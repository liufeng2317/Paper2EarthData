#!/usr/bin/env python3
"""Evaluate a submitted reconstruction of the 29-tile NZ beach DEM."""

import argparse
import ast
import json
import math
import sqlite3
import struct
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from affine import Affine
from shapely import from_wkb, points
from shapely.strtree import STRtree


SCORES = {0: 0.0, 1: 0.2, 2: 0.4, 3: 0.6, 4: 0.8, 5: 1.0}
# The request forbids identifiers, grid indices and the label (photon_bins is a
# label attribute, absent at void cells).  Other predictors, including ones derived
# from the supplied columns (e.g. band indices), are the builder's choice.
FORBIDDEN_FEATURES = {"tile_id", "row", "col", "elevation_egm2008", "photon_bins"}
# Reviewer: the author raster is a bilinear resampling of the authors' grid, which
# inflates its LiDAR errors on gap cells.  Applying an NZTM 30 m bilinear round trip
# to eight correct reconstructions raised gap RMSE by 0.014-0.035 m and gap MAE by
# 0.036-0.050 m; the maxima widen the S4/S5 margins.
REPR_MARGIN = {"rmse": 0.035, "mae": 0.050}


def criterion(cid, level, metric, value, threshold, passed, source,
              pairs=None, required=None, judged=True):
    def clean(x):
        if isinstance(x, (np.integer,)): return int(x)
        if isinstance(x, (np.floating,)): return float(x) if np.isfinite(x) else None
        return x
    return {"id": cid, "level": f"S{level}", "metric": metric,
            "value": clean(value), "threshold": clean(threshold),
            "passed": bool(passed), "pairs": clean(pairs),
            "required": clean(required), "source": source, "judged": bool(judged)}


def gpkg_geom(blob):
    """Extract WKB from a GeoPackage binary geometry (OGC GeoPackage 1.x)."""
    if not isinstance(blob, bytes) or blob[:2] != b"GP":
        raise ValueError("invalid GeoPackage geometry")
    flags = blob[3]
    envelope = (flags >> 1) & 7
    doubles = {0: 0, 1: 4, 2: 6, 3: 6, 4: 8}.get(envelope)
    if doubles is None:
        raise ValueError("invalid GeoPackage envelope")
    return from_wkb(blob[8 + 8 * doubles:])


def beach_ids(ref, support):
    """Assign LiDAR cell centres to the supplied frozen OSM beach polygons."""
    db = sqlite3.connect(str(ref / "task_input" / "osm_beaches_cleaned.gpkg"))
    try:
        rows = db.execute(
            "SELECT beach_id, geom FROM beaches_cleaned WHERE pass_all=1 ORDER BY beach_id"
        ).fetchall()
    finally:
        db.close()
    ids = np.asarray([r[0] for r in rows], dtype=np.int64)
    geoms = np.asarray([gpkg_geom(r[1]) for r in rows], dtype=object)
    hit = STRtree(geoms).query(points(support.lon.to_numpy(), support.lat.to_numpy()),
                               predicate="within")
    assigned = np.full(len(support), -1, dtype=np.int64)
    # A few centres lie in overlapping OSM polygons.  The stable lowest beach_id wins.
    for point_i, geom_i in zip(hit[0][::-1], hit[1][::-1]):
        assigned[point_i] = ids[geom_i]
    return assigned


def grouped_metric(frame, error_col, metric, min_cells=10):
    groups = []
    for bid, g in frame.groupby("beach_id", sort=True):
        e = g[error_col].to_numpy(dtype=float)
        e = e[np.isfinite(e)]
        if len(e) >= min_cells:
            groups.append((int(bid), e))
    if not groups:
        return math.nan, [], np.array([])
    all_e = np.concatenate([e for _, e in groups])
    if metric == "rmse": val = float(np.sqrt(np.mean(all_e ** 2)))
    elif metric == "mae": val = float(np.mean(np.abs(all_e)))
    elif metric == "bias_abs": val = float(abs(np.mean(all_e)))
    else: raise ValueError(metric)
    per = np.asarray([np.sqrt(np.mean(e ** 2)) if metric == "rmse"
                      else np.mean(np.abs(e)) if metric == "mae"
                      else abs(np.mean(e)) for _, e in groups])
    return val, groups, per


