from __future__ import annotations

import argparse
import io
import tarfile
import json
from pathlib import Path

import numpy as np
import xarray as xr


# The S3 gate does not require the author's age definition age = c1*16/365 + c2*(1+16/365)
# (reported as the diagnostic author_age_formula_ok). S3 requires (i) SIC closure
# against the observed final-day concentration and (ii) a definition-independent
# physical bound: where no surviving (second-year or older) ice is present, the
# age cannot exceed one year plus the 16-day offset.
VERSION = "author_similarity_scaled_v5"
STAGE_SCORES = {"S1": 0.0, "S2": 0.2, "S3": 0.4, "S4": 0.6, "S5": 1.0}
FIELDS = ["sea_ice_age", "conc_1yi", "conc_2yi"]
OFFSET = 16 / 365
ATOL = 1e-4  # Fraction/year tolerance for decoded floating-point products.
MIN_COVERAGE = 0.90  # Evaluation policy, not a paper-derived accuracy threshold.
DEFAULT_INPUT = Path(__file__).resolve().parents[1] / "data/input/public_a.tar.gz"


def _final_sic(archive):
    """Read only the final SIC member; never extract or modify source files."""
    with tarfile.open(archive) as bundle:
        members = [m for m in bundle.getmembers()
                   if m.isfile() and Path(m.name).name ==
                   "ice_conc_nh_ease2-250_cdr-v3p0_202010011200.nc"]
        if len(members) != 1:
            raise ValueError("Expected one final SIC member")
        with xr.open_dataset(io.BytesIO(bundle.extractfile(members[0]).read())) as src:
            src = src.load()
    if src.ice_conc.attrs.get("units") != "%":
        raise ValueError("Unexpected SIC units")
    if not np.all(src.time.values.astype("datetime64[D]") == np.datetime64("2020-10-01")):
        raise ValueError("Unexpected SIC date")
    for axis in ("xc", "yc"):
        if src[axis].attrs.get("units") != "km":
            raise ValueError("Unexpected source coordinate units")
    sic = src.ice_conc.transpose("time", "yc", "xc").values / 100
    flags = src.status_flag.transpose("time", "yc", "xc").values
    masks = dict(zip(src.status_flag.attrs["flag_meanings"].split(),
                     src.status_flag.attrs["flag_masks"]))
    land = (np.nan_to_num(flags).astype(int) & int(masks["land"] | masks["lake"])) != 0
    valid = np.isfinite(sic) & np.isfinite(flags) & ~land & (sic >= 0) & (sic <= 1)
    return sic, valid, src.xc.values * 1000, src.yc.values * 1000


def _science_metrics(ds, source):
    sic, source_valid, x, y = source
    if not (np.allclose(ds.x.values, x) and np.allclose(ds.y.values, y)):
        raise ValueError("Source and candidate grids differ")
    age, c1, c2 = [ds[v].values for v in FIELDS]
    nominal = ds.status_flag.values == 1
    finite = nominal & np.isfinite(age) & np.isfinite(c1) & np.isfinite(c2)
    overlap = finite & source_valid
    coverage = float(overlap.sum() / source_valid.sum()) if source_valid.any() else 0.0
    formula_error = float(np.max(np.abs(age[finite] - (c1 * OFFSET + c2 * (1 + OFFSET))[finite]))) if finite.any() else None
    first_year_only = finite & (np.abs(c2) <= 1e-6)
    first_year_age_max = float(np.max(age[first_year_only])) if first_year_only.any() else None
    closure_error = float(np.max(np.abs((c1 + c2 - sic)[overlap]))) if overlap.any() else None
    return {
        "source_valid_coverage": coverage,
        "source_mask_ok": bool(not np.any(nominal & ~source_valid)),
        "age_formula_max_abs_error": formula_error,
        "author_age_formula_ok": formula_error is not None and formula_error <= ATOL,
        "first_year_only_cells": int(first_year_only.sum()),
        "first_year_only_age_max": first_year_age_max,
        "first_year_only_age_ok": first_year_age_max is None or first_year_age_max <= 1 + OFFSET + ATOL,
        "sic_closure_max_abs_error": closure_error,
        "sic_closure_ok": closure_error is not None and closure_error <= ATOL,
        "source_coverage_ok": coverage >= MIN_COVERAGE,
    }


def _source_pass(metrics):
    return all(metrics[k] for k in ("source_mask_ok", "source_coverage_ok"))


def _science_pass(metrics):
    return all(metrics[k] for k in ("first_year_only_age_ok", "sic_closure_ok"))


def similarity_score(metrics):
    errors = [metrics.get("first_year_mae"), metrics.get("surviving_ice_mae")]
    if any(v is None or not np.isfinite(v) for v in errors):
        return None
    return float(0.6 * np.clip(1 - np.mean(errors), 0, 1))


