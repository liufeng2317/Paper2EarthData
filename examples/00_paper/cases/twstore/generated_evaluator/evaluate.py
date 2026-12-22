#!/usr/bin/env python3
"""Deterministic evaluator for the bounded TWSTORE reconstruction task."""

import argparse
import json
import os
import sys
import warnings

import numpy as np
import pandas as pd
from netCDF4 import Dataset, num2date

warnings.filterwarnings("ignore")

LEVEL_SCORE = {"S0": 0.0, "S1": 0.2, "S2": 0.4, "S3": 0.6,
               "S4": 0.8, "S5": 1.0}


def native(x):
    if x is None:
        return None
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if isinstance(x, (int, np.integer)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return float(x) if np.isfinite(x) else None
    return x


def criterion(cid, level, metric, value, threshold, passed, source,
              pairs=None, required=None, judged=True):
    return {"id": cid, "level": level, "metric": metric,
            "value": native(value), "threshold": native(threshold),
            "passed": bool(passed), "pairs": native(pairs),
            "required": native(required), "source": source,
            "judged": bool(judged)}


def result(level, criteria, reasons):
    return {"score": LEVEL_SCORE[level], "level": level,
            "criteria": criteria, "reason_codes": sorted(set(reasons))}


def fail0(code, metric="readable requested NetCDF", value=0):
    c = criterion("S0_USABLE", "S0", metric, value, 1, False,
                  "Request: Core scientific outputs", judged=True)
    print(json.dumps(result("S0", [c], [code]), allow_nan=False))


def corr(a, b):
    a = np.asarray(a, float); b = np.asarray(b, float)
    m = np.isfinite(a) & np.isfinite(b)
    if m.sum() < 3 or np.std(a[m]) == 0 or np.std(b[m]) == 0:
        return np.nan
    return float(np.corrcoef(a[m], b[m])[0, 1])


def deseason(s, dates):
    s = np.asarray(s, float).copy()
    months = np.array([d.month for d in dates])
    for m in range(1, 13):
        q = months == m
        s[q] -= np.mean(s[q])
    return s


def yearly_means(values, dates):
    years = np.array([d.year for d in dates])
    uy = np.unique(years)
    return uy, np.array([np.mean(np.asarray(values)[years == y]) for y in uy])


def bootstrap_improvement(product, author, truth, nboot=4000):
    """Lower 95% paired-block bootstrap bound on RMSE improvement."""
    product = np.asarray(product); author = np.asarray(author); truth = np.asarray(truth)
    n = len(truth)
    rng = np.random.default_rng(20250618)
    ix = rng.integers(0, n, size=(nboot, n))
    ea = author - truth; ep = product - truth
    dif = np.sqrt(np.mean(ea[ix] ** 2, axis=1)) - np.sqrt(np.mean(ep[ix] ** 2, axis=1))
    return float(np.quantile(dif, 0.025))


def bootstrap_secondary(product, author, truth, nboot=4000):
    """Lower paired-block bounds for correlation and trend-error gains."""
    product = np.asarray(product); author = np.asarray(author); truth = np.asarray(truth)
    n = len(truth); tt = np.arange(n, dtype=float)
    rng = np.random.default_rng(20250619)
    cg, tg = [], []
    for ix in rng.integers(0, n, size=(nboot, n)):
        if np.std(truth[ix]) == 0:
            continue
        cg.append(corr(author[ix], truth[ix]) * -1 + corr(product[ix], truth[ix]))
        ti = tt[ix]; ti = ti-ti.mean(); den = np.sum(ti*ti)
        if den <= 0:
            continue
        st = np.sum(ti*truth[ix])/den
        sa = np.sum(ti*author[ix])/den
        sp = np.sum(ti*product[ix])/den
        tg.append(abs(sa-st)-abs(sp-st))
    return float(np.quantile(cg, .025)), float(np.quantile(tg, .025))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--reference-dir", required=True)
    args = ap.parse_args()
    path = os.path.join(args.output_dir, "twstore_monthly_1984_2020.nc")
    if not os.path.isfile(path):
        return fail0("MISSING_NETCDF")

    ref = os.path.abspath(args.reference_dir)
    inp = os.path.join(ref, "task_input", "input")
    criteria, reasons = [], []
    try:
        grid_path = os.path.join(inp, "target_grid.nc")
        gd = Dataset(grid_path, "r")
        lat0 = np.asarray(gd.variables["lat"][:])
        lon0 = np.asarray(gd.variables["lon"][:])
        support_names = ["valid_land", "region_id", "superregion_id", "cell_id", "cell_area"]
        support = {n: np.asarray(gd.variables[n][:]) for n in support_names}
        gd.close()
        valid = support["valid_land"].astype(bool)
        if valid.sum() != 59354:
            raise ValueError("reference grid is inconsistent")
        ds = Dataset(path, "r")
    except Exception:
        return fail0("UNREADABLE_NETCDF")

    # S0: enough structure to compare.
    try:
        needed = set(["time", "lat", "lon", "twsa", "twsa_variance"] + support_names)
        names_ok = needed.issubset(ds.variables)
        dims_ok = (len(ds.dimensions.get("time", [])) == 444 and
                   len(ds.dimensions.get("lat", [])) == 360 and
                   len(ds.dimensions.get("lon", [])) == 720 and
                   ds.variables["twsa"].dimensions == ("time", "lat", "lon") and
                   ds.variables["twsa_variance"].dimensions == ("time", "lat", "lon"))
    except Exception:
        names_ok = dims_ok = False
    usable = names_ok and dims_ok
    criteria.append(criterion("S0_USABLE", "S0", "required variables and comparable dimensions",
                              int(usable), 1, usable, "Request: Core scientific outputs"))
    if not usable:
        ds.close()
        return print(json.dumps(result("S0", criteria, ["MALFORMED_STRUCTURE"]), allow_nan=False))

    try:
        # Coordinate and support checks are exact because these are copied authoritative inputs.
        coords_ok = (np.array_equal(np.asarray(ds.variables["lat"][:]), lat0) and
                     np.array_equal(np.asarray(ds.variables["lon"][:]), lon0))
        try:
            tv = ds.variables["time"]
            dd = num2date(tv[:], tv.units, getattr(tv, "calendar", "standard"),
                          only_use_cftime_datetimes=False,
                          only_use_python_datetimes=True)
            dates = list(dd)
            expected = list(pd.date_range("1984-01-01", "2020-12-01", freq="MS").to_pydatetime())
            time_ok = all(a.year == b.year and a.month == b.month and a.day == 1
                          for a, b in zip(dates, expected)) and len(dates) == 444
        except Exception:
            dates = list(pd.date_range("1984-01-01", "2020-12-01", freq="MS").to_pydatetime())
            time_ok = False
        support_ok = True
        for n in support_names:
            z = np.asarray(ds.variables[n][:])
            if z.shape != support[n].shape or ds.variables[n].dimensions != ("lat", "lon"):
                support_ok = False; break
            if np.issubdtype(support[n].dtype, np.floating):
                support_ok &= np.array_equal(z, support[n], equal_nan=True)
            else:
                support_ok &= np.array_equal(z, support[n])
        units1 = str(getattr(ds.variables["twsa"], "units", "")).lower().replace(" ", "")
        units2 = str(getattr(ds.variables["twsa_variance"], "units", "")).lower().replace(" ", "")
        units_ok = units1 == "mm" and units2 in {"mm2", "mm^2", "mm²"}
        attrs_blob = " ".join(a + " " + str(getattr(ds, a, "")) for a in ds.ncattrs()).lower()
        attrs_blob += " " + " ".join(a + " " + str(getattr(ds.variables[n], a, ""))
                                      for n in ["time", "lat", "lon", "twsa", "twsa_variance"]
                                      for a in ds.variables[n].ncattrs()).lower()
        metadata_ok = (all(w in attrs_blob for w in ["reconstruct", "uncert", "resolution"]) and
                       ("source" in attrs_blob or "lineage" in attrs_blob))
        chunk_ok = True
        for n in ["twsa", "twsa_variance"]:
            v = ds.variables[n]
            ch = v.chunking()
            filt = v.filters() or {}
            chunk_ok &= ch != "contiguous" and bool(filt.get("zlib", False) or filt.get("szip", False))

        # One streaming pass supplies completeness and all aggregate diagnostics.
        flat_valid = valid.ravel()
        area = support["cell_area"].ravel()[flat_valid].astype(float)
        area_sum = area.sum()
        rid_all = support["region_id"].ravel()[flat_valid].astype(int)
        region_ids = np.unique(rid_all)
        rindex = {r: i for i, r in enumerate(region_ids)}
        ri = np.array([rindex[r] for r in rid_all])
        rarea = np.bincount(ri, weights=area, minlength=len(region_ids))
        glob = np.empty(444); glob_var_cellmean = np.empty(444)
        reg = np.empty((444, len(region_ids)))
        trend_num = np.zeros(flat_valid.sum(), dtype=np.float64)
        x = np.arange(444, dtype=float); x -= x.mean(); trend_den = np.sum(x*x)
        finite_valid = True; missing_invalid = True; var_nonneg = True
        max_abs = 0.0; prev = None; max_jump = 0.0
        mean_var_space = np.zeros(flat_valid.sum(), dtype=float)
        spatial_sd = []
        for lo in range(0, 444, 12):
            hi = min(444, lo + 12)
            yy = np.ma.filled(np.ma.asarray(ds.variables["twsa"][lo:hi], dtype=float), np.nan).reshape(hi-lo, -1)
            vv = np.ma.filled(np.ma.asarray(ds.variables["twsa_variance"][lo:hi], dtype=float), np.nan).reshape(hi-lo, -1)
            yv, va = yy[:, flat_valid], vv[:, flat_valid]
            finite_valid &= bool(np.isfinite(yv).all() and np.isfinite(va).all())
            missing_invalid &= bool((~np.isfinite(yy[:, ~flat_valid])).all() and
                                    (~np.isfinite(vv[:, ~flat_valid])).all())
            if finite_valid:
                var_nonneg &= bool((va >= 0).all())
                max_abs = max(max_abs, float(np.max(np.abs(yv))))
                for j in range(hi-lo):
                    k = lo+j
                    glob[k] = np.dot(yv[j], area)/area_sum
                    glob_var_cellmean[k] = np.dot(va[j], area)/area_sum
                    reg[k] = np.bincount(ri, weights=yv[j]*area,
                                         minlength=len(region_ids))/rarea
                    trend_num += x[k]*yv[j]
                    mean_var_space += va[j]/444.0
                    spatial_sd.append(float(np.std(yv[j])))
                    if prev is not None:
                        max_jump = max(max_jump, float(np.quantile(np.abs(yv[j]-prev), .999)))
                    prev = yv[j].copy()
        coverage_ok = finite_valid and missing_invalid
        coords_all = coords_ok and time_ok and support_ok
        criteria.extend([
            criterion("S1_COORDS_SUPPORT", "S1", "exact authoritative coordinates/support", int(coords_all), 1,
                      coords_all, "Request: Spatial reconstruction and input_contract.json"),
            criterion("S1_UNITS", "S1", "declared twsa/variance units", int(units_ok), 1, units_ok,
                      "Request: Core scientific outputs"),
            criterion("S1_COVERAGE_MASK", "S1", "complete valid land and missing invalid land", int(coverage_ok), 1,
                      coverage_ok, "Request: Scientific quality requirements"),
            criterion("S1_STORAGE", "S1", "both fields compressed and chunked", int(chunk_ok), 1, chunk_ok,
                      "Request: Core scientific outputs"),
            criterion("S1_METADATA", "S1", "method, uncertainty, lineage and resolution metadata", int(metadata_ok),
                      1, metadata_ok, "Request: Core scientific outputs")])
        s1 = all(c["passed"] for c in criteria if c["level"] == "S1")
        if not s1:
            ds.close()
            reasons += (["COORDINATE_OR_SUPPORT_MISMATCH"] if not coords_all else [])
            reasons += (["INVALID_COVERAGE_OR_MASK"] if not coverage_ok else [])
            reasons += (["UNITS_STORAGE_OR_METADATA_NONCOMPLIANT"] if not (units_ok and chunk_ok and metadata_ok) else [])
            return print(json.dumps(result("S0", criteria, reasons), allow_nan=False))

        # Internal physical and method constraints.
        std_global = float(np.std(glob))
        sd_med = float(np.median(np.sqrt(mean_var_space)))
        cv_time = float(np.std(glob_var_cellmean)/np.mean(glob_var_cellmean)) if np.mean(glob_var_cellmean) > 0 else 0
        cv_space = float(np.std(mean_var_space)/np.mean(mean_var_space)) if np.mean(mean_var_space) > 0 else 0
        plausible = var_nonneg and max_abs <= 5000.0 and max_jump <= 1500.0
        nondeg = std_global >= 1.0 and np.median(spatial_sd) >= 1.0
        uncertainty_ok = (2.0 <= sd_med <= 300.0 and cv_time >= .01 and cv_space >= .05)

        # Check that sampled maps lie in the supplied regional EOF subspaces.
        basis = pd.read_csv(os.path.join(inp, "regional_eof_basis.csv.gz"),
                            usecols=["region_id", "cell_id", "area_weight", "mode_id", "eof_loading"])
        cidflat = support["cell_id"].ravel()
        pos = {int(c): i for i, c in enumerate(cidflat) if c >= 0}
        sample_months = [0, 63, 127, 191, 255, 319, 383, 443]
        resid2 = total2 = vresid2 = vtotal2 = 0.0
        for k in sample_months:
            field = np.ma.filled(np.ma.asarray(ds.variables["twsa"][k], dtype=float), np.nan).ravel()
            vfield = np.ma.filled(np.ma.asarray(ds.variables["twsa_variance"][k], dtype=float), np.nan).ravel()
            for r, bg in basis.groupby("region_id", sort=False):
                cells = bg.cell_id.drop_duplicates().to_numpy(dtype=int)
                modes = np.sort(bg.mode_id.unique())
                piv = bg.pivot(index="cell_id", columns="mode_id", values="eof_loading").reindex(index=cells, columns=modes)
                aw = bg.drop_duplicates("cell_id").set_index("cell_id").reindex(cells).area_weight.to_numpy()
                B = piv.to_numpy()*np.sqrt(aw)[:, None]
                y = np.array([field[pos[c]] for c in cells])
                coef = np.linalg.lstsq(B, y, rcond=None)[0]
                e = y-B@coef
                resid2 += float(e@e); total2 += float(y@y)
                # Any declared within-region covariance is legitimate: its
                # propagated diagonal lies in span{B_i B_j, i<=j}.
                By = np.column_stack([B[:, i]*B[:, j]
                                      for i in range(B.shape[1])
                                      for j in range(i, B.shape[1])])
                vy = np.array([vfield[pos[c]] for c in cells])
                vcoef = np.linalg.lstsq(By, vy, rcond=None)[0]
                ve = vy-By@vcoef
                vresid2 += float(ve@ve); vtotal2 += float(vy@vy)
        eof_rel = float(np.sqrt(resid2/max(total2, 1e-30)))
        veof_rel = float(np.sqrt(vresid2/max(vtotal2, 1e-30)))
        eof_ok = eof_rel <= .02
        veof_ok = veof_rel <= .02
        criteria.extend([
            criterion("S2_PHYSICAL", "S2", "nonnegative variance, |TWSA| and jump limits", int(plausible), 1,
                      plausible, "Request: Scientific quality requirements; judgement limits 5000/1500 mm"),
            criterion("S2_NONDEGENERATE", "S2", "global and spatial standard deviation >= 1 mm", int(nondeg), 1,
                      nondeg, "Request: empty or constant reconstructions are failures"),
            criterion("S2_UNCERTAINTY", "S2", "finite varying uncertainty with median SD in [2,300] mm",
                      int(uncertainty_ok), 1, uncertainty_ok,
                      "Article Sect. 2.3 (typical 20-60 mm); widened judgement bounds"),
            criterion("S2_EOF_SUBSPACE", "S2", "sampled relative residual from regional EOF spaces", eof_rel, .02,
                      eof_ok, "input_contract.json reconstruction equation; float precision allowance"),
            criterion("S2_VARIANCE_PROPAGATION", "S2", "sampled residual from squared-loading variance spaces",
                      veof_rel, .02, veof_ok,
                      "Request: variance-propagation form; allows any within-region covariance reading")])
        s2 = all(c["passed"] for c in criteria if c["level"] == "S2")
        if not s2:
            ds.close()
            reasons.append("INTERNAL_OR_METHOD_CONSTRAINT_FAILED")
            return print(json.dumps(result("S1", criteria, reasons), allow_nan=False))

        # Author diagnostics: broad, measured tolerances admit two defensible ridge readings.
        authg = pd.read_csv(os.path.join(ref, "author_global_diagnostics.csv.gz"), parse_dates=["time"])
        authr = pd.read_csv(os.path.join(ref, "author_regional_diagnostics.csv.gz"), parse_dates=["time"])
        gcorr = corr(glob, authg.twsa_mm)
        common_r = [r for r in authr.region_id.unique() if r in rindex]
        rc = []
        for r in common_r:
            ar = authr[authr.region_id == r].sort_values("time").twsa_mm.to_numpy()
            rc.append(corr(reg[:, rindex[r]], ar))
        rmed = float(np.nanmedian(rc))
        slope = (trend_num/trend_den)*12.0
        at = Dataset(os.path.join(ref, "author_trend_map.nc"), "r")
        atrend = np.asarray(np.ma.filled(at.variables["twsa_trend"][:], np.nan), float).ravel()[flat_valid]
        at.close()
        tcorr = corr(slope, atrend)

        # Independent ESA: monthly deseasonalized measures, with years as independent pairs.
        esa = pd.read_csv(os.path.join(ref, "independent_esa_lws.csv.gz"), parse_dates=["time"])
        lookup = {pd.Timestamp(d): i for i, d in enumerate(dates)}
        ix = np.array([lookup[pd.Timestamp(t)] for t in esa.time], dtype=int)
        edates = list(esa.time.dt.to_pydatetime())
        ep = deseason(glob[ix], edates)
        ea = deseason(authg.twsa_mm.to_numpy()[ix], edates)
        ey = deseason(esa.lws_mm.to_numpy(), edates)
        prmse = float(np.sqrt(np.mean((ep-ey)**2)))
        armse = float(np.sqrt(np.mean((ea-ey)**2)))
        pcorr = corr(ep, ey); acorr = corr(ea, ey)
        # 95% sampling allowances from 24 yearly blocks, bounded below by table rounding.
        _, yp = yearly_means(ep, edates); _, ya = yearly_means(ea, edates); _, yy = yearly_means(ey, edates)
        rmse_allow = max(.25, 1.96*np.std(np.abs(ya-yy), ddof=1)/np.sqrt(24))
        corr_allow = max(.03, 1.96/np.sqrt(24-3)*(1-acorr*acorr))
        tt = np.arange(24, dtype=float); tt -= tt.mean(); tden = np.sum(tt*tt)
        pt = float(np.sum(tt*yp)/tden); atv = float(np.sum(tt*ya)/tden); yt = float(np.sum(tt*yy)/tden)
        ptrend_err = abs(pt-yt); atrend_err = abs(atv-yt)
        trend_se = float(np.std((ya-yy) - np.polyval(np.polyfit(tt, ya-yy, 1), tt), ddof=2)
                         / np.sqrt(tden))
        criteria.extend([
            criterion("S3_AUTHOR_GLOBAL", "S3", "monthly correlation with author global series", gcorr, .80,
                      gcorr >= .80, "A diagnostics; tolerance measured from two defensible task-input rebuilds",
                      37, 30),
            criterion("S3_AUTHOR_REGIONAL", "S3", "median regional temporal correlation", rmed, .70,
                      rmed >= .70, "A diagnostics; tolerance measured from two defensible task-input rebuilds",
                      len(common_r), 30),
            criterion("S3_AUTHOR_TRENDS", "S3", "spatial correlation with author trend map", tcorr, .65,
                      tcorr >= .65, "A trend map; tolerance measured from two defensible task-input rebuilds",
                      len(common_r), 30),
            criterion("S3_ESA_RMSE", "S3", "deseasonalized monthly RMSE against ESA (mm)", prmse,
                      armse+rmse_allow, prmse <= armse+rmse_allow,
                      "Article Table 5 author RMSD; A-vs-B 24-year sampling allowance",
                      24, 24),
            criterion("S3_ESA_CORR", "S3", "deseasonalized monthly correlation with ESA", pcorr,
                      acorr-corr_allow, pcorr >= acorr-corr_allow,
                      "Article Table 5 author correlation; Fisher sampling allowance",
                      24, 24),
            criterion("S3_ESA_TREND", "S3", "absolute annual trend error against ESA (mm/year)",
                      ptrend_err, atrend_err+1.96*trend_se, ptrend_err <= atrend_err+1.96*trend_se,
                      "Article Table 5 trend; A-vs-B regression uncertainty",
                      24, 24)])
        s3 = all(c["passed"] for c in criteria if c["level"] == "S3")
        if not s3:
            ds.close(); reasons.append("AUTHOR_LEVEL_EVIDENCE_FAILED")
            return print(json.dumps(result("S2", criteria, reasons), allow_nan=False))

        # S4: paired yearly-block bootstrap, rather than a point-estimate win.
        lower = bootstrap_improvement(yp, ya, yy)
        s4 = lower > 0
        criteria.append(criterion("S4_ESA_RMSE", "S4",
                                  "lower 95% paired-bootstrap bound on annual RMSE improvement (mm)",
                                  lower, 0.0, s4,
                                  "Independent ESA yearly blocks; deterministic paired bootstrap",
                                  24, 24))
        if not s4:
            ds.close(); reasons.append("NO_SIGNIFICANT_INDEPENDENT_IMPROVEMENT")
            return print(json.dumps(result("S3", criteria, reasons), allow_nan=False))

        # S5: significant RMSE win, higher correlation, and a majority of annual blocks.
        better_fraction = float(np.mean(np.abs(yp-yy) < np.abs(ya-yy)))
        corr_lower, trend_lower = bootstrap_secondary(yp, ya, yy)
        c_corr = criterion("S5_ESA_CORR", "S5", "lower 95% bootstrap bound on annual correlation gain",
                           corr_lower, 0.0, corr_lower > 0,
                           "Independent ESA yearly blocks; deterministic paired bootstrap", 24, 24)
        c_trend = criterion("S5_ESA_TREND", "S5", "lower 95% bootstrap bound on trend-error improvement",
                            trend_lower, 0.0, trend_lower > 0,
                            "Independent ESA yearly blocks; deterministic paired bootstrap", 24, 24)
        c_blocks = criterion("S5_ESA_BLOCKS", "S5", "fraction of years with smaller absolute error",
                             better_fraction, .5, better_fraction > .5,
                             "Independent ESA yearly blocks", 24, 24)
        criteria.extend([c_corr, c_trend, c_blocks])
        s5 = c_corr["passed"] and c_trend["passed"] and c_blocks["passed"]
        ds.close()
        if s5:
            return print(json.dumps(result("S5", criteria, []), allow_nan=False))
        reasons.append("NOT_BETTER_ON_ALL_MEASURES_OR_MOST_BLOCKS")
        return print(json.dumps(result("S4", criteria, reasons), allow_nan=False))
    except Exception:
        try: ds.close()
        except Exception: pass
        # Product-triggered read failures are valid inputs and must not crash the evaluator.
        criteria.append(criterion("S0_READ_COMPLETE", "S0", "all product arrays readable", 0, 1, False,
                                  "Request: product must read"))
        return print(json.dumps(result("S0", criteria, ["UNREADABLE_OR_MALFORMED_ARRAY"]), allow_nan=False))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        fail0("EVALUATION_INPUT_ERROR")