def paired_stats(frame, mask, metric):
    """Product/author metrics and paired beach-jackknife uncertainty."""
    x = frame.loc[mask & np.isfinite(frame.author_error_m) &
                  np.isfinite(frame.product_error_m)].copy()
    counts = x.groupby("beach_id").size()
    keep = counts[counts >= 10].index
    x = x[x.beach_id.isin(keep)]
    bids = np.asarray(sorted(keep), dtype=np.int64)
    if len(bids) == 0:
        return (math.nan,) * 5 + (0, np.array([]), np.array([]))

    def met(e):
        if metric == "rmse": return float(np.sqrt(np.mean(e ** 2)))
        if metric == "mae": return float(np.mean(np.abs(e)))
        if metric == "bias_abs": return float(abs(np.mean(e)))
        raise ValueError(metric)

    pe = x.product_error_m.to_numpy(float)
    ae = x.author_error_m.to_numpy(float)
    pval, aval = met(pe), met(ae)
    dif = pval - aval
    jack = []
    for bid in bids:
        take = x.beach_id.to_numpy() != bid
        jack.append(met(pe[take]) - met(ae[take]))
    jack = np.asarray(jack)
    se = float(np.sqrt((len(jack) - 1) / len(jack) * np.sum((jack - jack.mean()) ** 2))) \
         if len(jack) > 1 else math.inf
    margin = max(0.05, 1.645 * se)  # one-sided 95%; 5 cm numerical floor
    pbeach = x.groupby("beach_id").product_error_m.apply(
        lambda z: float(np.sqrt(np.mean(np.asarray(z) ** 2))))
    abeach = x.groupby("beach_id").author_error_m.apply(
        lambda z: float(np.sqrt(np.mean(np.asarray(z) ** 2))))
    return pval, aval, dif, se, margin, len(bids), pbeach.to_numpy(), abeach.to_numpy()


def wilson_lower(k, n, z=1.645):
    if n == 0: return math.nan
    p = k / n
    return (p + z*z/(2*n) - z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))) / (1+z*z/n)