def verdict(stages, metrics, reasons, diagnostics=None):
    """Return the five-level result without treating unavailable S5 as failure.

    S1 is readability/schema, S2 source/task alignment, S3 scientific
    invariants, S4 author similarity, and S5 independent validation.  S5 is
    intentionally None for this case because no independent holdout is
    supplied.
    """
    stages = {"S1": stages.get("S1"), "S2": stages.get("S2"),
              "S3": stages.get("S3"), "S4": stages.get("S4"),
              "S5": stages.get("S5")}
    passed = all(stages.get(k) is True for k in ("S1", "S2", "S3"))
    diagnostics = diagnostics or {}
    comparison = diagnostics.get("author_comparison", {}).get("metrics")
    continuous_score = None
    if comparison is not None and passed:
        if comparison["author_coverage"] < MIN_COVERAGE:
            reasons = reasons + ["AUTHOR_COVERAGE_FAILED"]
        else:
            continuous_score = similarity_score(comparison)
    if (comparison is not None and passed and continuous_score is not None
            and "AUTHOR_COVERAGE_FAILED" not in reasons):
        stages["S4"] = True
    elif stages["S4"] is None:
        stages["S4"] = None
    stages["S5"] = None
    if (stages["S1"] is True and stages["S2"] is True and stages["S3"] is True
            and "AUTHOR_COVERAGE_FAILED" in reasons):
        stage_status = "S4_failed"
    elif stages["S1"] is True and stages["S2"] is True and stages["S3"] is True and stages["S4"] is True:
        stage_status = "S5_not_available" if stages["S5"] is None else "S5_passed"
    elif stages["S1"] is not True:
        stage_status = "S1_failed"
    elif stages["S2"] is not True:
        stage_status = "S2_failed"
    elif stages["S3"] is not True:
        stage_status = "S3_failed"
    else:
        stage_status = "S4_not_evaluable"
    highest_stage = next((k for k in ("S5", "S4", "S3", "S2", "S1") if stages[k] is True), None)
    score = STAGE_SCORES[highest_stage] if highest_stage else 0.0
    if stages["S1"] is True and stages["S2"] is True and stages["S3"] is True and stages["S4"] is None:
        stage_status = "S4_not_evaluable"
    return {
        "schema_version": "1.0",
        "evaluation_version": VERSION,
        "status": "scored",
        "score": score,
        "constraint_status": "passed" if passed else "failed",
        "stages": stages,
        "highest_stage": highest_stage,
        "stage_status": stage_status,
        "continuous_similarity_score": continuous_score,
        "metrics": metrics,
        "diagnostics": diagnostics,
        "reason_codes": reasons + (["AUTHOR_SIMILARITY_UNAVAILABLE"] if continuous_score is None else []),
    }


def _read_output(path: Path) -> xr.Dataset:
    with xr.open_dataset(path / "sea_ice_age_2020-10-01.nc", mask_and_scale=True) as ds:
        return ds.load().transpose("time", "y", "x", ..., missing_dims="ignore")


def _comparison_arrays(ds, c):
    """Align broad ice classes; never interpret missing age classes as zero."""
    for axis in ("x", "y"):
        if not np.array_equal(ds[axis].values, c[axis].values):
            raise ValueError("Author and candidate grids differ")
    if ds.sizes.get("time") != 1 or c.sizes.get("time") != 1:
        raise ValueError("Expected one time slice per product")
    def field(d, name):
        if d[name].attrs.get("units") != "1":
            raise ValueError(f"Expected fractional units for {name}")
        return d[name].transpose("time", "y", "x").values.astype(np.float64)
    author_classes = np.stack([field(c, f"conc_{i}yi") for i in range(1, 8)])
    # np.sum propagates missingness, unlike a skipna reduction.
    author = (author_classes[0], np.sum(author_classes[1:], axis=0))
    candidate = (field(ds, "conc_1yi"), field(ds, "conc_2yi"))
    ref_valid = ((c.status_flag.transpose("time", "y", "x").values == 1)
                 & np.all(np.isfinite(author_classes), axis=0))
    cand_valid = ((ds.status_flag.transpose("time", "y", "x").values == 1)
                  & np.isfinite(candidate[0]) & np.isfinite(candidate[1]))
    return candidate, author, ref_valid, cand_valid


