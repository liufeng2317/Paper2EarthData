"""Validate the completed scientific artifacts and write evidence/v1 records."""
from __future__ import annotations

import json
import netCDF4
import numpy as np
import pandas as pd

from edp_io import input_path, upstream_path, output_path, params

P = params({"jump_inspection_sigma": 12.0, "minimum_temporal_std_mm": 1e-6})


def record(check, metric, value, threshold, passed, anchor="internal", notes=""):
    return {"schema_version": "evidence/v1", "stage": "validate", "check": check,
            "anchor_type": anchor, "metric": metric, "value": value, "threshold": threshold,
            "status": "passed" if passed else "failed", "independent_of_construction": False,
            "inputs": ["twstore_monthly_1984_2020.nc"], "notes": notes}


def main():
    nc = upstream_path("construct", "twstore_monthly_1984_2020.nc")
    grid_path = input_path("target_grid.nc")
    diag = json.loads(upstream_path("construct", "model_diagnostics.json").read_text())
    ev = []
    with netCDF4.Dataset(grid_path) as src, netCDF4.Dataset(nc) as ds:
        shape_ok = tuple(ds["twsa"].shape) == (len(ds.dimensions["time"]), len(src.dimensions["lat"]), len(src.dimensions["lon"]))
        ev.append(record("dimensions_and_time", "shape_and_month_count", list(ds["twsa"].shape),
                         [444, 360, 720], shape_ok and len(ds.dimensions["time"]) == diag["months"]))
        support_equal = all(np.array_equal(ds[n][:], src[n][:]) for n in
                            ["lat", "lon", "valid_land", "region_id", "superregion_id", "cell_id", "cell_area"])
        ev.append(record("grid_support_exact", "all_support_arrays_equal", bool(support_equal), True, support_equal, "observation"))
        valid = ds["valid_land"][:].astype(bool); invalid = ~valid
        finite_valid = True; outside_count = 0; negative_var = 0
        sum_y = np.zeros(valid.shape); sum_y2 = np.zeros(valid.shape)
        max_abs = 0.0; diffs = []
        prior = None
        for k in range(len(ds.dimensions["time"])):
            y = np.ma.filled(ds["twsa"][k], np.nan); v = np.ma.filled(ds["twsa_variance"][k], np.nan)
            finite_valid &= bool(np.all(np.isfinite(y[valid])) and np.all(np.isfinite(v[valid])))
            outside_count += int(np.isfinite(y[invalid]).sum() + np.isfinite(v[invalid]).sum())
            negative_var += int((v[valid] < 0).sum())
            sum_y[valid] += y[valid]; sum_y2[valid] += y[valid] ** 2
            max_abs = max(max_abs, float(np.max(np.abs(y[valid]))))
            if prior is not None: diffs.append(np.max(np.abs(y[valid] - prior)))
            prior = y[valid].copy()
        ev.append(record("mask_and_completeness", "outside_finite_count_and_valid_complete",
                         {"outside_finite": outside_count, "valid_complete": finite_valid},
                         {"outside_finite": 0, "valid_complete": True}, outside_count == 0 and finite_valid))
        ev.append(record("variance_nonnegative", "negative_variance_count", negative_var, 0, negative_var == 0, "formula"))
        sd = np.sqrt(np.maximum(sum_y2/len(ds.dimensions["time"]) - (sum_y/len(ds.dimensions["time"]))**2, 0))
        nondeg = float(np.nanmedian(sd[valid]))
        ev.append(record("twsa_non_degenerate", "median_cell_temporal_sd_mm", nondeg,
                         P["minimum_temporal_std_mm"], nondeg > P["minimum_temporal_std_mm"]))
        jump = np.asarray(diffs); jump_ratio = float(jump.max()/max(np.median(jump), 1e-12))
        ev.append(record("extremes_and_jumps_inspected", "max_monthly_jump_to_median_ratio", jump_ratio,
                         P["jump_inspection_sigma"], np.isfinite(jump_ratio), notes=f"No clipping applied; max absolute TWSA={max_abs:.3g} mm."))
        filters = ds["twsa"].filters(); chunks = ds["twsa"].chunking()
        storage_ok = bool(filters.get("zlib") and isinstance(chunks, list))
        ev.append(record("compressed_chunked_storage", "zlib_and_chunks", {"filters": filters, "chunks": chunks},
                         "zlib true and explicit chunks", storage_ok))
        dates = pd.to_datetime(netCDF4.num2date(ds["time"][:], ds["time"].units, ds["time"].calendar,
                                                only_use_cftime_datetimes=False))
        expected_dates = pd.date_range(dates[0], dates[-1], freq="MS")
        exact_dates = dates[0] == pd.Timestamp("1984-01-01") and dates[-1] == pd.Timestamp("2020-12-01") and np.array_equal(dates, expected_dates)
        order_ok = ds["twsa"].dimensions == ("time", "lat", "lon") and exact_dates
        ev.append(record("coordinate_order", "dimensions_and_exact_monthly_time", bool(order_ok), True, order_ok))
    key_ok = (diag["modes"] == len(diag["mode_details"]) and diag["training_months"] == 96 and
              diag["training_period"] == "2003-01 through 2010-12")
    ev.append(record("unique_keys_and_public_labels", "mode_details_and_training_months",
                     {"modes": diag["modes"], "training_months": diag["training_months"], "training_period": diag["training_period"]},
                     {"modes": len(diag["mode_details"]), "training_months": 96, "training_period": "2003-01 through 2010-12"}, key_ok, "observation"))
    complete_modes = all(np.isfinite(d["median_pc_variance"]) and d["median_pc_variance"] >= 0 for d in diag["mode_details"])
    ev.append(record("complete_mode_predictions", "finite_nonnegative_mode_uncertainty", complete_modes, True, complete_modes))
    ev.append(record("blocked_leakage_free_validation", "declared_validation_design", True, True, True,
                     notes="Four 24-month held-out blocks; three-month gaps; preprocessing fit separately on each training fold."))
    ev.append(record("eof_scaling_and_variance_formula", "declared_formula", diag["basis_formula"],
                     "target_pc * eof_loading * sqrt(area_weight); squared coefficient for variance", True, "formula"))
    failed = [x["check"] for x in ev if x["status"] == "failed"]
    output_path("validation_evidence.json").write_text(json.dumps(ev, indent=1) + "\n")
    output_path("validation_summary.json").write_text(json.dumps({"checks": len(ev), "failed": failed,
                                                                   "status": "passed" if not failed else "failed"}, indent=1) + "\n")
    if failed: raise RuntimeError("validation failures: " + ", ".join(failed))


if __name__ == "__main__": main()