def evaluate(out, ref):
    criteria, reasons = [], []
    task = ref / "task_input"
    manifest = pd.read_csv(task / "feature_grid_manifest.csv")
    base_files = sorted((task / "deltadtm_target_tiles").glob("*.tif"))
    target_ids = [p.stem.replace("deltadtm_v1_1_native1as_", "") for p in base_files]
    manifest = manifest.set_index("tile_id").loc[target_ids]

    # S1: existence/readability and exact requested grid/encoding.
    expected = [out / f"{tid}.tif" for tid in target_ids]
    missing = [p.name for p in expected if not p.is_file()]
    report_path = out / "run_report.json"
    criteria.append(criterion("S1_FILES", 1, "missing_required_files",
        len(missing) + (not report_path.is_file()), 0,
        not missing and report_path.is_file(), "Request: Required product", None, None))
    if missing or not report_path.is_file():
        reasons.append("MISSING_REQUIRED_FILES")
        return finish(0, criteria, reasons)

    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except Exception:
        criteria.append(criterion("S1_REPORT_READABLE", 1, "valid_json_object", 0, 1,
                                   False, "Request: Required product", None, None))
        return finish(0, criteria, ["UNREADABLE_RUN_REPORT"])
    required_fields = {"seed", "model", "features", "n_train", "n_predict",
                       "per_tile_filled", "notes"}
    report_ok = isinstance(report, dict) and required_fields <= set(report) and \
        isinstance(report.get("seed"), int) and not isinstance(report.get("seed"), bool) and \
        isinstance(report.get("model"), str) and isinstance(report.get("features"), list) and \
        isinstance(report.get("per_tile_filled"), dict)
    criteria.append(criterion("S1_REPORT_SCHEMA", 1, "required_report_fields_valid",
                               int(report_ok), 1, report_ok,
                               "Request: run_report.json", None, None))

    arrays, features_by_tile = {}, {}
    grid_bad = dtype_bad = nodata_bad = unreadable = 0
    nonbeach_bad = beach_missing = baseline_bad = 0
    actual_filled = {}
    try:
        for tid, product_path, base_path in zip(target_ids, expected, base_files):
            row = manifest.loc[tid]
            feat = pd.read_parquet(task / "features_cells" / f"features_{tid}.parquet")
            features_by_tile[tid] = feat
            with rasterio.open(product_path) as ds:
                wanted = Affine(*ast.literal_eval(row["transform"]))
                shape_ok = ds.count == 1 and ds.width == int(row.width) and ds.height == int(row.height)
                if not shape_ok \
                   or ds.crs is None or ds.crs.to_epsg() != 4326 \
                   or not ds.transform.almost_equals(wanted, precision=1e-12):
                    grid_bad += 1
                if ds.count != 1 or ds.dtypes[0] != "float32": dtype_bad += 1
                if ds.nodata != -9999.0: nodata_bad += 1
                # Reject a wrong/possibly enormous shape from metadata, without
                # allocating an attacker-controlled raster.
                if not shape_ok:
                    continue
                a = ds.read(1)
            arrays[tid] = a
            rr, cc = feat.row.to_numpy(int), feat.col.to_numpy(int)
            beach = np.zeros(a.shape, dtype=bool); beach[rr, cc] = True
            outside = a[~beach]
            nonbeach_bad += int(np.count_nonzero(outside != -9999.0))
            vals = a[rr, cc]
            beach_missing += int(np.count_nonzero(~np.isfinite(vals) | (vals == -9999.0)))
            valid = ~feat.is_deltadtm_gap.to_numpy(bool)
            baseline_bad += int(np.count_nonzero(~np.isclose(vals[valid],
                feat.DeltaDTM.to_numpy(float)[valid], rtol=0, atol=1e-5, equal_nan=False)))
            actual_filled[tid] = int(np.count_nonzero(feat.is_deltadtm_gap.to_numpy(bool) &
                np.isfinite(vals) & (vals != -9999.0)))
    except Exception:
        unreadable += 1

    criteria.extend([
        criterion("S1_RASTERS_READABLE",1,"unreadable_tiles",unreadable,0,unreadable==0,
                  "Request: Required product",None,None),
        criterion("S1_GRID",1,"tiles_with_wrong_grid",grid_bad,0,grid_bad==0,
                  "Request: GeoTIFF CRS, affine, width, height",None,None),
        criterion("S1_DTYPE_NODATA",1,"tiles_with_wrong_dtype_or_nodata",dtype_bad+nodata_bad,0,
                  dtype_bad+nodata_bad==0,"Request: float32 and NoData -9999",None,None),
        criterion("S1_NONBEACH",1,"finite_nonbeach_pixels",nonbeach_bad,0,nonbeach_bad==0,
                  "Request: values only on listed beach cells",None,None),
        criterion("S1_COVERAGE",1,"missing_beach_cells",beach_missing,0,beach_missing==0,
                  "Request: every beach cell with complete features is finite",None,None),
        criterion("S1_BASELINE",1,"changed_DeltaDTM_valid_cells",baseline_bad,0,baseline_bad==0,
                  "Request: retain valid DeltaDTM; float32 precision tolerance 1e-5 m",None,None)
    ])
    if any(not c["passed"] for c in criteria if c["level"] == "S1"):
        reasons.append("FORM_OR_COVERAGE_FAILURE")
        return finish(0, criteria, reasons)

    # Report counts are testable facts, while modeling prose itself is not graded stylistically.
    # A builder may predict void cells beyond the 29 tiles (features are national), so
    # n_predict may exceed the filled total and per_tile_filled may list extra tiles.
    n_predict = report.get("n_predict")
    count_ok = isinstance(n_predict, (int, float)) and not isinstance(n_predict, bool) and \
        n_predict >= sum(actual_filled.values()) and all(
        report["per_tile_filled"].get(t) == actual_filled[t] for t in target_ids)
    feat_names = report.get("features", [])
    feature_ok = len(feat_names) > 0 and all(isinstance(n, str) for n in feat_names) and \
        len(feat_names) == len(set(feat_names)) and \
        not ({n.lower() for n in feat_names} & FORBIDDEN_FEATURES)
    criteria.extend([
        criterion("S2_REPORT_COUNTS",2,"reported_fill_counts_match_rasters",int(count_ok),1,
                  count_ok,"Request: run report and per-tile filled counts; n_predict >= filled total",None,None),
        criterion("S2_NO_LEAKAGE",2,"predictor_list_excludes_identifiers_and_label",int(feature_ok),1,feature_ok,
                  "Request: identifiers, grid indices and label excluded from predictors",None,None)
    ])
    gap_values = []
    for tid in target_ids:
        f = features_by_tile[tid]
        gap = f.is_deltadtm_gap.to_numpy(bool)
        gap_values.append(arrays[tid][f.row.to_numpy(int)[gap], f.col.to_numpy(int)[gap]])
    gap_values = np.concatenate(gap_values).astype(float)
    extreme_n = int(np.count_nonzero((gap_values < -5) | (gap_values > 15)))
    domain_fraction = float(np.mean((gap_values >= -2) & (gap_values <= 10)))
    criteria.extend([
        criterion("S2_EXTREME_RANGE",2,"gap_predictions_outside_-5_to_15_m",extreme_n,0,
                  extreme_n==0,"Article Sect. 3.1.3 active-beach interval, with 3/5 m extrapolation allowance",None,None),
        criterion("S2_ACTIVE_DOMAIN",2,"fraction_gap_predictions_in_-2_to_10_m",domain_fraction,0.99,
                  domain_fraction>=0.99,"Article Sects. 3.1.3/3.1.5; evaluator judgement allows 1% extrapolation",None,None)
    ])
    if any(not c["passed"] for c in criteria if c["level"] == "S2"):
        reasons.append("INTERNAL_OR_PHYSICAL_FAILURE")
        return finish(1, criteria, reasons)

    # Independent LiDAR assessment. Values are sampled by exact supplied row/column keys.
    support = pd.concat([
        pd.read_parquet(ref / "support_R1_north_westcoast.parquet"),
        pd.read_parquet(ref / "support_R2_south_westcoast.parquet")], ignore_index=True)
    support["beach_id"] = beach_ids(ref, support)
    product = np.empty(len(support), dtype=float)
    for tid, idx in support.groupby("tile_id", sort=False).groups.items():
        ii = np.asarray(list(idx), dtype=int)
        product[ii] = arrays[tid][support.loc[ii,"row"].to_numpy(int),
                                  support.loc[ii,"col"].to_numpy(int)]
    support["product_error_m"] = product - support.lidar_egm2008_m.to_numpy(float)
    gap = support.source_class.to_numpy() == 2
    low = gap & (support.lidar_egm2008_m.to_numpy() <= 1.0)

    # National article numbers are useful context but are not subset thresholds: the
    # task mandates unchanged DeltaDTM cells whereas the resampled author raster does not.
    overall_rmse, overall_groups, _ = grouped_metric(support, "product_error_m", "rmse")
    overall_mae, _, _ = grouped_metric(support, "product_error_m", "mae")
    n_overall = len(overall_groups)
    criteria.extend([
        criterion("S3_OVERALL_RMSE_REPORTED",3,"overall_RMSE_m",overall_rmse,1.17,
                  overall_rmse <= 1.17,"Article Sect. 4.2 national integrated-product RMSE; context only",
                  n_overall,30,False),
        criterion("S3_OVERALL_MAE_REPORTED",3,"overall_MAE_m",overall_mae,0.82,
                  overall_mae <= 0.82,"Article Sect. 4.2 national integrated-product MAE; context only",
                  n_overall,30,False)
    ])

    comparisons = {}
    for key, mask, metric in [
        ("gap_rmse",gap,"rmse"),("gap_mae",gap,"mae"),
        ("gap_abs_bias",gap,"bias_abs"),("low_mae",low,"mae")]:
        comparisons[key] = paired_stats(support, mask, metric)
    labels = {"gap_rmse":"RMSE_m", "gap_mae":"MAE_m",
              "gap_abs_bias":"absolute_bias_m", "low_mae":"MAE_m_lidar_le_1m"}
    s3_pass = True
    for key in ("gap_rmse","gap_mae","gap_abs_bias","low_mae"):
        pv,av,dif,se,margin,n,_,_ = comparisons[key]
        passed = n >= 30 and pv <= av + margin
        s3_pass &= passed
        criteria.append(criterion("S3_"+key.upper(),3,labels[key],pv,av+margin,passed,
            "Independent LiDAR (kind B), author raster (kind A), paired beach jackknife 95% margin",
            n,30))
    if not s3_pass:
        reasons.append("BELOW_AUTHOR_LEVEL_ON_LIDAR")
        # Report higher-level checks but do not let them decide after an S3 failure.
        add_higher(criteria, comparisons, judged=False)
        return finish(2, criteria, reasons)

    s4, s5 = add_higher(criteria, comparisons, judged=True)
    if not s4:
        reasons.append("NOT_SIGNIFICANTLY_BETTER_ON_GAP_RMSE")
        return finish(3, criteria, reasons)
    if not s5:
        reasons.append("NOT_CLEARLY_BETTER_ON_ALL_MAIN_MEASURES_OR_MOST_BEACHES")
        return finish(4, criteria, reasons)
    return finish(5, criteria, reasons)


