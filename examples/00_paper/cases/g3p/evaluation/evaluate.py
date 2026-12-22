"""Evaluate the G3P groundwater anomaly reproduction.

The product is fixed by the article's Eq. (1),
GWSA = TWS - SWS - SWE - RZSM - Glacier, applied to the supplied filtered
components.  The evaluator recomputes this difference R from the component
files itself and judges the candidate against it:

* G1 coverage: the candidate is finite on at least 99 % of the official
  product's finite cell-months.
* G2 formula: after removing each cell's time mean over the common months,
  the RMSE between candidate and R is at most 0.01 mm.
* G3 own construction: on the cells where R and the official product differ by
  more than 5 mm RMS over time, the candidate is closer to R than to the
  official product.

Score: 0.6 when the structure check and G1-G3 pass, 0.4 when only the
structure check passes, 0.0 otherwise.  The official G3P product is a
reproduction reference, not an independent truth set; its comparison metrics
are still reported.  In-situ well checks remain bounded sanity evidence and
never change the score.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
try:
    import xarray as xr
except ModuleNotFoundError:  # Keep the evaluator's result contract usable on minimal hosts.
    xr = None  # type: ignore[assignment]


CASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_CANDIDATE = (
    CASE_DIR
    / "evaluation"
    / "evaluation_results"
    / "candidates"
    / "codex"
    / "reconstructed_gwsa_g3p_200204_202309_monthly_05_degree.nc"
)
DEFAULT_REFERENCE = (
    CASE_DIR
    / "data"
    / "input"
    / "G3P_v1.12"
    / "GWSA"
    / "gwsa_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc"
)
DEFAULT_OUTPUT = CASE_DIR / "evaluation" / "evaluation_results" / "results.json"
CANDIDATES_ROOT = CASE_DIR / "evaluation" / "evaluation_results" / "candidates"

EXPECTED_START = np.datetime64("2002-04-01")
EXPECTED_END = np.datetime64("2023-09-01")
EXPECTED_TIME_COUNT = 225  # Sparse months actually supplied by the official G3P reference.
ALLOWED_CANDIDATE_TIME_COUNTS = {225, 258}
EXPECTED_LAT_COUNT = 360
EXPECTED_LON_COUNT = 720

EVALUATOR_VERSION = "g3p_reproduction_evaluation_v2"
# Components of the article's Eq. (1): (variable, directory, file name, sign).
# The directories sit beside the official GWSA directory under G3P_v1.12/.
COMPONENTS = (
    ("tws", "TWS", "tws_g3p_200204_202309_monthly_05_degree_costg_gravis.nc", 1.0),
    ("sws", "SWS", "sws_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc", -1.0),
    ("swe", "SWE", "swe_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc", -1.0),
    ("rzsm", "RZSM", "rzsm_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc", -1.0),
    ("glacier", "Glacier", "glacier_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc", -1.0),
)
G1_MIN_COVERAGE = 0.99  # fraction of the official product's finite cell-months
G2_MAX_RMSE_MM = 0.01  # numerical tolerance (float32 storage gives ~5e-5 mm)
G3_CELL_MIN_RMS_MM = 5.0  # cells where R and the official product differ (RMS over time)


def _json_number(value: Any) -> int | float | None:
    if value is None:
        return None
    value = float(value)
    return value if np.isfinite(value) else None


def _find_variable(ds: xr.Dataset, preferred: str = "gwsa") -> xr.DataArray:
    if preferred in ds.data_vars:
        return ds[preferred]
    candidates = [name for name, value in ds.data_vars.items() if value.ndim >= 3]
    if len(candidates) == 1:
        return ds[candidates[0]]
    raise ValueError(f"Could not identify a unique groundwater variable in {list(ds.data_vars)}")


def _normalise_dims(data: xr.DataArray) -> xr.DataArray:
    aliases = {"latitude": "lat", "longitude": "lon", "time_counter": "time"}
    rename = {old: new for old, new in aliases.items() if old in data.dims and new not in data.dims}
    if rename:
        data = data.rename(rename)
    required = {"time", "lat", "lon"}
    missing = required.difference(data.dims)
    if missing:
        raise ValueError(f"Groundwater variable is missing dimensions: {sorted(missing)}")
    data = data.transpose("time", "lat", "lon")
    # The reconstruction uses the first day of each month while the official
    # G3P file uses the sixteenth day.  The scientific product is monthly, so
    # compare year-month keys rather than exact day-of-month timestamps.
    month_keys = data.time.values.astype("datetime64[M]").astype("datetime64[ns]")
    if len(np.unique(month_keys)) != len(month_keys):
        raise ValueError("Time axis contains duplicate year-month keys")
    return data.assign_coords(time=month_keys)


def _structural_check(data: xr.DataArray, path: Path, *, strict: bool = True) -> dict[str, Any]:
    result: dict[str, Any] = {
        "path": str(path),
        "variable": data.name,
        "dimensions": {key: int(value) for key, value in data.sizes.items()},
        "units": data.attrs.get("units"),
        "checks": {},
    }
    times = np.asarray(data.time.values)
    result["time_start"] = str(times[0])[:10] if len(times) else None
    result["time_end"] = str(times[-1])[:10] if len(times) else None
    result["checks"]["has_required_dimensions"] = bool(set(data.dims) >= {"time", "lat", "lon"})
    expected_shape = (
        bool(data.sizes.get("time") in ALLOWED_CANDIDATE_TIME_COUNTS)
        and data.sizes.get("lat") == EXPECTED_LAT_COUNT
        and data.sizes.get("lon") == EXPECTED_LON_COUNT
    )
    expected_time_range = (
        bool(len(times) > 0 and times[0] == EXPECTED_START and times[-1] == EXPECTED_END)
    )
    units_are_mm = str(data.attrs.get("units", "")).lower() in {"mm", "millimeter", "millimetre"}
    if strict:
        result["checks"]["expected_shape"] = expected_shape
        result["checks"]["expected_time_range"] = expected_time_range
        result["checks"]["units_are_mm"] = units_are_mm
    else:
        # The official file is a sparse monthly reference and does not carry a
        # units attribute.  Its role here is to supply comparison values.
        result["checks"]["reference_grid"] = bool(
            data.sizes.get("lat") == EXPECTED_LAT_COUNT
            and data.sizes.get("lon") == EXPECTED_LON_COUNT
        )
    result["finite_values"] = int(np.isfinite(data.values).sum()) if strict else None
    result["checks"]["has_finite_values"] = (
        result["finite_values"] is None or result["finite_values"] > 0
    )
    result["passed"] = all(result["checks"].values())
    return result


def _compare(candidate: xr.DataArray, reference: xr.DataArray) -> dict[str, Any]:
    common_time_keys = np.intersect1d(candidate.time.values, reference.time.values)
    if not len(common_time_keys):
        raise ValueError("Candidate and reference have no common year-month keys")
    count = 0
    difference_sum = 0.0
    squared_sum = 0.0
    absolute_sum = 0.0
    common_months_with_values = 0
    common_lat_count = common_lon_count = 0
    # Read one month at a time. The two NetCDF files are large enough that
    # loading both full cubes can exhaust the evaluation host's memory.
    for month in common_time_keys:
        candidate_month, reference_month = xr.align(
            candidate.sel(time=month), reference.sel(time=month), join="inner"
        )
        candidate_values = np.asarray(candidate_month.values, dtype=float)
        reference_values = np.asarray(reference_month.values, dtype=float)
        valid = np.isfinite(candidate_values) & np.isfinite(reference_values)
        if valid.any():
            values = candidate_values[valid] - reference_values[valid]
            count += int(values.size)
            difference_sum += float(values.sum())
            squared_sum += float(np.square(values).sum())
            absolute_sum += float(np.abs(values).sum())
            common_months_with_values += 1
            common_lat_count = int(candidate_month.sizes.get("lat", 0))
            common_lon_count = int(candidate_month.sizes.get("lon", 0))
    if count == 0:
        raise ValueError("Candidate and reference have no common finite cells")
    common_times = len(common_time_keys)
    expected_fraction = common_months_with_values / EXPECTED_TIME_COUNT
    return {
        "common_time_count": common_times,
        "common_months_with_finite_support": common_months_with_values,
        "common_time_start": str(common_time_keys[0])[:10],
        "common_time_end": str(common_time_keys[-1])[:10],
        "common_lat_count": common_lat_count,
        "common_lon_count": common_lon_count,
        "common_valid_spatiotemporal_pairs": count,
        "common_time_fraction_of_expected": _json_number(expected_fraction),
        "global_mean_difference_mm": _json_number(difference_sum / count),
        "bias_mm": _json_number(difference_sum / count),
        "rmse_mm": _json_number(np.sqrt(squared_sum / count)),
        "mae_mm": _json_number(absolute_sum / count),
        "comparison_reference_role": "reproduction_reference_shared_lineage",
    }


def component_paths(components_root: Path) -> dict[str, Path]:
    return {variable: components_root / directory / name for variable, directory, name, _ in COMPONENTS}


def _same_axis(left: Any, right: Any) -> bool:
    left = np.asarray(left, dtype=float)
    right = np.asarray(right, dtype=float)
    return left.shape == right.shape and bool(np.allclose(left, right, rtol=0.0, atol=1e-4))


def component_residual(components_root: Path, reference: xr.DataArray) -> np.ndarray:
    """R = TWS - SWS - SWE - RZSM - Glacier on the official product's months, grid and mask.

    TWS, SWS and the official GWSA carry the 225 sparse GRACE months; SWE, RZSM
    and Glacier carry 258 months on the same day-16 axis.  Each component is
    selected on the official year-month keys and must share the official grid.
    """
    months = reference.time.values
    residual: np.ndarray | None = None
    for (variable, _directory, _name, sign), path in zip(COMPONENTS, component_paths(components_root).values()):
        with xr.open_dataset(path) as ds:
            if variable not in ds.data_vars:
                raise ValueError(f"Component {path.name} has no variable {variable!r}")
            data = _normalise_dims(ds[variable])
            units = str(data.attrs.get("units", "")).lower()
            if units not in {"mm", "millimeter", "millimetre"}:
                raise ValueError(f"Component {variable} has units {units!r}, expected mm")
            if not (_same_axis(data.lat.values, reference.lat.values) and _same_axis(data.lon.values, reference.lon.values)):
                raise ValueError(f"Component {variable} is not on the official product's grid")
            missing = np.setdiff1d(months, data.time.values)
            if missing.size:
                raise ValueError(f"Component {variable} lacks {missing.size} official months")
            values = np.asarray(data.sel(time=months).values, dtype=np.float64)
        if residual is None:
            residual = values if sign > 0 else -values
        elif sign > 0:
            np.add(residual, values, out=residual)
        else:
            np.subtract(residual, values, out=residual)
        del values
    assert residual is not None
    return residual


def align_candidate(candidate: xr.DataArray, reference: xr.DataArray) -> np.ndarray:
    """Candidate values on the official months and grid; absent months or cells become NaN."""
    aligned = candidate.reindex(time=reference.time.values)
    aligned = aligned.reindex(
        lat=reference.lat.values, lon=reference.lon.values, method="nearest", tolerance=1e-3
    )
    return np.asarray(aligned.values, dtype=np.float64)


def _anomalies(values: np.ndarray, valid: np.ndarray) -> np.ndarray:
    """Remove each cell's time mean over the valid months (axis 0); invalid entries become NaN."""
    out = np.where(valid, values, np.nan)
    count = valid.sum(axis=0)
    total = np.nansum(out, axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(count > 0, total / count, np.nan)
    out -= mean
    return out


def _rms(values: np.ndarray) -> float | None:
    finite = np.isfinite(values)
    if not finite.any():
        return None
    return float(np.sqrt(np.mean(np.square(values[finite]))))


def formula_gates(candidate: np.ndarray, residual: np.ndarray, official: np.ndarray) -> dict[str, Any]:
    """G1-G3 on arrays shaped (time, lat, lon) on the official axes."""
    official_finite = np.isfinite(official)
    official_count = int(official_finite.sum())
    candidate_finite = np.isfinite(candidate)
    covered = int((candidate_finite & official_finite).sum())
    g1_value = covered / official_count if official_count else 0.0
    g1_pass = bool(official_count > 0 and g1_value >= G1_MIN_COVERAGE)

    # Work on the cells that carry official values at all (land) to avoid full-grid copies.
    support = official_finite & np.isfinite(residual)  # official months and mask
    cells = support.any(axis=0)
    cand = candidate[:, cells]
    res = residual[:, cells]
    off = official[:, cells]
    support = support[:, cells]
    common = support & np.isfinite(cand)

    # G2: candidate vs R, both anomalies over the common months of each cell.
    cand_a = _anomalies(cand, common)
    res_a = _anomalies(res, common)
    off_a = _anomalies(off, common)
    common_count = int(common.sum())
    g2_value = _rms(cand_a - res_a) if common_count else None
    g2_pass = bool(g2_value is not None and g2_value <= G2_MAX_RMSE_MM)

    # G3: cells where R and the official product differ by more than 5 mm RMS over
    # time (a property of R and the official product only, so the selection does
    # not depend on the candidate).
    res_s = _anomalies(res, support)
    off_s = _anomalies(off, support)
    with np.errstate(invalid="ignore"):
        cell_rms = np.sqrt(np.nanmean(np.square(res_s - off_s), axis=0)) if support.any() else np.zeros(0)
    del res_s, off_s
    g3_cells = np.isfinite(cell_rms) & (cell_rms > G3_CELL_MIN_RMS_MM)
    g3_cell_count = int(g3_cells.sum())
    g3_to_r = _rms((cand_a - res_a)[:, g3_cells]) if g3_cell_count else None
    g3_to_official = _rms((cand_a - off_a)[:, g3_cells]) if g3_cell_count else None
    g3_pass = bool(g3_to_r is not None and g3_to_official is not None and g3_to_r < g3_to_official)

    return {
        "residual_definition": "R = TWS - SWS - SWE - RZSM - Glacier from the supplied G3P v1.12 component files, on the official product's months and finite mask",
        "anomaly_convention": "each cell's time mean over the common finite months is removed from candidate, R and the official product before G2/G3",
        "official_finite_cell_months": official_count,
        "candidate_finite_on_official_cell_months": covered,
        "common_cell_months": common_count,
        "residual_vs_official_rmse_mm": _rms(res_a - off_a) if common_count else None,
        "G1": {
            "name": "coverage",
            "value": _json_number(g1_value),
            "threshold": G1_MIN_COVERAGE,
            "rule": "candidate finite on >= 99 % of the official product's finite cell-months",
            "passed": g1_pass,
        },
        "G2": {
            "name": "formula",
            "value_rmse_mm": _json_number(g2_value),
            "threshold_mm": G2_MAX_RMSE_MM,
            "rule": "RMSE(candidate, R) <= 0.01 mm after removing each cell's time mean over the common months",
            "passed": g2_pass,
        },
        "G3": {
            "name": "own_construction",
            "cell_count": g3_cell_count,
            "cell_threshold_rms_mm": G3_CELL_MIN_RMS_MM,
            "rmse_to_residual_mm": _json_number(g3_to_r),
            "rmse_to_official_mm": _json_number(g3_to_official),
            "rule": "on cells where R and the official product differ by > 5 mm RMS over time, RMSE(candidate, R) < RMSE(candidate, official)",
            "passed": g3_pass,
        },
        "passed": bool(g1_pass and g2_pass and g3_pass),
    }


def evaluate(
    candidate_path: Path,
    reference_path: Path,
    output_path: Path,
    components_root: Path | None = None,
) -> dict[str, Any]:
    if xr is None:
        return _blocked(
            "EVALUATOR_DEPENDENCY_MISSING",
            reference_path,
            output_path,
            detail="Install xarray with a NetCDF backend in the evaluation environment; do not modify the shared construction environment.",
        )
    if not candidate_path.is_file():
        return _blocked("CANDIDATE_NOT_FOUND", candidate_path, output_path)
    if not reference_path.is_file():
        return _blocked("REFERENCE_NOT_FOUND", reference_path, output_path)
    # The components sit beside the official GWSA directory (G3P_v1.12/<COMPONENT>/).
    components_root = components_root or reference_path.parent.parent
    for path in component_paths(components_root).values():
        if not path.is_file():
            return _blocked("REFERENCE_NOT_FOUND", path, output_path)
    gates: dict[str, Any] | None = None
    try:
        with xr.open_dataset(candidate_path) as candidate_ds, xr.open_dataset(reference_path) as reference_ds:
            candidate = _normalise_dims(_find_variable(candidate_ds))
            reference = _normalise_dims(_find_variable(reference_ds))
            candidate_structure = _structural_check(candidate, candidate_path)
            reference_structure = _structural_check(reference, reference_path, strict=False)
            comparison = _compare(candidate, reference)
            if candidate_structure["passed"]:
                residual = component_residual(components_root, reference)
                official = np.asarray(reference.values, dtype=np.float64)
                candidate_values = align_candidate(candidate, reference)
                gates = formula_gates(candidate_values, residual, official)
                del residual, official, candidate_values
    except Exception as exc:  # Keep evaluator failures explicit and machine-readable.
        return _blocked("EVALUATOR_ERROR", reference_path, output_path, detail=str(exc))

    structural_pass = bool(candidate_structure["passed"])
    gates_pass = bool(gates is not None and gates["passed"])
    if structural_pass and gates_pass:
        score, level, status = 0.6, "S3", "scored"
    elif structural_pass:
        score, level, status = 0.4, "S2", "scored"
    else:
        score, level, status = 0.0, "S0", "failed_structural_contract"
    result = {
        "schema_version": EVALUATOR_VERSION,
        "evaluator_version": EVALUATOR_VERSION,
        "case_id": "g3p_groundwater_product",
        "candidate": candidate_path.parent.name,
        "run": candidate_path.parent.name,
        "evaluator": "evaluate.py",
        "status": status,
        "score": score,
        "score_level": level,
        "score_definition": "0.6 when the structure check and G1-G3 (coverage, Eq. (1) formula against R recomputed from the supplied components, own construction) pass; 0.4 when only the structure check passes; 0.0 otherwise. 0.6 is the ceiling: the product is fixed by its inputs; it is not an independent-accuracy or superiority score.",
        "reference_bundle": "local_public_g3p_v1.12_reference",
        "components_root": str(components_root),
        "structural_check": candidate_structure,
        "reference_structural_check": reference_structure,
        "formula_gates": gates if gates is not None else {"status": "not_evaluated", "reason": "structure check failed", "passed": False},
        "official_product_comparison": comparison,
        "independent_sanity_check": {
            "status": "not_scored",
            "reason": "In-situ well observations require record-specific sign, scale, and temporal handling; they cannot be converted to global GWSA millimetres by this evaluator.",
        },
        "interpretation": "The score judges the candidate against R = TWS - SWS - SWE - RZSM - Glacier from the supplied components (article Eq. (1)). Official-product agreement is reported as a reproduction diagnostic only: the official product filters the sum of the components, while the supplied inputs are filtered one by one.",
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return result


def _blocked(reason: str, path: Path, output_path: Path, detail: str | None = None) -> dict[str, Any]:
    result = {
        "schema_version": EVALUATOR_VERSION,
        "evaluator_version": EVALUATOR_VERSION,
        "case_id": "g3p_groundwater_product",
        "candidate": "codex",
        "status": "blocked",
        "score": None,
        "score_level": None,
        "reason_codes": [reason],
        "path": str(path),
        "detail": detail,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, default=None)
    parser.add_argument("--reference", type=Path, default=DEFAULT_REFERENCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--components-root",
        type=Path,
        default=None,
        help="Directory holding TWS/SWS/SWE/RZSM/Glacier (default: the parent of the reference's GWSA directory).",
    )
    args = parser.parse_args()
    args.reference = args.reference or DEFAULT_REFERENCE
    args.output = args.output or DEFAULT_OUTPUT
    if args.candidate is not None:
        result = evaluate(args.candidate, args.reference, args.output, args.components_root)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("status") == "scored" else 2

    candidate_paths = sorted(
        path / "reconstructed_gwsa_g3p_200204_202309_monthly_05_degree.nc"
        for path in CANDIDATES_ROOT.iterdir()
        if path.is_dir()
        and (path / "reconstructed_gwsa_g3p_200204_202309_monthly_05_degree.nc").is_file()
    ) if CANDIDATES_ROOT.is_dir() else []
    if not candidate_paths:
        result = evaluate(DEFAULT_CANDIDATE, args.reference, args.output, args.components_root)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("status") == "scored" else 2

    candidates = {}
    for candidate_path in candidate_paths:
        temporary_output = Path("/tmp") / f"g3p_evaluation_{candidate_path.parent.name}.json"
        candidates[candidate_path.parent.name] = evaluate(
            candidate_path, args.reference, temporary_output, args.components_root
        )
    payload = {
        "schema_version": EVALUATOR_VERSION,
        "case_id": "g3p_groundwater_product",
        "evaluator": "evaluate.py",
        "reference": str(args.reference),
        "candidates": candidates,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if all(item.get("status") == "scored" for item in candidates.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