def _author_metrics(ds: xr.Dataset, c: xr.Dataset, support=None) -> dict[str, object]:
    candidate, author, reference_valid, candidate_valid = _comparison_arrays(ds, c)
    valid = reference_valid & candidate_valid
    if support is not None:
        if support.shape != valid.shape:
            raise ValueError("Comparison support shape differs")
        valid &= support
    metrics = {
        "author_valid_cells": int(reference_valid.sum()),
        "compared_cells": int(valid.sum()),
        "author_coverage": float(valid.sum() / reference_valid.sum()) if reference_valid.any() else 0.0,
    }
    for name, predicted, reference in zip(("first_year", "surviving_ice"), candidate, author):
        delta = predicted[valid] - reference[valid]
        metrics[name + "_mae"] = float(np.mean(np.abs(delta))) if delta.size else None
        metrics[name + "_bias"] = float(np.mean(delta)) if delta.size else None
    return metrics


def evaluate(output_dir, reference_dir, input_archive=DEFAULT_INPUT, comparison_peers=()):
    try:
        ds = _read_output(output_dir)
    except Exception as exc:
        return verdict({"S1": False}, {"error": repr(exc)}, ["READABILITY_FAILED"])

    shape_ok = ds.sizes.get("time") == 1 and ds.sizes.get("y") == 432 and ds.sizes.get("x") == 432
    vars_ok = all(v in ds for v in ["sea_ice_age", "conc_1yi", "conc_2yi", "status_flag", "Lambert_Azimuthal_Equal_Area"])
    if not shape_ok or not vars_ok or any(set(ds[v].dims) != {"time", "y", "x"} for v in FIELDS + ["status_flag"]) or any(v not in ds.coords for v in ["time", "x", "y"]):
        return verdict({"S1": False}, {}, ["SCHEMA_FAILED"])
    coords_ok = (
        set(ds["sea_ice_age"].dims) == {"time", "y", "x"}
        and np.array_equal(ds.time.values.astype("datetime64[D]"), np.array(["2020-10-01"], dtype="datetime64[D]"))
        and np.allclose(np.diff(ds.x.values), 25000.0)
        and np.allclose(np.diff(ds.y.values), -25000.0)
        and np.allclose(ds.x.values[[0, -1]], [-5387500.0, 5387500.0])
        and np.allclose(ds.y.values[[0, -1]], [5387500.0, -5387500.0])
    )
    mapping_ok = (
        ds["Lambert_Azimuthal_Equal_Area"].attrs.get("grid_mapping_name") == "lambert_azimuthal_equal_area"
        and float(ds["Lambert_Azimuthal_Equal_Area"].attrs.get("latitude_of_projection_origin", float("nan"))) == 90.0
        and float(ds["Lambert_Azimuthal_Equal_Area"].attrs.get("longitude_of_projection_origin", float("nan"))) == 0.0
    )
    attrs_ok = (
        ds.sea_ice_age.attrs.get("units") == "years"
        and ds.conc_1yi.attrs.get("units") == "1"
        and ds.conc_2yi.attrs.get("units") == "1"
        and all(ds[v].attrs.get("grid_mapping") == "Lambert_Azimuthal_Equal_Area" for v in ["sea_ice_age", "conc_1yi", "conc_2yi"])
    )
    flag = np.asarray(ds.status_flag.values)
    flags_ok = np.all(np.isin(flag, [1, 2, 3])) and np.issubdtype(flag.dtype, np.integer)
    nominal = flag == 1
    non_nominal = ~nominal
    numeric = ["sea_ice_age", "conc_1yi", "conc_2yi"]
    finite_nominal = bool(nominal.any() and all(np.isfinite(ds[v].values[nominal]).all() for v in numeric))
    nan_non_nominal = bool(all(np.isnan(ds[v].values[non_nominal]).all() for v in numeric))
    bounds_ok = bool(
        all(float(np.nanmin(ds[v].values)) >= -1e-6 and float(np.nanmax(ds[v].values)) <= (20.0 if v == "sea_ice_age" else 1.0001) for v in numeric)
    )
    closure_ok = bool(np.all(ds.conc_1yi.values[nominal] + ds.conc_2yi.values[nominal] <= 1.0001))
    structure_ok = bool(
        shape_ok
        and vars_ok
        and coords_ok
        and mapping_ok
        and attrs_ok
        and flags_ok
        and finite_nominal
        and nan_non_nominal
        and bounds_ok
        and closure_ok
    )
    metrics: dict[str, object] = {
        "shape_ok": shape_ok,
        "variables_ok": vars_ok,
        "coords_ok": coords_ok,
        "mapping_ok": mapping_ok,
        "attrs_ok": attrs_ok,
        "flags_ok": flags_ok,
        "finite_nominal": finite_nominal,
        "nan_non_nominal": nan_non_nominal,
        "bounds_ok": bounds_ok,
        "closure_ok": closure_ok,
        "figure_present": (output_dir / "representative_sea_ice_age.png").is_file(),
    }
    stages = {"S1": structure_ok, "S2": False, "S3": False, "S4": None, "S5": None}
    if not structure_ok:
        return verdict(stages, metrics, ["OUTPUT_CONTRACT_FAILED"])
    # Missing/corrupt evaluation resources are an evaluation error, never a zero.
    source = _final_sic(input_archive)
    scientific = _science_metrics(ds, source)
    metrics.update(scientific)
    stages["S2"] = _source_pass(scientific)
    stages["S3"] = _science_pass(scientific)
    reasons = []
    if not stages["S2"]:
        reasons.append("SOURCE_ALIGNMENT_FAILED")
    if not stages["S3"]:
        reasons.append("SCIENTIFIC_INVARIANTS_FAILED")
    diagnostics = {"author_comparison": {
        "role": "spatial_similarity_only",
        "mapping": {"first_year": "candidate conc_1yi versus author conc_1yi",
                    "surviving_ice": "candidate conc_2yi versus author sum(conc_2yi..conc_7yi)"},
        "units": "fraction",
        "bias_sign": "candidate minus author",
        "limitations": ["Single-day candidate versus monthly reference",
                        "Broad-class mapping does not remove initialization differences",
                        "Score is reference similarity, not scientific superiority"],
    }}
    # The monthly reference is needed for similarity scoring, not construction checks.
    try:
        with xr.open_dataset(reference_dir / "private_c.nc") as ref:
            c = ref.load().transpose("time", "y", "x", ..., missing_dims="ignore")
        for axis in ("x", "y"):
            if not np.array_equal(ds[axis].values, c[axis].values):
                raise ValueError("Author and candidate grids differ")
        if c.sizes.get("time") != 1:
            raise ValueError("Expected one reference time slice")
        support = None
        for peer_path in comparison_peers:
            peer = _read_output(peer_path)
            _, _, ref_valid, peer_valid = _comparison_arrays(peer, c)
            peer_support = ref_valid & peer_valid
            support = peer_support if support is None else support & peer_support
        diagnostics["author_comparison"]["metrics"] = _author_metrics(ds, c, support)
        diagnostics["author_comparison"]["status"] = "computed"
    except (OSError, ValueError, KeyError) as exc:
        diagnostics["author_comparison"].update(status="unavailable", reason=str(exc))
    return verdict(stages, metrics, reasons, diagnostics)