def add_higher(criteria, comp, judged):
    src = ("Independent LiDAR (kind B), author raster (kind A), paired beach jackknife 95% margin "
           "plus author-raster resampling handicap (reviewer measurement)")
    rm = comp["gap_rmse"]
    thr = rm[1] - rm[4] - REPR_MARGIN["rmse"]
    s4 = rm[5] >= 30 and rm[0] < thr
    criteria.append(criterion("S4_GAP_RMSE",4,"RMSE_m",rm[0],thr,s4,src,rm[5],30,judged))
    sig = []
    for key in ("gap_rmse","gap_mae"):
        x=comp[key]; thr=x[1]-x[4]-REPR_MARGIN[key[4:]]
        passed=x[5]>=30 and x[0] < thr; sig.append(passed)
        criteria.append(criterion("S5_"+key.upper(),5,
            "RMSE_m" if key.endswith("rmse") else "MAE_m",x[0],thr,passed,src,
            x[5],30,judged))
    pb, ab = rm[6], rm[7]
    n=len(pb); wins=int(np.count_nonzero(pb < ab - REPR_MARGIN["rmse"])); lower=wilson_lower(wins,n)
    blocks = n>=30 and lower>0.5
    criteria.append(criterion("S5_MOST_BEACHES",5,"one_sided_95pct_lower_fraction_beaches_improved",
        lower,0.5,blocks,"Scale S5 'most blocks'; independent OSM beaches, Wilson lower bound; a win needs beach RMSE below author minus resampling handicap",
        n,30,judged))
    return s4, bool(all(sig) and blocks)


def finish(level, criteria, reasons):
    return {"score": SCORES[level], "level": f"S{level}",
            "criteria": criteria, "reason_codes": reasons}


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--output-dir",required=True)
    ap.add_argument("--reference-dir",required=True)
    args=ap.parse_args()
    try:
        result=evaluate(Path(args.output_dir),Path(args.reference_dir))
    except Exception as exc:
        result=finish(0,[criterion("S0_EVALUATION_INPUT",0,"evaluable_product",0,1,False,
            "Request: malformed products score S0",None,None)],
            ["MALFORMED_OR_UNREADABLE_PRODUCT"])
    print(json.dumps(result,separators=(",",":"),allow_nan=False))


if __name__ == "__main__":
    main()
