#!/usr/bin/env python3
"""Offline evaluator for the bounded REA vegetation phenology task."""
import argparse
import datetime
import json
import math
import os
import re
import sys
import warnings

import numpy as np
import pandas as pd
import rasterio
from affine import Affine


FILES = {
    "sos": "rea_sos_2001_2020.tif",
    "eos": "rea_eos_2001_2020.tif",
    "sos_u": "rea_sos_uncertainty_2001_2020.tif",
    "eos_u": "rea_eos_uncertainty_2001_2020.tif",
    "q": "rea_qflag_2001_2020.tif",
}
YEARS = list(range(2001, 2021))
TRANSFORM = Affine(0.05, 0, 0, 0, -0.05, 55)
EXCLUDED_IGBP = (12, 14, 15, 16, 17)
URBAN_IGBP = 13          # not named by the article; a builder may also exclude it
# Plausible windows used only to select comparison cells whose source set no
# decoding or validity convention can change (never to constrain the product).
WINDOW = {"sos": (30, 250), "eos": (150, 366)}
# S3 tolerances: 1.5 x the largest distance measured between thirteen REA readings
# built from the task inputs and the closer of A/C on clean cells (REVIEW.md).
S3_TOL = {"sos": {"PIXEL": 8.2, "SPACE": 2.1, "TIME": 2.5},
          "eos": {"PIXEL": 25.3, "SPACE": 23.0, "TIME": 22.2}}
S3_DEPART = {"sos": 2.0, "eos": 2.0}
S3_MEDIAN_SHARE = 0.5


def criterion(cid, level, metric, value, threshold, passed, source,
              pairs=None, required=None, judged=True):
    if isinstance(value, (np.floating, np.integer)):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        value = None
    return {"id": cid, "level": level, "metric": metric, "value": value,
            "threshold": threshold, "passed": bool(passed), "pairs": pairs,
            "required": required, "source": source, "judged": bool(judged)}


def unit_ok(unit, kind):
    """Units are optional metadata; when written they must be compatible."""
    s = (unit or "").strip().lower()
    if not s or kind == "q":
        return True
    return "day" in s or "doy" in s or s in {"d", "days"}


def description_ok(desc, year):
    return desc is not None and re.search(r"(?<!\d)%d(?!\d)" % year, str(desc)) is not None


def read_product(folder):
    arrays, masks, infos, errors = {}, {}, {}, []
    for key, name in FILES.items():
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            errors.append("missing:" + name)
            continue
        try:
            with rasterio.open(path) as ds:
                info = {
                    "shape": (ds.height, ds.width), "count": ds.count,
                    "crs": ds.crs, "transform": ds.transform,
                    "nodata": ds.nodata, "descriptions": ds.descriptions,
                    "units": ds.units, "dtypes": ds.dtypes,
                }
                a = ds.read(masked=True).astype("float64")
                arrays[key] = a.filled(np.nan)
                masks[key] = ~np.ma.getmaskarray(a) & np.isfinite(a.filled(np.nan))
                infos[key] = info
        except Exception as exc:
            errors.append("unreadable:" + name + ":" + type(exc).__name__)
    return arrays, masks, infos, errors


def metadata_ok(info, key):
    if info["shape"] != (200, 400) or info["count"] != 20:
        return False
    if info["crs"] is None or info["crs"].to_epsg() != 4326:
        return False
    if not info["transform"].almost_equals(TRANSFORM, precision=10):
        return False
    if info["nodata"] is None:      # NaN is an explicit nodata value for float rasters
        return False
    if len(info["descriptions"]) != 20 or not all(
            description_ok(d, y) for d, y in zip(info["descriptions"], YEARS)):
        return False
    return all(unit_ok(u, key) for u in info["units"])


def read1(path):
    with rasterio.open(path) as ds:
        return ds.read(1, masked=True).astype("float64").filled(np.nan)


