#!/usr/bin/env python3
"""Evaluate a submitted enGPS IWV CSV.  Prints exactly one JSON object."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import re
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd


COLS = [
    "station", "timestamp_utc", "ztd_mm", "ztd_sigma_mm", "era5_zhd_mm",
    "era5_tm_k", "iwv_kg_m2", "qc_flag",
]
NUM = COLS[2:7]
LEVEL_SCORE = {"S0": 0.0, "S1": 0.2, "S2": 0.4, "S3": 0.6,
               "S4": 0.8, "S5": 1.0}
TS_RE = re.compile(r"^2020-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
FOUR_DP_RE = re.compile(r"^[+-]?(?:\d+\.\d{4,}|\.\d{4,})(?:[eE][+-]?\d+)?$")
MISSING_TOKENS = {"", "nan", "na", "null", "none"}
# ERA5-derived columns may stay empty where ZTD exists but no ERA5 hour does.
ERA5_COLS = ["era5_zhd_mm", "era5_tm_k", "iwv_kg_m2"]
# Lower IWV bound: the article's 6 mm sigma_ZTD limit (Sect. 2.2) times its
# largest conversion factor 0.17 kg m-2 mm-1 (Sect. 2.3), i.e. zero IWV within
# the accepted ZTD error.  Unscreened negatives may remain (request: no silent
# deletion for physical-range failure; Sect. 2.4 screening is not required).
IWV_MIN = -1.0


def criterion(cid, level, metric, value, threshold, passed, source,
              pairs=None, required=None, judged=True):
    def clean(x):
        if isinstance(x, (np.bool_, bool)):
            return bool(x)
        if isinstance(x, (np.integer, int)):
            return int(x)
        if isinstance(x, (np.floating, float)):
            return float(x) if math.isfinite(float(x)) else None
        return x
    return {
        "id": cid, "level": level, "metric": metric,
        "value": clean(value), "threshold": clean(threshold),
        "passed": bool(passed), "pairs": clean(pairs),
        "required": clean(required), "source": source, "judged": bool(judged),
    }


def stopped(criteria, level):
    return any(c["judged"] and c["level"] == level and not c["passed"]
               for c in criteria)


def result(level, criteria, reasons):
    return {"score": LEVEL_SCORE[level], "level": level,
            "criteria": criteria, "reason_codes": sorted(set(reasons))}


def format_precision(path: Path):
    good = total = 0
    try:
        with path.open("r", encoding="utf-8", newline="") as fh:
            rd = csv.reader(fh)
            header = next(rd)
            if header != COLS:
                return 0.0
            for row in rd:
                if len(row) != len(COLS):
                    continue
                for x in row[2:7]:
                    # Missing cells are judged by the missing-value rule, not here.
                    if x.strip().lower() in MISSING_TOKENS:
                        continue
                    total += 1
                    good += bool(FOUR_DP_RE.fullmatch(x.strip()))
    except Exception:
        return 0.0
    return good / total if total else 0.0


def load_manifest(archive: Path):
    with zipfile.ZipFile(archive) as zf:
        m = pd.read_csv(zf.open("station_manifest.csv"), dtype={"station": str})
    m["start"] = pd.to_datetime(m["start_utc"], utc=True)
    m["end"] = pd.to_datetime(m["end_utc"], utc=True)
    # Manifest end is the last hourly ERA profile; the ZTD window continues to 23:55.
    m["end_support"] = m["end"] + pd.Timedelta(minutes=55)
    return m


def assign_windows(d, manifest):
    out = np.full(len(d), "", dtype=object)
    stations = d["station"].to_numpy()
    times = d["time"].astype("int64").to_numpy()
    for row in manifest.itertuples(index=False):
        mask = ((stations == row.station) &
                (times >= int(row.start.value)) &
                (times <= int(row.end_support.value)))
        out[mask] = row.window_id
    return out


def raw_trace(product, archive):
    """Return fraction of rows whose ZTD and sigma match an actual raw row."""
    keys = (product["station"].astype(str) + "\x1f" +
            product["timestamp_utc"].astype(str))
    key_to_positions = {}
    for pos, key in enumerate(keys):
        key_to_positions.setdefault(key, []).append(pos)
    ztd = product["ztd_mm"].to_numpy(float)
    sig = product["ztd_sigma_mm"].to_numpy(float)
    found = np.zeros(len(product), dtype=bool)
    with zipfile.ZipFile(archive) as zf:
        with zf.open("gps_ztd_sigma_igs14_2020.csv.gz") as raw:
            with gzip.GzipFile(fileobj=raw) as fh:
                for ch in pd.read_csv(fh, chunksize=500_000,
                                      dtype={"station": str, "timestamp_utc": str}):
                    ck = ch["station"] + "\x1f" + ch["timestamp_utc"]
                    hit = ck.isin(key_to_positions)
                    if not hit.any():
                        continue
                    for key, rz, rs in zip(ck[hit], ch.loc[hit, "ztd_mm"],
                                           ch.loc[hit, "ztd_sigma_mm"]):
                        for pos in key_to_positions.get(key, ()):
                            if abs(ztd[pos] - float(rz)) <= 5e-4 and abs(sig[pos] - float(rs)) <= 5e-4:
                                found[pos] = True
    return float(found.mean()) if len(found) else 0.0


def centered_means(data, refs, value):
    """Article Sect. 2.6: >=4 samples in a centred one-hour window."""
    by = {}
    for station, g in data.groupby("station", sort=False):
        g = g.sort_values("time")
        by[station] = (g["time"].astype("int64").to_numpy(),
                       g[value].to_numpy(float))
    ans = np.full(len(refs), np.nan)
    half = 30 * 60 * 1_000_000_000
    for j, r in enumerate(refs.itertuples(index=False)):
        item = by.get(r.station)
        if item is None:
            continue
        t, v = item
        x = int(r.time.value)
        lo = np.searchsorted(t, x - half, side="left")
        hi = np.searchsorted(t, x + half, side="right")
        vv = v[lo:hi]
        vv = vv[np.isfinite(vv)]
        if len(vv) >= 4:
            ans[j] = vv.mean()
    return ans


def nearest_values(data, refs, value, minutes=8):
    by = {}
    for station, g in data.groupby("station", sort=False):
        g = g.sort_values("time")
        by[station] = (g["time"].astype("int64").to_numpy(),
                       g[value].to_numpy(float))
    ans = np.full(len(refs), np.nan)
    tol = minutes * 60 * 1_000_000_000
    for j, r in enumerate(refs.itertuples(index=False)):
        item = by.get(r.station)
        if item is None:
            continue
        t, v = item
        x = int(r.time.value)
        k = np.searchsorted(t, x)
        candidates = [q for q in (k - 1, k) if 0 <= q < len(t)]
        if candidates:
            q = min(candidates, key=lambda n: abs(int(t[n]) - x))
            if abs(int(t[q]) - x) <= tol:
                ans[j] = v[q]
    return ans


def block_stats(refs, pv, av, ref_col, min_n):
    x = refs[["station", "window_id", ref_col]].copy()
    x["pv"] = pv
    x["av"] = av
    x = x.dropna()
    rows = []
    for _, g in x.groupby(["station", "window_id"], sort=True):
        if len(g) < min_n:
            continue
        pe = g["pv"].to_numpy() - g[ref_col].to_numpy()
        ae = g["av"].to_numpy() - g[ref_col].to_numpy()
        refv = g[ref_col].to_numpy()
        pc = np.corrcoef(g["pv"].to_numpy(), refv)[0, 1]
        ac = np.corrcoef(g["av"].to_numpy(), refv)[0, 1]
        rows.append((abs(pe.mean()), abs(ae.mean()),
                     np.std(pe, ddof=1), np.std(ae, ddof=1), pc, ac))
    return np.asarray(rows, dtype=float).reshape((-1, 6))


def margin(author_values, floor):
    n = len(author_values)
    if n < 2:
        return floor
    return max(floor, 1.96 * float(np.std(author_values, ddof=1)) / math.sqrt(n))


def method_block_mae(product, author, col):
    x = product[["station", "window_id", "timestamp_utc", col]].merge(
        author[["station", "window_id", "timestamp_utc", col]],
        on=["station", "window_id", "timestamp_utc"], suffixes=("_p", "_a"))
    x = x[np.isfinite(x[col + "_p"].to_numpy(float))]
    if x.empty:
        return np.array([])
    return x.groupby(["station", "window_id"]).apply(
        lambda g: float(np.mean(np.abs(g[col + "_p"] - g[col + "_a"]))),
        include_groups=False).to_numpy()


def evaluate(outdir: Path, refdir: Path):
    c, reasons = [], []
    csv_path = outdir / "engps_iwv_product.csv"
    archive = refdir / "task_input" / "engps_iwv_public_a.zip"
    required_refs = [archive, refdir / "author_baseline.csv.gz",
                     refdir / "independent_igra_iwv.csv.gz",
                     refdir / "independent_isd_zhd.csv.gz"]
    if not csv_path.is_file():
        c.append(criterion("readable_csv", "S0", "file_present", 0, 1, False,
                           "Request: Expected Outputs"))
        return result("S0", c, ["MISSING_PRODUCT_CSV"])
    if csv_path.stat().st_size > 100_000_000:
        c.append(criterion("readable_csv", "S0", "file_size_within_limit", 0, 1, False,
                           "Evaluator safety limit (100 MB; reference CSV is 20.4 MB)"))
        return result("S0", c, ["PRODUCT_TOO_LARGE"])
    if not all(p.is_file() for p in required_refs):
        c.append(criterion("reference_available", "S0", "reference_files", 0, 1, False,
                           "Reference README"))
        return result("S0", c, ["REFERENCE_UNAVAILABLE"])
    try:
        p = pd.read_csv(csv_path, dtype={"station": str, "timestamp_utc": str,
                                        "qc_flag": str}, low_memory=False)
    except Exception:
        c.append(criterion("readable_csv", "S0", "csv_readable", 0, 1, False,
                           "Request: UTF-8 CSV"))
        return result("S0", c, ["UNREADABLE_PRODUCT_CSV"])
    schema_ok = list(p.columns) == COLS and len(p) > 0
    c.append(criterion("csv_schema", "S0", "exact_columns_and_nonempty", int(schema_ok),
                       1, schema_ok, "Request: exact CSV column order"))
    if not schema_ok:
        return result("S0", c, ["BAD_SCHEMA_OR_EMPTY"])
    try:
        for x in NUM:
            p[x] = pd.to_numeric(p[x], errors="raise")
        p["time"] = pd.to_datetime(p["timestamp_utc"], utc=True, errors="raise")
    except Exception:
        c.append(criterion("parseable_values", "S0", "numeric_and_time_parse", 0, 1,
                           False, "Request: variables and UTC timestamps"))
        return result("S0", c, ["UNPARSEABLE_VALUES"])
    ztd_finite = np.isfinite(p[["ztd_mm", "ztd_sigma_mm"]].to_numpy(float))
    finite = bool(ztd_finite.all())
    c.append(criterion("finite_values", "S0", "finite_ztd_and_sigma_fraction",
                       float(ztd_finite.mean()), 1.0, finite,
                       "Request: every row is an observed, accepted ZTD record"))
    if not finite:
        return result("S0", c, ["NONFINITE_VALUES"])

    try:
        m = load_manifest(archive)
        p["window_id"] = assign_windows(p, m)
    except Exception:
        return result("S0", c + [criterion("manifest_read", "S0", "manifest_readable",
                                             0, 1, False, "Request: station manifest")],
                      ["REFERENCE_UNAVAILABLE"])
    expected_stations = set(m["station"])
    exact_ts = p["timestamp_utc"].map(lambda x: bool(TS_RE.fullmatch(str(x)))).mean()
    station_ok = set(p["station"]) == expected_stations
    inside = float((p["window_id"] != "").mean())
    keys = p["station"].astype(str) + "\x1f" + p["timestamp_utc"].astype(str)
    unique = not keys.duplicated().any()
    sorted_ok = keys.tolist() == sorted(keys.tolist())
    observed_windows = set(zip(p.loc[p.window_id != "", "station"],
                               p.loc[p.window_id != "", "window_id"]))
    expected_windows = set(zip(m.station, m.window_id))
    coverage = len(observed_windows & expected_windows) / len(expected_windows)
    qc_ok = bool((p["qc_flag"] == "pass").all())
    five_min = bool(((p["time"].dt.minute % 5 == 0) &
                     (p["time"].dt.second == 0)).all())
    structure_ok = (station_ok and inside == 1 and unique and sorted_ok and
                    coverage == 1 and qc_ok and five_min and exact_ts == 1)
    c.append(criterion("support_and_keys", "S1", "contract_rules_fraction",
                       float(np.mean([station_ok, inside == 1, unique, sorted_ok,
                                      coverage == 1, qc_ok, five_min, exact_ts == 1])),
                       1.0, structure_ok,
                       "Request: support, sorting, unique keys, UTC format, qc_flag"))
    # ERA5-derived values may be empty only after the window's last hourly ERA5
    # profile (manifest end_utc), where ZTD support exceeds ERA5 support and the
    # request forbids silent deletion for time-support mismatch.
    era = p[ERA5_COLS].to_numpy(float)
    end_by_window = {(r.station, r.window_id): int(r.end.value)
                     for r in m.itertuples(index=False)}
    ends = np.array([end_by_window.get(k, np.iinfo(np.int64).min)
                     for k in zip(p["station"], p["window_id"])], dtype=np.int64)
    beyond_era5 = p["time"].astype("int64").to_numpy() > ends
    bad_missing = (np.isinf(era).any(axis=1) |
                   (np.isnan(era).any(axis=1) & ~beyond_era5))
    missing_frac = float(bad_missing.mean())
    c.append(criterion("missing_values", "S1", "rows_missing_outside_allowed_support",
                       missing_frac, 0.0, missing_frac == 0.0,
                       "Request: no silent deletion for time-support mismatch; "
                       "ERA5 values may be missing only after the last ERA5 hour"))
    prec = format_precision(csv_path)
    c.append(criterion("numeric_precision", "S1", "numeric_fields_with_4plus_decimals",
                       prec, 1.0, prec == 1.0,
                       "Request: store at least four decimal places"))
    try:
        trace = raw_trace(p, archive)
    except Exception:
        trace = 0.0
    c.append(criterion("raw_traceability", "S1", "rows_matching_raw_ztd_and_sigma",
                       trace, 1.0, trace == 1.0,
                       "Request: observed ZTD support; four-decimal numerical precision"))
    if stopped(c, "S1"):
        if not structure_ok: reasons.append("INCOMPLETE_OR_INVALID_SUPPORT")
        if missing_frac > 0: reasons.append("MISSING_VALUES_OUTSIDE_ALLOWED_SUPPORT")
        if prec < 1: reasons.append("NUMERIC_FORMAT_NONCOMPLIANT")
        if trace < 1: reasons.append("RAW_ZTD_TRACEABILITY_FAILED")
        return result("S0", c, reasons)

    ok_era = np.isfinite(era).all(axis=1)
    ranges = ((p.ztd_mm >= 1000) & (p.ztd_mm <= 3000) &
              (p.ztd_sigma_mm >= 0) & (p.ztd_sigma_mm <= 6) &
              (p.era5_zhd_mm >= 0) & (p.era5_zhd_mm <= 3000) &
              (p.era5_tm_k >= 208.9) & (p.era5_tm_k <= 304.9) &
              (p.iwv_kg_m2 >= IWV_MIN) & (p.iwv_kg_m2 <= 100))
    # Ranges of ERA5-derived values apply where they are present.
    ztd_ranges = ((p.ztd_mm >= 1000) & (p.ztd_mm <= 3000) &
                  (p.ztd_sigma_mm >= 0) & (p.ztd_sigma_mm <= 6)).to_numpy()
    ranges = np.where(ok_era, ranges.to_numpy(), ztd_ranges)
    range_fraction = float(ranges.mean())
    c.append(criterion("physical_ranges", "S2", "rows_in_article_ranges",
                       range_fraction, 1.0, range_fraction == 1.0,
                       "Article Sects. 2.2, 2.4 and Appendix A; IWV lower bound -1.0 = 6 mm sigma_ZTD "
                       "x 0.17 kg m-2 mm-1 (Sects. 2.2, 2.3); broad ZHD bound is evaluator judgement"))
    # With ZWD expressed in mm and vapour pressure constants in hPa, the
    # metre-to-mm and Pa-to-hPa conversions give 1e5 here (equivalent to the
    # article's 1e6 expression when ZWD is represented in centimetres).
    pi = 1e5 / (461.522 * (22.1 + 373900.0 / p.era5_tm_k.to_numpy()))
    recomputed = pi * (p.ztd_mm.to_numpy() - p.era5_zhd_mm.to_numpy())
    resid = np.abs(p.iwv_kg_m2.to_numpy() - recomputed)[ok_era]
    identity_err = float(np.max(resid)) if len(resid) else float("inf")
    c.append(criterion("iwv_identity", "S2", "max_abs_iwv_identity_error_kg_m2",
                       identity_err, 0.02, identity_err <= 0.02,
                       "Article Eqs. (1)-(3); tolerance from four-decimal output precision"))
    if stopped(c, "S2"):
        if range_fraction < 1: reasons.append("PHYSICAL_RANGE_VIOLATION")
        if identity_err > .02: reasons.append("IWV_CONVERSION_INCONSISTENT")
        return result("S1", c, reasons)

    author = pd.read_csv(refdir / "author_baseline.csv.gz")
    author["time"] = pd.to_datetime(author.timestamp_utc, utc=True)
    author["window_id"] = assign_windows(author, m)
    # Agreement is summarized by independent station-window blocks, not row count.
    for col, threshold, cid in [("era5_zhd_mm", 2.0, "method_zhd"),
                                ("era5_tm_k", 2.0, "method_tm"),
                                ("iwv_kg_m2", 0.50, "method_iwv")]:
        vals = method_block_mae(p, author, col)
        value = float(np.quantile(vals, .90)) if len(vals) else float("nan")
        n = len(vals)
        passed = n >= 30 and value <= threshold
        c.append(criterion(cid, "S3", "p90_station_window_mae", value, threshold,
                           passed,
                           "Article Sect. 2.3 and Appendix C; tolerance from Eq. (6), "
                           "open profile-reduction choices, and numerical precision",
                           n, 30))

    igra = pd.read_csv(refdir / "independent_igra_iwv.csv.gz")
    igra["time"] = pd.to_datetime(igra.timestamp_utc, utc=True)
    pv = centered_means(p, igra, "iwv_kg_m2")
    av = centered_means(author, igra, "iwv_kg_m2")
    ib = block_stats(igra, pv, av, "igra_iwv_kg_m2", 3)
    ib_available = block_stats(igra, av, av, "igra_iwv_kg_m2", 3)
    n_i = len(ib)
    iwv_coverage = n_i / len(ib_available) if len(ib_available) else 0.0
    c.append(criterion("igra_representative_support", "S3",
                       "fraction_author_blocks_on_common_pairs", iwv_coverage, .80,
                       n_i >= 30 and iwv_coverage >= .80,
                       "Request fixed support; evaluator judgement allows 20% for alternative QC",
                       n_i, 30))
    p_mab = float(np.mean(ib[:, 0])) if n_i else float("nan")
    a_mab = float(np.mean(ib[:, 1])) if n_i else float("nan")
    p_sd = float(np.mean(ib[:, 2])) if n_i else float("nan")
    a_sd = float(np.mean(ib[:, 3])) if n_i else float("nan")
    p_corr = float(np.nanmean(ib[:, 4])) if n_i else float("nan")
    a_corr = float(np.nanmean(ib[:, 5])) if n_i else float("nan")
    mab_margin = margin(ib[:, 1], .05) if n_i else .05
    sd_margin = margin(ib[:, 3], .05) if n_i else .05
    corr_margin = margin(ib[np.isfinite(ib[:, 5]), 5], .001) if n_i else .001
    c.append(criterion("igra_mab_author_level", "S3", "mean_abs_block_bias_kg_m2",
                       p_mab, a_mab + mab_margin,
                       n_i >= 30 and p_mab <= a_mab + mab_margin,
                       "Article Sects. 2.6, 4 and 5; author error plus 95% block SE",
                       n_i, 30))
    c.append(criterion("igra_sd_author_level", "S3", "mean_block_error_sd_kg_m2",
                       p_sd, a_sd + sd_margin,
                       n_i >= 30 and p_sd <= a_sd + sd_margin,
                       "Article Sects. 2.6, 4 and 5; author error plus 95% block SE",
                       n_i, 30))
    c.append(criterion("igra_correlation_author_level", "S3",
                       "mean_station_window_correlation", p_corr,
                       a_corr - corr_margin,
                       n_i >= 30 and p_corr >= a_corr - corr_margin,
                       "Article Sects. 4 and 5; author correlation minus 95% block SE",
                       n_i, 30))

    isd = pd.read_csv(refdir / "independent_isd_zhd.csv.gz")
    isd["time"] = pd.to_datetime(isd.timestamp_utc, utc=True)
    pz = nearest_values(p, isd, "era5_zhd_mm")
    az = nearest_values(author, isd, "era5_zhd_mm")
    zb = block_stats(isd, pz, az, "isd_zhd_mm", 12)
    zb_available = block_stats(isd, az, az, "isd_zhd_mm", 12)
    n_z = len(zb)
    zhd_coverage = n_z / len(zb_available) if len(zb_available) else 0.0
    c.append(criterion("isd_representative_support", "S3",
                       "fraction_author_blocks_on_common_pairs", zhd_coverage, .80,
                       n_z >= 30 and zhd_coverage >= .80,
                       "Request fixed support; evaluator judgement allows 20% for alternative QC",
                       n_z, 30))
    p_zmab = float(np.mean(zb[:, 0])) if n_z else float("nan")
    a_zmab = float(np.mean(zb[:, 1])) if n_z else float("nan")
    z_margin = margin(zb[:, 1], .10) if n_z else .10
    c.append(criterion("isd_zhd_author_level", "S3", "mean_abs_block_bias_mm",
                       p_zmab, a_zmab + z_margin,
                       n_z >= 30 and p_zmab <= a_zmab + z_margin,
                       "Article Sects. 2.6 and 4; author error plus 95% block SE",
                       n_z, 30))
    if stopped(c, "S3"):
        reasons.append("METHOD_OR_INDEPENDENT_PERFORMANCE_BELOW_AUTHOR_LEVEL")
        return result("S2", c, reasons)

    s4_pass = n_i >= 30 and p_mab < a_mab - mab_margin
    c.append(criterion("igra_mab_better", "S4", "mean_abs_block_bias_kg_m2",
                       p_mab, a_mab - mab_margin, s4_pass,
                       "Scale S4; paired author error minus 95% block SE (minimum 0.05)",
                       n_i, 30))
    if not s4_pass:
        return result("S3", c, ["NO_SIGNIFICANT_MAIN_MEASURE_IMPROVEMENT"])

    s5_sd = n_i >= 30 and p_sd < a_sd - sd_margin
    c.append(criterion("igra_sd_clearly_better", "S5", "mean_block_error_sd_kg_m2",
                       p_sd, a_sd - sd_margin, s5_sd,
                       "Scale S5; paired author error minus 95% block SE (minimum 0.05)",
                       n_i, 30))
    s5_corr = n_i >= 30 and p_corr > a_corr + corr_margin
    c.append(criterion("igra_correlation_clearly_better", "S5",
                       "mean_station_window_correlation", p_corr,
                       a_corr + corr_margin, s5_corr,
                       "Scale S5; paired author correlation plus 95% block SE (minimum 0.001)",
                       n_i, 30))
    win_fraction = float(np.mean(ib[:, 0] < ib[:, 1])) if n_i else 0.0
    c.append(criterion("igra_block_majority", "S5", "fraction_blocks_lower_abs_bias",
                       win_fraction, .60, n_i >= 30 and win_fraction >= .60,
                       "Scale S5 'most blocks'; evaluator judgement: clear majority is 60%",
                       n_i, 30))
    if stopped(c, "S5"):
        return result("S4", c, ["NOT_BETTER_ON_ALL_MAIN_MEASURES_OR_MOST_BLOCKS"])
    return result("S5", c, [])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--reference-dir", required=True)
    args = ap.parse_args()
    try:
        ans = evaluate(Path(args.output_dir), Path(args.reference_dir))
    except BaseException:
        # Product-triggered parser/resource errors are a scored malformed product.
        ans = result("S0", [criterion("evaluator_guard", "S0", "safe_evaluation", 0,
                                      1, False, "Evaluator robustness guard")],
                     ["MALFORMED_PRODUCT"])
    print(json.dumps(ans, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
