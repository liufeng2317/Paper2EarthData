#!/usr/bin/env python3
"""Evaluate the Greenland ice-marginal lake reproduction product.

The program intentionally writes nothing.  All failures in a submitted product are
converted to an S0--S3 result rather than allowed to escape as exceptions.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import os
import zipfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely


LEVEL_SCORE = {"S0": 0.0, "S1": 0.2, "S2": 0.4, "S3": 0.6, "S4": 0.8, "S5": 1.0}
INV_NAME = "greenland_lake_annual_inventory.gpkg"
CHANGE_NAME = "greenland_lake_area_change.csv"
TEMP_NAME = "greenland_lake_surface_temperature.csv"
INV_COLS = ["year", "lake_id", "region", "margin", "area_km2", "geometry"]
CHANGE_COLS = ["lake_id", "n_years", "first_year", "last_year", "slope_km2_per_year", "change_class"]
TEMP_COLS = ["year", "lake_id", "temp_aver_c"]


def criterion(cid, level, metric, value, threshold, passed, source,
              pairs=None, required=None, judged=True):
    """Make a JSON-safe criterion record."""
    if isinstance(value, (np.bool_, bool)):
        value = bool(value)
    elif isinstance(value, (np.integer,)):
        value = int(value)
    elif isinstance(value, (np.floating, float)):
        value = float(value) if math.isfinite(float(value)) else None
    return {"id": cid, "level": level, "metric": metric, "value": value,
            "threshold": threshold, "passed": bool(passed), "pairs": pairs,
            "required": required, "source": source, "judged": bool(judged)}


def output_result(level, criteria, reasons):
    print(json.dumps({"score": LEVEL_SCORE[level], "level": level,
                      "criteria": criteria, "reason_codes": list(dict.fromkeys(reasons))},
                     allow_nan=False, separators=(",", ":")))


def integer_series(s):
    x = pd.to_numeric(s, errors="coerce").to_numpy(dtype=float)
    ok = np.isfinite(x) & (np.abs(x - np.rint(x)) <= 1e-8)
    return x, bool(ok.all())


def key_tuples(df, cols):
    return set(map(tuple, df[cols].itertuples(index=False, name=None)))


def sorted_by(df, cols):
    if len(df) < 2:
        return True
    vals = list(df[cols].itertuples(index=False, name=None))
    return all(vals[i] <= vals[i + 1] for i in range(len(vals) - 1))


def read_task_input(refdir):
    """Return method-input finite temperatures with three defensible aggregations,
    and the direct-water (year, lake_id) keys holding an invalid, empty or
    non-polygonal SAR/VIS input geometry (the request lets these be excluded)."""
    zpath = refdir / "task_input" / "greenland_lake_method_geometries.zip"
    frames = []
    with zipfile.ZipFile(zpath) as zf:
        for year in range(2016, 2024):
            member = f"method_geometries_{year}.parquet"
            raw = io.BytesIO(zf.read(member))
            frames.append(pd.read_parquet(raw, columns=["year", "lake_id", "method",
                                                         "temp_aver", "geometry"]))
    x = pd.concat(frames, ignore_index=True)
    d = x[x["method"].isin(["SAR", "VIS"])]
    geom = shapely.from_wkb(d["geometry"].to_numpy())
    bad = (shapely.is_missing(geom) | shapely.is_empty(geom) | ~shapely.is_valid(geom) |
           ~np.isin(shapely.get_type_id(geom), [3, 6]))
    bad_keys = key_tuples(d[bad].astype({"year": "int64", "lake_id": "int64"}), ["year", "lake_id"])
    x["temp"] = pd.to_numeric(x["temp_aver"], errors="coerce")
    x = x[np.isfinite(x["temp"])].copy()
    grp = x.groupby(["year", "lake_id"], sort=True)["temp"]
    agg = pd.DataFrame({"mean": grp.mean(), "median": grp.median(),
                        "unique_mean": grp.agg(lambda v: np.mean(np.unique(v)))})
    agg = agg.reset_index().astype({"year": "int64", "lake_id": "int64"})
    return agg, bad_keys


def fail_s0(criteria, reasons, message_id="PRODUCT_UNREADABLE"):
    if not criteria:
        criteria.append(criterion("s0_readable", "S0", "all_required_tables_readable",
                                   0, 1, False, "Request: Core scientific outputs"))
    reasons.append(message_id)
    output_result("S0", criteria, reasons)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--reference-dir", required=True)
    args = ap.parse_args()
    outdir, refdir = Path(args.output_dir), Path(args.reference_dir)
    criteria, reasons = [], []

    # A malformed reference installation is an evaluator condition, but still must
    # not make the program crash.  It is deliberately not confused with a pass.
    try:
        truth = pd.read_csv(refdir / "paper_truth_year_lake.csv.gz")
        truth_geom = gpd.read_file(refdir / "direct_year_lake_geometry.gpkg")
        truth_change = pd.read_csv(refdir / "paper_ols_canonical.csv.gz")
        truth_temp, invalid_input_keys = read_task_input(refdir)
    except Exception:
        fail_s0(criteria, ["REFERENCE_UNREADABLE"], "REFERENCE_UNREADABLE")
        return

    paths = [outdir / INV_NAME, outdir / CHANGE_NAME, outdir / TEMP_NAME]
    existence = [p.is_file() for p in paths]
    criteria.append(criterion("s0_files", "S0", "required_data_files_present",
                               int(sum(existence)), 3, all(existence),
                               "Request: Core scientific outputs"))
    if not all(existence):
        fail_s0(criteria, ["MISSING_REQUIRED_FILE"], "MISSING_REQUIRED_FILE")
        return

    try:
        inv = gpd.read_file(paths[0])
        change = pd.read_csv(paths[1])
        temp = pd.read_csv(paths[2])
    except Exception:
        criteria.append(criterion("s0_readable", "S0", "all_required_tables_readable",
                                   0, 1, False, "Request: reopening must preserve data"))
        fail_s0(criteria, ["UNREADABLE_REQUIRED_FILE"])
        return

    required_ok = (set(INV_COLS).issubset(inv.columns) and
                   set(CHANGE_COLS).issubset(change.columns) and
                   set(TEMP_COLS).issubset(temp.columns))
    nonempty = len(inv) > 0 and len(change) > 0 and len(temp) > 0
    criteria.append(criterion("s0_schema", "S0", "required_columns_and_nonempty_tables",
                               int(required_ok and nonempty), 1, required_ok and nonempty,
                               "Request: artifact column specifications"))
    if not required_ok or not nonempty:
        fail_s0(criteria, ["SCHEMA_PREVENTS_COMPARISON"])
        return

    try:
        crs_ok = inv.crs is not None and inv.crs.to_epsg() == 3413
    except Exception:
        crs_ok = False
    criteria.append(criterion("s0_crs", "S0", "inventory_crs_epsg", 3413 if crs_ok else 0,
                               3413, crs_ok, "Request: inventory layer in EPSG:3413"))
    if not crs_ok:
        fail_s0(criteria, ["WRONG_OR_MISSING_CRS"])
        return

    # Normalize key fields only after establishing that the files are comparable.
    try:
        iy, iy_ok = integer_series(inv["year"]); ii, ii_ok = integer_series(inv["lake_id"])
        ci, ci_ok = integer_series(change["lake_id"])
        ty, ty_ok = integer_series(temp["year"]); ti, ti_ok = integer_series(temp["lake_id"])
        inv = inv.copy(); change = change.copy(); temp = temp.copy()
        inv["year"], inv["lake_id"] = np.rint(iy).astype("int64"), np.rint(ii).astype("int64")
        change["lake_id"] = np.rint(ci).astype("int64")
        temp["year"], temp["lake_id"] = np.rint(ty).astype("int64"), np.rint(ti).astype("int64")
        key_types_ok = iy_ok and ii_ok and ci_ok and ty_ok and ti_ok
    except Exception:
        key_types_ok = False
    criteria.append(criterion("s1_key_types", "S1", "integer_like_identifiers_and_years",
                               int(key_types_ok), 1, key_types_ok,
                               "Request: year and lake identifiers"))
    if not key_types_ok:
        reasons.append("INVALID_KEYS")

    # S1: exact requested support and organization, but not reference values.
    unique_ok = (not inv.duplicated(["year", "lake_id"]).any() and
                 not change.duplicated(["lake_id"]).any() and
                 not temp.duplicated(["year", "lake_id"]).any())
    criteria.append(criterion("s1_unique", "S1", "unique_keys_all_tables", int(unique_ok), 1,
                               unique_ok, "Request: one row per key"))
    if not unique_ok: reasons.append("DUPLICATE_KEYS")

    ordered_ok = (sorted_by(inv, ["year", "lake_id"]) and sorted_by(change, ["lake_id"]) and
                  sorted_by(temp, ["year", "lake_id"]))
    criteria.append(criterion("s1_order", "S1", "tables_sorted_as_requested", int(ordered_ok), 1,
                               ordered_ok, "Request: sorted by year/lake ID or lake ID"))
    if not ordered_ok: reasons.append("UNSORTED_ROWS")

    # Inventory support: every product key must be a supplied SAR/VIS key.  A key
    # may be absent only where the request or the article leaves its exclusion to
    # the builder: an invalid/empty/non-polygonal direct-water input geometry
    # (request: handle explicitly and record every exclusion) or a dissolved
    # direct-water area below the article's 0.05 km2 lake-size threshold.
    inv_support_ok = change_support_ok = temp_support_ok = False
    attr_ok = False
    inv_unexplained = math.inf
    inv_omitted = 0
    try:
        expected_inv = key_tuples(truth, ["year", "lake_id"])
        omissible = (key_tuples(truth[truth["area_km2"] < 0.05], ["year", "lake_id"]) |
                     (invalid_input_keys & expected_inv))
        got_inv = key_tuples(inv, ["year", "lake_id"])
        missing = expected_inv - got_inv
        extra = got_inv - expected_inv
        inv_omitted = len(missing)
        inv_unexplained = len(extra) + len(missing - omissible)
        inv_support_ok = inv_unexplained == 0
        counts = inv.groupby("lake_id").size()
        expected_change = set(counts[counts >= 2].index.astype(int))
        change_support_ok = set(change["lake_id"].astype(int)) == expected_change
        expected_temp = key_tuples(truth_temp, ["year", "lake_id"])
        temp_support_ok = key_tuples(temp, ["year", "lake_id"]) == expected_temp
        attrs = inv[["year", "lake_id", "region", "margin"]].merge(
            truth[["year", "lake_id", "region", "margin"]], on=["year", "lake_id"],
            how="inner", suffixes=("_p", "_r"))
        attr_ok = (len(attrs) == len(inv) and
                   (attrs["region_p"].astype(str) == attrs["region_r"].astype(str)).all() and
                   (attrs["margin_p"].astype(str) == attrs["margin_r"].astype(str)).all())
    except Exception:
        pass
    support_ok = inv_support_ok and change_support_ok and temp_support_ok
    criteria.append(criterion("s1_inventory_support", "S1",
                               "direct_water_keys_extra_or_missing_without_permitted_exclusion",
                               inv_unexplained, 0, inv_support_ok,
                               "Request: direct-water support, invalid-geometry exclusions recorded; "
                               "Article Sect. 2.1/3.1.4: 0.05 km2 lake-size threshold"))
    criteria.append(criterion("s1_inventory_omitted", "S1", "direct_water_keys_omitted_by_permitted_exclusion",
                               inv_omitted, None, True,
                               "Reported only: invalid input geometry or area below 0.05 km2",
                               judged=False))
    criteria.append(criterion("s1_change_support", "S1", "change_lakes_equal_inventory_lakes_with_2plus_years",
                               int(change_support_ok), 1, change_support_ok,
                               "Request: one row for every lake with at least two supported years"))
    criteria.append(criterion("s1_temperature_support", "S1", "exact_finite_input_temperature_keys",
                               int(temp_support_ok), 1, temp_support_ok,
                               "Request: finite temperatures aggregated independently of the geometry filter"))
    criteria.append(criterion("s1_attributes", "S1", "region_and_margin_match_input_support",
                               int(attr_ok), 1, attr_ok,
                               "Request: preserve region and margin identifiers"))
    if not support_ok: reasons.append("INCOMPLETE_OR_EXTRA_SUPPORT")
    if not attr_ok: reasons.append("ATTRIBUTE_MISMATCH")

    s1_pass = key_types_ok and unique_ok and ordered_ok and support_ok and attr_ok
    if not s1_pass:
        output_result("S0", criteria, reasons)
        return

    # S2: geometry, physical values, and all identities between released files.
    area = pd.to_numeric(inv["area_km2"], errors="coerce").to_numpy(float)
    geom_ok_rows = (~inv.geometry.isna()).to_numpy() & (~inv.geometry.is_empty.to_numpy()) & \
                   inv.geometry.is_valid.to_numpy() & inv.geom_type.isin(["Polygon", "MultiPolygon"]).to_numpy()
    criteria.append(criterion("s2_geometry", "S2", "fraction_valid_nonempty_polygonal",
                               float(geom_ok_rows.mean()), 1.0, bool(geom_ok_rows.all()),
                               "Request: geometry quality requirements"))
    if not geom_ok_rows.all(): reasons.append("INVALID_GEOMETRY")

    numeric_ok = np.isfinite(area).all() and (area > 0).all()
    # Tolerance: 1e-6 relative, or half the 1e-4 km2 unit at which the authors'
    # tables and published product report area (formatting must not invalidate).
    rel_internal = np.full(len(inv), np.inf)
    if geom_ok_rows.all() and numeric_ok:
        ga = inv.geometry.area.to_numpy(float) / 1_000_000.0
        rel_internal = np.abs(area - ga) / np.maximum(1e-6 * np.abs(ga), 5.001e-5)
    max_internal = float(np.max(rel_internal)) if len(rel_internal) else math.inf
    internal_ok = numeric_ok and max_internal <= 1.0
    criteria.append(criterion("s2_area_identity", "S2",
                               "maximum_geometry_area_error_over_max(1e-6_relative,5e-5_km2)",
                               max_internal, 1.0, internal_ok,
                               "Request: area agrees numerically with geometry; numerical precision or "
                               "half the 1e-4 km2 precision of the authors' area tables"))
    if not internal_ok: reasons.append("AREA_GEOMETRY_MISMATCH")

    temp_values = pd.to_numeric(temp["temp_aver_c"], errors="coerce").to_numpy(float)
    temp_physical = np.isfinite(temp_values).all() and (temp_values >= 0).all() and (temp_values <= 40).all()
    criteria.append(criterion("s2_temperature_range", "S2", "fraction_finite_0_to_40_c",
                               float((np.isfinite(temp_values) & (temp_values >= 0) & (temp_values <= 40)).mean()),
                               1.0, temp_physical,
                               "Article Sect. 3.2 removes below-freezing values; 40 C plausibility ceiling"))
    if not temp_physical: reasons.append("IMPLAUSIBLE_TEMPERATURE")

    # Slopes may be written at the 1e-4 km2/yr precision of the authors' tables;
    # the tolerance is half that unit (request: formatting must not invalidate).
    slope_tol = 5.001e-5
    trend_ok = endpoints_ok = classes_ok = False
    max_slope_error = math.inf
    try:
        d = inv[["year", "lake_id", "area_km2"]].copy()
        d["area_km2"] = pd.to_numeric(d["area_km2"], errors="coerce")
        rows = []
        for lid, q in d.groupby("lake_id", sort=True):
            if len(q) < 2: continue
            xx = q["year"].to_numpy(float); yy = q["area_km2"].to_numpy(float)
            slope = float(np.sum((xx - xx.mean()) * (yy - yy.mean())) / np.sum((xx - xx.mean()) ** 2))
            rows.append((lid, len(q), int(xx.min()), int(xx.max()), slope, ""))
        rec = pd.DataFrame(rows, columns=CHANGE_COLS)
        z = change.merge(rec, on="lake_id", suffixes=("_p", "_r"), how="outer", indicator=True)
        endpoints_ok = (len(z) == len(rec) and (z["_merge"] == "both").all() and
                        (pd.to_numeric(z["n_years_p"], errors="coerce") == z["n_years_r"]).all() and
                        (pd.to_numeric(z["first_year_p"], errors="coerce") == z["first_year_r"]).all() and
                        (pd.to_numeric(z["last_year_p"], errors="coerce") == z["last_year_r"]).all())
        slope_p = pd.to_numeric(z["slope_km2_per_year_p"], errors="coerce").to_numpy(float)
        slope_r = z["slope_km2_per_year_r"].to_numpy(float)
        max_slope_error = float(np.nanmax(np.abs(slope_p - slope_r)))
        trend_ok = np.isfinite(slope_p).all() and max_slope_error <= slope_tol
        # The class must follow +/-0.05 applied to the released or the recomputed
        # slope; at exactly +/-0.05 either side of the boundary is accepted.
        cls_p = z["change_class_p"].astype(str).to_numpy()
        accepted = np.zeros(len(z), dtype=bool)
        for s in (slope_p, slope_r):
            for c, ok in (("larger", s > 0.05), ("larger", s >= 0.05),
                          ("smaller", s < -0.05), ("smaller", s <= -0.05),
                          ("stable", np.abs(s) <= 0.05), ("stable", np.abs(s) < 0.05)):
                accepted |= (cls_p == c) & ok
        classes_ok = bool(accepted.all())
    except Exception:
        pass
    criteria.append(criterion("s2_trend_support", "S2", "trend_counts_and_endpoints_recomputable",
                               int(endpoints_ok), 1, endpoints_ok,
                               "Request: all supported years, first and last year"))
    criteria.append(criterion("s2_trend_slope", "S2", "maximum_recomputed_ols_slope_error",
                               max_slope_error, slope_tol, trend_ok,
                               "Request: all-supported-year rate; half the 1e-4 km2/yr precision of the authors' tables"))
    criteria.append(criterion("s2_trend_class", "S2", "all_classes_follow_0.05_threshold",
                               int(classes_ok), 1, classes_ok,
                               "Article Sect. 4.2 and Fig. 4: +/-0.05 km2/year; boundary convention open"))
    if not (endpoints_ok and trend_ok and classes_ok): reasons.append("TREND_NOT_RECOMPUTABLE")

    s2_pass = geom_ok_rows.all() and internal_ok and temp_physical and endpoints_ok and trend_ok and classes_ok
    if not s2_pass:
        output_result("S1", criteria, reasons)
        return

    # S3: agreement with the paper/rebuild on its central scientific products.
    # Pairs count independent lake identifiers, not correlated annual rows.
    # Counts are of compared lakes (a permitted exclusion can remove a few).
    inv_pairs = trend_pairs = 0
    temp_pairs = int(truth_temp["lake_id"].nunique())
    required = 30

    area_row_ok = area_total_ok = False
    med_rel = annual_total_max = math.inf
    try:
        m = inv[["year", "lake_id", "area_km2"]].merge(
            truth[["year", "lake_id", "area_km2"]], on=["year", "lake_id"],
            suffixes=("_p", "_r"), validate="one_to_one")
        inv_pairs = int(m["lake_id"].nunique())
        ap = pd.to_numeric(m["area_km2_p"], errors="coerce").to_numpy(float)
        ar = m["area_km2_r"].to_numpy(float)
        rel = np.abs(ap - ar) / np.maximum(np.abs(ar), 1e-4)
        med_rel = float(np.median(rel))
        area_row_ok = med_rel <= 0.05
        totals = m.groupby("year")[["area_km2_p", "area_km2_r"]].sum()
        annual_total_max = float(np.max(np.abs(totals.iloc[:, 0] - totals.iloc[:, 1]) /
                                        np.maximum(np.abs(totals.iloc[:, 1]), 1e-8)))
        area_total_ok = annual_total_max <= 0.05
    except Exception:
        pass
    criteria.append(criterion("s3_lake_area", "S3", "median_absolute_relative_lake_area_error",
                               med_rel, 0.05, area_row_ok,
                               "Article Sect. 5.3: central lake-area error +/-5%",
                               inv_pairs, required))
    criteria.append(criterion("s3_annual_area", "S3", "maximum_annual_total_relative_area_error",
                               annual_total_max, 0.05, area_total_ok,
                               "Article Sect. 5.3: total lake-area central error +/-5%",
                               inv_pairs, required))
    if not (area_row_ok and area_total_ok): reasons.append("AREA_REFERENCE_MISMATCH")

    spatial_ok = False
    median_iou = 0.0
    spatial_pairs = 0
    try:
        # Polygon overlay is the one potentially expensive operation.  Select 50
        # independent lake IDs per region, evenly through sorted identifiers, and
        # use each lake's first supported year.  This is deterministic, spatially
        # distributed, and avoids counting correlated years as independent pairs.
        first = truth.sort_values(["lake_id", "year"]).drop_duplicates("lake_id")
        picked = []
        for _, q in first.groupby("region", sort=True):
            q = q.sort_values("lake_id")
            n = min(50, len(q))
            pos = np.unique(np.linspace(0, len(q) - 1, n, dtype=int))
            picked.append(q.iloc[pos][["year", "lake_id"]])
        sample_keys = pd.concat(picked, ignore_index=True)
        a = sample_keys.merge(inv[["year", "lake_id", "geometry"]],
                              on=["year", "lake_id"], validate="one_to_one").merge(
            truth_geom[["year", "lake_id", "geometry"]], on=["year", "lake_id"],
            suffixes=("_p", "_r"), validate="one_to_one")
        spatial_pairs = int(a["lake_id"].nunique())
        gp = gpd.GeoSeries(a["geometry_p"], crs=inv.crs).array
        gr = gpd.GeoSeries(a["geometry_r"], crs=truth_geom.crs).array
        inter = shapely.area(shapely.intersection(gp, gr))
        uni = shapely.area(shapely.union(gp, gr))
        iou = np.divide(inter, uni, out=np.zeros_like(inter, dtype=float), where=uni > 0)
        median_iou = float(np.median(iou))
        spatial_ok = np.isfinite(iou).all() and median_iou >= 0.95
    except Exception:
        pass
    criteria.append(criterion("s3_spatial_extent", "S3", "median_polygon_intersection_over_union",
                               median_iou, 0.95, spatial_ok,
                               "Request/Article Sect. 3.1.4: union direct-water extents; deterministic 50-lakes-per-region sample; tolerance allows boundary/repair choices",
                               spatial_pairs, required))
    if not spatial_ok: reasons.append("SPATIAL_EXTENT_MISMATCH")

    slope_ref_ok = class_ref_ok = False
    slope_mae = math.inf; class_fraction = 0.0
    try:
        z = change.merge(truth_change, on="lake_id", suffixes=("_p", "_r"), validate="one_to_one")
        trend_pairs = int(len(z))
        sp = pd.to_numeric(z["slope_km2_per_year_p"], errors="coerce").to_numpy(float)
        sr = z["slope_km2_per_year_r"].to_numpy(float)
        slope_mae = float(np.mean(np.abs(sp - sr)))
        class_fraction = float((z["change_class_p"].astype(str) == z["change_class_r"].astype(str)).mean())
        slope_ref_ok = np.isfinite(sp).all() and slope_mae <= 0.0025
        class_ref_ok = class_fraction >= 0.99
    except Exception:
        pass
    criteria.append(criterion("s3_trend_rate", "S3", "mean_absolute_ols_slope_error_km2_per_year",
                               slope_mae, 0.0025, slope_ref_ok,
                               "Article +/-0.05 class boundary; 5% numerical allowance",
                               trend_pairs, required))
    criteria.append(criterion("s3_trend_classes", "S3", "fraction_matching_paper_change_class",
                               class_fraction, 0.99, class_ref_ok,
                               "Article Sect. 4.2/Fig. 4 counts and +/-0.05 rule; 1% boundary allowance",
                               trend_pairs, required))
    if not (slope_ref_ok and class_ref_ok): reasons.append("TREND_REFERENCE_MISMATCH")

    # Temperatures may be written at 0.01 C, the finest precision the article
    # reports (Sect. 4.3); the tolerance is half that unit.
    temp_ok = False; temp_max_distance = math.inf; temp_tol = 0.00501
    try:
        z = temp.merge(truth_temp, on=["year", "lake_id"], validate="one_to_one")
        tv = pd.to_numeric(z["temp_aver_c"], errors="coerce").to_numpy(float)
        candidates = z[["mean", "median", "unique_mean"]].to_numpy(float)
        temp_max_distance = float(np.max(np.min(np.abs(candidates - tv[:, None]), axis=1)))
        temp_ok = np.isfinite(tv).all() and temp_max_distance <= temp_tol
    except Exception:
        pass
    criteria.append(criterion("s3_temperature", "S3", "maximum_distance_to_defensible_aggregate_c",
                               temp_max_distance, temp_tol, temp_ok,
                               "Request: finite annual aggregate; mean/median/distinct-mean readings; half the 0.01 C reporting precision of Article Sect. 4.3",
                               temp_pairs, required))
    if not temp_ok: reasons.append("TEMPERATURE_METHOD_MISMATCH")

    s3_pass = (area_row_ok and area_total_ok and spatial_ok and slope_ref_ok and
               class_ref_ok and temp_ok)
    # No observation independent of the inventory exists on this supplied subset.
    criteria.append(criterion("s4_independent_main", "S4", "independent_main_measure_available",
                               0, 1, False, "scale.json: independent_support count 0",
                               0, 30, judged=False))
    criteria.append(criterion("s5_independent_blocks", "S5", "independent_block_measures_available",
                               0, 1, False, "scale.json: independent_support count 0",
                               0, 30, judged=False))
    if s3_pass:
        reasons.append("INDEPENDENT_VALIDATION_UNAVAILABLE")
        output_result("S3", criteria, reasons)
    else:
        output_result("S2", criteria, reasons)


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        # Last-resort containment for hostile/corrupt products.  Keep stdout valid JSON.
        output_result("S0", [], ["PRODUCT_EVALUATION_ERROR"])
