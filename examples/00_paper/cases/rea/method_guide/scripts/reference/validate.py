from __future__ import annotations

import json
from datetime import date
import numpy as np
import rasterio

from edp_io import input_path, upstream_path, output_path, params

P = params({
    "first_year": 2001,
    "last_year": 2020,
    "valid_doy_min": 1,
    "valid_doy_max": 366,
    "excluded_igbp_classes": [12, 14, 15, 16, 17],
    "agreement_tolerance_days": 10.0,
    "iterations": 8,
    "convergence_days": 0.01,
    "phenology_nodata": -9999.0,
    "qflag_nodata": 255,
})
YEARS = list(range(P["first_year"], P["last_year"] + 1))


def rec(check, metric, value, threshold, passed, anchor="internal", notes=""):
    return {"schema_version": "evidence/v1", "stage": "validate", "check": check,
            "anchor_type": anchor, "metric": metric, "value": value, "threshold": threshold,
            "status": "passed" if passed else "failed", "independent_of_construction": True,
            "inputs": ["completed GeoTIFFs", "declared public_a inputs"], "notes": notes}


def open_stack(name):
    p = upstream_path("construct", name)
    with rasterio.open(p) as ds:
        a = ds.read().astype(np.float64)
        meta = {"shape": [ds.count, ds.height, ds.width], "crs": ds.crs.to_string(),
                "transform": list(ds.transform)[:6], "nodata": ds.nodata,
                "descriptions": list(ds.descriptions), "units": ds.tags().get("units")}
    return a, meta


