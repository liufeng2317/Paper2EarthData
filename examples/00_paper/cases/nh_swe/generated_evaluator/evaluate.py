#!/usr/bin/env python3
"""Evaluate the requested Kuhtai daily SWE product.

The program deliberately evaluates only the data artifact.  The task harness does
not provide the submitted figure or construction record to evaluators.
"""

from __future__ import annotations

import argparse
import gzip
import io
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import t


NROWS = 7305
NPairs = 14
NSnowYears = 20  # snow years in the task input
PRODUCT_NAME = "nh_swe_kuhtai.csv.gz"


def criterion(cid: str, level: str, metric: str, value: Any, threshold: Any,
              passed: bool, pairs: int | None, required: int | None,
              source: str, judged: bool = True) -> dict[str, Any]:
    """Construct a JSON-safe criterion record."""
    if isinstance(value, (np.integer, np.floating)):
        value = value.item()
    if isinstance(threshold, (np.integer, np.floating)):
        threshold = threshold.item()
    if isinstance(value, float) and not math.isfinite(value):
        value = None
    if isinstance(threshold, float) and not math.isfinite(threshold):
        threshold = None
    return {
        "id": cid, "level": level, "metric": metric, "value": value,
        "threshold": threshold, "passed": bool(passed), "pairs": pairs,
        "required": required, "source": source, "judged": judged,
    }


def emit(score: float, level: str, criteria: list[dict[str, Any]],
         reasons: list[str]) -> None:
    print(json.dumps({"score": score, "level": level, "criteria": criteria,
                      "reason_codes": reasons}, allow_nan=False,
                     separators=(",", ":")))


def longest_positive_slice(values: np.ndarray) -> tuple[int, int] | None:
    """Return [start, stop) of the longest positive run; earliest wins ties."""
    positive = np.isfinite(values) & (values > 0.0)
    best: tuple[int, int] | None = None
    start: int | None = None
    for i, is_positive in enumerate(np.r_[positive, False]):
        if is_positive and start is None:
            start = i
        elif not is_positive and start is not None:
            if best is None or i - start > best[1] - best[0]:
                best = (start, i)
            start = None
    return best


def season_peak_and_onset(group: pd.DataFrame, column: str) -> tuple[float, pd.Timestamp]:
    """Article Sect. 3.1 peak and last day of peak in the annual snow season."""
    values = group[column].to_numpy(dtype=float)
    span = longest_positive_slice(values)
    if span is None:
        # Not expected in the reference, but keep malformed science scoreable.
        return 0.0, pd.Timestamp(group["date"].iloc[0])
    a, b = span
    seasonal = values[a:b]
    peak = float(np.max(seasonal))
    # Tiny tolerance only absorbs CSV representation noise in a flat peak.
    at_peak = np.flatnonzero(np.isclose(seasonal, peak, rtol=0.0, atol=1e-9))
    onset_i = a + int(at_peak[-1])
    return peak, pd.Timestamp(group["date"].iloc[onset_i])


def annual_losses(frame: pd.DataFrame, model_col: str) -> pd.DataFrame:
    rows: list[dict[str, float | int]] = []
    for year, group in frame.groupby("snow_year_start", sort=True):
        error = group[model_col].to_numpy(float) - group["observed_swe_mm"].to_numpy(float)
        model_peak, model_onset = season_peak_and_onset(group, model_col)
        obs_peak, obs_onset = season_peak_and_onset(group, "observed_swe_mm")
        rows.append({
            "snow_year_start": int(year),
            "daily_rmse": float(np.sqrt(np.mean(error * error))),
            "peak_abs_error": abs(model_peak - obs_peak),
            "onset_abs_error": abs((model_onset - obs_onset).days),
        })
    return pd.DataFrame(rows).set_index("snow_year_start")


def upper_margin(values: np.ndarray) -> float:
    """One-sided 95% Student-t margin across independent snow years."""
    values = np.asarray(values, dtype=float)
    if len(values) < 2:
        return math.inf
    return float(t.ppf(0.95, len(values) - 1) * np.std(values, ddof=1) / np.sqrt(len(values)))