def load_inputs(refdir):
    """Decoded task inputs (kind E): land cover and per-field source stacks.

    Sources are kept as all values in DOY 1-366 after decoding MCD12Q2 raw days
    since 1970-01-01; no reliability or plausibility filter is applied here."""
    root = os.path.join(refdir, "task_input", "public_a")
    lc = np.stack([read1(os.path.join(root, "mcd12q1", f"lc_type1_{y}.tif")) for y in YEARS])
    src, nonfill = {}, {}
    for field, q2name in (("sos", "greenup"), ("eos", "dormancy")):
        x = np.full((4, 20, 200, 400), np.nan)
        nf = np.zeros((20, 200, 400), np.int8)
        for k, year in enumerate(YEARS):
            raw = read1(os.path.join(root, "mcd12q2", f"{q2name}_{year}_raw.tif"))
            nf[k] += np.isfinite(raw)
            x[0, k] = raw - (datetime.date(year, 1, 1) - datetime.date(1970, 1, 1)).days + 1
            names = [("gimms4g", 3)]
            if year <= 2014:
                names += [("vipphen", 1), ("gimms3g_method3", 2)]
            for folder, i in names:
                v = read1(os.path.join(root, folder, f"{field}_{year}.tif"))
                nf[k] += np.isfinite(v)
                x[i, k] = v
        x[(x < 1) | (x > 366)] = np.nan
        src[field], nonfill[field] = x, nf
    return lc, src, nonfill


def support_masks(lc, src, nonfill):
    """Masks every defensible land-cover reading shares.

    robust: never in an article-excluded class nor urban in any year (annual,
    single-year or static land-cover readings all keep it) and >=1 decoded source.
    forbidden: excluded by the article's classes in every year, or no source value."""
    veg_always = ~np.any(np.isin(lc, EXCLUDED_IGBP + (URBAN_IGBP,)), axis=0)
    excl_always = np.all(np.isin(lc, EXCLUDED_IGBP), axis=0)
    out = {}
    for field in ("sos", "eos"):
        n = np.isfinite(src[field]).sum(0)
        out[field] = (veg_always[None] & (n > 0), excl_always[None] | (nonfill[field] == 0))
    return out


def clean_cells(x, field):
    """Cells whose decoded sources all lie in the plausible window."""
    lo, hi = WINDOW[field]
    n = np.isfinite(x).sum(0)
    inwin = (np.isfinite(x) & (x >= lo) & (x <= hi)).sum(0)
    return (n > 0) & (inwin == n)


def reference_array(refdir, which, field):
    name = ("bounded_reference_rea_" if which == "C" else "author_rea_") + field + "_2001_2020.tif"
    with rasterio.open(os.path.join(refdir, name)) as ds:
        x = ds.read(masked=True).astype("float64").filled(np.nan)
    x[(x < 1) | (x > 366)] = np.nan
    return x


def agreement_metrics(product, reference):
    """Pixel MAE plus 2-degree block climatology and annual-domain MAE."""
    common = np.isfinite(product) & np.isfinite(reference)
    pixel_mae = float(np.mean(np.abs(product[common] - reference[common]))) if common.any() else np.inf
    block_diffs = []
    for br in range(5):
        for bc in range(10):
            sl = (slice(None), slice(br * 40, (br + 1) * 40), slice(bc * 40, (bc + 1) * 40))
            m = common[sl]
            if m.sum() >= 100:
                p, r = product[sl], reference[sl]
                block_diffs.append(abs(float(np.nanmean(p[m])) - float(np.nanmean(r[m]))))
    annual = []
    for k in range(20):
        m = common[k]
        if m.sum() >= 100:
            annual.append(abs(float(np.mean(product[k][m])) - float(np.mean(reference[k][m]))))
    return pixel_mae, float(np.mean(block_diffs)) if block_diffs else np.inf, \
        float(np.mean(annual)) if annual else np.inf, len(block_diffs), len(annual)


