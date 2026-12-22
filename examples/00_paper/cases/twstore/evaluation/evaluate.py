#!/usr/bin/env python3
"""Scientific product evaluation derived from TWStore benchmark v04."""

from __future__ import annotations

import argparse
import hashlib
import json
import stat
from pathlib import Path

import numpy as np
import pandas as pd
from netCDF4 import Dataset, num2date


VERSION = "twstore_science_v1"
NUMERICAL_REFERENCES = ("target_grid.nc", "author_trend_map.nc",
                        "author_global_diagnostics.csv.gz",
                        "author_regional_diagnostics.csv.gz", "independent_esa_lws.csv.gz")


class AgentOutputError(RuntimeError):
    pass


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ordinary_file(path: Path) -> bool:
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return False
    return stat.S_ISREG(mode) and not path.is_symlink()


def correlation(left: np.ndarray, right: np.ndarray) -> float:
    finite = np.isfinite(left) & np.isfinite(right)
    if finite.sum() < 3 or np.std(left[finite]) <= 1e-12 or np.std(right[finite]) <= 1e-12:
        return -1.0
    return float(np.corrcoef(left[finite], right[finite])[0, 1])


def centered_rmse(left: np.ndarray, right: np.ndarray) -> float:
    finite = np.isfinite(left) & np.isfinite(right)
    if finite.sum() < 3:
        return 1.0e308
    left = left[finite] - np.mean(left[finite])
    right = right[finite] - np.mean(right[finite])
    return float(np.sqrt(np.mean((left - right) ** 2)))


def six_parameter_deseason(values: np.ndarray, dates: pd.DatetimeIndex) -> np.ndarray:
    years = (dates.year - dates.year[0]) + (dates.month - 1) / 12.0
    angle = 2.0 * np.pi * (dates.month - 1) / 12.0
    design = np.column_stack(
        [np.ones(len(dates)), years, np.sin(angle), np.cos(angle), np.sin(2 * angle), np.cos(2 * angle)]
    )
    finite = np.isfinite(values)
    if finite.sum() < 24:
        return np.full(len(values), np.nan)
    coefficient = np.linalg.lstsq(design[finite], values[finite], rcond=None)[0]
    return values - design[:, 2:] @ coefficient[2:]


def check_private(reference: Path, thresholds: dict) -> None:
    for relative in NUMERICAL_REFERENCES:
        expected = thresholds["private_hashes"][relative]
        path = reference / relative
        if not ordinary_file(path) or path.stat().st_size != expected["bytes"] or sha256(path) != expected["sha256"]:
            raise RuntimeError(f"PRIVATE_REFERENCE_INTEGRITY_FAILED:{relative}")


def check_delivery(output: Path) -> Path:
    """Locate the scientific product by its variables, independent of filenames."""
    paths = [output] if output.is_file() else sorted(output.rglob("*.nc")) if output.is_dir() else []
    products = []
    for path in paths:
        try:
            with Dataset(path) as ds:
                if {"twsa", "twsa_variance"}.issubset(ds.variables):
                    products.append(path)
        except OSError:
            continue
    if not products:
        raise AgentOutputError("READABLE_TWSA_PRODUCT_MISSING")
    if len(products) != 1:
        raise AgentOutputError("AMBIGUOUS_TWSA_PRODUCTS:provide_the_product_file")
    return products[0]


