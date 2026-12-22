"""Private cumulative evaluator for the 36-station enGPS-IWV v0.3 Case."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib.image as mpimg
import numpy as np
import pandas as pd


DELIVERABLES = {
    "engps_iwv_product.csv",
    "process_data.py",
    "processing_report.md",
    "representative_iwv.png",
}
FIELDS = [
    "station",
    "timestamp_utc",
    "ztd_mm",
    "ztd_sigma_mm",
    "era5_zhd_mm",
    "era5_tm_k",
    "iwv_kg_m2",
    "qc_flag",
]


def pi_kg_m2_per_mm(tm_k):
    return 1e5 / (461.522 * (22.1 + 373900.0 / np.asarray(tm_k)))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _key_sha256(frame: pd.DataFrame) -> str:
    keys = frame[["station", "timestamp_utc"]].copy()
    keys["timestamp_utc"] = pd.to_datetime(keys["timestamp_utc"], utc=True).dt.strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    keys = keys.sort_values(["station", "timestamp_utc"], kind="stable")
    payload = "".join(f"{row.station},{row.timestamp_utc}\n" for row in keys.itertuples(index=False))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _stage(stage: str, passed: bool, reasons: list[str], metrics: dict | None = None) -> dict:
    return {"stage": stage, "passed": bool(passed), "reasons": reasons, "metrics": metrics or {}}


def _rmse(left, right) -> float:
    difference = np.asarray(left, dtype=float) - np.asarray(right, dtype=float)
    return float(np.sqrt(np.mean(difference**2)))


def _correlation(left, right) -> float | None:
    left, right = np.asarray(left, dtype=float), np.asarray(right, dtype=float)
    if len(left) < 2 or np.std(left) == 0 or np.std(right) == 0:
        return None
    value = float(np.corrcoef(left, right)[0, 1])
    return value if np.isfinite(value) else None


def _safe_output(output_dir: Path, minimum_pixels: list[int]) -> tuple[bool, list[str]]:
    if not output_dir.is_dir() or output_dir.is_symlink():
        return False, ["OUTPUT_DIRECTORY_MISSING_OR_UNSAFE"]
    reasons = []
    names = {item.name for item in output_dir.iterdir()}
    if names != DELIVERABLES:
        reasons.append("DELIVERABLE_SET_MISMATCH")
    for name in sorted(DELIVERABLES):
        path = output_dir / name
        if not path.is_file() or path.is_symlink():
            reasons.append(f"UNSAFE_OR_MISSING_{name}")
        elif path.stat().st_size == 0:
            reasons.append(f"EMPTY_{name}")
    if reasons:
        return False, reasons
    try:
        image = mpimg.imread(output_dir / "representative_iwv.png")
        minimum_width, minimum_height = minimum_pixels
        if image.ndim not in (2, 3) or image.shape[1] < minimum_width or image.shape[0] < minimum_height:
            reasons.append("PNG_TOO_SMALL")
    except Exception:
        reasons.append("PNG_UNREADABLE")
    return not reasons, reasons


def _read_product(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    if list(frame.columns) != FIELDS:
        raise ValueError("OUTPUT_FIELDS_MISMATCH")
    frame["timestamp_utc"] = pd.to_datetime(frame["timestamp_utc"], utc=True, errors="raise")
    for field in FIELDS[2:7]:
        frame[field] = pd.to_numeric(frame[field], errors="raise")
    return frame


def _read_reference(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    frame["timestamp_utc"] = pd.to_datetime(frame["timestamp_utc"], utc=True, errors="raise")
    return frame


def _verify_private_reference(reference_dir: Path, contract: dict) -> dict[str, pd.DataFrame]:
    for relative, expected_hash in contract["reference_sha256"].items():
        path = reference_dir / relative
        if path.is_symlink() or not path.is_file() or _sha256(path) != expected_hash:
            raise ValueError("PRIVATE_REFERENCE_INTEGRITY_FAILED")
    files = {
        "public": "public_support.csv.gz",
        "author_product": "author_product.csv.gz",
        "author_baseline": "author_baseline.csv.gz",
        "igra": "independent_igra_iwv.csv.gz",
        "isd": "independent_isd_zhd.csv.gz",
    }
    frames = {name: _read_reference(reference_dir / filename) for name, filename in files.items()}
    for name, frame in frames.items():
        support = contract["fixed_support"][name]
        if len(frame) != support["count"] or _key_sha256(frame) != support["key_sha256"]:
            raise ValueError("PRIVATE_FIXED_SUPPORT_FAILED")
        observed = {key: int(value) for key, value in frame.groupby("station").size().items()}
        if observed != support["per_station"]:
            raise ValueError("PRIVATE_STATION_SUPPORT_FAILED")
    return frames


def _centered_hourly(frame: pd.DataFrame, support: pd.DataFrame, field: str) -> pd.DataFrame:
    rows = []
    for support_row in support.itertuples(index=False):
        selected = frame[
            (frame.station == support_row.station)
            & (frame.timestamp_utc >= support_row.timestamp_utc - pd.Timedelta(minutes=30))
            & (frame.timestamp_utc <= support_row.timestamp_utc + pd.Timedelta(minutes=30))
        ]
        if len(selected) >= 4:
            rows.append((support_row.station, support_row.timestamp_utc, float(selected[field].mean())))
    return pd.DataFrame(rows, columns=["station", "timestamp_utc", "candidate"])


def _interpolate_support(
    frame: pd.DataFrame, support: pd.DataFrame, field: str, stations: list[str]
) -> pd.DataFrame:
    rows = []
    for station in stations:
        series = frame[frame.station == station].set_index("timestamp_utc")[field].sort_index()
        target = support[support.station == station].timestamp_utc
        union = series.index.union(target).sort_values()
        values = series.reindex(union).interpolate(method="time", limit_area="inside").reindex(target)
        rows.extend((station, timestamp, value) for timestamp, value in values.items() if np.isfinite(value))
    return pd.DataFrame(rows, columns=["station", "timestamp_utc", "candidate"])


def _independent_stage(
    name: str,
    candidate: pd.DataFrame,
    baseline: pd.DataFrame,
    support: pd.DataFrame,
    value_field: str,
    reference_field: str,
    stations: list[str],
    blocks: dict[str, str],
    contract: dict,
) -> dict:
    reasons, metrics, ratios_by_block = [], {}, {}
    for station in stations:
        station_support = support[support.station == station]
        candidate_match = candidate[candidate.station == station].merge(
            station_support, on=["station", "timestamp_utc"]
        )
        baseline_match = baseline[baseline.station == station].merge(
            station_support, on=["station", "timestamp_utc"]
        )
        candidate_rmse = _rmse(candidate_match[value_field], candidate_match[reference_field])
        baseline_rmse = _rmse(baseline_match[value_field], baseline_match[reference_field])
        ratio = candidate_rmse / baseline_rmse if baseline_rmse > 0 else float("inf")
        metrics[station] = {
            "support": len(candidate_match),
            "candidate_rmse": candidate_rmse,
            "author_rmse": baseline_rmse,
            "rmse_ratio": ratio if np.isfinite(ratio) else None,
        }
        ratios_by_block.setdefault(blocks[station], []).append(ratio)
        if (
            len(candidate_match) != len(station_support)
            or len(baseline_match) != len(station_support)
            or not np.isfinite(ratio)
            or ratio > contract["independent_rmse_ratio_max"]
            or baseline_rmse - candidate_rmse < contract["independent_absolute_gain_min"]
        ):
            reasons.append(f"{station}_{name}_STRICT_GAIN_FAILED")
    block_metrics = {}
    for block, ratios in sorted(ratios_by_block.items()):
        median_ratio = float(np.median(ratios))
        block_metrics[block] = {"station_count": len(ratios), "median_rmse_ratio": median_ratio}
        if not np.isfinite(median_ratio) or median_ratio > contract["independent_block_ratio_max"]:
            reasons.append(f"{block}_{name}_BLOCK_GAIN_FAILED")
    metrics["blocks"] = block_metrics
    return _stage(name, not reasons, reasons, metrics)


def evaluate(output_dir: Path, reference_dir: Path) -> dict:
    contract = json.loads((reference_dir / "evaluation_contract.json").read_text(encoding="utf-8"))
    references = _verify_private_reference(reference_dir, contract)
    stations = contract["stations"]
    blocks = contract["station_blocks"]
    stages = []

    valid, reasons = _safe_output(output_dir, contract["figure_minimum_pixels"])
    stages.append(_stage("S0", valid, reasons))
    if not valid:
        return _result(stages)
    try:
        product = _read_product(output_dir / "engps_iwv_product.csv")
    except Exception as exc:
        stages.append(_stage("S1", False, [str(exc)]))
        return _result(stages)

    public = references["public"]
    structural_reasons = []
    if product.empty or product.duplicated(["station", "timestamp_utc"]).any():
        structural_reasons.append("EMPTY_OR_DUPLICATE_PRODUCT")
    if set(product.station) != set(stations):
        structural_reasons.append("STATION_SET_MISMATCH")
    if not product.qc_flag.eq("pass").all():
        structural_reasons.append("QC_FLAG_MISMATCH")
    ordered = product.sort_values(["station", "timestamp_utc"], kind="stable").reset_index(drop=True)
    if not product.reset_index(drop=True).equals(ordered):
        structural_reasons.append("PRODUCT_NOT_SORTED")
    if not ((product.timestamp_utc.dt.minute % 5 == 0) & (product.timestamp_utc.dt.second == 0)).all():
        structural_reasons.append("NON_FIVE_MINUTE_EPOCH")
    numeric = product[FIELDS[2:7]].to_numpy(float)
    if not np.isfinite(numeric).all():
        structural_reasons.append("NONFINITE_VALUES")
    expected_keys = public[["station", "timestamp_utc"]]
    key_check = product[["station", "timestamp_utc"]].merge(
        expected_keys, on=["station", "timestamp_utc"], how="left", indicator=True
    )
    if not key_check["_merge"].eq("both").all():
        structural_reasons.append("OUTPUT_KEY_OUTSIDE_PUBLIC_SUPPORT")
    counts = {key: int(value) for key, value in product.groupby("station").size().items()}
    expected_counts = contract["fixed_support"]["public"]["per_station"]
    coverage = {
        station: counts.get(station, 0) / expected_counts[station]
        for station in stations
    }
    if any(value < contract["s1_station_coverage_minimum"] for value in coverage.values()):
        structural_reasons.append("INSUFFICIENT_STATION_SUPPORT")
    ranges = contract["physical_ranges"]
    if any(not product[field].between(*bounds).all() for field, bounds in ranges.items()):
        structural_reasons.append("PHYSICAL_RANGE_FAILED")
    if any(
        product[product.station == station].iwv_kg_m2.std() < contract["minimum_station_iwv_std"]
        or product[product.station == station].era5_tm_k.std() < contract["minimum_station_tm_std"]
        for station in stations
    ):
        structural_reasons.append("PRODUCT_DEGENERATE")
    stages.append(
        _stage(
            "S1",
            not structural_reasons,
            structural_reasons,
            {"rows": len(product), "station_rows": counts, "station_coverage": coverage},
        )
    )
    if structural_reasons:
        return _result(stages)

    joined = product.merge(public, on=["station", "timestamp_utc"], suffixes=("", "_public"))
    physical_reasons, physical_metrics = [], {}
    if len(joined) != len(public) or len(product) != len(public) or _key_sha256(product) != _key_sha256(public):
        physical_reasons.append("PUBLIC_FIXED_SUPPORT_COVERAGE_FAILED")
    for station in stations:
        match = joined[joined.station == station]
        ztd_rmse = _rmse(match.ztd_mm, match.ztd_mm_public)
        sigma_rmse = _rmse(match.ztd_sigma_mm, match.ztd_sigma_mm_public)
        closure = _rmse(
            match.iwv_kg_m2,
            pi_kg_m2_per_mm(match.era5_tm_k) * (match.ztd_mm - match.era5_zhd_mm),
        )
        physical_metrics[station] = {
            "support": len(match),
            "ztd_rmse_mm": ztd_rmse,
            "sigma_rmse_mm": sigma_rmse,
            "formula_closure_rmse": closure,
        }
        if ztd_rmse > contract["public_ztd_rmse_max"] or sigma_rmse > contract["public_sigma_rmse_max"]:
            physical_reasons.append(f"{station}_PUBLIC_ZTD_OR_SIGMA_CHANGED")
        if closure > contract["formula_closure_rmse_max"]:
            physical_reasons.append(f"{station}_IWV_FORMULA_CLOSURE_FAILED")
    stages.append(_stage("S2", not physical_reasons, physical_reasons, physical_metrics))
    if physical_reasons:
        return _result(stages)

    author = references["author_product"]
    fidelity_reasons, fidelity_metrics = [], {}
    for station in stations:
        station_author = author[author.station == station]
        match = product[product.station == station].merge(
            station_author, on=["station", "timestamp_utc"], suffixes=("", "_author")
        )
        station_metrics = {"coverage": len(match) / len(station_author)}
        for field in ("iwv_kg_m2", "era5_zhd_mm", "era5_tm_k"):
            station_metrics[f"{field}_rmse"] = _rmse(match[field], match[f"{field}_author"])
            station_metrics[f"{field}_correlation"] = _correlation(match[field], match[f"{field}_author"])
        fidelity_metrics[station] = station_metrics
        if station_metrics["coverage"] < contract["author_coverage_minimum"]:
            fidelity_reasons.append(f"{station}_AUTHOR_COVERAGE_FAILED")
        for field, threshold in contract["author_rmse_max"].items():
            value = station_metrics[f"{field}_rmse"]
            if not np.isfinite(value) or value > threshold:
                fidelity_reasons.append(f"{station}_{field}_FIDELITY_FAILED")
        correlation = station_metrics["iwv_kg_m2_correlation"]
        if correlation is None or correlation < contract["author_iwv_correlation_minimum"]:
            fidelity_reasons.append(f"{station}_IWV_CORRELATION_FAILED")
    stages.append(_stage("S3", not fidelity_reasons, fidelity_reasons, fidelity_metrics))
    if fidelity_reasons:
        return _result(stages)

    baseline = references["author_baseline"]
    igra = references["igra"]
    candidate_iwv = _centered_hourly(product, igra, "iwv_kg_m2").rename(columns={"candidate": "value"})
    baseline_iwv = _centered_hourly(baseline, igra, "iwv_kg_m2").rename(columns={"candidate": "value"})
    s4 = _independent_stage(
        "S4",
        candidate_iwv,
        baseline_iwv,
        igra,
        "value",
        "igra_iwv_kg_m2",
        stations,
        blocks,
        contract,
    )
    stages.append(s4)
    if not s4["passed"]:
        return _result(stages)

    isd = references["isd"]
    candidate_zhd = _interpolate_support(product, isd, "era5_zhd_mm", stations).rename(
        columns={"candidate": "value"}
    )
    baseline_zhd = _interpolate_support(baseline, isd, "era5_zhd_mm", stations).rename(
        columns={"candidate": "value"}
    )
    stages.append(
        _independent_stage(
            "S5",
            candidate_zhd,
            baseline_zhd,
            isd,
            "value",
            "isd_zhd_mm",
            stations,
            blocks,
            contract,
        )
    )
    return _result(stages)


def _result(stages: list[dict]) -> dict:
    score = 0.0
    for index, stage in enumerate(stages):
        if not stage["passed"]:
            break
        if index > 0:
            score = index * 0.2
    highest_stage = next((stage["stage"] for stage in reversed(stages) if stage["passed"]), "S0")
    return {
        "schema_version": "1.0",
        "status": "scored",
        "score": round(score, 1),
        "score_level": highest_stage,
        "highest_stage": highest_stage,
        "stages": stages,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--reference-dir", required=True, type=Path)
    arguments = parser.parse_args()
    try:
        result = evaluate(arguments.output_dir.resolve(), arguments.reference_dir.resolve())
    except Exception as exc:
        result = {
            "schema_version": "1.0",
            "status": "evaluator_internal_error",
            "score": None,
            "detail": type(exc).__name__,
        }
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
