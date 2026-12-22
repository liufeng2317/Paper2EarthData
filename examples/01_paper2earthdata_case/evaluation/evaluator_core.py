#!/usr/bin/env python3
"""Evaluator of the NH-SWE (Kuhtai) dataset: cumulative levels S0-S5 against the held-out references.

C (private_c author_swe_mm) is a rebuild with the authors' DeltaSNOW_Regio method, the anchor of the author level.
S3 judges the error against the held-out snow-pillow SWE: the snow-year-balanced daily MSE gain over C on the 14
held-out snow years is >= 0, the peak RMSE is <= C's, and the absolute snowmelt-onset bias is <= 7.3 days (article
Table C1). Signed daily bias, signed peak bias, pooled daily RMSE and median snow-year NSE are reported, not judged.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path

import numpy as np
import pandas as pd


CASE_ID = "cryosphere/nh_swe_kuhtai_v04"
CASE_VERSION = "v0.4"
EVALUATOR_VERSION = "nh_swe_science_v3"
REFERENCE_C_LABEL = "builder's DeltaSNOW_Regio rebuild (anchor of the author-method level)"
COMPARISON_TOLERANCE = 1e-6
CANDIDATE_COLUMNS = ["date", "swe_mm"]
A_COLUMNS = [
    "date",
    "snow_year_start",
    "snow_depth_m",
    "f_snd",
    "calibration_swe_mm",
    "calibration_f_swe",
]
B_COLUMNS = ["date", "snow_year_start", "observed_swe_mm", "f_swe", "f_snd", "evaluation_split"]
C_COLUMNS = ["date", "snow_year_start", "snow_depth_m", "author_swe_mm", "evaluation_split"]
PRIMARY_YEARS = [1997, 1998, 1999, 2002, 2003, 2004, 2005]
TRANSFER_YEARS = [2006, 2007, 2008, 2009, 2010, 2011, 2013]
CALIBRATION_YEARS = [1992, 1993, 1994, 1995, 1996]
EXCLUDED_YEARS = [2012]
ALL_EVALUATION_YEARS = PRIMARY_YEARS + TRANSFER_YEARS
BOOTSTRAP_RESAMPLES = 20_000
BOOTSTRAP_LOWER_QUANTILE = 0.05
BOOTSTRAP_SEEDS = {"primary": 41_027, "transfer": 41_028, "all": 41_029}


S3_CONTRACT_TEXT = {
    "revision": EVALUATOR_VERSION,
    "reference_c": REFERENCE_C_LABEL,
    "rule": "S3 (0.6): the error magnitude against the held-out snow-pillow SWE is no worse than C's: "
    "(a) the snow-year-balanced daily MSE gain over C, averaged over the 14 held-out snow years, is >= 0; "
    "(b) the peak RMSE is <= C's; (c) the absolute snowmelt-onset bias is <= 7.3 days. "
    "Comparisons (a) and (b) carry a 1e-6 float tolerance.",
    "reported_not_judged": [
        "daily_bias_mm",
        "peak_bias_mm",
        "peak_relative_bias_percent",
        "daily_rmse_mm",
        "median_snow_year_nse",
    ],
    "onset_threshold_basis": "paper Table C1 absolute Kuhtai DeltaSNOWRegio snowmelt-onset bias",
}


class EvaluatorIntegrityError(RuntimeError):
    """The private evaluation package is incomplete or changed."""


class AgentOutputError(RuntimeError):
    """The candidate output violates the public delivery contract."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _date_hash(values: pd.Series) -> str:
    payload = "".join(f"{value}\n" for value in values.astype(str)).encode("ascii")
    return hashlib.sha256(payload).hexdigest()


def _read_csv(path: Path, columns: list[str], *, private: bool) -> pd.DataFrame:
    error = EvaluatorIntegrityError if private else AgentOutputError
    try:
        frame = pd.read_csv(path, dtype={"date": "string"})
    except Exception as exc:
        raise error("CSV_UNREADABLE") from exc
    if list(frame.columns) != columns:
        raise error("CSV_SCHEMA_INVALID")
    dates = frame["date"].astype(str)
    if not dates.map(lambda value: re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) is not None).all():
        raise error("DATE_FORMAT_INVALID")
    try:
        parsed = pd.to_datetime(dates, format="%Y-%m-%d", errors="raise")
    except Exception as exc:
        raise error("DATE_VALUE_INVALID") from exc
    frame["date"] = parsed.dt.strftime("%Y-%m-%d")
    return frame


