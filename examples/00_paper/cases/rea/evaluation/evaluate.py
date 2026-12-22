from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio


REQUIRED = [
    "rea_sos_2001_2020.tif", "rea_eos_2001_2020.tif",
    "rea_sos_uncertainty_2001_2020.tif", "rea_eos_uncertainty_2001_2020.tif",
    "rea_qflag_2001_2020.tif",
]
# Coverage and diagnostics:
# - qflag value semantics (integer source count 0-4) and estimates in excluded
#   land-cover classes are reported as diagnostics instead of failing to S0;
#   both are method-side conventions, and scoring already uses allowed cells only;
# - observation coverage is defined on PhenoCam support in allowed land cover,
#   independent of whether the author product has a value there; RMSE ratios
#   remain on pairs where candidate and author are both valid. Because the author
#   product itself covers only 86.4% of eligible sites in one cell, the fixed 0.9
#   coverage bar is replaced by an anchored bar: 0.9 x the author's own coverage of
#   the same cell (the author passes by construction).
COVERAGE_FRACTION_OF_AUTHOR = 0.9
EVALUATION_VERSION = "source_range_v5"
# The anchor is the authors' REA method applied to the bounded inputs (reference/bounded_reference/, built by
# build_bounded_reference.py), not the published author product, which was fused over 1982-2020 and cannot be
# reproduced from the supplied 2001-2020 inputs.
# - pixel-wise agreement with the anchor is a reported diagnostic only (metrics.anchor_similarity), like the
#   published author product: the anchor fixes conventions the article does not state (per-source epsilon, 5-year window, same-source
#   EOS <= SOS removal, m = n = 1), so a gate on it would test adherence to those conventions, not to the article;
# - convention-free structure check: the article's Eq. (1) is a weighted mean with non-negative weights, so each
#   fused value lies within the range of that pixel-year's valid source values. For SOS and for EOS separately, at
#   least SOURCE_RANGE_MIN_FRACTION of the candidate's valid pixel-years must lie within
#   [min - SOURCE_RANGE_TOLERANCE_DAYS, max + SOURCE_RANGE_TOLERANCE_DAYS]; a product failing it stays at 0.4;
# - beside the PhenoCam ratio rule and the coverage gate, bootstrap 90 % intervals of the four RMSE ratios
#   (resampling sites) are reported beside them.
ANCHOR = "bounded_reference"
ANCHOR_DIAGNOSTIC_V4_GATE = {"rmse_days_max": {"sos": 12.0, "eos": 30.0}, "overlap_fraction_min": 0.9}
SOURCE_RANGE_TOLERANCE_DAYS = 0.5
SOURCE_RANGE_MIN_FRACTION = 0.99
BOOTSTRAP = {"resamples": 1000, "seed": 20261103, "interval": (5.0, 95.0), "unit": "site"}
# The source products the task supplies (data/input/public_a, inventory a_manifest_v03_r4.json), decoded as the task
# defines them: declared nodata; MCD12Q2 days since 1970-01-01 -> DOY of the product year; GIMMS4g 0 and VIPPHEN
# negative values are fill; valid dates are DOY 1-366. No method convention is applied (no land-cover mask, no
# same-source EOS <= SOS removal): the check needs only the range of the values a fusion could have weighted.
SOURCES = {  # name: (folder, sos file, eos file, years available)
    "mcd12q2": ("mcd12q2", "greenup_{y}_raw.tif", "dormancy_{y}_raw.tif", range(2001, 2021)),
    "vipphen": ("vipphen", "sos_{y}.tif", "eos_{y}.tif", range(2001, 2015)),
    "gimms3g": ("gimms3g_method3", "sos_{y}.tif", "eos_{y}.tif", range(2001, 2015)),
    "gimms4g": ("gimms4g", "sos_{y}.tif", "eos_{y}.tif", range(2001, 2021)),
}
# The task's input directory (case/data/input/public_a); the pipeline runs with cwd = case directory.
DEFAULT_INPUT_DIR = Path(__file__).resolve().parents[1] / "data" / "input" / "public_a"
EXCLUDED_LAND_COVER = [12, 14, 15, 16, 17]
GRID = {"count": 20, "width": 400, "height": 200, "crs": "EPSG:4326", "transform": (0.05, 0.0, 0.0, 0.0, -0.05, 55.0)}
PRIMARY = {"sos": "rea_sos_2001_2020.tif", "eos": "rea_eos_2001_2020.tif"}


def fail(detail: str, metrics: dict | None = None) -> dict:
    return {"schema_version": "1.0", "evaluation_version": EVALUATION_VERSION, "status": "scored", "score": 0.0, "score_level": "S0", "detail": detail, "metrics": metrics or {}}