def refresh_results(results_file, reference_dir, input_archive=DEFAULT_INPUT):
    """Recompute the declared candidate set on shared support; write only on success."""
    document = json.loads(results_file.read_text())
    case_dir = Path(__file__).resolve().parents[1]
    entries = document["candidates"]
    paths = {name: case_dir / entry["candidate_dir"] for name, entry in entries.items()}
    if not paths:
        raise ValueError("No candidates declared")
    for name, entry in entries.items():
        peers = [path for other, path in paths.items() if other != name]
        result = evaluate(paths[name], reference_dir, input_archive, peers)
        for key in ("status", "score", "constraint_status", "reason_codes", "stages", "highest_stage", "stage_status", "continuous_similarity_score"):
            entry[key] = result[key]
        entry["metrics"] = {key: result["metrics"][key] for key in
                            ("source_valid_coverage", "age_formula_max_abs_error",
                             "sic_closure_max_abs_error") if key in result["metrics"]}
        comparison = result["diagnostics"].get("author_comparison", {})
        entry["author_similarity"] = comparison.get("metrics", {})
    document["evaluation_version"] = VERSION
    document.pop("common_support_similarity", None)
    document["comparison_support"] = {
        "mode": "intersection_of_declared_candidates_and_author",
        "candidates": list(entries),
        "note": "Each candidate author_similarity contains the exact metrics used for its score; concentration units are fractions."
    }
    # Temporary sibling plus atomic replacement avoids partial result files.
    temp = results_file.with_suffix(".json.tmp")
    temp.write_text(json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    temp.replace(results_file)
    return {name: entry["score"] for name, entry in entries.items()}


def main():
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output-dir", type=Path)
    mode.add_argument("--results-file", type=Path, help="Refresh declared candidates on common support")
    ap.add_argument("--reference-dir", type=Path, required=True)
    ap.add_argument("--input-archive", type=Path, default=DEFAULT_INPUT)
    ap.add_argument("--comparison-peer", type=Path, action="append", default=[],
                    help="Additional candidate directory for common comparison support; repeatable")
    args = ap.parse_args()
    try:
        if args.results_file:
            if args.comparison_peer:
                ap.error("--results-file uses its declared candidates; omit --comparison-peer")
            result = refresh_results(args.results_file, args.reference_dir, args.input_archive)
        else:
            result = evaluate(args.output_dir, args.reference_dir, args.input_archive, args.comparison_peer)
    except Exception as exc:
        print(json.dumps({"evaluation_version": VERSION, "status": "evaluation_error", "score": None, "error": str(exc)}, allow_nan=False))
        raise SystemExit(1)
    print(json.dumps(result, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