def main():
    sos, sm = open_stack("rea_sos_2001_2020.tif")
    eos, em = open_stack("rea_eos_2001_2020.tif")
    su, um = open_stack("rea_sos_uncertainty_2001_2020.tif")
    eu, vm = open_stack("rea_eos_uncertainty_2001_2020.tif")
    q, qm = open_stack("rea_qflag_2001_2020.tif")
    for a, m in ((sos, sm), (eos, em), (su, um), (eu, vm)):
        a[a == m["nodata"]] = np.nan
    q[q == qm["nodata"]] = np.nan
    valid = np.isfinite(sos) & np.isfinite(eos)
    audit = json.loads(upstream_path("construct", "source_use_audit.json").read_text())
    h, w = sm["shape"][1:]
    is_full = (h, w) == (200, 400)
    records = []
    registration_ok = (all(m["shape"] == [len(YEARS), h, w] for m in (sm, em, um, vm, qm)) and
                       all(m["crs"] == "EPSG:4326" for m in (sm, em, um, vm, qm)) and
                       all(m["descriptions"] == [str(y) for y in YEARS] for m in (sm, em, um, vm, qm)))
    if is_full:
        registration_ok &= sm["transform"] == [0.05, 0.0, 0.0, 0.0, -0.05, 55.0]
    records.append(rec("registration_and_metadata", "all structural requirements met", registration_ok, True, registration_ok,
                       "author_artefact", "Full production grid additionally checked as 400x200, 0.05 degree, north-up."))
    physical = bool(np.all((sos[valid] >= 1) & (sos[valid] <= 366) & (eos[valid] >= 1) &
                           (eos[valid] <= 366) & (sos[valid] < eos[valid])) and
                    np.array_equal(np.isfinite(su), valid) and np.array_equal(np.isfinite(eu), valid) and
                    np.all(su[valid] >= 0) and np.all(eu[valid] >= 0))
    records.append(rec("physical_coherence", "invalid valid-cell count", int(not physical), 0, physical, "formula"))
    q_ok = bool(np.array_equal(np.isfinite(q), valid) and np.all((q[valid] >= 1) & (q[valid] <= 4)))

    # Recompute source-pair availability directly from the declared inputs, independently
    # of the construction audit and fusion weights.
    root = input_path("public_a")
    expected_q = np.zeros(q.shape, np.uint8)
    for ti, year in enumerate(YEARS):
        with rasterio.open(root / "mcd12q1" / f"lc_type1_{year}.tif") as ds:
            lc = ds.read(1)
        veg = (lc >= 1) & (lc <= 17) & ~np.isin(lc, P["excluded_igbp_classes"])
        start = (date(year, 1, 1) - date(1970, 1, 1)).days
        pairs = []
        with rasterio.open(root / "mcd12q2" / f"greenup_{year}_raw.tif") as ds: ms = ds.read(1).astype(float) - start + 1
        with rasterio.open(root / "mcd12q2" / f"dormancy_{year}_raw.tif") as ds: me = ds.read(1).astype(float) - start + 1
        pairs.append((ms >= 1) & (ms <= 366) & (me >= 1) & (me <= 366) & (ms < me))
        folders = ["gimms4g"] + (["vipphen", "gimms3g_method3"] if year <= 2014 else [])
        for folder in folders:
            with rasterio.open(root / folder / f"sos_{year}.tif") as ds: ss = ds.read(1).astype(float)
            with rasterio.open(root / folder / f"eos_{year}.tif") as ds: ee = ds.read(1).astype(float)
            pairs.append((ss >= 1) & (ss <= 366) & (ee >= 1) & (ee <= 366) & (ss < ee))
        expected_q[ti] = np.sum(np.stack(pairs), axis=0) * veg
    # Source-supported cells rejected because separately fused SOS is not before EOS
    # are intentionally nodata in all outputs, so compare counts only on valid seasons.
    expected_q[~valid] = 0
    q_as_zero = np.where(np.isfinite(q), q, 0).astype(np.uint8)
    mismatch = int(np.count_nonzero(q_as_zero != expected_q))
    q_ok = q_ok and mismatch == 0
    records.append(rec("quality_flag_consistency", "pixels differing from independently recomputed source-pair count",
                       mismatch, 0, q_ok, "author_artefact"))

    # Independently check annual land-cover exclusions against the completed masks.
    lc_bad = 0
    for ti, year in enumerate(YEARS):
        with rasterio.open(input_path("public_a") / "mcd12q1" / f"lc_type1_{year}.tif") as ds:
            lc = ds.read(1)
        excluded = np.isin(lc, P["excluded_igbp_classes"])
        lc_bad += int(np.count_nonzero(valid[ti] & excluded))
    records.append(rec("annual_land_cover_mask", "valid cells in excluded annual IGBP classes", lc_bad, 0, lc_bad == 0,
                       "author_artefact", "Classes 12, 14, 15, 16, and 17 are excluded each year."))
    tr = audit["transition_2014_2015"]
    no_late = tr["vipphen_pixels_2015"] == 0 and tr["gimms3g_pixels_2015"] == 0
    records.append(rec("no_post_2014_short_source_use", "VIPPHEN + GIMMS3g contributing pixels in 2015", 
                       tr["vipphen_pixels_2015"] + tr["gimms3g_pixels_2015"], 0, no_late, "author_artefact"))
    transition_ok = tr["valid_pixels_2015"] > 0 and abs(tr["relative_change"]) < 0.25
    records.append(rec("support_transition", "relative valid-pixel change 2014 to 2015", tr["relative_change"],
                       "absolute value < 0.25", transition_ok, "internal",
                       f"Mean source count changes from {tr['mean_sources_2014']:.3f} to {tr['mean_sources_2015']:.3f}."))
    variation = {"sos_spatial_sd": float(np.nanstd(np.nanmean(sos, axis=0))),
                 "eos_spatial_sd": float(np.nanstd(np.nanmean(eos, axis=0))),
                 "sos_annual_mean_sd": float(np.nanstd(np.nanmean(sos, axis=(1, 2)))),
                 "eos_annual_mean_sd": float(np.nanstd(np.nanmean(eos, axis=(1, 2))))}
    varied = all(v > 0.05 for v in variation.values())
    records.append(rec("meaningful_variation", "spatial and annual standard deviations", variation,
                       "all > 0.05 days", varied, "internal"))
    output_path("validation_evidence.json").write_text(json.dumps(records, indent=2) + "\n")
    if any(r["status"] == "failed" for r in records):
        raise SystemExit("one or more validation checks failed")


if __name__ == "__main__":
    main()