def read_raster(path: Path) -> tuple[np.ndarray, rasterio.profiles.Profile, tuple[str, ...]]:
    with rasterio.open(path) as ds:
        return ds.read(), ds.profile, tuple(ds.descriptions)


def contract_check(out: Path) -> tuple[dict, dict | None]:
    loaded = {}
    for name in REQUIRED:
        path = out / name
        if not path.is_file() or path.is_symlink():
            return {}, fail("CORE_RASTER_MISSING_OR_NOT_ORDINARY", {"file": name})
        try:
            arr, profile, _ = read_raster(path)
        except (OSError, rasterio.errors.RasterioError, ValueError):
            return {}, fail("CORE_RASTER_UNREADABLE", {"file": name})
        if arr.shape != (GRID["count"], GRID["height"], GRID["width"]):
            return {}, fail("GRID_SHAPE")
        if str(profile.get("crs")) != GRID["crs"]:
            return {}, fail("GRID_CRS")
        tr = tuple(round(float(x), 8) for x in profile["transform"][:6])
        if tr != GRID["transform"]:
            return {}, fail("GRID_TRANSFORM")
        if np.isinf(arr).any():
            return {}, fail("INFINITE_ARRAY", {"file": name})
        # Decode declared nodata before checking values. NaN denotes missing,
        # but uncertainty must still exist wherever its estimate exists.
        if name != "rea_qflag_2001_2020.tif":
            nodata = profile.get("nodata")
            if nodata is None:
                return {}, fail("NODATA_UNDECLARED", {"file": name})
            arr = arr.astype(np.float64)
            if np.isfinite(nodata):
                arr[arr == nodata] = np.nan
        loaded[name] = arr
    sos, eos = (loaded[PRIMARY[f]] for f in ("sos", "eos"))
    su = loaded["rea_sos_uncertainty_2001_2020.tif"]
    eu = loaded["rea_eos_uncertainty_2001_2020.tif"]
    q = loaded["rea_qflag_2001_2020.tif"]
    for arr in (sos, eos):
        v = arr[np.isfinite(arr)]
        if len(v) == 0 or v.min() < 1 or v.max() > 366:
            return {}, fail("DOY_RANGE_OR_DEGENERATE")
    for estimate, uncertainty in ((sos, su), (eos, eu)):
        valid = np.isfinite(uncertainty)
        if not valid.any() or np.any(uncertainty[valid] < 0) or np.any(uncertainty[valid] > 366):
            return {}, fail("UNCERTAINTY_RANGE_OR_DEGENERATE")
        if np.any(np.isfinite(estimate) & ~valid):
            return {}, fail("UNCERTAINTY_MISSING_AT_VALID_ESTIMATE")
    qflag_ok = bool(np.isfinite(q).all() and np.all(q == np.floor(q)) and np.all((q >= 0) & (q <= 4)))
    metrics = {"sos_valid_fraction": float(np.mean(sos > 0)), "eos_valid_fraction": float(np.mean(eos > 0))}
    if min(metrics.values()) < 0.02:
        return {}, fail("PRIMARY_DEGENERATE", metrics)
    return {"sos": sos, "eos": eos, "sos_uncertainty": su, "eos_uncertainty": eu, "qflag": q,
            "metrics": metrics, "qflag_integer_source_count": qflag_ok}, None


def load_allowed_mask(ref: Path) -> np.ndarray:
    # Fixed public input, independent of either candidate's missing-value mask.
    with np.load(ref / "land_cover.npz", allow_pickle=False) as data:
        land_cover = data["land_cover"]
        if land_cover.shape != (20, 200, 400) or not np.array_equal(data["years"], np.arange(2001, 2021)):
            raise ValueError("Invalid frozen land-cover grid or years")
    return ~np.isin(land_cover, EXCLUDED_LAND_COVER)


def valid_doy(value):
    return np.isfinite(value) & (value >= 1) & (value <= 366)


def load_author(ref: Path, folder: str = ANCHOR) -> dict:
    """The anchor (default) or, with folder="author", the published author product (diagnostic only)."""
    result = {}
    for field, filename in PRIMARY.items():
        arr, profile, _ = read_raster(ref / folder / filename)
        if arr.shape != (20, 200, 400) or str(profile["crs"]) != GRID["crs"]:
            raise ValueError("Invalid author grid")
        if not np.allclose(tuple(profile["transform"])[:6], GRID["transform"], rtol=0, atol=1e-8):
            raise ValueError("Invalid author transform")
        arr = arr.astype(float)
        nodata = profile.get("nodata")
        if nodata is not None:
            arr[arr == nodata] = np.nan
        result[field] = np.where(valid_doy(arr), arr, np.nan)
    return result


