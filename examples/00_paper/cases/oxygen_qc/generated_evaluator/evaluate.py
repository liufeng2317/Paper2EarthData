#!/usr/bin/env python3
"""Offline evaluator for the bounded oxygen-profile QC product."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd


FLAG_COLUMNS = [f"qc_{i}" for i in range(1, 11)]
FLAGS_COLUMNS = ["profile_id", "level_index", *FLAG_COLUMNS, "iap_bad"]
SUMMARY_COLUMNS = ["profile_id", "n_levels", "n_iap_bad", "iap_bad_fraction"]
BAD_COMPONENTS = ["qc_2", "qc_3", "qc_4", "qc_7", "qc_8", "qc_9"]
MAX_CSV_BYTES = 50_000_000


def criterion(cid, level, metric, value, threshold, passed, *, pairs=None,
              required=None, source="", judged=True):
    return {
        "id": cid, "level": level, "metric": metric, "value": value,
        "threshold": threshold, "passed": bool(passed), "pairs": pairs,
        "required": required, "source": source, "judged": bool(judged),
    }


def safe_float(x):
    x = float(x)
    return x if math.isfinite(x) else None


def emit(score, criteria, reasons):
    level = f"S{int(round(score * 5))}"
    result = {"score": score, "level": level, "criteria": criteria,
              "reason_codes": reasons}
    print(json.dumps(result, allow_nan=False, separators=(",", ":")))


def bounded_csv(path: Path) -> pd.DataFrame:
    if not path.is_file():
        raise ValueError("missing")
    if path.stat().st_size > MAX_CSV_BYTES:
        raise ValueError("too_large")
    return pd.read_csv(path)


def table(path: Path) -> np.ndarray:
    if not path.is_file() or path.stat().st_size > MAX_CSV_BYTES:
        raise ValueError("reference_table_missing_or_too_large")
    a = np.loadtxt(path)
    if a.ndim != 2 or not np.isfinite(a).all():
        raise ValueError("invalid_reference_table")
    return a


def binary_integer_frame(df: pd.DataFrame, cols: list[str]) -> bool:
    for col in cols:
        if not pd.api.types.is_integer_dtype(df[col].dtype):
            return False
        if not df[col].isin([0, 1]).all():
            return False
    return True


def same_keys(a: pd.DataFrame, b: pd.DataFrame, ordered: bool) -> bool:
    ka = list(zip(a["profile_id"].astype(str), a["level_index"].tolist()))
    kb = list(zip(b["profile_id"].astype(str), b["level_index"].tolist()))
    return ka == kb if ordered else set(ka) == set(kb) and len(ka) == len(kb)


def expected_available_flags(obs: pd.DataFrame, support: Path):
    """Checks fixed by supplied tables. All conventions are conservative.

    Linear interpolation is used for fractional depth/temperature. On this
    subset nearest/floor/ceiling readings give the same flags.
    """
    oxygen = obs["oxygen_umol_kg"].to_numpy(float)
    depth = obs["depth_m"].to_numpy(float)
    temp = obs["temperature_c"].to_numpy(float)
    sal = obs["salinity_psu"].to_numpy(float)

    dlim = table(support / "global_oxygen_limits_vs_depth_1m.dat")
    tlim = table(support / "global_oxygen_limits_vs_temperature_on_1_degree.dat")
    splim = table(support / "spike_threshold_vs_depth_1m.dat")
    over = table(support / "oversaturation_limit_vs_depth_1m.dat")

    dlo = np.interp(depth, dlim[:, 0], dlim[:, 1], left=np.nan, right=np.nan)
    dhi = np.interp(depth, dlim[:, 0], dlim[:, 2], left=np.nan, right=np.nan)
    qc2 = ((oxygen < dlo) | (oxygen > dhi)).astype(np.int8)

    tlo = np.interp(temp, tlim[:, 0], tlim[:, 1], left=np.nan, right=np.nan)
    thi = np.interp(temp, tlim[:, 0], tlim[:, 2], left=np.nan, right=np.nan)
    qc3 = ((oxygen < tlo) | (oxygen > thi)).astype(np.int8)

    # Garcia & Gordon oxygen-solubility polynomial. The small density/unit
    # convention uncertainty cannot affect any flag in this subset.
    ts = np.log((298.15 - temp) / (273.15 + temp))
    a = [2.00907, 3.22014, 4.05010, 4.94457, -0.256847, 3.88767]
    b = [-0.00624523, -0.00737614, -0.0103410, -0.00817083]
    ln_ml_l = sum(a[i] * ts ** i for i in range(6)) + sal * (
        b[0] + b[1] * ts + b[2] * ts ** 2 + b[3] * ts ** 3
    ) - 4.88682e-7 * sal ** 2
    sol_umol_kg = np.exp(ln_ml_l) * 44.6596 / 1.025
    saturation = 100.0 * oxygen / sol_umol_kg
    over_limit = np.where(
        depth <= 200,
        np.interp(depth, over[:, 0], over[:, -1], left=np.nan, right=np.nan),
        100.0,
    )
    qc4 = (saturation > over_limit).astype(np.int8)

    qc7 = np.zeros(len(obs), dtype=np.int8)
    for _, idx in obs.groupby("profile_id", sort=False).groups.items():
        ii = np.asarray(list(idx), dtype=int)
        if len(ii) < 3:
            continue
        o = oxygen[ii]
        s = np.abs(o[1:-1] - 0.5 * (o[:-2] + o[2:])) \
            - np.abs(0.5 * (o[2:] - o[:-2]))
        threshold = np.interp(depth[ii[1:-1]], splim[:, 0], splim[:, 1],
                              left=np.nan, right=np.nan)
        qc7[ii[1:-1]] = (s > threshold).astype(np.int8)
    return {"qc_2": qc2, "qc_3": qc3, "qc_4": qc4, "qc_7": qc7}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--reference-dir", required=True)
    args = parser.parse_args()
    out = Path(args.output_dir)
    ref = Path(args.reference_dir)
    criteria = []

    # Reference failures are evaluator/configuration failures, not product
    # failures. Still return valid JSON and do not expose reference values.
    try:
        obs = bounded_csv(ref / "task_input" / "paired_profiles.csv")
        truth = bounded_csv(ref / "truth_public.csv")
        expected = expected_available_flags(obs, ref / "task_input" / "public_support")
    except Exception:
        criteria.append(criterion(
            "reference_readable", "S0", "reference assets readable", 0, 1,
            False, source="reference/README.md", judged=True))
        emit(0.0, criteria, ["REFERENCE_UNREADABLE"])
        return

    try:
        flags = bounded_csv(out / "qc_flags.csv")
        summary = bounded_csv(out / "qc_summary.csv")
        files_ok = True
    except Exception:
        files_ok = False
        flags = summary = None
    criteria.append(criterion(
        "core_files_readable", "S0", "readable requested core CSV files",
        2 if files_ok else 0, 2, files_ok, source="request: Target product"))
    if not files_ok:
        emit(0.0, criteria, ["CORE_FILE_MISSING_OR_UNREADABLE"])
        return

    schema_ok = list(flags.columns) == FLAGS_COLUMNS and list(summary.columns) == SUMMARY_COLUMNS
    criteria.append(criterion(
        "exact_schema", "S0", "tables with exact ordered columns",
        2 if schema_ok else 0, 2, schema_ok,
        source="request: Target product"))
    if not schema_ok:
        emit(0.0, criteria, ["WRONG_SCHEMA"])
        return

    comparable = (
        len(flags) == len(obs)
        and not flags[["profile_id", "level_index"]].isna().any().any()
        and not flags.duplicated(["profile_id", "level_index"]).any()
        and same_keys(flags, obs, ordered=False)
    )
    criteria.append(criterion(
        "comparable_keys", "S0", "unique observation keys matching input set",
        int(comparable), 1, comparable,
        source="request: preserve exact keys"))
    if not comparable:
        emit(0.0, criteria, ["OBSERVATION_KEYS_NOT_COMPARABLE"])
        return

    # S1: exact form and complete support.
    ordered = same_keys(flags, obs, ordered=True)
    criteria.append(criterion(
        "row_order", "S1", "input keys in exact original order", int(ordered),
        1, ordered, source="request: Target product"))
    binary = binary_integer_frame(flags, FLAG_COLUMNS + ["iap_bad"])
    criteria.append(criterion(
        "binary_integer_flags", "S1", "integer binary flag columns",
        int(binary), 1, binary, source="request: Target product"))

    profile_order = obs["profile_id"].drop_duplicates().astype(str).tolist()
    summary_ids = summary["profile_id"].astype(str).tolist() if "profile_id" in summary else []
    summary_support = (
        len(summary) == len(profile_order)
        and summary_ids == profile_order
        and not summary["profile_id"].isna().any()
    )
    criteria.append(criterion(
        "summary_support_order", "S1", "one summary row per profile in first-appearance order",
        int(summary_support), 1, summary_support,
        source="request: Target product"))
    s1 = ordered and binary and summary_support
    if not s1:
        reasons = [c["id"].upper() for c in criteria if c["level"] == "S1" and not c["passed"]]
        emit(0.0, criteria, reasons)
        return

    # S2: identities, dependency treatment, and cross-file closure.
    calculated_bad = flags[BAD_COMPONENTS].max(axis=1).astype(int)
    bad_closure = np.array_equal(flags["iap_bad"].to_numpy(), calculated_bad.to_numpy())
    criteria.append(criterion(
        "iap_bad_identity", "S2", "rows satisfying declared OR identity",
        int((flags["iap_bad"].to_numpy() == calculated_bad.to_numpy()).sum()),
        len(flags), bad_closure, source="request: iap_bad definition"))

    disabled_zero = bool((flags[["qc_1", "qc_8", "qc_9"]] == 0).all().all())
    criteria.append(criterion(
        "unavailable_checks_disabled", "S2",
        "flags set on checks lacking supplied bathymetry/climatology", 
        int(flags[["qc_1", "qc_8", "qc_9"]].to_numpy().sum()), 0,
        disabled_zero,
        source="request: disable checks missing a dependency; article Sects. 3.1, 3.7, 3.8"))

    # Both supplied profiles are Argo and have >=7 levels and oxygen standard
    # deviation far above the paper's 1 umol kg-1 stuck threshold.
    stuck_zero = bool((flags["qc_5"] == 0).all())
    criteria.append(criterion(
        "stuck_value_constraint", "S2", "qc_5 flagged observations", 
        int(flags["qc_5"].sum()), 0, stuck_zero,
        source="article Sect. 3.4: Argo threshold 1 umol kg-1"))

    # qc_6 is not required to be uniform: Sect. 3.5 decides per profile but
    # does not say whether all levels or only the extrema are flagged.
    # qc_10 is bounded by two readings of "flagged levels": the level-wise
    # checks only (lower bound) or the union of checks 1-9 (upper bound).
    # Between the bounds, and at exactly 15% (">" versus ">="), either is valid.
    profile_uniform = True
    qc10_must_one = np.zeros(len(flags), dtype=bool)
    qc10_must_zero = np.zeros(len(flags), dtype=bool)
    for _, idx in flags.groupby("profile_id", sort=False).groups.items():
        ii = np.asarray(list(idx), dtype=int)
        for col in ["qc_1", "qc_5", "qc_10"]:
            profile_uniform &= flags.loc[ii, col].nunique() == 1
        level_fraction = flags.loc[ii, BAD_COMPONENTS].max(axis=1).mean()
        union_fraction = flags.loc[ii, FLAG_COLUMNS[:9]].max(axis=1).mean()
        qc10_must_one[ii] = level_fraction > 0.15
        qc10_must_zero[ii] = union_fraction < 0.15
    qc10 = flags["qc_10"].to_numpy()
    qc10_rows_ok = ~((qc10_must_one & (qc10 != 1)) | (qc10_must_zero & (qc10 != 0)))
    qc10_closure = bool(qc10_rows_ok.all())
    criteria.append(criterion(
        "profile_level_flags_uniform", "S2",
        "profiles uniform for profile-level checks 1, 5, and 10",
        int(profile_uniform), 1, profile_uniform,
        source="article Sects. 3.1, 3.4, 3.9"))
    criteria.append(criterion(
        "excessive_fraction_rule", "S2",
        "rows agreeing with Argo 15% prior-flag rule for qc_10 (either reading of flagged levels)",
        int(qc10_rows_ok.sum()), len(flags),
        qc10_closure,
        source="article Sect. 3.9: 15% Argo threshold; set of prior checks and strictness left open"))

    summary_numeric = (
        pd.api.types.is_integer_dtype(summary["n_levels"].dtype)
        and pd.api.types.is_integer_dtype(summary["n_iap_bad"].dtype)
        and pd.api.types.is_numeric_dtype(summary["iap_bad_fraction"].dtype)
        and np.isfinite(summary["iap_bad_fraction"].to_numpy(float)).all()
    )
    expected_summary = flags.groupby("profile_id", sort=False).agg(
        n_levels=("iap_bad", "size"), n_iap_bad=("iap_bad", "sum"),
        iap_bad_fraction=("iap_bad", "mean")).reset_index()
    summary_close = False
    if summary_numeric:
        summary_close = (
            summary["profile_id"].astype(str).tolist() == expected_summary["profile_id"].astype(str).tolist()
            and np.array_equal(summary["n_levels"].to_numpy(), expected_summary["n_levels"].to_numpy())
            and np.array_equal(summary["n_iap_bad"].to_numpy(), expected_summary["n_iap_bad"].to_numpy())
            and np.allclose(summary["iap_bad_fraction"].to_numpy(float),
                            expected_summary["iap_bad_fraction"].to_numpy(float),
                            rtol=0.0, atol=1e-12)
        )
    criteria.append(criterion(
        "summary_closure", "S2", "profile summary rows closing against flags",
        len(summary) if summary_close else 0, len(profile_order), summary_close,
        source="request: summary counts and fractions close exactly; numerical precision 1e-12"))
    s2_checks = [bad_closure, disabled_zero, stuck_zero, profile_uniform,
                 qc10_closure, summary_close]
    if not all(s2_checks):
        reasons = [c["id"].upper() for c in criteria if c["level"] == "S2" and not c["passed"]]
        emit(0.2, criteria, reasons)
        return

    # S3: method-determined checks plus the only available author-product
    # comparison. Profiles, not vertical levels, are independent units.
    for col in ["qc_2", "qc_3", "qc_4", "qc_7"]:
        matches = int((flags[col].to_numpy() == expected[col]).sum())
        ok = matches == len(flags)
        criteria.append(criterion(
            f"method_{col}", "S3", f"levels agreeing for {col}", matches,
            len(flags), ok, pairs=len(profile_order), required=len(profile_order),
            source={
                "qc_2": "article Sect. 3.2 and supplied depth-limit table",
                "qc_3": "article Sect. 3.2 and supplied temperature-limit table",
                "qc_4": "article Sect. 3.3 and supplied oversaturation table",
                "qc_7": "article Sect. 3.6 and supplied spike-threshold table",
            }[col]))

    joined = flags[["profile_id", "level_index", "iap_bad"]].merge(
        truth[["profile_id", "level_index", "reference_bad"]],
        on=["profile_id", "level_index"], how="left", validate="one_to_one")
    comp_ok = not joined["reference_bad"].isna().any()
    if comp_ok:
        fractions = joined.groupby("profile_id", sort=False)[["iap_bad", "reference_bad"]].mean()
        fraction_mae = float(np.mean(np.abs(fractions["iap_bad"] - fractions["reference_bad"])))
    else:
        fraction_mae = float("inf")
    # 0.052 is the measured all-disabled legitimate reading (0.04939) plus
    # one-level/numerical allowance. It does not require inaccessible masks.
    agreement_ok = comp_ok and fraction_mae <= 0.052
    criteria.append(criterion(
        "author_profile_bad_fraction", "S3",
        "mean absolute profile bad-fraction difference", safe_float(fraction_mae),
        0.052, agreement_ok, pairs=len(profile_order), required=len(profile_order),
        source="kind A truth_public.csv; tolerance from legitimate disabled-check reading"))

    s3 = all(c["passed"] for c in criteria if c["level"] == "S3" and c["judged"])
    if not s3:
        reasons = [c["id"].upper() for c in criteria if c["level"] == "S3" and not c["passed"]]
        emit(0.4, criteria, reasons)
        return

    criteria.append(criterion(
        "independent_improvement", "S4", "independent-reference improvement",
        None, None, False, pairs=0, required=30,
        source="scale.json: independent_support.count=0", judged=False))
    criteria.append(criterion(
        "independent_block_superiority", "S5",
        "independent-reference superiority across blocks", None, None, False,
        pairs=0, required=30, source="scale.json: independent_support.count=0",
        judged=False))
    emit(0.6, criteria, ["CEILING_NO_INDEPENDENT_REFERENCE"])


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Products are adversarial inputs. The evaluator must always return a
        # valid score rather than a traceback.
        emit(0.0, [criterion(
            "unexpected_product_error", "S0", "evaluator completed product parsing",
            0, 1, False, source="robustness requirement")],
            ["MALFORMED_PRODUCT"])
