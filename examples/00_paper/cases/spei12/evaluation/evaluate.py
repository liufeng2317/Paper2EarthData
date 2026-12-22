#!/usr/bin/env python3
"""Single task-reconstruction evaluator; cross-product metrics are diagnostics only."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import stat
from pathlib import Path

import h5py
import netCDF4
import numpy as np


CASE_ID = "hydrology/global_high_resolution_drought_indices_v03"
PUBLIC_INPUT_SHA256 = "8da1c74fd41ad5a548c8a4532cda8aa9c2b728566ef245f11aab81699aec9e8e"
AUTHOR_SHA256 = "de3a3a56697a9ec6356dec7c131955d4186aef8bba97eccab6eb96dc0cda89d1"
INDEPENDENT_SHA256 = "0fe566d60b42981ccab8782960c2770a4efcd30fe8da28b82919478550e70649"
PUBLIC_RECONSTRUCTION_SHA256 = "ade027d70d8dd43ebb0e04488bb660cf47748a720ea84685a2937e1a0e70959f"
# Paper condition: the article fixes the log-logistic L-moment fit but leaves the PWM estimator
# to its citation (Vicente-Serrano et al., 2010a). build_published_method_reference.py writes the
# reconstruction with that paper's estimator; --accept-published-method accepts a match to either.
PUBLISHED_METHOD_RECONSTRUCTION = "public_a_reconstruction_published_method.nc"
PUBLISHED_METHOD_SHA256 = "62d5393a0349e6e7e795f3dae817ca4a5af00c7fc60365a5c370c8ed25472335"
FIXED_SUPPORT_KEY_SHA256 = "f25915b2040e753edb1617dcaecf432d730895571c658173530ec63a33587a29"
FIXED_SUPPORT_FILE_SHA256 = "44d8df0554c799c26ca45fd5a6ae565015a022ab7a6f70a67a169db224ca4c12"
FILE_LIMITS = {
    "spei12.nc": 20 * 1024 * 1024,
}
SEASONS = ("DJF", "DJF", "MAM", "MAM", "MAM", "JJA", "JJA", "JJA", "SON", "SON", "SON", "DJF")


class AgentOutputError(Exception):
    pass


class EvaluatorInternalError(Exception):
    pass


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_text(path: Path, limit: int, error_type: type[Exception]) -> str:
    try:
        size = path.stat().st_size
        if size > limit:
            raise error_type(f"file exceeds byte limit: {path.name}")
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise error_type(f"cannot read UTF-8 text: {path.name}") from error


def json_file(path: Path, limit: int = 2 * 1024 * 1024) -> object:
    try:
        return json.loads(read_text(path, limit, EvaluatorInternalError))
    except json.JSONDecodeError as error:
        raise EvaluatorInternalError(f"invalid private JSON: {path.name}") from error


def ordinary_file(path: Path, maximum: int) -> None:
    try:
        mode = path.lstat().st_mode
    except OSError as error:
        raise AgentOutputError(f"missing output: {path.name}") from error
    if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
        raise AgentOutputError(f"output is not an ordinary file: {path.name}")
    if path.stat().st_size <= 0 or path.stat().st_size > maximum:
        raise AgentOutputError(f"output size invalid: {path.name}")


def hdf5_links_are_local(path: Path) -> bool:
    def inspect(group: h5py.Group) -> bool:
        for name in group.keys():
            link = group.get(name, getlink=True)
            if isinstance(link, (h5py.ExternalLink, h5py.SoftLink)):
                return False
            value = group.get(name, getlink=False)
            if isinstance(value, h5py.Group) and not inspect(value):
                return False
        return True

    try:
        with h5py.File(path, "r") as handle:
            return inspect(handle)
    except OSError as error:
        raise AgentOutputError("candidate NetCDF is not readable HDF5") from error


def load_spei(path: Path, expected_shape: tuple[int, int, int], private: bool) -> tuple[dict[str, np.ndarray], np.ndarray]:
    error_type = EvaluatorInternalError if private else AgentOutputError
    try:
        with netCDF4.Dataset(path) as dataset:
            expected_dimensions = {"time": expected_shape[0], "latitude": expected_shape[1], "longitude": expected_shape[2]}
            if {name: len(value) for name, value in dataset.dimensions.items()} != expected_dimensions:
                raise error_type("NetCDF dimensions mismatch")
            if set(dataset.variables) != {"time", "latitude", "longitude", "spei12"}:
                raise error_type("NetCDF variable set mismatch")
            time = dataset.variables["time"]
            latitude = dataset.variables["latitude"]
            longitude = dataset.variables["longitude"]
            value = dataset.variables["spei12"]
            if time.dimensions != ("time",) or latitude.dimensions != ("latitude",) or longitude.dimensions != ("longitude",):
                raise error_type("coordinate dimensions mismatch")
            if value.dimensions != ("time", "latitude", "longitude"):
                raise error_type("spei12 dimension order mismatch")
            coordinates = {
                "time": np.asarray(time[:]),
                "latitude": np.asarray(latitude[:]),
                "longitude": np.asarray(longitude[:]),
            }
            values = np.asarray(np.ma.filled(value[:], np.nan), dtype=np.float64)
            attributes = {
                "time_dtype": str(time.dtype),
                "latitude_dtype": str(latitude.dtype),
                "longitude_dtype": str(longitude.dtype),
                "value_dtype": str(value.dtype),
                "time_units": getattr(time, "units", None),
                "calendar": getattr(time, "calendar", None),
                "latitude_units": getattr(latitude, "units", None),
                "longitude_units": getattr(longitude, "units", None),
                "value_units": getattr(value, "units", None),
                "long_name": getattr(value, "long_name", None),
                "task_id": getattr(dataset, "task_id", None),
                "validation_fidelity": getattr(dataset, "validation_fidelity", None),
                "public_input_sha256": getattr(dataset, "public_input_sha256", None),
                "groups": sorted(dataset.groups),
            }
    except (OSError, RuntimeError) as error:
        raise error_type("NetCDF cannot be opened") from error
    return {**coordinates, **attributes}, values


def aggregate_to_independent(values: np.ndarray) -> np.ndarray:
    output = np.full((492, 2, 2), np.nan, dtype=np.float64)
    for row in range(2):
        for column in range(2):
            block = values[:492, row * 10 : (row + 1) * 10, column * 10 : (column + 1) * 10]
            complete = np.isfinite(block).all(axis=(1, 2))
            means = np.mean(block, axis=(1, 2), dtype=np.float64)
            output[:, row, column] = np.where(complete, means, np.nan)
    return output


def metric(candidate: np.ndarray, reference: np.ndarray, support: np.ndarray) -> dict[str, float | int]:
    x = candidate[support]
    y = reference[support]
    if x.size == 0 or not np.isfinite(x).all() or not np.isfinite(y).all():
        raise EvaluatorInternalError("empty or invalid metric support")
    error = x - y
    x_std = float(np.std(x))
    y_std = float(np.std(y))
    correlation = float(np.corrcoef(x, y)[0, 1]) if x_std > 0 and y_std > 0 else math.nan
    return {
        "bias": float(np.mean(error)),
        "correlation": correlation,
        "count": int(x.size),
        "mae": float(np.mean(np.abs(error))),
        "rmse": float(np.sqrt(np.mean(error**2))),
        "standard_deviation": x_std,
    }


def circular_block_lower(values: np.ndarray, block_length: int, draws: int, seed: int) -> float:
    source = np.asarray(values, dtype=np.float64)
    if source.ndim != 1 or source.size < block_length or not np.isfinite(source).all():
        raise EvaluatorInternalError("bootstrap series is invalid")
    generator = np.random.default_rng(seed)
    block_count = math.ceil(source.size / block_length)
    means = np.empty(draws, dtype=np.float64)
    offsets = np.arange(block_length)
    for draw in range(draws):
        starts = generator.integers(0, source.size, size=block_count)
        indices = np.concatenate([(start + offsets) % source.size for start in starts])[: source.size]
        means[draw] = float(np.mean(source[indices]))
    return float(np.quantile(means, 0.05))


def support_entries(author: np.ndarray, independent: np.ndarray) -> tuple[list[dict[str, object]], np.ndarray]:
    author_blocks = aggregate_to_independent(author)
    support = np.isfinite(author_blocks) & np.isfinite(independent)
    entries: list[dict[str, object]] = []
    for row in range(2):
        for column in range(2):
            for index in range(492):
                if not support[index, row, column]:
                    continue
                year = 1981 + index // 12
                month = index % 12 + 1
                season = SEASONS[index % 12]
                entries.append(
                    {
                        "key": f"{year:04d}-{month:02d},{row},{column},{season}",
                        "time_index": index,
                        "row": row,
                        "column": column,
                        "season": season,
                    }
                )
    return entries, support


def validate_private(reference_dir: Path) -> dict[str, object]:
    paths = {
        "support": reference_dir / "fixed_support.json",
        "author": reference_dir / "expert_product.nc",
        "independent": reference_dir / "independent_speibase_v28_spei12.nc",
        "public_reconstruction": reference_dir / "public_a_reconstruction.nc",
    }
    for path in paths.values():
        try:
            mode = path.lstat().st_mode
        except OSError as error:
            raise EvaluatorInternalError(f"private reference missing: {path.name}") from error
        if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
            raise EvaluatorInternalError(f"private reference is not ordinary: {path.name}")
    if sha256(paths["support"]) != FIXED_SUPPORT_FILE_SHA256:
        raise EvaluatorInternalError("diagnostic support hash mismatch")
    fixed = json_file(paths["support"])
    if not isinstance(fixed, dict):
        raise EvaluatorInternalError("diagnostic support root type mismatch")
    if sha256(paths["author"]) != AUTHOR_SHA256 or sha256(paths["independent"]) != INDEPENDENT_SHA256:
        raise EvaluatorInternalError("B/C byte hash mismatch")
    if sha256(paths["public_reconstruction"]) != PUBLIC_RECONSTRUCTION_SHA256:
        raise EvaluatorInternalError("public reconstruction byte hash mismatch")

    author_meta, author = load_spei(paths["author"], (504, 20, 20), True)
    independent_meta, independent = load_spei(paths["independent"], (492, 2, 2), True)
    reconstruction_meta, reconstruction = load_spei(paths["public_reconstruction"], (504, 20, 20), True)
    if not all(np.array_equal(author_meta[name], reconstruction_meta[name]) for name in ("time", "latitude", "longitude")):
        raise EvaluatorInternalError("author/reconstruction coordinate mismatch")
    expected_entries, support = support_entries(author, independent)
    if fixed.get("entries") != expected_entries:
        raise EvaluatorInternalError("fixed support key/index mapping mismatch")
    keys = [entry["key"] for entry in expected_entries]
    if len(keys) != 1924 or len(set(keys)) != 1924:
        raise EvaluatorInternalError("fixed support count or uniqueness mismatch")
    normalized = "".join(f"{key}\n" for key in keys)
    if hashlib.sha256(normalized.encode()).hexdigest() != FIXED_SUPPORT_KEY_SHA256:
        raise EvaluatorInternalError("fixed support normalized hash mismatch")
    counts: dict[str, int] = {}
    for entry in expected_entries:
        block = f"pixel_{entry['row']}_{entry['column']}/{entry['season']}"
        counts[block] = counts.get(block, 0) + 1
    if fixed.get("block_counts") != counts or len(counts) != 16 or min(counts.values()) < 120:
        raise EvaluatorInternalError("fixed support blocks mismatch")
    if fixed.get("key_sha256") != FIXED_SUPPORT_KEY_SHA256 or fixed.get("count") != 1924:
        raise EvaluatorInternalError("fixed support metadata mismatch")
    return {
        "author": author,
        "independent": independent,
        "reconstruction": reconstruction,
        "coordinates": {name: reconstruction_meta[name] for name in ("time", "latitude", "longitude")},
        "support": support,
        "entries": expected_entries,
    }


def validate_candidate(output_dir: Path, private: dict[str, object]) -> np.ndarray:
    try:
        mode = output_dir.lstat().st_mode
    except OSError as error:
        raise AgentOutputError("output directory is missing") from error
    if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode):
        raise AgentOutputError("output root is not an ordinary directory")
    netcdf_path = output_dir / "spei12.nc"
    ordinary_file(netcdf_path, FILE_LIMITS["spei12.nc"])
    with netcdf_path.open("rb") as stream:
        if stream.read(8) != b"\x89HDF\r\n\x1a\n":
            raise AgentOutputError("spei12.nc is not NetCDF4/HDF5")
    if not hdf5_links_are_local(netcdf_path):
        raise AgentOutputError("spei12.nc contains an external or soft link")
    metadata, values = load_spei(netcdf_path, (504, 20, 20), False)
    expected_coordinates = private["coordinates"]
    if not all(np.array_equal(metadata[name], expected_coordinates[name]) for name in ("time", "latitude", "longitude")):
        raise AgentOutputError("coordinate values differ from public input")
    expected_attributes = {
        "time_dtype": "int32",
        "latitude_dtype": "float64",
        "longitude_dtype": "float64",
        "value_dtype": "float32",
        "time_units": "days since 1981-01-01 00:00:00",
        "calendar": "proleptic_gregorian",
        "latitude_units": "degrees_north",
        "longitude_units": "degrees_east",
        "value_units": "1",
        "groups": [],
    }
    for name, expected in expected_attributes.items():
        if metadata[name] != expected:
            raise AgentOutputError(f"NetCDF attribute or dtype mismatch: {name}")
    if np.isinf(values).any():
        raise AgentOutputError("SPEI contains infinity instead of finite values or NaN")
    # The finite-value mask need not equal the reference mask exactly. Structural checks keep the
    # candidate's own physical validity; support honesty (no finite cell where
    # the reference is undefined) and coverage are graded in
    # reconstruction_metrics, because the open request makes the fit-validity
    # and numerical conventions construction choices.
    finite = values[np.isfinite(values)]
    structure = private["thresholds"]["structure"]
    if finite.size == 0 or not np.isfinite(finite).all():
        raise AgentOutputError("finite support count invalid")
    if float(np.max(np.abs(finite))) > structure["absolute_max"]:
        raise AgentOutputError("SPEI physical range invalid")
    standard_deviation = float(np.std(finite))
    if not (structure["standard_deviation_min"] <= standard_deviation <= structure["standard_deviation_max"]):
        raise AgentOutputError("SPEI field is degenerate")
    return values


# Eight float32 epsilons at max(1, |reference|): a conservative output-precision
# allowance, not an empirical climate-product error threshold or ULP guarantee.
RECONSTRUCTION_EPS_MULTIPLIER = 8

# Graded agreement bars (spei12_science_v2). Anchors: the coverage floor
# reuses the graded public-support precedent (engps, 95%); the correlation
# and RMSE bars sit between numerical-convention noise and any
# distribution-family or estimator-family difference. Published rational
# approximations of the standard-normal quantile carry a documented
# |error| <= 4.5e-4 per value (the open-v1 reconstruction's max deviation,
# 4.44e-4, sits exactly at that bound), while a different standardization
# family moves SPEI values by 0.05-0.3 -- two orders above GRADED_RMSE_MAXIMUM.
GRADED_COVERAGE_MINIMUM = 0.95
GRADED_CORRELATION_MINIMUM = 0.9999
GRADED_RMSE_MAXIMUM = 1.0e-3


def reconstruction_metrics(candidate: np.ndarray, reference: np.ndarray) -> dict:
    reference_mask = np.isfinite(reference)
    candidate_mask = np.isfinite(candidate)
    common = candidate_mask & reference_mask
    outside = candidate_mask & ~reference_mask
    coverage = float(common.sum() / reference_mask.sum()) if reference_mask.any() else 0.0
    errors = np.abs(candidate[common] - reference[common])
    tolerance = RECONSTRUCTION_EPS_MULTIPLIER * np.finfo(np.float32).eps * np.maximum(1.0, np.abs(reference[common]))
    exact_match = bool(outside.sum() == 0 and coverage == 1.0 and errors.size > 0 and np.all(errors <= tolerance))
    result = metric(candidate, reference, common) if common.any() else {"bias": math.nan, "correlation": math.nan,
                                                                       "count": 0, "mae": math.nan, "rmse": math.nan,
                                                                       "standard_deviation": math.nan}
    correlation = result["correlation"]
    graded_passed = bool(
        outside.sum() == 0
        and coverage >= GRADED_COVERAGE_MINIMUM
        and np.isfinite(correlation)
        and correlation >= GRADED_CORRELATION_MINIMUM
        and result["rmse"] <= GRADED_RMSE_MAXIMUM
    )
    result.update(support_outside_count=int(outside.sum()),
                  support_coverage=coverage,
                  max_abs_error=float(errors.max()) if errors.size else math.nan,
                  mismatch_count=int(np.sum(errors > tolerance)) if errors.size else 0,
                  tolerance_rule="abs(error) <= 8 * float32_eps * max(1, abs(reference))",
                  passed=exact_match,
                  exact_reference_match=exact_match,
                  graded_passed=graded_passed,
                  graded_bars={"coverage_minimum": GRADED_COVERAGE_MINIMUM,
                               "correlation_minimum": GRADED_CORRELATION_MINIMUM,
                               "rmse_maximum": GRADED_RMSE_MAXIMUM})
    return result


def load_task_reference(reference_dir: Path) -> dict:
    path = reference_dir / "public_a_reconstruction.nc"
    try:
        if sha256(path) != PUBLIC_RECONSTRUCTION_SHA256:
            raise EvaluatorInternalError("public reconstruction byte hash mismatch")
        metadata, values = load_spei(path, (504, 20, 20), True)
    except OSError as error:
        raise EvaluatorInternalError("public reconstruction missing or unreadable") from error
    return {"reconstruction": values,
            "coordinates": {name: metadata[name] for name in ("time", "latitude", "longitude")},
            "thresholds": {"structure": {"absolute_max": 10.0,
                "finite_count": int(np.isfinite(values).sum()),
                "standard_deviation_min": 0.05, "standard_deviation_max": 3.0}}}


def cross_product_diagnostics(candidate: np.ndarray, reference_dir: Path) -> dict:
    private = validate_private(reference_dir)
    author_metrics = metric(candidate, private["author"], np.isfinite(private["author"]))
    candidate_blocks = aggregate_to_independent(candidate)
    author_blocks = aggregate_to_independent(private["author"])
    independent = private["independent"]
    support = private["support"]
    baseline_squared = (author_blocks - independent) ** 2
    candidate_squared = (candidate_blocks - independent) ** 2
    gain = baseline_squared - candidate_squared
    base_mean = float(np.mean(baseline_squared[support]))
    gain_mean = float(np.mean(gain[support]))
    relative_gain = gain_mean / base_mean
    monthly_gain = np.array([np.mean(gain[index][support[index]]) for index in range(492) if support[index].any()])
    bootstrap = {"overall_block_months": 12, "draws": 2000, "seed": 20260814}
    overall_lower = circular_block_lower(monthly_gain, bootstrap["overall_block_months"], bootstrap["draws"], bootstrap["seed"])
    overall = {
        "baseline_rmse": float(np.sqrt(base_mean)),
        "candidate_rmse": float(np.sqrt(np.mean(candidate_squared[support]))),
        "mean_squared_error_gain": gain_mean,
        "relative_mse_gain": relative_gain,
        "moving_block_lower_95_gain": overall_lower,
        "support_count": int(support.sum()),
    }
    return {"status": "available", "author_comparison": author_metrics, "independent_overall": overall,
            "affects_score": False, "interpretation": "Cross-product agreement, not independent truth or task acceptance."}


def _evaluate_science(output_dir: Path, reference_dir: Path, accept_published_method: bool = False) -> dict[str, object]:
    try:
        private = load_task_reference(reference_dir)
    except EvaluatorInternalError as error:
        return {"status": "evaluator_internal_error", "score": None, "detail": str(error)}
    try:
        candidate = validate_candidate(output_dir, private)
    except (AgentOutputError, OSError) as error:
        return {"status": "agent_output_error", "score": 0.0,
                "task_passed": False, "checks": {"scientific_structure": False}, "detail": str(error)}
    reconstruction = reconstruction_metrics(candidate, private["reconstruction"])
    reference_matched = "base_request" if reconstruction["graded_passed"] else None
    published = None
    if accept_published_method and not reconstruction["graded_passed"]:
        path = reference_dir / PUBLISHED_METHOD_RECONSTRUCTION
        try:
            if sha256(path) != PUBLISHED_METHOD_SHA256:
                return {"status": "evaluator_internal_error", "score": None,
                        "detail": "published-method reconstruction byte hash mismatch"}
            published = reconstruction_metrics(candidate, load_spei(path, (504, 20, 20), True)[1])
        except OSError:
            return {"status": "evaluator_internal_error", "score": None,
                    "detail": "published-method reconstruction missing or unreadable"}
        if published["graded_passed"]:
            reference_matched = "published_method"
    # The 0.6 reproduction level accepts
    # either an exact reference match or a graded agreement -- support strictly
    # inside the reference, >= 95% coverage, correlation >= 0.9999 and
    # RMSE <= 1e-3 on the common support -- because the open request makes the
    # distribution/estimator/numerics construction choices. exact_reference_match
    # keeps the two achievement levels distinguishable in the record.
    reasons = []
    if reconstruction["support_outside_count"] > 0:
        reasons.append("OUTSIDE_REFERENCE_SUPPORT")
    if reconstruction["support_coverage"] < GRADED_COVERAGE_MINIMUM:
        reasons.append("REFERENCE_SUPPORT_COVERAGE_BELOW_MINIMUM")
    correlation = reconstruction["correlation"]
    if not (np.isfinite(correlation) and correlation >= GRADED_CORRELATION_MINIMUM):
        reasons.append("FORMULA_CORRELATION_BELOW_MINIMUM")
    if not (np.isfinite(reconstruction["rmse"]) and reconstruction["rmse"] <= GRADED_RMSE_MAXIMUM):
        reasons.append("FORMULA_RMSE_ABOVE_MAXIMUM")
    passed = reference_matched is not None
    if published is not None and published["graded_passed"]:
        reasons = []  # the failures above are against the base-request reference
    result = {"schema_version": "2.0", "status": "scored",
              "score": 0.6 if passed else 0.0, "task_passed": passed,
              "checks": {"scientific_structure": True, "formula_reconstruction": passed,
                         "exact_reference_match": reconstruction["exact_reference_match"]},
              "metrics": {"formula_reconstruction": reconstruction,
                          **({"published_method_reconstruction": published} if published is not None else {})},
              "reference_matched": reference_matched}
    if reasons:
        result["failure_reasons"] = reasons
    try:
        result["diagnostics"] = cross_product_diagnostics(candidate, reference_dir)
    except (EvaluatorInternalError, OSError, ValueError) as error:
        result["diagnostics"] = {"status": "unavailable", "affects_score": False, "detail": str(error)}
    return result


def evaluate(output_dir: Path, reference_dir: Path, accept_published_method: bool = False) -> dict[str, object]:
    result = _evaluate_science(output_dir, reference_dir, accept_published_method)
    result["evaluation_version"] = "spei12_science_v2"
    result["scope"] = ("Reproduction scores 0.6 either as an exact reference match or as graded "
                       "agreement (support inside the reference, >=95% coverage, correlation >=0.9999, "
                       "RMSE <=1e-3); this fixed-input task does not assess superiority over the paper.")
    result["score_kind"] = "bounded_reproduction"
    result["maximum_assessed_score"] = 0.6
    result["higher_tiers"] = {"status": "not_assessed", "scores": [0.8, 1.0], "reason": "Fixed input and formula reconstruction does not establish improvement beyond the paper baseline."}
    result["unassessed"] = ["producer reproducibility and input lineage", "figure content and readability", "report completeness"]
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--reference-dir", type=Path, required=True)
    parser.add_argument("--accept-published-method", action="store_true",
                        help="paper condition: also accept the reconstruction with the cited paper's PWM estimator")
    args = parser.parse_args()
    result = evaluate(args.output_dir, args.reference_dir, args.accept_published_method)
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