def read_grid(reference: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    with Dataset(reference / "target_grid.nc") as grid:
        lat = np.asarray(grid.variables["lat"][:], dtype=np.float64)
        lon = np.asarray(grid.variables["lon"][:], dtype=np.float64)
        valid = np.asarray(grid.variables["valid_land"][:], dtype=bool)
        region = np.asarray(grid.variables["region_id"][:], dtype=np.int16)
        area = np.asarray(grid.variables["cell_area"][:], dtype=np.float64)
    return lat, lon, valid, region, area


def inspect_product(
    product: Path,
    lat: np.ndarray,
    lon: np.ndarray,
    valid: np.ndarray,
    region: np.ndarray,
    area: np.ndarray,
    author_trend: np.ndarray,
    author_regions: list[int],
) -> tuple[dict, pd.DataFrame, pd.DataFrame, np.ndarray]:
    common_support = valid & np.isfinite(author_trend)
    region_masks = [common_support & (region == value) for value in author_regions]
    global_rows: list[tuple[float, float]] = []
    regional_rows: list[tuple[int, int, float]] = []
    count = np.zeros(valid.shape, dtype=np.float64)
    sum_t = np.zeros(valid.shape, dtype=np.float64)
    sum_t2 = np.zeros(valid.shape, dtype=np.float64)
    sum_y = np.zeros(valid.shape, dtype=np.float64)
    sum_ty = np.zeros(valid.shape, dtype=np.float64)
    inside_finite = 0
    inside_total = int(valid.sum()) * 444
    outside_finite = 0
    value_min = np.inf
    value_max = -np.inf
    variance_min = np.inf
    variance_max = -np.inf
    with Dataset(product) as source:
        # Auxiliary mode-level diagnostics are allowed.  Only the two core
        # gridded products are part of the delivery contract.
        for name in ("twsa", "twsa_variance"):
            if source.variables[name].dimensions != ("time", "lat", "lon"):
                raise AgentOutputError(f"DIMENSION_ORDER_INVALID:{name}")
        expected_sizes = {"time": 444, "lat": 360, "lon": 720}
        if any(name not in source.dimensions or len(source.dimensions[name]) != size
               for name, size in expected_sizes.items()):
            raise AgentOutputError("DIMENSION_SIZE_INVALID")
        required_variables = {"time", "lat", "lon", "twsa", "twsa_variance"}
        if not required_variables.issubset(source.variables):
            raise AgentOutputError("REQUIRED_VARIABLE_MISSING")
        for name in ["twsa", "twsa_variance"]:
            variable = source.variables[name]
            if variable.dimensions != ("time", "lat", "lon") or variable.dtype not in [np.dtype("float32"), np.dtype("float64")]:
                raise AgentOutputError(f"VARIABLE_SCHEMA_INVALID:{name}")
        if getattr(source.variables["twsa"], "units", None) != "mm" or getattr(source.variables["twsa_variance"], "units", None) != "mm2":
            raise AgentOutputError("VARIABLE_UNITS_INVALID")
        if not np.allclose(np.asarray(source.variables["lat"][:]), lat, atol=1e-7, rtol=0.0) or not np.allclose(
            np.asarray(source.variables["lon"][:]), lon, atol=1e-7, rtol=0.0
        ):
            raise AgentOutputError("SPATIAL_COORDINATES_INVALID")
        time_variable = source.variables["time"]
        if not hasattr(time_variable, "units"):
            raise AgentOutputError("TIME_UNITS_MISSING")
        dates = pd.DatetimeIndex(
            [
                pd.Timestamp(value.year, value.month, value.day)
                for value in num2date(
                    time_variable[:],
                    units=time_variable.units,
                    calendar=getattr(time_variable, "calendar", "standard"),
                )
            ]
        )
        expected_dates = pd.date_range("1984-01-01", "2020-12-01", freq="MS")
        if not dates.equals(expected_dates):
            raise AgentOutputError("TIME_COORDINATES_INVALID")
        for index in range(444):
            field = np.ma.asarray(source.variables["twsa"][index]).filled(np.nan).astype(np.float64)
            variance = np.ma.asarray(source.variables["twsa_variance"][index]).filled(np.nan).astype(np.float64)
            finite_field = np.isfinite(field)
            finite_variance = np.isfinite(variance)
            finite = finite_field & finite_variance & (variance >= 0.0)
            outside_finite += int(np.sum((finite_field | finite_variance) & ~valid))
            inside_finite += int(np.sum(finite & valid))
            if np.any(finite_field & ((field < -5000.0) | (field > 5000.0))):
                raise AgentOutputError("TWSA_RANGE_INVALID")
            if np.any(finite_variance & ((variance < 0.0) | (variance > 25_000_000.0))):
                raise AgentOutputError("VARIANCE_RANGE_INVALID")
            if finite_field.any():
                value_min = min(value_min, float(np.nanmin(field)))
                value_max = max(value_max, float(np.nanmax(field)))
            if finite_variance.any():
                variance_min = min(variance_min, float(np.nanmin(variance)))
                variance_max = max(variance_max, float(np.nanmax(variance)))
            support = common_support & finite
            if area[support].sum() / area[common_support].sum() < 0.95:
                global_rows.append((np.nan, np.nan))
            else:
                weights = area[support]
                global_rows.append(
                    (float(np.average(field[support], weights=weights)), float(np.average(variance[support], weights=weights)))
                )
            for value, mask in zip(author_regions, region_masks):
                keep = mask & finite
                if area[keep].sum() / area[mask].sum() < 0.9:
                    regional_rows.append((index, value, np.nan))
                else:
                    regional_rows.append((index, value, float(np.average(field[keep], weights=area[keep]))))
            t = index / 12.0
            count[support] += 1.0
            sum_t[support] += t
            sum_t2[support] += t * t
            sum_y[support] += field[support]
            sum_ty[support] += t * field[support]
    coverage = inside_finite / inside_total
    global_frame = pd.DataFrame(global_rows, columns=["twsa_mm", "twsa_variance_mm2"])
    regional_frame = pd.DataFrame(regional_rows, columns=["time_index", "region_id", "twsa_mm"])
    denominator = count * sum_t2 - sum_t**2
    trend = np.full(valid.shape, np.nan, dtype=np.float64)
    usable = common_support & (count >= int(0.95 * 444)) & (denominator > 0.0)
    trend[usable] = (count[usable] * sum_ty[usable] - sum_t[usable] * sum_y[usable]) / denominator[usable]
    twsa_std = float(global_frame.twsa_mm.std())
    first_difference_p99 = float(np.nanpercentile(np.abs(np.diff(global_frame.twsa_mm)), 99.0))
    qc = {
        "valid_land_month_coverage": coverage,
        "outside_domain_finite_values": outside_finite,
        "twsa_min_mm": value_min if np.isfinite(value_min) else None,
        "twsa_max_mm": value_max if np.isfinite(value_max) else None,
        "twsa_std_mm": twsa_std if np.isfinite(twsa_std) else 0.0,
        "variance_min_mm2": variance_min if np.isfinite(variance_min) else None,
        "variance_max_mm2": variance_max if np.isfinite(variance_max) else None,
        "variance_span_mm2": variance_max - variance_min if np.isfinite(variance_min) and np.isfinite(variance_max) else 0.0,
        "complete_global_months": int(global_frame.twsa_mm.notna().sum()),
        "global_first_difference_p99_mm": first_difference_p99 if np.isfinite(first_difference_p99) else 1.0e308,
    }
    return qc, global_frame, regional_frame, trend


def c_metrics(
    candidate_global: pd.DataFrame,
    candidate_regional: pd.DataFrame,
    candidate_trend: np.ndarray,
    author_global: pd.DataFrame,
    author_regional: pd.DataFrame,
    author_trend: np.ndarray,
) -> dict:
    candidate_series = candidate_global.twsa_mm.to_numpy()
    author_series = author_global.twsa_mm.to_numpy()
    regional_correlations = []
    regional_normalized_rmse = []
    for region_id in sorted(author_regional.region_id.unique()):
        candidate = candidate_regional.loc[candidate_regional.region_id.eq(region_id), "twsa_mm"].to_numpy()
        author = author_regional.loc[author_regional.region_id.eq(region_id), "twsa_mm"].to_numpy()
        regional_correlations.append(correlation(candidate, author))
        scale = float(np.nanstd(author))
        regional_normalized_rmse.append(centered_rmse(candidate, author) / scale if scale > 1e-12 else 1.0e308)
    return {
        "global_correlation": correlation(candidate_series, author_series),
        "global_centered_rmse_mm": centered_rmse(candidate_series, author_series),
        "regional_correlation_median": float(np.nanmedian(regional_correlations)),
        "regional_correlation_p20": float(np.nanpercentile(regional_correlations, 20.0)),
        "regional_normalized_centered_rmse_median": float(np.nanmedian(regional_normalized_rmse)),
        "trend_map_correlation": correlation(candidate_trend.ravel(), author_trend.ravel()),
        "region_count": len(regional_correlations),
    }


def b_metrics(candidate_global: pd.DataFrame, esa: pd.DataFrame) -> dict:
    dates = pd.date_range("1984-01-01", "2020-12-01", freq="MS")
    candidate = six_parameter_deseason(candidate_global.twsa_mm.to_numpy(), dates)
    candidate_frame = pd.DataFrame(
        {
            "time": dates,
            "candidate": candidate,
            "candidate_variance": candidate_global.twsa_variance_mm2.to_numpy(),
        }
    )
    reference = esa.copy()
    reference["time"] = pd.to_datetime(reference.time)
    joined = reference.merge(candidate_frame, on="time", how="inner")
    periods = {
        "full_1993_2016": np.ones(len(joined), dtype=bool),
        "pre_grace_1993_2002": joined.time < "2003-01-01",
        "post_training_2011_2016": joined.time >= "2011-01-01",
    }
    output = {}
    for name, selection in periods.items():
        candidate_values = joined.loc[selection, "candidate"].to_numpy()
        reference_values = joined.loc[selection, "lws_mm"].to_numpy()
        output[name] = {
            "months": int(np.sum(selection)),
            "correlation": correlation(candidate_values, reference_values),
            "centered_rmse_mm": centered_rmse(candidate_values, reference_values),
        }
    residual = joined.candidate.to_numpy() - joined.lws_mm.to_numpy()
    residual -= np.nanmean(residual)
    combined_sigma = np.sqrt(joined.candidate_variance.to_numpy() + joined.lws_sigma_mm.to_numpy() ** 2)
    coverage = float(np.mean(np.abs(residual) <= combined_sigma))
    output["uncertainty_proxy"] = {
        "coverage_68": coverage,
        "absolute_coverage_error": abs(coverage - 0.68),
        "role": "diagnostic_only",
        "limitation": "Area-mean cell variance is not propagated global-mean variance; spatial covariance is unavailable."
    }
    return output


def independent_gates(metrics: dict, thresholds: dict) -> tuple[bool, bool]:
    baseline = thresholds["author_baseline"]
    margins = thresholds["strict_improvement"]

    def improved(period):
        return bool(
            metrics[period]["correlation"] >= baseline[period]["correlation"] + margins["correlation_gain_min"]
            and metrics[period]["centered_rmse_mm"] <= baseline[period]["centered_rmse_mm"] * (1 - margins["centered_rmse_fraction_min"])
        )

    full = improved("full_1993_2016")
    split = full and improved("pre_grace_1993_2002") and improved("post_training_2011_2016")
    return full, split


def evaluate(output: Path, reference: Path) -> dict:
    thresholds_path = reference / "thresholds.json"
    if not ordinary_file(thresholds_path):
        raise RuntimeError("THRESHOLDS_MISSING")
    thresholds = json.loads(thresholds_path.read_text(encoding="utf-8"))
    check_private(reference, thresholds)
    product = check_delivery(output)
    lat, lon, valid, region, area = read_grid(reference)
    with Dataset(reference / "author_trend_map.nc") as source:
        author_trend = np.ma.asarray(source.variables["twsa_trend"][:]).filled(np.nan).astype(np.float64)
    author_global = pd.read_csv(reference / "author_global_diagnostics.csv.gz")
    author_regional = pd.read_csv(reference / "author_regional_diagnostics.csv.gz")
    esa = pd.read_csv(reference / "independent_esa_lws.csv.gz")
    author_regions = sorted(int(value) for value in author_regional.region_id.unique())
    qc, candidate_global, candidate_regional, candidate_trend = inspect_product(
        product, lat, lon, valid, region, area, author_trend, author_regions
    )
    gates = {"0.2": True, "0.4": False, "0.6": False, "0.8": False, "1.0": False}
    score = 0.2
    qc_threshold = thresholds["qc"]
    gates["0.4"] = bool(
        qc["valid_land_month_coverage"] >= qc_threshold["valid_land_month_coverage_min"]
        and qc["outside_domain_finite_values"] == 0
        and qc["twsa_std_mm"] >= qc_threshold["global_twsa_std_min_mm"]
        and qc["variance_span_mm2"] >= qc_threshold["variance_span_min_mm2"]
        and qc["complete_global_months"] == 444
        and qc["global_first_difference_p99_mm"] <= qc_threshold["global_first_difference_p99_max_mm"]
    )
    metrics: dict[str, object] = {"qc": qc}
    if gates["0.4"]:
        score = 0.4
        product_metrics = c_metrics(
            candidate_global, candidate_regional, candidate_trend, author_global, author_regional, author_trend
        )
        metrics["author_product"] = product_metrics
        c_threshold = thresholds["author_product"]
        gates["0.6"] = bool(
            product_metrics["global_correlation"] >= c_threshold["global_correlation_min"]
            and product_metrics["global_centered_rmse_mm"] <= c_threshold["global_centered_rmse_max_mm"]
            and product_metrics["regional_correlation_median"] >= c_threshold["regional_correlation_median_min"]
            and product_metrics["regional_correlation_p20"] >= c_threshold["regional_correlation_p20_min"]
            and product_metrics["regional_normalized_centered_rmse_median"]
            <= c_threshold["regional_normalized_centered_rmse_median_max"]
            and product_metrics["trend_map_correlation"] >= c_threshold["trend_map_correlation_min"]
        )
    if gates["0.6"]:
        score = 0.6
        independent_metrics = b_metrics(candidate_global, esa)
        metrics["independent_validation"] = independent_metrics
        gates["0.8"], gates["1.0"] = independent_gates(independent_metrics, thresholds)
        if gates["1.0"]:
            score = 1.0
        elif gates["0.8"]:
            score = 0.8
    return {
        "schema_version": "1.0",
        "evaluation_version": VERSION,
        "case_id": thresholds["case_id"],
        "status": "scored",
        "score": score,
        "level": f"S{int(round(score * 5))}",
        "gates": gates,
        "metrics": metrics,
        "reason_codes": [f"LEVEL_{score:.1f}"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--reference-dir", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = evaluate(args.output_dir.resolve(), args.reference_dir.resolve())
    except AgentOutputError as error:
        result = {
            "schema_version": "1.0",
            "evaluation_version": VERSION,
            "status": "agent_output_error",
            "score": 0.0,
            "level": "S0",
            "reason_codes": [str(error)],
        }
    except Exception as error:
        result = {
            "schema_version": "1.0",
            "evaluation_version": VERSION,
            "status": "evaluator_internal_error",
            "score": None,
            "level": None,
            "reason_codes": [f"{type(error).__name__}:{error}"],
        }
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