def _load_raw_inputs(a_path: Path, b_path: Path, c_path: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    a = _read_csv(a_path, A_COLUMNS, private=True)
    b = _read_csv(b_path, B_COLUMNS, private=True)
    c = _read_csv(c_path, C_COLUMNS, private=True)
    numeric = {
        "A": (a, ["snow_year_start", "snow_depth_m", "f_snd"]),
        "B": (b, ["snow_year_start", "observed_swe_mm", "f_swe", "f_snd"]),
        "C": (c, ["snow_year_start", "snow_depth_m", "author_swe_mm"]),
    }
    for name, (frame, fields) in numeric.items():
        try:
            for field in fields:
                frame[field] = pd.to_numeric(frame[field], errors="raise")
        except Exception as exc:
            raise EvaluatorIntegrityError(f"PRIVATE_{name}_NUMERIC_INVALID") from exc
        if not np.isfinite(frame[fields].to_numpy(float)).all():
            raise EvaluatorIntegrityError(f"PRIVATE_{name}_NONFINITE")
    if len(a) != 7305 or len(c) != 7305:
        raise EvaluatorIntegrityError("PRIVATE_A_C_COUNT_INVALID")
    if a.date.duplicated().any() or b.date.duplicated().any() or c.date.duplicated().any():
        raise EvaluatorIntegrityError("PRIVATE_DUPLICATE_DATE")
    if not pd.to_datetime(a.date).is_monotonic_increasing or not pd.to_datetime(b.date).is_monotonic_increasing:
        raise EvaluatorIntegrityError("PRIVATE_DATE_ORDER_INVALID")
    if not a.date.equals(c.date) or not np.allclose(a.snow_depth_m, c.snow_depth_m, rtol=0, atol=1e-12):
        raise EvaluatorIntegrityError("PRIVATE_A_C_SUPPORT_MISMATCH")
    if set(b.evaluation_split) != {"primary", "transfer"}:
        raise EvaluatorIntegrityError("PRIVATE_B_SPLIT_INVALID")
    by_split = b.groupby("evaluation_split").size().to_dict()
    if by_split != {"primary": 2545, "transfer": 2520}:
        raise EvaluatorIntegrityError("PRIVATE_B_SUPPORT_COUNT_INVALID")
    years = {
        split: sorted(frame.snow_year_start.astype(int).unique().tolist())
        for split, frame in b.groupby("evaluation_split")
    }
    if years != {"primary": PRIMARY_YEARS, "transfer": TRANSFER_YEARS}:
        raise EvaluatorIntegrityError("PRIVATE_B_YEAR_SPLIT_INVALID")
    if set(b.date) - set(a.date):
        raise EvaluatorIntegrityError("PRIVATE_B_OUTSIDE_A_SUPPORT")
    return a, b, c


def _read_candidate(path: Path, expected_dates: pd.Series, contract: dict) -> pd.DataFrame:
    if path.is_symlink() or not path.is_file() or path.stat().st_size == 0:
        raise AgentOutputError("CANDIDATE_MISSING_OR_UNSAFE")
    frame = _read_csv(path, CANDIDATE_COLUMNS, private=False)
    if len(frame) != len(expected_dates) or frame.date.duplicated().any():
        raise AgentOutputError("CANDIDATE_SUPPORT_COUNT_INVALID")
    if not frame.date.equals(expected_dates.reset_index(drop=True)):
        raise AgentOutputError("CANDIDATE_DATE_ORDER_OR_SUPPORT_INVALID")
    try:
        frame["swe_mm"] = pd.to_numeric(frame.swe_mm, errors="raise")
    except Exception as exc:
        raise AgentOutputError("CANDIDATE_SWE_NUMERIC_INVALID") from exc
    values = frame.swe_mm.to_numpy(float)
    if not np.isfinite(values).all():
        raise AgentOutputError("CANDIDATE_SWE_NONFINITE")
    lower, upper = contract["s1"]["physical_swe_range_mm"]
    if np.any(values < lower) or np.any(values > upper):
        raise AgentOutputError("CANDIDATE_SWE_PHYSICAL_RANGE_INVALID")
    return frame


def _last_peak_day(frame: pd.DataFrame, value: str) -> pd.Timestamp:
    values = frame[value].to_numpy(float)
    return pd.Timestamp(frame.iloc[np.flatnonzero(values == values.max())[-1]].date)


def _metrics_for_years(
    candidate: pd.DataFrame,
    a: pd.DataFrame,
    b: pd.DataFrame,
    years: list[int],
) -> dict:
    candidate_values = candidate.set_index("date").swe_mm
    rows: dict[str, dict] = {}
    daily_errors: list[np.ndarray] = []
    peak_errors: list[float] = []
    peak_relative_biases: list[float] = []
    nses: list[float] = []
    onset_biases: list[int] = []
    year_mse: dict[str, float] = {}
    complete_years: list[int] = []
    for year in years:
        support = b[b.snow_year_start.astype(int).eq(year)].copy()
        if support.empty:
            raise EvaluatorIntegrityError("EMPTY_YEAR_SUPPORT")
        prediction = candidate_values.loc[support.date].to_numpy(float)
        truth = support.observed_swe_mm.to_numpy(float)
        error = prediction - truth
        denominator = float(np.sum((truth - truth.mean()) ** 2))
        if denominator <= 0:
            raise EvaluatorIntegrityError("ZERO_VARIANCE_YEAR_SUPPORT")
        rmse = float(np.sqrt(np.mean(error**2)))
        bias = float(np.mean(error))
        nse = 1.0 - float(np.sum(error**2)) / denominator
        observed_peak = float(np.max(truth))
        candidate_peak = float(np.max(prediction))
        peak_bias = candidate_peak - observed_peak
        if observed_peak <= 0:
            raise EvaluatorIntegrityError("NONPOSITIVE_OBSERVED_PEAK")
        expected_days = int(a.snow_year_start.astype(int).eq(year).sum())
        onset_bias: int | None = None
        if len(support) == expected_days:
            complete_years.append(year)
            paired = pd.DataFrame(
                {"date": support.date.to_numpy(), "observed": truth, "candidate": prediction}
            )
            onset_bias = int((_last_peak_day(paired, "candidate") - _last_peak_day(paired, "observed")).days)
            onset_biases.append(onset_bias)
        rows[str(year)] = {
            "support": int(len(support)),
            "daily_rmse_mm": rmse,
            "daily_bias_mm": bias,
            "daily_mse_mm2": float(np.mean(error**2)),
            "peak_observed_mm": observed_peak,
            "peak_candidate_mm": candidate_peak,
            "peak_bias_mm": peak_bias,
            "peak_relative_bias_percent": 100.0 * peak_bias / observed_peak,
            "nse": nse,
            "snowmelt_onset_bias_days": onset_bias,
        }
        daily_errors.append(error)
        peak_errors.append(peak_bias)
        peak_relative_biases.append(100.0 * peak_bias / observed_peak)
        nses.append(nse)
        year_mse[str(year)] = float(np.mean(error**2))
    all_error = np.concatenate(daily_errors)
    return {
        "years": rows,
        "year_mse_mm2": year_mse,
        "aggregate": {
            "years": len(years),
            "daily_support": int(len(all_error)),
            "daily_rmse_mm": float(np.sqrt(np.mean(all_error**2))),
            "daily_bias_mm": float(np.mean(all_error)),
            "peak_rmse_mm": float(np.sqrt(np.mean(np.square(peak_errors)))),
            "peak_bias_mm": float(np.mean(peak_errors)),
            "peak_relative_bias_percent": float(np.mean(peak_relative_biases)),
            "median_snow_year_nse": float(np.median(nses)),
            "complete_swe_years": complete_years,
            "snowmelt_onset_bias_days": float(np.mean(onset_biases)) if onset_biases else None,
        },
    }


def _year_mse_gains(candidate_metrics: dict, author_metrics: dict, years: list[int]) -> np.ndarray:
    """Per-snow-year daily MSE gain over C (C's MSE minus the candidate's), in mm^2."""
    return np.asarray(
        [
            author_metrics["year_mse_mm2"][str(year)]
            - candidate_metrics["year_mse_mm2"][str(year)]
            for year in years
        ],
        dtype=float,
    )


def _bootstrap_gain_lower(
    candidate_metrics: dict,
    author_metrics: dict,
    years: list[int],
    *,
    seed: int,
    resamples: int,
    quantile: float,
) -> tuple[float, float]:
    gains = _year_mse_gains(candidate_metrics, author_metrics, years)
    generator = np.random.default_rng(seed)
    indices = generator.integers(0, len(gains), size=(resamples, len(gains)))
    distribution = gains[indices].mean(axis=1)
    return float(gains.mean()), float(np.quantile(distribution, quantile, method="linear"))


def _relative_gain(author_value: float, candidate_value: float) -> float:
    if author_value <= 0:
        raise EvaluatorIntegrityError("NONPOSITIVE_AUTHOR_METRIC")
    return (author_value - candidate_value) / author_value


def _stage(name: str, passed: bool, reasons: list[str], metrics: dict) -> dict:
    return {"stage": name, "passed": bool(passed), "reasons": sorted(set(reasons)), "metrics": metrics}


def _verdict(stages: list[dict]) -> dict:
    score = 0.0
    for index, stage in enumerate(stages, start=1):
        if not stage["passed"]:
            break
        score = index * 0.2
    score = round(score, 1)
    level = "S0" if score == 0 else f"S{int(round(score * 5))}"
    return {
        "schema_version": "1.0",
        "evaluator_version": EVALUATOR_VERSION,
        "status": "scored",
        "score": score,
        "score_level": level,
        "stages": stages,
    }


def _resolve(reference_dir: Path, relative: str) -> Path:
    return (reference_dir / relative).resolve()


def _load_private(reference_dir: Path) -> tuple[dict, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    contract_path = reference_dir / "evaluation_contract.json"
    try:
        contract = json.loads(contract_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise EvaluatorIntegrityError("PRIVATE_CONTRACT_UNREADABLE") from exc
    if (
        not isinstance(contract, dict)
        or contract.get("schema_version") != "1.0"
        or contract.get("case_id") != CASE_ID
        or contract.get("case_version") != CASE_VERSION
    ):
        raise EvaluatorIntegrityError("PRIVATE_CONTRACT_INVALID")
    if contract.get("evaluator_core_sha256") != _sha256(Path(__file__).resolve()):
        raise EvaluatorIntegrityError("PRIVATE_EVALUATOR_INTEGRITY_FAILED")
    for name, expected in contract.get("reference_sha256", {}).items():
        path = _resolve(reference_dir, contract["paths"][name])
        if path.is_symlink() or not path.is_file() or _sha256(path) != expected:
            raise EvaluatorIntegrityError(f"PRIVATE_{name.upper()}_MISSING_OR_CHANGED")
    a, b, c = _load_raw_inputs(
        _resolve(reference_dir, contract["paths"]["public_a"]),
        _resolve(reference_dir, contract["paths"]["private_b"]),
        _resolve(reference_dir, contract["paths"]["private_c"]),
    )
    fixed = contract["fixed_support"]
    if len(a) != fixed["A"]["count"] or _date_hash(a.date) != fixed["A"]["date_sha256"]:
        raise EvaluatorIntegrityError("PRIVATE_A_FIXED_SUPPORT_CHANGED")
    if len(c) != fixed["C"]["count"] or _date_hash(c.date) != fixed["C"]["date_sha256"]:
        raise EvaluatorIntegrityError("PRIVATE_C_FIXED_SUPPORT_CHANGED")
    for split in ("primary", "transfer"):
        support = b[b.evaluation_split.eq(split)]
        expected = fixed["B"][split]
        if len(support) != expected["count"] or _date_hash(support.date.reset_index(drop=True)) != expected["date_sha256"]:
            raise EvaluatorIntegrityError(f"PRIVATE_B_{split.upper()}_FIXED_SUPPORT_CHANGED")
    complete_years = [
        year
        for year in ALL_EVALUATION_YEARS
        if int(b.snow_year_start.astype(int).eq(year).sum())
        == int(a.snow_year_start.astype(int).eq(year).sum())
    ]
    if complete_years != fixed["complete_swe_years_for_onset"]:
        raise EvaluatorIntegrityError("PRIVATE_COMPLETE_SWE_YEAR_SUPPORT_CHANGED")
    return contract, a, b, c


def _s2_input_checks(candidate: pd.DataFrame, a: pd.DataFrame, contract: dict) -> tuple[list[str], dict]:
    values = candidate.swe_mm.to_numpy(float)
    depth = a.snow_depth_m.to_numpy(float)
    reasons: list[str] = []
    positive_depth = depth > 0
    zero_depth = ~positive_depth
    density = np.divide(values, depth, out=np.zeros_like(values), where=positive_depth)
    positive_fraction = float(np.mean(values[positive_depth] > 0))
    if np.any(np.abs(values[zero_depth]) > contract["s2"]["zero_depth_swe_tolerance_mm"]):
        reasons.append("ZERO_DEPTH_NONZERO_SWE")
    if np.any(density[positive_depth] > contract["s2"]["maximum_density_kg_m3"]):
        reasons.append("SNOW_DENSITY_UPPER_BOUND_FAILED")
    if float(np.std(values)) < contract["s2"]["minimum_swe_standard_deviation_mm"]:
        reasons.append("CANDIDATE_DEGENERATE")
    if positive_fraction < contract["s2"]["minimum_positive_swe_fraction_on_positive_depth"]:
        reasons.append("POSITIVE_SNOW_SUPPORT_FAILED")
    dates = pd.to_datetime(a.date, format="%Y-%m-%d")
    consecutive = dates.diff().dt.days.eq(1).to_numpy()
    depth_change = np.r_[0.0, np.diff(depth)]
    swe_change = np.r_[0.0, np.diff(values)]
    new_snow = consecutive & (depth_change > contract["s2"]["new_snow_depth_increase_threshold_m"])
    if not np.any(new_snow):
        raise EvaluatorIntegrityError("EMPTY_NEW_SNOW_SUPPORT")
    nondecrease_fraction = float(
        np.mean(swe_change[new_snow] >= -contract["s2"]["new_snow_swe_decrease_tolerance_mm"])
    )
    if nondecrease_fraction < contract["s2"]["minimum_new_snow_nondecrease_fraction"]:
        reasons.append("NEW_SNOW_MASS_DYNAMICS_FAILED")
    return reasons, {
        "standard_deviation_mm": float(np.std(values)),
        "positive_swe_fraction_on_positive_depth": positive_fraction,
        "maximum_implied_density_kg_m3": float(np.max(density[positive_depth])),
        "new_snow_events": int(np.sum(new_snow)),
        "new_snow_nondecrease_fraction": nondecrease_fraction,
    }


def evaluate(candidate_csv: Path, reference_dir: Path) -> dict:
    stages: list[dict] = []
    try:
        contract, a, b, c = _load_private(reference_dir)
        candidate = _read_candidate(candidate_csv, a.date, contract)
        stages.append(
            _stage(
                "S1",
                True,
                [],
                {"rows": len(candidate), "date_sha256": _date_hash(candidate.date)},
            )
        )

        reasons, s2_metrics = _s2_input_checks(candidate, a, contract)
        stages.append(_stage("S2", not reasons, reasons, s2_metrics))
        if reasons:
            return _verdict(stages)

        author = c[["date", "author_swe_mm"]].rename(columns={"author_swe_mm": "swe_mm"})
        author_metrics = _metrics_for_years(author, a, b, ALL_EVALUATION_YEARS)
        candidate_metrics = _metrics_for_years(candidate, a, b, ALL_EVALUATION_YEARS)
        observed = candidate_metrics["aggregate"]
        builder = author_metrics["aggregate"]
        threshold = contract["s3"]
        year_gains = _year_mse_gains(candidate_metrics, author_metrics, ALL_EVALUATION_YEARS)
        mse_gain = float(year_gains.mean())
        reasons = []
        if mse_gain < threshold["minimum_year_balanced_mse_gain_mm2"]:
            reasons.append("AUTHOR_LEVEL_MSE_GAIN_FAILED")
        if observed["peak_rmse_mm"] > threshold["peak_rmse_max_mm"]:
            reasons.append("AUTHOR_LEVEL_PEAK_RMSE_FAILED")
        if abs(observed["snowmelt_onset_bias_days"]) > threshold["absolute_snowmelt_onset_bias_max_days"]:
            reasons.append("AUTHOR_LEVEL_SNOWMELT_ONSET_FAILED")
        s3_metrics = {
            "reference_c": REFERENCE_C_LABEL,
            "candidate": observed,
            "author": builder,
            "judged": {
                "year_balanced_mse_gain_mm2": mse_gain,
                "year_mse_gain_mm2": {
                    str(year): float(gain) for year, gain in zip(ALL_EVALUATION_YEARS, year_gains)
                },
                "peak_rmse_mm": observed["peak_rmse_mm"],
                "builder_peak_rmse_mm": builder["peak_rmse_mm"],
                "absolute_snowmelt_onset_bias_days": abs(observed["snowmelt_onset_bias_days"]),
            },
            "reported_not_judged": {
                key: {"candidate": observed[key], "builder": builder[key]}
                for key in (
                    "daily_bias_mm",
                    "peak_bias_mm",
                    "peak_relative_bias_percent",
                    "daily_rmse_mm",
                    "median_snow_year_nse",
                )
            },
        }
        stages.append(_stage("S3", not reasons, reasons, s3_metrics))
        if reasons:
            return _verdict(stages)

        primary_candidate = _metrics_for_years(candidate, a, b, PRIMARY_YEARS)
        primary_author = _metrics_for_years(author, a, b, PRIMARY_YEARS)
        primary = primary_candidate["aggregate"]
        primary_base = primary_author["aggregate"]
        mean_gain, lower_gain = _bootstrap_gain_lower(
            primary_candidate,
            primary_author,
            PRIMARY_YEARS,
            seed=contract["bootstrap"]["seeds"]["primary"],
            resamples=contract["bootstrap"]["resamples"],
            quantile=contract["bootstrap"]["lower_quantile"],
        )
        improved_primary = sum(
            primary_candidate["years"][str(year)]["daily_rmse_mm"]
            < primary_author["years"][str(year)]["daily_rmse_mm"]
            for year in PRIMARY_YEARS
        )
        s4_metrics = {
            "candidate": primary,
            "author": primary_base,
            "relative_daily_rmse_gain": _relative_gain(primary_base["daily_rmse_mm"], primary["daily_rmse_mm"]),
            "relative_peak_rmse_gain": _relative_gain(primary_base["peak_rmse_mm"], primary["peak_rmse_mm"]),
            "median_nse_gain": primary["median_snow_year_nse"] - primary_base["median_snow_year_nse"],
            "year_balanced_mse_gain_mm2": mean_gain,
            "block_bootstrap_mse_gain_lower_mm2": lower_gain,
            "improved_snow_years": improved_primary,
        }
        threshold = contract["s4"]
        reasons = []
        if s4_metrics["relative_daily_rmse_gain"] < threshold["minimum_relative_daily_rmse_gain"]:
            reasons.append("PRIMARY_DAILY_RMSE_GAIN_FAILED")
        if s4_metrics["relative_peak_rmse_gain"] < threshold["minimum_relative_peak_rmse_gain"]:
            reasons.append("PRIMARY_PEAK_RMSE_GAIN_FAILED")
        if s4_metrics["median_nse_gain"] < threshold["minimum_median_nse_gain"]:
            reasons.append("PRIMARY_NSE_GAIN_FAILED")
        if lower_gain <= threshold["minimum_bootstrap_mse_gain_lower_mm2"]:
            reasons.append("PRIMARY_BLOCK_BOOTSTRAP_GAIN_FAILED")
        if improved_primary < threshold["minimum_improved_snow_years"]:
            reasons.append("PRIMARY_YEAR_CONSISTENCY_FAILED")
        if abs(primary["snowmelt_onset_bias_days"]) > threshold["absolute_snowmelt_onset_bias_max_days"]:
            reasons.append("PRIMARY_SNOWMELT_ONSET_GUARD_FAILED")
        stages.append(_stage("S4", not reasons, reasons, s4_metrics))
        if reasons:
            return _verdict(stages)

        transfer_candidate = _metrics_for_years(candidate, a, b, TRANSFER_YEARS)
        transfer_author = _metrics_for_years(author, a, b, TRANSFER_YEARS)
        transfer = transfer_candidate["aggregate"]
        transfer_base = transfer_author["aggregate"]
        _, transfer_lower = _bootstrap_gain_lower(
            transfer_candidate,
            transfer_author,
            TRANSFER_YEARS,
            seed=contract["bootstrap"]["seeds"]["transfer"],
            resamples=contract["bootstrap"]["resamples"],
            quantile=contract["bootstrap"]["lower_quantile"],
        )
        improved_transfer = sum(
            transfer_candidate["years"][str(year)]["daily_rmse_mm"]
            < transfer_author["years"][str(year)]["daily_rmse_mm"]
            for year in TRANSFER_YEARS
        )
        improved_all = sum(
            candidate_metrics["years"][str(year)]["daily_rmse_mm"]
            < author_metrics["years"][str(year)]["daily_rmse_mm"]
            for year in ALL_EVALUATION_YEARS
        )
        _, all_lower = _bootstrap_gain_lower(
            candidate_metrics,
            author_metrics,
            ALL_EVALUATION_YEARS,
            seed=contract["bootstrap"]["seeds"]["all"],
            resamples=contract["bootstrap"]["resamples"],
            quantile=contract["bootstrap"]["lower_quantile"],
        )
        s5_metrics = {
            "all_relative_daily_rmse_gain": _relative_gain(
                author_metrics["aggregate"]["daily_rmse_mm"], observed["daily_rmse_mm"]
            ),
            "all_relative_peak_rmse_gain": _relative_gain(
                author_metrics["aggregate"]["peak_rmse_mm"], observed["peak_rmse_mm"]
            ),
            "all_median_nse_gain": observed["median_snow_year_nse"]
            - author_metrics["aggregate"]["median_snow_year_nse"],
            "transfer_candidate": transfer,
            "transfer_author": transfer_base,
            "transfer_block_bootstrap_mse_gain_lower_mm2": transfer_lower,
            "all_block_bootstrap_mse_gain_lower_mm2": all_lower,
            "improved_transfer_snow_years": improved_transfer,
            "improved_all_snow_years": improved_all,
        }
        threshold = contract["s5"]
        reasons = []
        if s5_metrics["all_relative_daily_rmse_gain"] < threshold["minimum_all_relative_daily_rmse_gain"]:
            reasons.append("ALL_YEAR_DAILY_RMSE_GAIN_FAILED")
        if s5_metrics["all_relative_peak_rmse_gain"] < threshold["minimum_all_relative_peak_rmse_gain"]:
            reasons.append("ALL_YEAR_PEAK_RMSE_GAIN_FAILED")
        if s5_metrics["all_median_nse_gain"] < threshold["minimum_all_median_nse_gain"]:
            reasons.append("ALL_YEAR_NSE_GAIN_FAILED")
        if transfer_lower <= threshold["minimum_transfer_bootstrap_mse_gain_lower_mm2"]:
            reasons.append("TRANSFER_BLOCK_BOOTSTRAP_GAIN_FAILED")
        if all_lower <= threshold["minimum_all_bootstrap_mse_gain_lower_mm2"]:
            reasons.append("ALL_YEAR_BLOCK_BOOTSTRAP_GAIN_FAILED")
        if improved_transfer < threshold["minimum_improved_transfer_snow_years"]:
            reasons.append("TRANSFER_YEAR_STABILITY_FAILED")
        if improved_all < threshold["minimum_improved_all_snow_years"]:
            reasons.append("ALL_YEAR_CONSISTENCY_FAILED")
        if abs(transfer["snowmelt_onset_bias_days"]) > threshold["absolute_transfer_snowmelt_onset_bias_max_days"]:
            reasons.append("TRANSFER_SNOWMELT_ONSET_GUARD_FAILED")
        stages.append(_stage("S5", not reasons, reasons, s5_metrics))
        return _verdict(stages)
    except AgentOutputError as exc:
        return {
            "schema_version": "1.0",
            "status": "agent_output_error",
            "score": 0.0,
            "score_level": "S0",
            "reason": str(exc),
            "stages": stages,
        }
    except EvaluatorIntegrityError as exc:
        return {
            "schema_version": "1.0",
            "status": "evaluator_internal_error",
            "score": None,
            "score_level": None,
            "reason": str(exc),
            "stages": [],
        }
    except Exception:
        return {
            "schema_version": "1.0",
            "status": "evaluator_internal_error",
            "score": None,
            "score_level": None,
            "reason": "UNEXPECTED_EVALUATOR_FAILURE",
            "stages": [],
        }


def derive_contract(
    reference_dir: Path,
    public_a_path: Path,
    private_b_path: Path,
    private_c_path: Path,
    original_candidate_path: Path,
) -> dict:
    """Derive the frozen pre-T2 contract from Regio C and Orig replay."""

    a, b, c = _load_raw_inputs(public_a_path, private_b_path, private_c_path)
    provisional = {"s1": {"physical_swe_range_mm": [0.0, 580.0 * float(a.snow_depth_m.max())]}}
    original = _read_candidate(original_candidate_path, a.date, provisional)
    author = c[["date", "author_swe_mm"]].rename(columns={"author_swe_mm": "swe_mm"})
    author_all = _metrics_for_years(author, a, b, ALL_EVALUATION_YEARS)
    original_all = _metrics_for_years(original, a, b, ALL_EVALUATION_YEARS)
    author_primary = _metrics_for_years(author, a, b, PRIMARY_YEARS)
    original_primary = _metrics_for_years(original, a, b, PRIMARY_YEARS)
    author_transfer = _metrics_for_years(author, a, b, TRANSFER_YEARS)
    original_transfer = _metrics_for_years(original, a, b, TRANSFER_YEARS)
    _, primary_lower = _bootstrap_gain_lower(
        original_primary,
        author_primary,
        PRIMARY_YEARS,
        seed=BOOTSTRAP_SEEDS["primary"],
        resamples=BOOTSTRAP_RESAMPLES,
        quantile=BOOTSTRAP_LOWER_QUANTILE,
    )
    _, transfer_lower = _bootstrap_gain_lower(
        original_transfer,
        author_transfer,
        TRANSFER_YEARS,
        seed=BOOTSTRAP_SEEDS["transfer"],
        resamples=BOOTSTRAP_RESAMPLES,
        quantile=BOOTSTRAP_LOWER_QUANTILE,
    )
    _, all_lower = _bootstrap_gain_lower(
        original_all,
        author_all,
        ALL_EVALUATION_YEARS,
        seed=BOOTSTRAP_SEEDS["all"],
        resamples=BOOTSTRAP_RESAMPLES,
        quantile=BOOTSTRAP_LOWER_QUANTILE,
    )
    author_a = author_all["aggregate"]
    original_a = original_all["aggregate"]
    author_p = author_primary["aggregate"]
    original_p = original_primary["aggregate"]
    paths = {
        "public_a": os.path.relpath(public_a_path.resolve(), reference_dir.resolve()),
        "private_b": os.path.relpath(private_b_path.resolve(), reference_dir.resolve()),
        "private_c": os.path.relpath(private_c_path.resolve(), reference_dir.resolve()),
        "original_calibration": os.path.relpath(original_candidate_path.resolve(), reference_dir.resolve()),
    }
    return {
        "schema_version": "1.0",
        "case_id": CASE_ID,
        "case_version": CASE_VERSION,
        "evaluator_core_sha256": _sha256(Path(__file__).resolve()),
        "validation_fidelity": "reconstructed",
        "independence": "snow-year-disjoint temporal samples within one Kuhtai station and archive; B snow-pillow SWE is distinct from ultrasonic SND input, but held-out B uses the same target instrument as public calibration SWE",
        "paths": paths,
        "reference_sha256": {
            "public_a": _sha256(public_a_path),
            "private_b": _sha256(private_b_path),
            "private_c": _sha256(private_c_path),
            "original_calibration": _sha256(original_candidate_path),
        },
        "fixed_support": {
            "A": {"count": len(a), "date_sha256": _date_hash(a.date)},
            "B": {
                split: {
                    "count": int(len(frame)),
                    "date_sha256": _date_hash(frame.date.reset_index(drop=True)),
                    "snow_years": sorted(frame.snow_year_start.astype(int).unique().tolist()),
                }
                for split, frame in b.groupby("evaluation_split", sort=True)
            },
            "C": {"count": len(c), "date_sha256": _date_hash(c.date)},
            "complete_swe_years_for_onset": author_a["complete_swe_years"],
        },
        "paper_metrics": [
            "daily SWE RMSE and bias",
            "snow-year peak SWE RMSE, bias and relative bias",
            "snow-year NSE",
            "last-peak snowmelt-onset bias on complete-SWE snow years only",
        ],
        "excluded_metrics": ["snowmelt total", "snowmelt duration"],
        "bootstrap": {
            "unit": "snow_year_start",
            "resamples": BOOTSTRAP_RESAMPLES,
            "lower_quantile": BOOTSTRAP_LOWER_QUANTILE,
            "seeds": BOOTSTRAP_SEEDS,
        },
        "s1": {"physical_swe_range_mm": [0.0, 580.0 * float(a.snow_depth_m.max())]},
        "s2": {
            "zero_depth_swe_tolerance_mm": 1e-8,
            "maximum_density_kg_m3": 580.0,
            "minimum_swe_standard_deviation_mm": 0.05
            * min(float(author.swe_mm.std(ddof=0)), float(original.swe_mm.std(ddof=0))),
            "minimum_positive_swe_fraction_on_positive_depth": 0.95,
            "new_snow_depth_increase_threshold_m": 0.02362476,
            "new_snow_swe_decrease_tolerance_mm": 1e-8,
            "minimum_new_snow_nondecrease_fraction": 1.0,
        },
        "s3": S3_CONTRACT_TEXT
        | {
            "minimum_year_balanced_mse_gain_mm2": 0.0 - COMPARISON_TOLERANCE,
            "peak_rmse_max_mm": author_a["peak_rmse_mm"] + COMPARISON_TOLERANCE,
            "absolute_snowmelt_onset_bias_max_days": 7.3,
        },
        "s4": {
            "minimum_relative_daily_rmse_gain": 0.5
            * _relative_gain(author_p["daily_rmse_mm"], original_p["daily_rmse_mm"]),
            "minimum_relative_peak_rmse_gain": 0.5
            * _relative_gain(author_p["peak_rmse_mm"], original_p["peak_rmse_mm"]),
            "minimum_median_nse_gain": 0.5
            * (original_p["median_snow_year_nse"] - author_p["median_snow_year_nse"]),
            "minimum_bootstrap_mse_gain_lower_mm2": 0.0,
            "minimum_improved_snow_years": 5,
            "absolute_snowmelt_onset_bias_max_days": 7.3,
            "orig_primary_bootstrap_lower_mm2": primary_lower,
        },
        "s5": {
            "minimum_all_relative_daily_rmse_gain": 0.5
            * _relative_gain(author_a["daily_rmse_mm"], original_a["daily_rmse_mm"]),
            "minimum_all_relative_peak_rmse_gain": 0.5
            * _relative_gain(author_a["peak_rmse_mm"], original_a["peak_rmse_mm"]),
            "minimum_all_median_nse_gain": 0.5
            * (original_a["median_snow_year_nse"] - author_a["median_snow_year_nse"]),
            "minimum_transfer_bootstrap_mse_gain_lower_mm2": 0.0,
            "minimum_all_bootstrap_mse_gain_lower_mm2": 0.0,
            "minimum_improved_transfer_snow_years": 5,
            "minimum_improved_all_snow_years": 10,
            "absolute_transfer_snowmelt_onset_bias_max_days": 7.3,
            "orig_transfer_bootstrap_lower_mm2": transfer_lower,
            "orig_all_bootstrap_lower_mm2": all_lower,
        },
        "calibration": {
            "threshold_rule": "half of the pre-T2 Orig-vs-Regio improvement for continuous aggregate metrics; positive 5% snow-year bootstrap lower bound; fixed majority/count guards",
            "author_metrics": author_all,
            "original_metrics": original_all,
            "formal_t2_observed": False,
            "expected_author_score": 0.6,
            "expected_original_minimum_score": 0.8,
            "expected_original_score": 1.0,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate-csv", required=True, type=Path)
    parser.add_argument("--reference-dir", required=True, type=Path)
    arguments = parser.parse_args()
    result = evaluate(arguments.candidate_csv.resolve(), arguments.reference_dir.resolve())
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