def _read_source(path: Path) -> np.ndarray:
    with rasterio.open(path) as ds:
        if ds.shape != (GRID["height"], GRID["width"]) or str(ds.crs) != GRID["crs"]:
            raise ValueError(f"Invalid source grid: {path.name}")
        if not np.allclose(tuple(ds.transform)[:6], GRID["transform"], rtol=0, atol=1e-8):
            raise ValueError(f"Invalid source transform: {path.name}")
        a = ds.read(1).astype(np.float64)
        nodata = ds.nodata
    if nodata is not None:
        a[a == nodata] = np.nan
    return a


def source_range(input_dir: Path) -> dict:
    """Per field: (min, max, count) of the valid source values of each pixel-year, shape (20, 200, 400)."""
    years = list(range(2001, 2021))
    shape = (len(years), GRID["height"], GRID["width"])
    out = {}
    for k, field in ((1, "sos"), (2, "eos")):
        lo, hi = np.full(shape, np.inf), np.full(shape, -np.inf)
        count = np.zeros(shape, dtype=np.int64)
        for name, spec in SOURCES.items():
            folder, fname = spec[0], spec[k]
            for y in spec[3]:
                t = years.index(y)
                a = _read_source(input_dir / folder / fname.format(y=y))
                if name == "mcd12q2":  # days since 1970-01-01 -> DOY of the product year
                    a = a - (dt.date(y, 1, 1) - dt.date(1970, 1, 1)).days + 1
                if name == "gimms4g":
                    a[a == 0] = np.nan
                if name == "vipphen":
                    a[a < 0] = np.nan
                ok = valid_doy(a)
                lo[t] = np.where(ok, np.minimum(lo[t], a), lo[t])
                hi[t] = np.where(ok, np.maximum(hi[t], a), hi[t])
                count[t] += ok
        out[field] = (np.where(count > 0, lo, np.nan), np.where(count > 0, hi, np.nan), count)
    return out


def structure_check(arrays: dict, ranges: dict) -> dict:
    """Each valid candidate value must lie within its pixel-year's source range (+- tolerance); a value with no
    valid source value is outside by definition (a weighted mean of nothing does not exist)."""
    result = {"tolerance_days": SOURCE_RANGE_TOLERANCE_DAYS, "min_fraction": SOURCE_RANGE_MIN_FRACTION}
    for field in ("sos", "eos"):
        lo, hi, count = ranges[field]
        c = arrays[field]
        valid = valid_doy(c)
        with np.errstate(invalid="ignore"):
            within = valid & (c >= lo - SOURCE_RANGE_TOLERANCE_DAYS) & (c <= hi + SOURCE_RANGE_TOLERANCE_DAYS)
        n = int(valid.sum())
        frac = float(within.sum() / n) if n else 0.0
        result[field] = {"valid_pixel_years": n, "within_range": int(within.sum()),
                         "without_valid_source": int((valid & (count == 0)).sum()),
                         "below_min": int((valid & (count > 0) & (c < lo - SOURCE_RANGE_TOLERANCE_DAYS)).sum()),
                         "above_max": int((valid & (count > 0) & (c > hi + SOURCE_RANGE_TOLERANCE_DAYS)).sum()),
                         "fraction_within": frac, "passed": bool(n and frac >= SOURCE_RANGE_MIN_FRACTION)}
    result["passed"] = result["sos"]["passed"] and result["eos"]["passed"]
    return result


def _ratio(cr: np.ndarray, ar: np.ndarray) -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(ar > 0, cr / np.where(ar > 0, ar, 1), np.where(cr == 0, 1.0, np.nan))


def bootstrap_ratio(candidate, baseline, obs, sites) -> dict | None:
    """90 % percentile interval of the RMSE ratio, resampling sites with replacement (fixed seed)."""
    if sites is None or len(candidate) == 0:
        return None
    labels, idx = np.unique(np.asarray(sites, dtype=str), return_inverse=True)
    rng = np.random.default_rng(BOOTSTRAP["seed"])
    draws = rng.integers(0, len(labels), size=(BOOTSTRAP["resamples"], len(labels)))
    counts = np.stack([np.bincount(d, minlength=len(labels)) for d in draws])  # (B, sites)
    w = counts[:, idx].astype(float)  # (B, pairs)
    n = w.sum(1)
    cr = np.sqrt((w * (candidate - obs) ** 2).sum(1) / n)
    ar = np.sqrt((w * (baseline - obs) ** 2).sum(1) / n)
    r = _ratio(cr, ar)
    ok = np.isfinite(r)
    lo, hi = (np.percentile(r[ok], BOOTSTRAP["interval"]) if ok.any() else (None, None))
    return {"ci90": [None if lo is None else float(lo), None if hi is None else float(hi)],
            "sites": int(len(labels)), "resamples": BOOTSTRAP["resamples"], "seed": BOOTSTRAP["seed"],
            "undefined_resamples": int((~ok).sum())}