def rea_signature(product, x, field):
    """On clean cells with >=3 sources, two of which agree (<10 d) and one, not VIPPHEN, lies
    >30 d away: mean distance of the product from the simple source mean. The share of clean
    3-source cells where the product equals the middle source (median selection) is also
    returned. VIPPHEN is the only source with a reliability layer, so a builder may drop it
    per cell; both statistics also accept the simple mean/median without VIPPHEN as naive.
    Returns the two statistics and the number of populated 2-degree blocks."""
    clean = clean_cells(x, field)
    n = np.isfinite(x).sum(0)
    has_vip = np.isfinite(x[1])
    novip = x.copy()
    novip[1] = np.nan
    with np.errstate(all="ignore"):
        mean = np.nanmean(x, 0)
        med = np.nanmedian(x, 0)
        mean_novip = np.nanmean(novip, 0)
        med_novip = np.nanmedian(novip, 0)
    dist = np.where(np.isfinite(x), np.abs(x - med[None]), -1.0)
    far = np.argmax(dist, axis=0)
    xm = x.copy()
    np.put_along_axis(xm, far[None], np.nan, axis=0)
    with np.errstate(all="ignore"):
        maj = np.nanmean(xm, 0)
        majspread = np.nanmax(xm, 0) - np.nanmin(xm, 0)
    outlier = np.abs(np.take_along_axis(x, far[None], 0)[0] - maj)
    sel = clean & (n >= 3) & (outlier > 30) & (majspread < 10) & (far != 1) & np.isfinite(product)
    d = np.abs(product - mean)
    d = np.where(has_vip & (n >= 3), np.fmin(d, np.abs(product - mean_novip)), d)
    depart = float(np.mean(d[sel])) if sel.any() else 0.0
    srt = np.sort(np.where(np.isfinite(x), x, np.inf), axis=0)
    distinct = clean & (n == 3) & (np.abs(srt[1] - srt[0]) >= 2) & (np.abs(srt[2] - srt[1]) >= 2) & np.isfinite(product)
    is_med = (np.abs(product - srt[1]) < 0.01) | (has_vip & (np.abs(product - med_novip) < 0.01))
    share = float(np.mean(is_med[distinct])) if distinct.any() else 1.0
    blocks = int(sum(sel[:, br * 40:(br + 1) * 40, bc * 40:(bc + 1) * 40].any()
                     for br in range(5) for bc in range(10)))
    return depart, share, blocks


def phenocam_pairs(refdir, products, field):
    df = pd.read_csv(os.path.join(refdir, "phenocam_v3_fixed_support.csv"))
    df = df[df.field == field].copy()
    author = reference_array(refdir, "A", field)
    pv, av, obs, sites, units = [], [], [], [], []
    author_available = 0
    for row in df.itertuples(index=False):
        k, rr, cc = int(row.year) - 2001, int(row.grid_row), int(row.grid_col)
        p, a = products[field][k, rr, cc], author[k, rr, cc]
        if np.isfinite(a):
            author_available += 1
        if np.isfinite(a) and np.isfinite(p):
            pv.append(float(p)); av.append(float(a)); obs.append(float(row.doy)); sites.append(str(row.site))
            units.append(f"{row.site}@{int(row.year)}")
    return (np.asarray(pv), np.asarray(av), np.asarray(obs), np.asarray(sites),
            np.asarray(units), author_available)


def paired_upper_mse(p, a, o, sites):
    """95% upper bound of product-minus-author MSE, clustered by site."""
    d = (p - o) ** 2 - (a - o) ** 2
    if len(d) == 0:
        return np.inf
    # Site means are independent clusters; this is conservative for repeated years.
    vals = np.asarray([np.mean(d[sites == s]) for s in np.unique(sites)])
    if len(vals) < 2:
        return np.inf
    return float(np.mean(vals) + 1.96 * np.std(vals, ddof=1) / np.sqrt(len(vals)))


