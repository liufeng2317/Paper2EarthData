#!/usr/bin/env python3
"""Grade the bounded GC-Net hourly reconstruction.

Only the paths supplied on the command line are read.  All errors in a
submitted product are converted to an S0 result rather than raised.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd


PRODUCT = "gcnet_multistation_hourly.csv"
COLUMNS = ["station_id", "timestamp", "TA2", "P", "RH1", "VW2", "DW2"]
VARS = ["TA2", "P", "RH1", "VW2", "DW2"]
INDEP = dict(TA2="t_u", P="p_u", RH1="rh_u", VW2="wspd_u", DW2="wdir_u")
WINDOWS = [
    ("EGRIP", "2014-05-17T20:00:00Z", "2019-05-21T18:00:00Z", "EGRIP"),
    ("SWISS_CAMP", "2021-05-27T00:00:00Z", "2021-08-05T14:00:00Z", "SWISS_CAMP"),
    ("DYE2", "2016-04-28T03:00:00Z", "2016-10-15T13:00:00Z", "DYE2_2016"),
    ("DYE2", "2022-06-16T00:00:00Z", "2022-10-07T05:00:00Z", "DYE2_2022"),
    ("GITS", "2018-05-25T18:00:00Z", "2018-10-07T11:00:00Z", "GITS"),
]
# Instrument precision/accuracy anchors from article Table 2.  RH is stated
# accuracy; the other values are stated sensor precision/accuracy.
METHOD_TOL = dict(TA2=0.1, P=0.1, RH1=10.0, VW2=0.1, DW2=5.0)
RANGES = dict(TA2=(-90.0, 30.0), P=(500.0, 1100.0), RH1=(0.0, 120.0),
              VW2=(0.0, 80.0), DW2=(0.0, 360.0))
# Request: a corrupted transmission packet carries marker values in this closed
# interval in at least two fields; only the two NEAD transmission windows have them.
MARKER = (23.15, 23.65)
TRANSMISSION_WINDOWS = ("SWISS_CAMP", "DYE2_2022")
# Retained-value screen: a station-month whose MAE against kind B exceeds this
# multiple of the authors' worst station-month MAE is counted as a failed month.
RETAINED_VARS = ["TA2", "P", "RH1", "VW2"]
RETAINED_FACTOR = 2.0
RETAINED_MAX_FRACTION = 0.10
COVERAGE_MONTH_FRACTION = 0.80


def criterion(cid, level, metric, value, threshold, passed, pairs, required,
              source, judged=True):
    def clean(x):
        if isinstance(x, (np.integer,)): return int(x)
        if isinstance(x, (np.floating,)): x = float(x)
        if isinstance(x, float) and not math.isfinite(x): return None
        return x
    return {"id": cid, "level": level, "metric": metric,
            "value": clean(value), "threshold": clean(threshold),
            "passed": bool(passed), "pairs": clean(pairs),
            "required": clean(required), "source": source,
            "judged": bool(judged)}


def result(level, criteria, reasons):
    n = int(level[1])
    return {"score": round(n * 0.2, 1), "level": level,
            "criteria": criteria, "reason_codes": reasons}


def expected_support():
    frames = []
    for station, start, end, label in WINDOWS:
        t = pd.date_range(start, end, freq="h", tz="UTC")
        frames.append(pd.DataFrame({"station_id": station, "_time": t,
                                    "_window": label}))
    return pd.concat(frames, ignore_index=True)


def circ_error(a, b):
    return ((a - b + 180.0) % 360.0) - 180.0


def block_key(df):
    return df["station_id"].astype(str) + "|" + df["_time"].dt.strftime("%Y-%m")


def rmse(error):
    a = np.asarray(error, dtype=float)
    return float(np.sqrt(np.mean(a * a)))


def fail_s0(code, metric="readable requested CSV", value=0):
    c = criterion("S0_USABLE", "S0", metric, value, 1, False, None, None,
                  "request: core artifact and fixed table structure")
    return result("S0", [c], [code])


def load_product(path):
    # A generous cap prevents pathological submissions from exhausting the
    # evaluator while remaining over 30 times larger than the reference CSV.
    if not path.is_file():
        raise FileNotFoundError
    if path.stat().st_size > 100_000_000:
        raise ValueError("oversize")
    df = pd.read_csv(path, keep_default_na=True, na_values=["NAN", "NaN", "nan"])
    if list(df.columns) != COLUMNS:
        raise KeyError("columns")
    if len(df) == 0:
        raise ValueError("empty")
    for v in VARS:
        raw_nonmissing = df[v].notna()
        converted = pd.to_numeric(df[v], errors="coerce")
        if (raw_nonmissing & converted.isna()).any():
            raise TypeError("nonnumeric")
        df[v] = converted.astype(float)
    if np.isinf(df[VARS].to_numpy()).any():
        raise ValueError("nonfinite")
    df["_time"] = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
    if df["_time"].isna().any():
        raise ValueError("timestamp")
    return df


def load_reference(refdir):
    a = pd.read_csv(refdir / "gcnet_hourly.csv")
    b = pd.read_csv(refdir / "independent_hourly.csv")
    if list(a.columns) != COLUMNS or list(b.columns) != ["station_id", "timestamp", "t_u", "p_u", "rh_u", "wspd_u", "wdir_u"]:
        raise ValueError("reference columns")
    for d in (a, b):
        d["_time"] = pd.to_datetime(d["timestamp"], utc=True, errors="raise")
    return a, b


def independent_blocks(product, author, independent, var):
    """Return paired monthly RMSE losses, guarding against selective masking."""
    y = INDEP[var]
    keys = ["station_id", "_time"]
    p = product[keys + [var]].rename(columns={var: "prod"})
    a = author[keys + [var]].rename(columns={var: "auth"})
    b = independent[keys + [y]].rename(columns={y: "obs"})
    d = a.merge(b, on=keys, how="inner").merge(p, on=keys, how="left")
    d["block"] = block_key(d)
    rows = []
    for name, q in d.groupby("block", sort=True):
        base = q["auth"].notna() & q["obs"].notna()
        nb = int(base.sum())
        if nb < 24:
            continue
        use = base & q["prod"].notna()
        n = int(use.sum())
        coverage = n / nb
        if n < 24 or coverage < 0.80:
            continue
        ep = q.loc[use, "prod"].to_numpy() - q.loc[use, "obs"].to_numpy()
        ea = q.loc[use, "auth"].to_numpy() - q.loc[use, "obs"].to_numpy()
        if var == "DW2":
            ep = circ_error(q.loc[use, "prod"].to_numpy(), q.loc[use, "obs"].to_numpy())
            ea = circ_error(q.loc[use, "auth"].to_numpy(), q.loc[use, "obs"].to_numpy())
        rows.append((name, rmse(ep), rmse(ea), coverage, n))
    return pd.DataFrame(rows, columns=["block", "product", "author", "coverage", "hours"])


def monthly_mae(values, independent, var):
    """Station-month MAE of a series against kind B (blocks of >=24 pairs)."""
    d = pd.DataFrame({"station_id": independent["station_id"].to_numpy(),
                      "_time": independent["_time"].to_numpy(),
                      "err": np.abs(values - independent[INDEP[var]].to_numpy(dtype=float))})
    d = d.dropna(subset=["err"])
    d["block"] = block_key(d)
    g = d.groupby("block")["err"]
    return g.mean()[g.size() >= 24]


def retained_blocks(product, author, independent, var):
    """Count product station-months worse than twice the authors' worst month.

    Unlike the S3 comparisons with kind A, every value the product keeps is
    screened, including hours where the authors' QC rejected the value.
    """
    keys = ["station_id", "_time"]
    base = independent[keys + [INDEP[var]]]
    a = base.merge(author[keys + [var]], on=keys, how="left")[var].to_numpy(dtype=float)
    p = base.merge(product[keys + [var]], on=keys, how="left")[var].to_numpy(dtype=float)
    bound = RETAINED_FACTOR * float(monthly_mae(a, base, var).max())
    mp = monthly_mae(p, base, var)
    return int((mp > bound).sum()), int(len(mp)), bound


def evaluate(args):
    outdir = Path(args.output_dir)
    refdir = Path(args.reference_dir)
    try:
        product = load_product(outdir / PRODUCT)
    except FileNotFoundError:
        return fail_s0("MISSING_CORE_CSV")
    except KeyError:
        return fail_s0("WRONG_COLUMNS")
    except pd.errors.ParserError:
        return fail_s0("UNREADABLE_CSV")
    except UnicodeError:
        return fail_s0("UNREADABLE_CSV")
    except TypeError:
        return fail_s0("NONNUMERIC_VALUES")
    except ValueError as e:
        code = {"oversize": "PRODUCT_TOO_LARGE", "empty": "EMPTY_CSV",
                "nonfinite": "INFINITE_VALUES", "timestamp": "INVALID_TIMESTAMPS"}.get(str(e), "MALFORMED_CSV")
        return fail_s0(code)
    except Exception:
        return fail_s0("UNREADABLE_CSV")

    try:
        author, independent = load_reference(refdir)
    except Exception:
        return fail_s0("REFERENCE_UNAVAILABLE", "reference tables readable", 0)

    criteria = [criterion("S0_USABLE", "S0", "readable requested CSV", 1, 1,
                          True, None, None, "request: core artifact and table columns")]
    support = expected_support()

    # S1: exact row-wise support simultaneously checks row count, station IDs,
    # window order, hourly continuity, uniqueness, and UTC interpretation.
    exact_support = (len(product) == len(support) and
                     product["station_id"].astype(str).reset_index(drop=True).equals(support["station_id"]) and
                     product["_time"].reset_index(drop=True).equals(support["_time"]))
    criteria.append(criterion("S1_FIXED_SUPPORT", "S1", "fraction of exact ordered hourly keys",
                              1.0 if exact_support else 0.0, 1.0, exact_support,
                              None, None, "request: fixed hourly support, order, unique key"))
    no_dupes = not product.duplicated(["station_id", "_time"]).any()
    criteria.append(criterion("S1_UNIQUE_KEYS", "S1", "duplicate key count",
                              int(product.duplicated(["station_id", "_time"]).sum()), 0,
                              no_dupes, None, None, "request: unique (station_id, timestamp) key"))

    # The request lets quality control reject values, so a whole station-window
    # channel may legitimately be missing (for example a direction that cannot
    # be screened because its wind speed was rejected).  Only a requested
    # variable left empty everywhere is an omission at this level; how much of
    # the authors' support is retained is judged at S3 (S3_COVERAGE_*).
    present = [v for v in VARS if product[v].notna().any()] if exact_support else []
    criteria.append(criterion("S1_VARIABLE_PRESENCE", "S1",
                              "fraction of requested variables containing data",
                              len(present) / len(VARS), 1.0, len(present) == len(VARS),
                              None, None,
                              "request: all five variables delivered; QC may reject whole station-window channels"))

    s1_ok = all(c["passed"] for c in criteria if c["level"] == "S1")
    if not s1_ok:
        reasons = [c["id"] + "_FAILED" for c in criteria if c["level"] == "S1" and not c["passed"]]
        return result("S0", criteria, reasons)

    # S2: generous Greenland AWS physical bounds catch unit/calibration errors
    # without treating the authors' observed extrema as hard truth.
    for v in VARS:
        x = product[v].dropna()
        lo, hi = RANGES[v]
        if v == "DW2":
            bad = int(((x < lo) | (x >= hi)).sum())
        else:
            bad = int(((x < lo) | (x > hi)).sum())
        criteria.append(criterion("S2_RANGE_" + v, "S2", "out-of-range finite values", bad, 0,
                                  bad == 0, None, None,
                                  "request units and definitions; broad physical plausibility bounds (reviewer judgement)"))

    # Constant series are the principal internally detectable fabrication.  A
    # check is made for each combination that contains at least two values.
    q = product.copy(); q["_window"] = support["_window"].to_numpy()
    constant = 0; checked = 0
    for _, g in q.groupby("_window", sort=False):
        for v in VARS:
            x = g[v].dropna()
            if len(x) >= 2:
                checked += 1
                constant += int(x.nunique() < 2)
    criteria.append(criterion("S2_NONCONSTANT", "S2", "constant populated window-variable series",
                              constant, 0, constant == 0 and checked > 0, None, None,
                              "request: do not fabricate constants; applied exhaustively"))
    paired = product["VW2"].notna() & product["DW2"].notna()
    low_n = int((paired & (product["VW2"] < 0.5)).sum())
    low_frac = low_n / int(paired.sum()) if paired.any() else 0.0
    criteria.append(criterion("S2_LOW_WIND_DIRECTION_REPORTED", "S2",
                              "fraction paired directions retained below 0.5 m/s",
                              low_frac, 0.0, low_n == 0, None, None,
                              "article section 4.1; non-judged because request permits independently derived QC and kind A retains some", False))
    # Corrupted transmission packets (request, transmission facts): a row that
    # still holds marker values in two or more output variables kept the packet.
    tw = q["_window"].isin(TRANSMISSION_WINDOWS).to_numpy()
    in_marker = ((product[VARS] >= MARKER[0]) & (product[VARS] <= MARKER[1])).sum(axis=1).to_numpy()
    n_corrupt = int(((in_marker >= 2) & tw).sum())
    criteria.append(criterion("S2_CORRUPT_PACKETS_MASKED", "S2",
                              "transmission-window rows retaining marker values in two or more variables",
                              n_corrupt, 0, n_corrupt == 0, None, None,
                              "request: transmission facts, corrupted-packet definition [23.15, 23.65]"))
    s2_ok = all(c["passed"] for c in criteria if c["level"] == "S2" and c["judged"])
    if not s2_ok:
        reasons = [c["id"] + "_FAILED" for c in criteria if c["level"] == "S2" and c["judged"] and not c["passed"]]
        return result("S1", criteria, reasons)

    # S3 method fidelity: monthly MAE to kind A on common values plus at least
    # 90% coverage of A values in 80% of months. Different defensible masks
    # remain acceptable.
    keys = ["station_id", "_time"]
    method_blocks = {}
    for v in VARS:
        d = author[keys + [v]].rename(columns={v: "auth"}).merge(
            product[keys + [v]].rename(columns={v: "prod"}), on=keys, how="left")
        d["block"] = block_key(d)
        # Station-specific calibrations differ by window, so the median is
        # taken per window: EGRIP's months must not hide a small window.
        d["_window"] = support["_window"].to_numpy()
        maes = []; eligible = 0; covered = 0; window_maes = {}
        for (w, _), g in d.groupby(["_window", "block"], sort=True):
            base = g["auth"].notna(); nb = int(base.sum())
            if nb < 24: continue
            eligible += 1
            use = base & g["prod"].notna(); cov = int(use.sum()) / nb
            if cov >= 0.90 and int(use.sum()) >= 24:
                covered += 1
                if v == "DW2": e = circ_error(g.loc[use,"prod"].to_numpy(), g.loc[use,"auth"].to_numpy())
                else: e = g.loc[use,"prod"].to_numpy() - g.loc[use,"auth"].to_numpy()
                maes.append(float(np.mean(np.abs(e))))
                window_maes.setdefault(w, []).append(maes[-1])
        method_blocks[v] = (eligible, covered)
        covratio = covered / eligible if eligible else 0.0
        criteria.append(criterion("S3_COVERAGE_" + v, "S3",
                                  "fraction eligible author station-months with >=90% value coverage",
                                  covratio, COVERAGE_MONTH_FRACTION,
                                  eligible >= 30 and covratio >= COVERAGE_MONTH_FRACTION,
                                  eligible, 30,
                                  "kind A; inner 90% is judgement; outer 80% lies below the 0.866 measured on a rebuild that masks DW2 where VW2 is rejected (article 4.1 low-wind rule)"))
        med = max(float(np.median(x)) for x in window_maes.values()) if maes else math.inf
        criteria.append(criterion("S3_METHOD_" + v, "S3",
                                  "largest per-window median station-month MAE to author product" + (" (circular degrees)" if v == "DW2" else ""),
                                  med, METHOD_TOL[v], len(maes) >= 30 and med <= METHOD_TOL[v],
                                  len(maes), 30,
                                  "kind A and article Table 2 instrument precision/accuracy"))

    # S3 independent non-inferiority. Sampling units are station-months and all
    # comparisons use precisely the same hourly pairs for product and author.
    indep_by_var = {}
    for v in VARS:
        z = independent_blocks(product, author, independent, v)
        indep_by_var[v] = z
        if len(z):
            diff = (z["product"] - z["author"]).to_numpy()
            value = float(np.mean(diff))
            se95 = 1.96 * float(np.std(diff, ddof=1)) / math.sqrt(len(diff)) if len(diff) > 1 else math.inf
            allowance = max(METHOD_TOL[v], se95)
        else:
            value = math.inf; allowance = METHOD_TOL[v]
        criteria.append(criterion("S3_INDEPENDENT_" + v, "S3",
                                  "mean monthly RMSE excess over author" + (" (circular degrees)" if v == "DW2" else ""),
                                  value, allowance, len(z) >= 30 and value <= allowance,
                                  len(z), 30,
                                  "kind B paired to kind A; 95% sampling uncertainty and article Table 2 floor"))

    # S3 retained values: the comparisons above use only hours the authors kept,
    # so they cannot see values the product keeps where the authors' QC rejected
    # them (failed barometers, a half-speed anemometer).  Every product value
    # with an independent observation is screened here, month by month.
    for v in RETAINED_VARS:
        bad, nblocks, bound = retained_blocks(product, author, independent, v)
        frac = bad / nblocks if nblocks else math.inf
        criteria.append(criterion("S3_RETAINED_" + v, "S3",
                                  "fraction of product station-months with MAE to kind B above %g x the authors' worst station-month MAE (%.3g)" % (RETAINED_FACTOR, bound),
                                  frac, RETAINED_MAX_FRACTION,
                                  nblocks >= 30 and frac <= RETAINED_MAX_FRACTION,
                                  nblocks, 30,
                                  "kind B versus the authors' worst kind-B month; article 4.1 filtering; factor 2 and 10% are judgement checked on rebuilds", judged=False))  # human review: reported only

    s3_ok = all(c["passed"] for c in criteria if c["level"] == "S3" and c["judged"])
    if not s3_ok:
        reasons = [c["id"] + "_FAILED" for c in criteria if c["level"] == "S3" and c["judged"] and not c["passed"]]
        return result("S2", criteria, reasons)

    # S4: equal-variable aggregate improvement, reduced to one value per
    # station-month so the five variables do not masquerade as independent.
    block_improvements = {}
    for v, z in indep_by_var.items():
        for row in z.itertuples(index=False):
            denom = max(row.author, METHOD_TOL[v])
            block_improvements.setdefault(row.block, []).append((row.author - row.product) / denom)
    block_vals = np.array([np.mean(x) for x in block_improvements.values()], dtype=float)
    imp = float(np.mean(block_vals)) if len(block_vals) else -math.inf
    imp_se95 = 1.96 * float(np.std(block_vals, ddof=1)) / math.sqrt(len(block_vals)) if len(block_vals) > 1 else math.inf
    s4_threshold = max(0.05, imp_se95)
    s4_pass = len(block_vals) >= 30 and imp > s4_threshold
    criteria.append(criterion("S4_AGGREGATE_IMPROVEMENT", "S4",
                              "mean fractional monthly RMSE improvement (equal-variable within block)",
                              imp, s4_threshold, s4_pass, len(block_vals), 30,
                              "kind B versus kind A; 95% sampling uncertainty; 5% practical floor (judgement)"))
    if not s4_pass:
        return result("S3", criteria, ["NO_SIGNIFICANT_AGGREGATE_IMPROVEMENT"])

    # S5: every variable significantly better, and improvement in >60% of the
    # independent station-month blocks (a clear majority rather than 50% noise).
    s5_var_pass = True
    for v, z in indep_by_var.items():
        gain = (z["author"] - z["product"]).to_numpy()
        mean_gain = float(np.mean(gain)) if len(gain) else -math.inf
        se95 = 1.96 * float(np.std(gain, ddof=1)) / math.sqrt(len(gain)) if len(gain) > 1 else math.inf
        threshold = max(METHOD_TOL[v], se95)
        passed = len(gain) >= 30 and mean_gain > threshold
        s5_var_pass &= passed
        criteria.append(criterion("S5_EVERY_MEASURE_" + v, "S5",
                                  "mean monthly RMSE improvement" + (" (circular degrees)" if v == "DW2" else ""),
                                  mean_gain, threshold, passed, len(gain), 30,
                                  "kind B versus kind A; 95% sampling uncertainty and article Table 2 floor"))
    majority = float(np.mean(block_vals > 0)) if len(block_vals) else 0.0
    maj_pass = len(block_vals) >= 30 and majority > 0.60
    criteria.append(criterion("S5_MOST_BLOCKS", "S5",
                              "fraction station-months with positive aggregate improvement",
                              majority, 0.60, maj_pass, len(block_vals), 30,
                              "scale: most blocks; 60% clear-majority threshold is evaluator judgement"))
    if s5_var_pass and maj_pass:
        return result("S5", criteria, [])
    reasons = [c["id"] + "_FAILED" for c in criteria if c["level"] == "S5" and not c["passed"]]
    return result("S4", criteria, reasons)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output-dir", required=True)
    p.add_argument("--reference-dir", required=True)
    args = p.parse_args()
    try:
        ans = evaluate(args)
    except Exception:
        # A final guard: arbitrary malformed products must never crash grading.
        ans = fail_s0("EVALUATION_GUARD_TRIGGERED")
    print(json.dumps(ans, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