def support_metrics(arrays: dict, author: dict, support: pd.DataFrame,
                    partition: str, allowed: np.ndarray) -> dict:
    column, label = (("s4_partition", "site_disjoint_s4") if partition == "s4"
                     else ("s5_partition", "site_year_disjoint_s5"))
    sub = support[support[column] == label]
    result = {}
    for field in ("sos", "eos"):
        pairs, sites = [], []
        eligible = 0
        covered = 0
        for row in sub[sub.field == field].itertuples():
            if not np.isfinite([row.year, row.lat, row.lon]).all():
                raise ValueError("Nonfinite observation coordinates")
            t = int(row.year) - 2001
            y = math.floor((55.0 - row.lat) / 0.05)
            x = math.floor(row.lon / 0.05)
            if row.year != int(row.year) or not (0 <= t < 20 and 0 <= y < 200 and 0 <= x < 400):
                raise ValueError("Observation outside declared grid/year")
            target = author[field][t, y, x]
            if not allowed[t, y, x] or not valid_doy(row.doy):
                continue
            eligible += 1
            pred = arrays[field][t, y, x]
            if valid_doy(pred):
                covered += 1
                if valid_doy(target):
                    pairs.append((pred, target, row.doy))
                    sites.append(getattr(row, "site", None))
        if not eligible:
            raise ValueError(f"No eligible author/obs support: {partition}/{field}")
        metrics = {"count": len(pairs), "eligible_count": eligible, "covered_count": covered,
                   "coverage": covered / eligible,
                   "candidate_rmse_days": None, "author_rmse_days": None,
                   "rmse_ratio": None, "rmse_ratio_bootstrap": None}
        if pairs:
            candidate, baseline, obs = np.asarray(pairs, dtype=float).T
            cr = float(np.sqrt(np.mean((candidate - obs)**2)))
            ar = float(np.sqrt(np.mean((baseline - obs)**2)))
            # A perfect author can be matched, but cannot be improved upon.
            ratio = cr / ar if ar > 0 else (1.0 if cr == 0 else None)
            # Reported beside the ratio, not judged (v5).
            boot = bootstrap_ratio(candidate, baseline, obs, None if any(s is None for s in sites) else sites)
            metrics.update(candidate_rmse_days=cr, author_rmse_days=ar, rmse_ratio=ratio,
                           rmse_ratio_bootstrap=boot)
        result[field] = metrics
    return result


def score_observations(observations: dict, coverage_bars: dict | None = None) -> dict:
    cells = [(f"{part}_{field}".upper(), observations[part][field])
             for part in ("s4", "s5") for field in ("sos", "eos")]
    bars = coverage_bars or {}
    reasons = [name + "_COVERAGE_BELOW_BAR" for name, m in cells
               if m["coverage"] < bars.get(name, .9)]
    score, level = (0.0, "S0") if reasons else (0.4, "S2")
    if not reasons:
        for threshold, value, stage in [(1.1, .6, "S3"), (.9, .8, "S4"), (.8, 1.0, "S5")]:
            if all(m["rmse_ratio"] is not None and m["rmse_ratio"] <= threshold for _, m in cells):
                score, level = value, stage
        next_threshold = {0.4: 1.1, 0.6: .9, 0.8: .8}.get(score)
        if next_threshold is not None:
            reasons = [name + "_RMSE_RATIO_ABOVE_" + str(next_threshold)
                       for name, m in cells
                       if m["rmse_ratio"] is None or m["rmse_ratio"] > next_threshold]
    return {"schema_version": "1.0", "evaluation_version": EVALUATION_VERSION,
            "status": "scored", "score": score, "score_level": level,
            "reason_codes": reasons, "metrics": {"observations": observations}}