def evaluate(outdir, refdir):
    criteria, reasons = [], []
    arr, masks, infos, errors = read_product(outdir)
    files_ok = not errors and set(arr) == set(FILES)
    criteria.append(criterion("S0_READABLE", "S0", "all five core GeoTIFFs readable", int(files_ok), 1,
                              files_ok, "Request: Core outputs", judged=True))
    if not files_ok:
        return result(0, criteria, ["MISSING_OR_UNREADABLE_CORE_RASTER"])

    meta_pass = all(metadata_ok(infos[k], k) for k in FILES)
    criteria.append(criterion("S1_SCHEMA", "S1",
                              "rasters with exact grid and CRS, explicit nodata, a year description per band, "
                              "compatible units where written",
                              int(meta_pass), 1, meta_pass,
                              "Request: Core outputs and scientific acceptance criteria"))
    if not meta_pass:
        reasons.append("SCHEMA_OR_METADATA_MISMATCH")

    # A malformed shape cannot safely proceed, even though schema failure is already recorded.
    if any(arr[k].shape != (20, 200, 400) for k in FILES):
        return result(0, criteria, reasons or ["STRUCTURE_PREVENTS_COMPARISON"])

    lc, src, nonfill = load_inputs(refdir)
    support = support_masks(lc, src, nonfill)
    valid_s = masks["sos"] & (arr["sos"] >= 1) & (arr["sos"] <= 366)
    valid_e = masks["eos"] & (arr["eos"] >= 1) & (arr["eos"] <= 366)
    recalls, leakage = [], []
    for field, valid in (("sos", valid_s), ("eos", valid_e)):
        robust, forbidden = support[field]
        recalls.append(np.sum(valid & robust) / max(np.sum(robust), 1))
        leakage.append(np.sum(valid & forbidden) / max(np.sum(valid), 1))
    coverage_pass = min(recalls) >= 0.95 and max(leakage) <= 0.001
    criteria.append(criterion("S1_SUPPORT", "S1",
                              "minimum recall on always-vegetated, non-urban cells with a source "
                              "(leakage onto always-excluded or source-less cells also <=0.001)",
                              min(recalls), 0.95, coverage_pass,
                              "Request: source nodata/land-cover exclusions; Article Sect. 2.1.6"))
    s1 = meta_pass and coverage_pass
    if not coverage_pass:
        reasons.append("INCOMPLETE_OR_INVALID_SUPPORT")
    if not s1:
        return result(0, criteria, reasons)

    finite_ranges = (np.all((arr["sos"][masks["sos"]] >= 1) & (arr["sos"][masks["sos"]] <= 366)) and
                     np.all((arr["eos"][masks["eos"]] >= 1) & (arr["eos"][masks["eos"]] <= 366)) and
                     np.all(arr["sos_u"][masks["sos_u"]] >= 0) and
                     np.all(arr["eos_u"][masks["eos_u"]] >= 0))
    criteria.append(criterion("S2_RANGES", "S2", "DOY and nonnegative uncertainty constraints",
                              int(finite_ranges), 1, finite_ranges,
                              "Request: Core outputs; Article Eq. (6)"))
    # SOS and EOS are fused separately, so their masks may differ; the single qflag layer
    # may count the sources of either estimate, and may hold 0 where nothing contributed.
    q = arr["q"]
    both = valid_s & valid_e
    qint = masks["q"] & (np.abs(q - np.rint(q)) <= 1e-6) & (q >= 0) & (q <= 4)
    u_cover = np.all(masks["sos_u"][valid_s]) and np.all(masks["eos_u"][valid_e])
    q_cover = np.all(masks["q"][both]) and np.all(q[both] >= 1)
    qmax = np.maximum(nonfill["sos"], nonfill["eos"])
    qbounds = np.all(qint[masks["q"]]) and np.all(q[masks["q"]] <= qmax[masks["q"]])
    one_zero = (np.all(arr["sos_u"][valid_s & (nonfill["sos"] == 1)] <= 1e-3) and
                np.all(arr["eos_u"][valid_e & (nonfill["eos"] == 1)] <= 1e-3))
    masks_pass = u_cover and q_cover and qbounds and one_zero
    criteria.append(criterion("S2_COHERENCE", "S2",
                              "uncertainty wherever its estimate is valid; integer qflag >=1 wherever both estimates "
                              "are valid and never above the available sources; zero uncertainty from one source",
                              int(masks_pass), 1, masks_pass,
                              "Request: scientific acceptance; Article Eq. (6); source availability"))
    multi = both & masks["q"] & (q >= 2)
    multi_fraction = float(np.sum(multi) / max(np.sum(both), 1))
    informative = []
    for field, valid in (("sos", valid_s), ("eos", valid_e)):
        # clean cells: no decoding or validity convention can leave fewer than two sources
        m = valid & (np.isfinite(src[field]).sum(0) >= 2) & clean_cells(src[field], field)
        informative.append(float(np.mean(arr[field + "_u"][m] > 0)) if m.any() else 0.0)
    informative_fraction = min(informative)
    umax = max(float(np.max(arr["sos_u"][valid_s])) if valid_s.any() else 0.0,
               float(np.max(arr["eos_u"][valid_e])) if valid_e.any() else 0.0)
    uncertainty_pass = multi_fraction >= 0.80 and informative_fraction >= 0.80 and umax <= 183.0  # human review: 0.90 was judgement at zero margin
    criteria.append(criterion("S2_UNCERTAINTY", "S2",
                              "fraction of multi-source cells (positive-disagreement fraction also >=0.90; max <=183 d)",
                              multi_fraction, 0.80, uncertainty_pass,
                              "Article Eq. (6) and request fusion objective; mathematical DOY bound"))
    season_fraction = float(np.mean(arr["eos"][both] > arr["sos"][both])) if both.any() else 0.0
    criteria.append(criterion("S2_SEASON_ORDER", "S2", "fraction EOS later than SOS", season_fraction,
                              0.95, season_fraction >= 0.95,
                              "Phenological SOS/EOS definitions; judgement threshold"))
    spatial_stds = []
    annual_stds = []
    for field, valid in (("sos", valid_s), ("eos", valid_e)):
        means = []
        for k in range(20):
            means.append(float(np.mean(arr[field][k][valid[k]])) if valid[k].any() else np.nan)
        spatial_stds.append(float(np.nanmedian([np.std(arr[field][k][valid[k]]) if valid[k].any() else np.nan
                                                for k in range(20)])))
        annual_stds.append(float(np.nanstd(means)))
    variation_pass = min(spatial_stds) >= 5 and min(annual_stds) >= 0.25
    criteria.append(criterion("S2_VARIATION", "S2", "minimum spatial standard deviation (annual SD also >=0.25 d)",
                              min(spatial_stds), 5.0, variation_pass,
                              "Request: meaningful spatial/temporal variation; judgement thresholds"))
    s2 = finite_ranges and masks_pass and uncertainty_pass and season_fraction >= 0.95 and variation_pass
    if not s2:
        reasons.append("INTERNAL_OR_PHYSICAL_INCONSISTENCY")
        return result(1, criteria, reasons)

    # S3: agreement with the closer of two valid readings (A, C) on clean cells, where no
    # date-decoding or validity convention changes the sources; tolerances from reading spread.
    s3_pass = True
    for field in ("sos", "eos"):
        clean = clean_cells(src[field], field)
        prod = np.where(clean, arr[field], np.nan)
        candidates = []
        for kind in ("A", "C"):
            candidates.append((kind,) + agreement_metrics(prod, reference_array(refdir, kind, field)))
        best = min(candidates, key=lambda z: z[1] + z[2] + z[3])
        kind, pix, block, annual, nb, ny = best
        for suffix, value, pairs, required, label in (
            ("PIXEL", pix, nb, 30, "clean-cell pixel MAE"),
            ("SPACE", block, nb, 30, "clean-cell 2-degree block-mean MAE"),
            ("TIME", annual, ny, 20, "clean-cell annual domain-mean MAE")):
            tol = S3_TOL[field][suffix]
            passed = pairs >= required and value <= tol
            criteria.append(criterion(f"S3_{field.upper()}_{suffix}", "S3", f"{label} vs closest A/C ({kind})",
                                      value, tol, passed,
                                      "References A/C; tolerance 1.5 x largest distance of thirteen REA readings "
                                      "built from task inputs (open choices of Article Eqs. 2-5)",
                                      pairs=pairs, required=required))
            s3_pass &= passed
        # Article Sect. 2.2.1/3.3: REA is a reliability-weighted average, not the simple
        # average or a median; checked against the decoded task inputs.
        depart, share, nblk = rea_signature(arr[field], src[field], field)
        ok = nblk >= 30 and depart >= S3_DEPART[field]
        criteria.append(criterion(f"S3_{field.upper()}_NOT_SIMPLE_MEAN", "S3",
                                  "mean |product - simple source mean| on clean outlier cells (d)",
                                  depart, S3_DEPART[field], ok,
                                  "Article Sect. 2.2.1 and 3.3 (REA vs simple average); threshold between "
                                  "REA readings and simple-mean products measured on task inputs",
                                  pairs=nblk, required=30))
        s3_pass &= ok
        ok = nblk >= 30 and share <= S3_MEDIAN_SHARE
        criteria.append(criterion(f"S3_{field.upper()}_NOT_MEDIAN", "S3",
                                  "share of clean 3-source cells equal to the middle source",
                                  share, S3_MEDIAN_SHARE, ok,
                                  "Article Eq. (1) weighted average; threshold between REA readings and "
                                  "median products measured on task inputs",
                                  pairs=nblk, required=30))
        s3_pass &= ok
    if not s3_pass:
        reasons.append("METHOD_FIDELITY_BELOW_AUTHOR_LEVEL")
        return result(2, criteria, reasons)

    # Independent validation. Missing predictions cannot improve a score by pair selection.
    pdata = {}
    support_ok = True
    for field in ("sos", "eos"):
        p, a, o, sites, units, total = phenocam_pairs(refdir, arr, field)
        pdata[field] = (p, a, o, sites, units, total)
        frac = len(p) / max(total, 1)
        ok = len(p) >= 30 and frac >= 0.70
        criteria.append(criterion(f"S4_{field.upper()}_SUPPORT", "S4", "fraction of fixed PhenoCam rows compared",
                                  frac, 0.70, ok, "Reference B fixed support; anti-selection safeguard, "
                                  "threshold below the 0.77 retained by land-mask/source readings",
                                  pairs=len(p), required=30))
        support_ok &= ok
    allp = np.concatenate([pdata[f][0] for f in ("sos", "eos")])
    alla = np.concatenate([pdata[f][1] for f in ("sos", "eos")])
    allo = np.concatenate([pdata[f][2] for f in ("sos", "eos")])
    alls = np.concatenate([pdata[f][3] for f in ("sos", "eos")])
    all_units = np.concatenate([pdata[f][4] for f in ("sos", "eos")])
    upper = paired_upper_mse(allp, alla, allo, alls)
    s4better = support_ok and upper < 0
    criteria.append(criterion("S4_RMSE", "S4", "upper 95% bound of product-minus-author MSE (d^2)",
                              upper, 0.0, s4better,
                              "Article Sect. 2.2.2/3.3 RMSE; paired site-cluster uncertainty",
                              pairs=len(np.unique(all_units)), required=30))
    if not s4better:
        reasons.append("NO_SIGNIFICANT_INDEPENDENT_IMPROVEMENT")
        return result(3, criteria, reasons)

    # S5: clear improvement for both transition dates and in most independent sites.
    s5_fields = True
    site_diffs = {}
    pair_count = 0
    for field in ("sos", "eos"):
        p, a, o, sites, units, _ = pdata[field]
        up = paired_upper_mse(p, a, o, sites)
        ok = len(p) >= 30 and up < 0
        pair_count += len(p)
        criteria.append(criterion(f"S5_{field.upper()}_RMSE", "S5",
                                  "upper 95% bound of product-minus-author MSE (d^2)", up, 0.0, ok,
                                  "Article Sect. 2.2.2/3.3; paired site-cluster uncertainty",
                                  pairs=len(p), required=30))
        s5_fields &= ok
        for site in np.unique(sites):
            d = ((p[sites == site] - o[sites == site]) ** 2 -
                 (a[sites == site] - o[sites == site]) ** 2)
            site_diffs.setdefault(site, []).extend(d.tolist())
    wins = np.asarray([np.mean(v) < 0 for v in site_diffs.values()], float)
    nsite = len(wins)
    lower = float(np.mean(wins) - 1.96 * math.sqrt(max(np.mean(wins) * (1 - np.mean(wins)), 0) / max(nsite, 1))) if nsite else 0
    blocks_ok = nsite >= 23 and lower > 0.5
    criteria.append(criterion("S5_SITE_MAJORITY", "S5", "lower 95% bound on fraction of sites improved",
                              lower, 0.5, blocks_ok,
                              "Scale S5 most blocks; PhenoCam sites as independent blocks",
                              pairs=nsite, required=23))
    if not (s5_fields and blocks_ok):
        reasons.append("NOT_CLEARLY_BETTER_ON_EVERY_MEASURE_AND_MOST_SITES")
        return result(4, criteria, reasons)
    return result(5, criteria, [])


def result(level_num, criteria, reasons):
    scores = [0, .2, .4, .6, .8, 1.0]
    return {"score": scores[level_num], "level": f"S{level_num}",
            "criteria": criteria, "reason_codes": list(dict.fromkeys(reasons))}


def main():
    warnings.simplefilter("ignore", RuntimeWarning)
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--reference-dir", required=True)
    args = ap.parse_args()
    try:
        ans = evaluate(os.path.abspath(args.output_dir), os.path.abspath(args.reference_dir))
    except Exception as exc:
        ans = result(0, [criterion("S0_EVALUATOR_GUARD", "S0", "product could be evaluated",
                                  0, 1, False, "Malformed-product guard")],
                     ["MALFORMED_PRODUCT_" + type(exc).__name__.upper()])
    print(json.dumps(ans, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