def load_references(reference_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    inp = pd.read_csv(reference_dir / "task_input" / "input_open" /
                      "kuhtai_daily_input.csv.gz", dtype={"date": "string"})
    author = pd.read_csv(reference_dir / "private_c.csv.gz", dtype={"date": "string"})
    obs = pd.read_csv(reference_dir / "private_b.csv.gz", dtype={"date": "string"})
    for frame in (inp, author, obs):
        frame["date"] = pd.to_datetime(frame["date"], format="%Y-%m-%d", errors="raise")
    return inp, author, obs


def evaluate(output_dir: Path, reference_dir: Path) -> tuple[float, str, list[dict[str, Any]], list[str]]:
    checks: list[dict[str, Any]] = []
    reasons: list[str] = []

    # Trusted references may still be reported as an evaluator failure rather than
    # producing a traceback; no product can be meaningfully graded without them.
    try:
        inp, author, obs = load_references(reference_dir)
    except Exception:
        checks.append(criterion("reference_readable", "S0", "reference files readable",
                                0, 1, False, None, None,
                                "reference/README.md", True))
        return 0.0, "S0", checks, ["REFERENCE_UNREADABLE"]

    # The file is read through the product folder; a harness may provide it as
    # a symlink, which is still the delivered file.
    product_path = output_dir / PRODUCT_NAME
    try:
        present = product_path.is_file()
    except Exception:
        present = False
    if not present:
        checks.append(criterion("product_readable", "S1", "requested data file readable",
                                0, 1, False, None, None,
                                "request: Expected Outputs", True))
        return 0.0, "S0", checks, ["MISSING_DATA_FILE"]
    try:
        # Refuse unexpectedly large inputs and require actual gzip, both to bound
        # runtime and to enforce the requested artifact format.
        if product_path.stat().st_size > 50_000_000:
            raise ValueError("oversized")
        with product_path.open("rb") as stream:
            if stream.read(2) != b"\x1f\x8b":
                raise ValueError("not gzip")
        # Bound decompressed content too, so a small gzip bomb cannot evade the
        # compressed-size check or the evaluator's runtime limit.
        with gzip.open(product_path, "rb") as stream:
            payload = stream.read(5_000_001)
        if len(payload) > 5_000_000:
            raise ValueError("oversized decompressed CSV")
        text = payload.decode("utf-8")
        product = pd.read_csv(io.StringIO(text),
                              dtype={"date": "string", "swe_mm": "string"})
    except Exception:
        checks.append(criterion("product_readable", "S1", "UTF-8 gzip CSV readable",
                                0, 1, False, None, None,
                                "request: Daily SWE Product", True))
        return 0.0, "S0", checks, ["UNREADABLE_DATA_FILE"]

    checks.append(criterion("product_readable", "S1", "UTF-8 gzip CSV readable",
                            1, 1, True, None, None,
                            "request: Daily SWE Product", True))

    exact_columns = list(product.columns) == ["date", "swe_mm"]
    checks.append(criterion("schema", "S1", "exact ordered columns", int(exact_columns),
                            1, exact_columns, None, None,
                            "request: Daily SWE Product", True))
    if not exact_columns:
        return 0.0, "S0", checks, ["WRONG_SCHEMA"]

    rows_ok = len(product) == NROWS
    checks.append(criterion("row_count", "S1", "data rows", len(product), NROWS,
                            rows_ok, None, None, "request: Daily SWE Product", True))
    if not rows_ok:
        return 0.0, "S0", checks, ["WRONG_ROW_COUNT"]

    expected_dates = inp["date"].dt.strftime("%Y-%m-%d").tolist()
    supplied_dates = product["date"].fillna("").astype(str).tolist()
    dates_ok = supplied_dates == expected_dates
    checks.append(criterion("date_sequence", "S1", "dates matching source in order",
                            sum(a == b for a, b in zip(supplied_dates, expected_dates)),
                            NROWS, dates_ok, None, None,
                            "request: Selection and Quality Rules", True))

    numeric = pd.to_numeric(product["swe_mm"], errors="coerce").to_numpy(float)
    finite_nonnegative = bool(np.all(np.isfinite(numeric)) and np.all(numeric >= 0.0))
    checks.append(criterion("finite_nonnegative", "S1",
                            "finite non-negative SWE rows",
                            int(np.sum(np.isfinite(numeric) & (numeric >= 0.0))), NROWS,
                            finite_nonnegative, None, None,
                            "request: Selection and Quality Rules", True))
    if not (dates_ok and finite_nonnegative):
        if not dates_ok:
            reasons.append("DATE_COVERAGE_OR_ORDER")
        if not finite_nonnegative:
            reasons.append("INVALID_SWE_VALUES")
        return 0.0, "S0", checks, reasons

    # S2: exact method invariants and broad physical bounds.  Transitions never
    # cross the supplied date-block gap.
    depth = inp["snow_depth_m"].to_numpy(float)
    zero = depth == 0.0
    zero_error = float(np.max(np.abs(numeric[zero]))) if np.any(zero) else 0.0
    zero_ok = zero_error <= 1e-6
    checks.append(criterion("zero_depth_zero_swe", "S2",
                            "maximum SWE where snow depth is zero (mm)", zero_error,
                            1e-6, zero_ok, None, None,
                            "request: Selection and Quality Rules; numerical precision", True))

    # Days whose source depth carries a quality flag, and the transitions that
    # touch them, are left to the builder: the request supplies the flag but
    # leaves its use open (a builder may keep or screen those depths).
    flagged = inp["f_snd"].fillna(0).to_numpy(float) != 0.0
    flag_touch = flagged | np.r_[False, flagged[:-1]]
    snow_year = inp["snow_year_start"].to_numpy()

    # SWE may stay zero at small positive depths (a depth rise from zero below
    # tau need not create a layer), so only the upper bound is required.
    positive = (depth > 0.0) & ~flagged
    density = numeric[positive] / depth[positive]  # mm/m == kg/m3
    density_max = float(np.max(density)) if len(density) else math.inf
    density_ok = bool(len(density) and density_max <= 600.0)
    checks.append(criterion("physical_density", "S2",
                            "maximum implied bulk density on unflagged snow days (kg m-3)",
                            density_max, 600.0, density_ok, None, None,
                            "article Sect. 3.3 rho_max range (to 600); request: physical plausibility", True))

    dates = inp["date"]
    continuous = dates.diff().dt.days.eq(1).to_numpy() & ~flag_touch
    depth_change = np.diff(depth, prepend=np.nan)
    swe_change = np.diff(numeric, prepend=np.nan)
    large_gain = continuous & (depth_change > 0.024)
    gain_fail = int(np.sum(swe_change[large_gain] <= 0.0))
    gain_ok = bool(np.sum(large_gain) > 0 and gain_fail == 0)
    checks.append(criterion("accumulation_response", "S2",
                            "large depth gains without SWE gain", gain_fail, 0,
                            gain_ok, None, None,
                            "article Sect. 3.2 new-snow module; tau=2.4 cm", True))

    # Pooled day fractions rest on the snow years they span (one per year).
    decline = continuous & (depth_change < 0.0)
    decline_years = int(len(np.unique(snow_year[decline])))
    decline_increase_fraction = (float(np.mean(swe_change[decline] > 1e-6))
                                 if np.any(decline) else 1.0)
    decline_ok = bool(decline_increase_fraction <= 0.15 and decline_years >= NSnowYears)
    checks.append(criterion("no_mass_gain_on_depth_loss", "S2",
                            "fraction of depth-loss days with SWE gain",
                            decline_increase_fraction, 0.15, decline_ok,
                            decline_years, NSnowYears,
                            "article Sect. 3.2 compaction/drenching; threshold above the largest value "
                            "of DeltaSNOW rebuilds over the article's rho0/rho_max ranges (0.122)", True))

    # Dry compaction and drenching densify without losing SWE (Sect. 3.2, 4.1);
    # only runoff at rho_max removes mass.  A depth-proportional construction
    # loses SWE on every depth decline.
    settling = decline & (depth > 0.0) & np.r_[False, depth[:-1] > 0.0]
    settling_years = int(len(np.unique(snow_year[settling])))
    conserved_fraction = (float(np.mean(swe_change[settling] >= -0.01))
                          if np.any(settling) else 0.0)
    conserved_ok = bool(conserved_fraction >= 0.10 and settling_years >= NSnowYears)
    checks.append(criterion("swe_conserved_during_settling", "S2",
                            "fraction of depth-loss snow days without SWE loss",
                            conserved_fraction, 0.10, conserved_ok,
                            settling_years, NSnowYears,
                            "article Sects. 3.2, 4.1 (compaction/drenching conserve SWE); threshold below "
                            "the smallest value of DeltaSNOW rebuilds over the article's parameter ranges (0.186)",
                            True))

    s2_ok = zero_ok and density_ok and gain_ok and decline_ok and conserved_ok
    if not s2_ok:
        if not zero_ok:
            reasons.append("NONZERO_SWE_WITHOUT_SNOW")
        if not density_ok:
            reasons.append("IMPLAUSIBLE_DENSITY")
        if not gain_ok:
            reasons.append("NO_ACCUMULATION_RESPONSE")
        if not decline_ok:
            reasons.append("MASS_GAIN_DURING_DEPTH_LOSS")
        if not conserved_ok:
            reasons.append("NO_MASS_CONSERVING_COMPACTION")
        return 0.2, "S1", checks, reasons

    # Align references by date.  Each annual loss is one independent pair.
    model = pd.DataFrame({"date": inp["date"], "product_swe_mm": numeric})
    comparison = (obs[["date", "snow_year_start", "observed_swe_mm"]]
                  .merge(author[["date", "author_swe_mm"]], on="date", how="inner")
                  .merge(model, on="date", how="inner"))
    reference_losses = annual_losses(comparison, "author_swe_mm")
    product_losses = annual_losses(comparison, "product_swe_mm")
    common = reference_losses.index.intersection(product_losses.index)
    reference_losses = reference_losses.loc[common]
    product_losses = product_losses.loc[common]
    pairs = len(common)

    # Agreement with the rebuild is a broad dynamics safeguard, not identity.
    joined = author[["date", "author_swe_mm"]].merge(model, on="date", how="inner")
    corr = float(np.corrcoef(joined["author_swe_mm"], joined["product_swe_mm"])[0, 1])
    corr_ok = bool(np.isfinite(corr) and corr >= 0.95 and pairs == NPairs)
    checks.append(criterion("daily_dynamics", "S3",
                            "correlation with organiser DeltaSNOW rebuild", corr, 0.95,
                            corr_ok, pairs, NPairs,
                            "article Sects. 3.2, 4.2; judgement allowing alternative empirical constructions", True))

    s3_passes = [corr_ok]
    metric_specs = [
        ("independent_daily", "daily_rmse", "mean annual daily RMSE (mm)"),
        ("independent_peak", "peak_abs_error", "mean annual peak absolute error (mm)"),
        ("independent_onset", "onset_abs_error", "mean annual onset absolute error (days)"),
    ]
    for cid, column, label in metric_specs:
        ref_values = reference_losses[column].to_numpy(float)
        value = float(product_losses[column].mean())
        threshold = float(reference_losses[column].mean() + upper_margin(ref_values))
        passed = bool(pairs == NPairs and value <= threshold)
        checks.append(criterion(cid, "S3", label, value, threshold, passed,
                                pairs, NPairs,
                                "article Table 3/Sects. 4.1-4.2; kind B vs kind C plus one-sided 95% snow-year t margin", True))
        s3_passes.append(passed)
    if not all(s3_passes):
        if not corr_ok:
            reasons.append("DAILY_DYNAMICS_DISAGREE")
        if not s3_passes[1]:
            reasons.append("DAILY_ERROR_ABOVE_AUTHOR_LEVEL")
        if not s3_passes[2]:
            reasons.append("PEAK_ERROR_ABOVE_AUTHOR_LEVEL")
        if not s3_passes[3]:
            reasons.append("ONSET_ERROR_ABOVE_AUTHOR_LEVEL")
        return 0.4, "S2", checks, reasons

    # S4: daily SWE is the main/primary measure.  Improvement must exceed the
    # paired one-sided 95% uncertainty across snow years.
    daily_diff = (product_losses["daily_rmse"] - reference_losses["daily_rmse"]).to_numpy(float)
    daily_diff_mean = float(np.mean(daily_diff))
    s4_threshold = -upper_margin(daily_diff)
    s4_ok = bool(pairs == NPairs and daily_diff_mean < s4_threshold)
    checks.append(criterion("better_daily", "S4",
                            "paired mean daily-RMSE difference, product minus author (mm)",
                            daily_diff_mean, s4_threshold, s4_ok, pairs, NPairs,
                            "scale S4; article Table 3; paired one-sided 95% snow-year t uncertainty", True))
    if not s4_ok:
        return 0.6, "S3", checks, ["NO_CLEAR_DAILY_IMPROVEMENT"]

    # S5 requires clear paired improvement in all three main measures.
    s5_all = True
    for cid, column, label in metric_specs:
        diff = (product_losses[column] - reference_losses[column]).to_numpy(float)
        value = float(np.mean(diff))
        threshold = -upper_margin(diff)
        passed = bool(value < threshold)
        checks.append(criterion("clear_" + cid.removeprefix("independent_"), "S5",
                                "paired mean " + label + " difference, product minus author",
                                value, threshold, passed, pairs, NPairs,
                                "scale S5; article Table 3; paired one-sided 95% snow-year t uncertainty", True))
        s5_all = s5_all and passed

    improved_years = int(np.sum(daily_diff < 0.0))
    blocks_ok = improved_years >= 8
    checks.append(criterion("most_snow_years", "S5",
                            "snow years with lower daily RMSE", improved_years, 8,
                            blocks_ok, pairs, NPairs,
                            "scale S5 'most blocks'; majority of 14 independent snow years", True))
    if s5_all and blocks_ok:
        return 1.0, "S5", checks, []
    failed = []
    if not s5_all:
        failed.append("NOT_CLEARLY_BETTER_ON_ALL_MEASURES")
    if not blocks_ok:
        failed.append("NOT_BETTER_IN_MOST_SNOW_YEARS")
    return 0.8, "S4", checks, failed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--reference-dir", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = evaluate(args.output_dir, args.reference_dir)
        emit(*result)
    except Exception:
        # Any unforeseen product-triggered condition is still a scoreable S0.
        emit(0.0, "S0", [criterion("evaluator_safe_failure", "S0",
                                    "product could be evaluated", 0, 1, False,
                                    None, None, "evaluator robustness", True)],
             ["MALFORMED_PRODUCT"])


if __name__ == "__main__":
    main()
