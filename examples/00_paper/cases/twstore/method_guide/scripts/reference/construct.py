"""Fit regional-mode models and reconstruct the gridded TWSA product."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import netCDF4
import numpy as np
import pandas as pd
from scipy import sparse

from edp_io import input_path, output_path, params

P = params({
    "ridge_alphas": [0.1, 1.0, 10.0, 100.0],
    "validation_blocks": 4,
    "validation_gap_months": 3,
    "slr_min_relative_improvement": 0.01,
    "weight_clip_min": 0.1,
    "weight_clip_max": 10.0,
    "uncertainty_month_shrinkage": 6.0,
    "uncertainty_disagreement_fraction": 0.25,
    "uncertainty_target_variance_fraction": 0.25,
    "compression_level": 4,
    "time_chunk": 1,
    "lat_chunk": 180,
    "lon_chunk": 360,
})

KEY = ["time", "region_id", "mode_id"]


def weighted_ridge_fit_predict(x_train, y_train, obs_var, x_pred, alpha):
    """Leakage-free standardization and deterministic variance-weighted ridge."""
    mu = np.mean(x_train, axis=0)
    sd = np.std(x_train, axis=0)
    keep = np.isfinite(sd) & (sd > 1e-12) & np.all(np.isfinite(x_train), axis=0)
    if not np.any(keep):
        w = np.ones(len(y_train))
        return np.full(len(x_pred), np.average(y_train, weights=w)), 0
    z = (x_train[:, keep] - mu[keep]) / sd[keep]
    zp = (x_pred[:, keep] - mu[keep]) / sd[keep]
    med = max(float(np.median(obs_var)), 1e-12)
    w = np.clip(med / np.maximum(obs_var, 1e-12), P["weight_clip_min"], P["weight_clip_max"])
    design = np.column_stack([np.ones(len(z)), z])
    lhs = design.T @ (w[:, None] * design)
    penalty = np.eye(lhs.shape[0]) * float(alpha)
    penalty[0, 0] = 0.0
    rhs = design.T @ (w * y_train)
    try:
        coef = np.linalg.solve(lhs + penalty, rhs)
    except np.linalg.LinAlgError:
        coef = np.linalg.lstsq(lhs + penalty, rhs, rcond=None)[0]
    return np.column_stack([np.ones(len(zp)), zp]) @ coef, int(keep.sum())


def validate_inputs(features, targets, basis, static, slr, grid, contract):
    errors = []
    for name, frame, key in [
        ("features", features, KEY), ("targets", targets, KEY), ("slr", slr, KEY),
        ("basis", basis, ["region_id", "cell_id", "mode_id"]),
    ]:
        if frame.duplicated(key).any(): errors.append(f"duplicate {name} keys")
    modes = lambda d: set(map(tuple, d[["region_id", "mode_id"]].drop_duplicates().to_numpy()))
    if not (modes(features) == modes(targets) == modes(basis) == modes(slr)):
        errors.append("mode support mismatch")
    if set(static.region_id) != set(features.region_id): errors.append("region support mismatch")
    if not np.array_equal(features[KEY].to_numpy(), slr[KEY].to_numpy()): errors.append("SLR key order mismatch")
    if not np.allclose(features.slr_pc, slr.slr_pc, rtol=0, atol=0): errors.append("SLR values mismatch")
    expected = pd.date_range(features.time.min(), features.time.max(), freq="MS")
    if not np.array_equal(features.time.drop_duplicates().to_numpy(), expected.to_numpy()): errors.append("feature time gaps")
    train_expected = pd.date_range(targets.time.min(), targets.time.max(), freq="MS")
    if not np.array_equal(targets.time.drop_duplicates().to_numpy(), train_expected.to_numpy()): errors.append("target time gaps")
    declared_training = contract.get("time", {}).get("training_period", "")
    actual_training = f"{targets.time.min():%Y-%m} through {targets.time.max():%Y-%m}"
    if declared_training and actual_training != declared_training: errors.append("target labels outside declared training period")
    valid_ids = set(grid.cell_id.values[grid.valid_land.values.astype(bool)].astype(int))
    if set(basis.cell_id.astype(int)) != valid_ids: errors.append("basis/grid cell support mismatch")
    if errors: raise ValueError("; ".join(errors))
    return {
        "feature_rows": len(features), "target_rows": len(targets), "basis_rows": len(basis),
        "months": len(expected), "training_months": len(train_expected),
        "training_period": actual_training,
        "regions": features.region_id.nunique(), "modes": len(modes(features)),
        "valid_land_cells": len(valid_ids), "contract_case_id": contract.get("case_id"),
    }


def main():
    features = pd.read_csv(input_path("regional_mode_features.csv.gz"), parse_dates=["time"])
    targets = pd.read_csv(input_path("target_pc_training.csv.gz"), parse_dates=["time"])
    basis = pd.read_csv(input_path("regional_eof_basis.csv.gz"))
    static = pd.read_csv(input_path("regional_static.csv.gz"))
    slr = pd.read_csv(input_path("slr_doris_pc.csv.gz"), parse_dates=["time"])
    with open(input_path("input_contract.json"), encoding="utf-8") as fh: contract = json.load(fh)
    with open(input_path("source_lineage.json"), encoding="utf-8") as fh: lineage = json.load(fh)
    import xarray as xr
    grid = xr.open_dataset(input_path("target_grid.nc"), decode_cf=False).load()
    audit = validate_inputs(features, targets, basis, static, slr, grid, contract)

    feature_cols = [c for c in features.columns if c not in KEY + ["slr_pc"]]
    climate_cols = feature_cols
    augmented_cols = feature_cols + ["slr_pc"]
    mode_keys = (features[["region_id", "mode_id"]].drop_duplicates()
                 .sort_values(["region_id", "mode_id"]).reset_index(drop=True))
    ntime, nmodes = features.time.nunique(), len(mode_keys)
    pc = np.empty((ntime, nmodes), dtype=np.float64)
    pc_var = np.empty_like(pc)
    climate_pc = np.empty_like(pc)
    slr_pc_pred = np.empty_like(pc)
    detail, choices = [], {"climate": 0, "climate_plus_slr": 0}

    for j, row in mode_keys.iterrows():
        r, m = int(row.region_id), int(row.mode_id)
        fg = features[(features.region_id == r) & (features.mode_id == m)].sort_values("time")
        tg = targets[(targets.region_id == r) & (targets.mode_id == m)].sort_values("time")
        merged = tg.merge(fg, on=KEY, validate="one_to_one", sort=True)
        y = merged.target_pc.to_numpy(float)
        v = merged.target_pc_variance.to_numpy(float)
        n = len(y)
        blocks = np.array_split(np.arange(n), int(P["validation_blocks"]))
        scores, oof = {}, {}
        for candidate, cols in [("climate", climate_cols), ("climate_plus_slr", augmented_cols)]:
            x = merged[cols].to_numpy(float)
            for alpha in P["ridge_alphas"]:
                pred = np.full(n, np.nan)
                for val in blocks:
                    gap = int(P["validation_gap_months"])
                    lo, hi = max(0, val[0] - gap), min(n, val[-1] + gap + 1)
                    train = np.ones(n, dtype=bool); train[lo:hi] = False
                    pred[val], _ = weighted_ridge_fit_predict(x[train], y[train], v[train], x[val], alpha)
                rmse = float(np.sqrt(np.mean((y - pred) ** 2)))
                scores[(candidate, float(alpha))] = rmse
                oof[(candidate, float(alpha))] = pred
        ca = min(map(float, P["ridge_alphas"]), key=lambda a: scores[("climate", a)])
        sa = min(map(float, P["ridge_alphas"]), key=lambda a: scores[("climate_plus_slr", a)])
        crmse, srmse = scores[("climate", ca)], scores[("climate_plus_slr", sa)]
        improvement = (crmse - srmse) / max(crmse, 1e-12)
        selected = "climate_plus_slr" if improvement >= P["slr_min_relative_improvement"] else "climate"
        alpha = sa if selected == "climate_plus_slr" else ca
        cols = augmented_cols if selected == "climate_plus_slr" else climate_cols
        pred, used = weighted_ridge_fit_predict(merged[cols].to_numpy(float), y, v,
                                                fg[cols].to_numpy(float), alpha)
        cpred, _ = weighted_ridge_fit_predict(merged[climate_cols].to_numpy(float), y, v,
                                              fg[climate_cols].to_numpy(float), ca)
        spred, _ = weighted_ridge_fit_predict(merged[augmented_cols].to_numpy(float), y, v,
                                              fg[augmented_cols].to_numpy(float), sa)
        residual = y - oof[(selected, alpha)]
        overall = float(np.mean(residual ** 2))
        month_var = {}
        shrink = float(P["uncertainty_month_shrinkage"])
        months = merged.time.dt.month.to_numpy()
        for mon in range(1, 13):
            rr = residual[months == mon] ** 2
            month_var[mon] = (float(rr.sum()) + shrink * overall) / (len(rr) + shrink)
        out_month = fg.time.dt.month.to_numpy()
        base = np.array([month_var[x] for x in out_month])
        obs_component = P["uncertainty_target_variance_fraction"] * float(np.median(v))
        disagreement = P["uncertainty_disagreement_fraction"] * (cpred - spred) ** 2
        variance = np.maximum(base + obs_component + disagreement, 0.0)
        if not (np.all(np.isfinite(pred)) and np.all(np.isfinite(variance))):
            raise ValueError(f"non-finite result for mode {(r, m)}")
        pc[:, j], pc_var[:, j] = pred, variance
        climate_pc[:, j], slr_pc_pred[:, j] = cpred, spred
        choices[selected] += 1
        detail.append({"region_id": r, "mode_id": m, "selected": selected, "alpha": alpha,
                       "climate_rmse": crmse, "climate_plus_slr_rmse": srmse,
                       "relative_slr_improvement": improvement, "features_used": used,
                       "median_pc_variance": float(np.median(variance))})

    # Sparse cell-by-mode synthesis matrix: loading and sqrt(area_weight), exactly once.
    mode_index = {(int(r.region_id), int(r.mode_id)): i for i, r in mode_keys.iterrows()}
    valid_flat = np.flatnonzero(grid.valid_land.values.astype(bool).ravel())
    cell_to_col = {int(grid.cell_id.values.ravel()[k]): i for i, k in enumerate(valid_flat)}
    rows = basis.cell_id.map(cell_to_col).to_numpy(int)
    cols = np.array([mode_index[(int(r), int(m))] for r, m in basis[["region_id", "mode_id"]].to_numpy()], int)
    coeff = basis.eof_loading.to_numpy(float) * np.sqrt(basis.area_weight.to_numpy(float))
    B = sparse.coo_matrix((coeff, (rows, cols)), shape=(len(valid_flat), nmodes)).tocsr()

    ncpath = output_path("twstore_monthly_1984_2020.nc")
    lat, lon = grid.lat.values, grid.lon.values
    times = pd.DatetimeIndex(features.time.drop_duplicates().sort_values())
    with netCDF4.Dataset(ncpath, "w", format="NETCDF4") as ds:
        ds.createDimension("time", len(times)); ds.createDimension("lat", len(lat)); ds.createDimension("lon", len(lon))
        tv = ds.createVariable("time", "i4", ("time",)); tv[:] = netCDF4.date2num(times.to_pydatetime(), "days since 1984-01-01", "proleptic_gregorian")
        tv.units = "days since 1984-01-01"; tv.calendar = "proleptic_gregorian"; tv.standard_name = "time"; tv.long_name = "month start"
        lav = ds.createVariable("lat", "f8", ("lat",)); lav[:] = lat; lav.units = "degrees_north"; lav.standard_name = "latitude"; lav.axis = "Y"
        lov = ds.createVariable("lon", "f8", ("lon",)); lov[:] = lon; lov.units = "degrees_east"; lov.standard_name = "longitude"; lov.axis = "X"
        for name, dtype in [("valid_land", "i1"), ("region_id", "i2"), ("superregion_id", "i2"), ("cell_id", "i4"), ("cell_area", "f8")]:
            vv = ds.createVariable(name, dtype, ("lat", "lon"), zlib=True, complevel=P["compression_level"])
            vv[:] = grid[name].values
        ds.variables["valid_land"].long_name = "valid reconstruction land mask"
        ds.variables["region_id"].long_name = "regional EOF region identifier"
        ds.variables["superregion_id"].long_name = "superregion identifier"
        ds.variables["cell_id"].long_name = "source grid cell identifier"
        ds.variables["cell_area"].units = "m2"; ds.variables["cell_area"].long_name = "spherical Earth grid-cell area"
        chunks = (min(P["time_chunk"], len(times)), min(P["lat_chunk"], len(lat)), min(P["lon_chunk"], len(lon)))
        kw = dict(zlib=True, complevel=P["compression_level"], shuffle=True, chunksizes=chunks, fill_value=np.float32(-9999.0))
        tw = ds.createVariable("twsa", "f4", ("time", "lat", "lon"), **kw)
        va = ds.createVariable("twsa_variance", "f4", ("time", "lat", "lon"), **kw)
        tw.units = "mm"; tw.long_name = "terrestrial water storage anomaly"
        va.units = "mm2"; va.long_name = "terrestrial water storage anomaly variance"
        tw.coordinates = "time lat lon"; va.coordinates = "time lat lon"
        full_size = len(lat) * len(lon)
        for start in range(0, len(times), 12):
            stop = min(start + 12, len(times))
            vals = (B @ pc[start:stop].T).T
            vars_ = (B.multiply(B) @ pc_var[start:stop].T).T
            out = np.full((stop-start, full_size), np.nan, np.float32); out[:, valid_flat] = vals.astype(np.float32)
            outv = np.full_like(out, np.nan); outv[:, valid_flat] = vars_.astype(np.float32)
            tw[start:stop] = out.reshape(stop-start, len(lat), len(lon))
            va[start:stop] = outv.reshape(stop-start, len(lat), len(lon))
        ds.title = "TWSTORE bounded multidecadal terrestrial-water-storage reconstruction"
        ds.summary = "Monthly TWSA reconstructed independently in supplied regional GRACE EOF modes from climate predictors and an optional SLR-DORIS constraint selected by gap-blocked validation."
        ds.source = "Supplied bounded TWSTORE v0.4 regional-mode package; see source_lineage.json"
        ds.source_lineage = f"paper DOI {lineage.get('paper_doi')}; bounded package case {lineage.get('bounded_scope', {}).get('period')}"
        ds.history = f"created {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} by executable workflow"
        ds.reconstruction_method = "Per-mode variance-weighted ridge; four contiguous temporal validation blocks with a three-month exclusion gap; SLR candidate accepted at >=1% RMSE improvement; EOF synthesis is PC*eof_loading*sqrt(area_weight)."
        ds.uncertainty = "Modes are assumed mutually independent. PC variance combines blocked residual variance by calendar month (shrunk), 0.25 median target-observation variance, and 0.25 squared climate-versus-SLR model disagreement; grid variance is sum(coefficient^2*PC variance)."
        ds.covariance_assumption = "regional EOF mode prediction errors independent across modes and regions"
        ds.spatial_resolution = "0.5 degree sampling grid; effective resolving scale approximately 330 km (several hundred kilometres)"
        ds.interpretation_boundary = "Conditional on supplied EOF basis, 2003-2010 public targets, predictors, SLR-DORIS series, and blocked-validation model; structural EOF stationarity and water-management errors are not fully represented."
        ds.climatology_note = "Overview deseasonalization uses the full 1984-2020 monthly climatology."
        ds.Conventions = "CF-1.8"

    np.savez_compressed(output_path("regional_pc_predictions.npz"), time=times.strftime("%Y-%m-%d").to_numpy(),
                        region_id=mode_keys.region_id.to_numpy(), mode_id=mode_keys.mode_id.to_numpy(),
                        pc=pc, pc_variance=pc_var, climate_pc=climate_pc, climate_plus_slr_pc=slr_pc_pred)
    q = lambda a: {str(x): float(np.quantile(a, x)) for x in (0, .25, .5, .75, 1)}
    audit.update({"feature_columns_climate": climate_cols, "candidate_selection_counts": choices,
                  "blocked_rmse_quantiles": q([d["climate_plus_slr_rmse"] if d["selected"] == "climate_plus_slr" else d["climate_rmse"] for d in detail]),
                  "pc_variance_quantiles": q(pc_var.ravel()), "mode_details": detail,
                  "basis_formula": contract["basis_reconstruction"], "covariance_assumption": "independent regional modes"})
    output_path("model_diagnostics.json").write_text(json.dumps(audit, indent=1) + "\n")


if __name__ == "__main__": main()