def evaluate(out: Path, ref: Path, input_dir: Path | None = None) -> dict:
    try:
        arrays, error = contract_check(out)
        if error:
            error["evaluation_version"] = EVALUATION_VERSION
            return error
        allowed = load_allowed_mask(ref)
        excluded_estimates = {f: int(np.sum(np.isfinite(arrays[f]) & ~allowed)) for f in ("sos", "eos")}
        author = load_author(ref)
        support = pd.read_csv(ref / "support/phenocam_v3_fixed_support.csv")
        observations = {p: support_metrics(arrays, author, support, p, allowed) for p in ("s4", "s5")}
        bars = author_coverage_bars(author, support, allowed)
        verdict = score_observations(observations, bars)
        verdict["metrics"]["coverage_bars"] = bars
        def similarity_to(target):
            sim = {}
            for field in ("sos", "eos"):
                mask = allowed & valid_doy(target[field]) & valid_doy(arrays[field])
                total = int((allowed & valid_doy(target[field])).sum())
                sim[field] = {"overlap": int(mask.sum()),
                    "overlap_fraction": float(mask.sum() / total) if total else 0.0,
                    "rmse_days": float(np.sqrt(np.mean((arrays[field][mask]-target[field][mask])**2))) if mask.any() else None}
            return sim
        # Structure check (v5): each fused value within its pixel-year's source range; gates 0.6 and above.
        structure = structure_check(arrays, source_range(input_dir or DEFAULT_INPUT_DIR))
        verdict["metrics"]["source_range_check"] = structure
        failed = [f.upper() for f in ("sos", "eos") if not structure[f]["passed"]]
        if failed and verdict["score"] > 0.4:
            verdict["score"], verdict["score_level"] = 0.4, "S2"
            verdict["reason_codes"] = [f"{f}_SOURCE_RANGE_FAILED" for f in failed]
        elif failed and verdict["score"] == 0.4:
            verdict["reason_codes"] = list(verdict["reason_codes"]) + [f"{f}_SOURCE_RANGE_FAILED" for f in failed]
        # Pixel agreement with the anchor is diagnostic only (v5); the v4 gate values are reported for comparison.
        anchor_sim = similarity_to(author)
        verdict["metrics"]["anchor_similarity"] = anchor_sim
        gate = ANCHOR_DIAGNOSTIC_V4_GATE
        verdict["metrics"]["anchor_similarity_v4_gate_diagnostic"] = dict(gate, within={
            f: bool(anchor_sim[f]["rmse_days"] is not None and anchor_sim[f]["rmse_days"] <= gate["rmse_days_max"][f]
                    and anchor_sim[f]["overlap_fraction"] >= gate["overlap_fraction_min"]) for f in ("sos", "eos")},
            scored=False)
        # Similarity to the published author product (1982-2020 fusion) is diagnostic only.
        verdict["metrics"]["author_similarity_diagnostic"] = similarity_to(load_author(ref, "author"))
        verdict["metrics"]["diagnostics"] = {
            "qflag_integer_source_count": arrays["qflag_integer_source_count"],
            "estimates_in_excluded_land_cover": excluded_estimates}
        return verdict
    except Exception as exc:
        return {"schema_version": "1.0", "evaluation_version": EVALUATION_VERSION,
                "status": "evaluator_internal_error", "score": None,
                "detail": type(exc).__name__ + ":" + str(exc)[:180]}


def author_coverage_bars(author: dict, support: pd.DataFrame, allowed: np.ndarray) -> dict:
    """Anchored coverage bar per cell: a fraction of the author's own coverage."""
    bars = {}
    for p in ("s4", "s5"):
        m = support_metrics(author, author, support, p, allowed)
        for f in ("sos", "eos"):
            bars[f"{p}_{f}".upper()] = COVERAGE_FRACTION_OF_AUTHOR * m[f]["coverage"]
    return bars


def evaluate_author(ref: Path) -> dict:
    """Reference baseline, not a submission; no waiver for candidate contracts."""
    try:
        author = load_author(ref)
        allowed = load_allowed_mask(ref)
        support = pd.read_csv(ref / "support/phenocam_v3_fixed_support.csv")
        result = score_observations({p: support_metrics(author, author, support, p, allowed)
                                     for p in ("s4", "s5")},
                                    author_coverage_bars(author, support, allowed))
        result["role"] = "author_reference_baseline"
        return result
    except Exception as exc:
        return {"schema_version": "1.0", "evaluation_version": EVALUATION_VERSION,
                "status": "evaluator_internal_error", "score": None, "detail": str(exc)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--reference-dir", required=True)
    ap.add_argument("--input-dir", default=None,
                    help="the task's source products (default: data/input/public_a of this case)")
    args = ap.parse_args()
    verdict = evaluate(Path(args.output_dir), Path(args.reference_dir),
                       Path(args.input_dir) if args.input_dir else None)
    verdict["evaluation_version"] = EVALUATION_VERSION
    print(json.dumps(verdict, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
