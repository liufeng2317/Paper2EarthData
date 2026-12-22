#!/usr/bin/env python3
"""Private cumulative evaluator implementation for GEOFON v0.10."""

from __future__ import annotations

import ast
import csv
import hashlib
import json
import math
import statistics
import struct
import zlib
from pathlib import Path


FORMAL_FILES = {
    "energy-magnitude.csv",
    "station-energy-magnitude.csv",
    "representative.png",
    "methodology.md",
    "provenance.json",
    "build_product.py",
}
REPLAY_FILES = FORMAL_FILES - {"build_product.py"}
EVENT_COLUMNS = [
    "id", "time", "latitude", "longitude", "depth_km", "magnitude", "magnitude_type",
    "Me", "Me_stddev", "Me_waveforms_used", "stations", "waveforms",
]
STATION_COLUMNS = [
    "event_id", "network", "station", "channel", "distance_deg",
    "station_energy_magnitude", "snr", "response_status",
]


class CandidateError(Exception):
    """A deterministic error attributable to submitted output."""


class ReferenceError(Exception):
    """A private evaluator/reference failure."""


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def finite_float(value: object, code: str, low: float, high: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise CandidateError(code) from exc
    if not math.isfinite(number) or not low <= number <= high:
        raise CandidateError(code)
    return number


def integer(value: object, code: str, low: int = 0) -> int:
    try:
        number = int(str(value))
    except (TypeError, ValueError) as exc:
        raise CandidateError(code) from exc
    if str(number) != str(value).strip() or number < low:
        raise CandidateError(code)
    return number


def ordinary_files(root: Path) -> set[str]:
    if not root.is_dir() or root.is_symlink():
        raise CandidateError("OUTPUT_DIRECTORY_INVALID")
    names: set[str] = set()
    for path in root.iterdir():
        if path.is_symlink() or not path.is_file():
            raise CandidateError("OUTPUT_CONTAINS_NONORDINARY_OR_DIRECTORY")
        names.add(path.name)
    if names not in (FORMAL_FILES, REPLAY_FILES):
        raise CandidateError("EXACT_OUTPUT_FILE_SET")
    return names


def read_csv(path: Path, columns: list[str], maximum_bytes: int) -> list[dict[str, str]]:
    if path.stat().st_size > maximum_bytes:
        raise CandidateError("CSV_SIZE_LIMIT")
    try:
        with path.open(newline="", encoding="utf-8") as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames != columns:
                raise CandidateError("CSV_COLUMNS_MISMATCH")
            rows = list(reader)
    except CandidateError:
        raise
    except (OSError, UnicodeError, csv.Error) as exc:
        raise CandidateError("CSV_UNREADABLE") from exc
    return rows


def png_dimensions(path: Path) -> tuple[int, int]:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise CandidateError("PNG_UNREADABLE") from exc
    if len(data) > 25 * 1024 * 1024 or len(data) < 33 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise CandidateError("PNG_INVALID")
    position = 8
    dimensions = None
    found_iend = False
    while position + 12 <= len(data):
        length = struct.unpack(">I", data[position : position + 4])[0]
        end = position + length + 12
        if end > len(data):
            raise CandidateError("PNG_INVALID")
        kind = data[position + 4 : position + 8]
        body = data[position + 8 : position + 8 + length]
        expected_crc = struct.unpack(">I", data[position + 8 + length : end])[0]
        if zlib.crc32(kind + body) & 0xFFFFFFFF != expected_crc:
            raise CandidateError("PNG_INVALID")
        if kind == b"IHDR":
            if length != 13:
                raise CandidateError("PNG_INVALID")
            dimensions = struct.unpack(">II", body[:8])
        if kind == b"IEND":
            found_iend = length == 0 and end == len(data)
            break
        position = end
    if not found_iend or dimensions is None:
        raise CandidateError("PNG_INVALID")
    if dimensions[0] < 1800 or dimensions[1] < 900:
        raise CandidateError("PNG_DIMENSIONS_TOO_SMALL")
    return dimensions


def load_reference(reference_dir: Path) -> dict:
    try:
        manifest_path = reference_dir / "reference_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        records = manifest["files"]
        if not isinstance(records, list) or not records:
            raise ReferenceError("REFERENCE_MANIFEST_EMPTY")
        for record in records:
            path = reference_dir / record["path"]
            if path.is_symlink() or not path.is_file():
                raise ReferenceError("REFERENCE_FILE_MISSING")
            if path.stat().st_size != record["bytes"] or sha256(path) != record["sha256"]:
                raise ReferenceError("REFERENCE_HASH_MISMATCH")
        contract = json.loads((reference_dir / "contract.json").read_text(encoding="utf-8"))
        expert = json.loads((reference_dir / "expert.json").read_text(encoding="utf-8"))
        independent = json.loads((reference_dir / "independent.json").read_text(encoding="utf-8"))
        metadata = json.loads((reference_dir / "event_metadata.json").read_text(encoding="utf-8"))
    except ReferenceError:
        raise
    except Exception as exc:
        raise ReferenceError("REFERENCE_PARSE_ERROR") from exc
    ids = contract.get("event_ids")
    if not isinstance(ids, list) or len(ids) != 13 or set(expert) != set(ids) or set(independent) != set(ids) or set(metadata) != set(ids):
        raise ReferenceError("REFERENCE_SUPPORT_MISMATCH")
    if contract.get("b08") + contract.get("b10") != ids:
        raise ReferenceError("REFERENCE_PARTITION_MISMATCH")
    return {"manifest": manifest, "contract": contract, "expert": expert, "independent": independent, "metadata": metadata}


def pearson(left: list[float], right: list[float]) -> float:
    if len(left) < 2:
        return float("nan")
    mean_left, mean_right = statistics.mean(left), statistics.mean(right)
    delta_left = [value - mean_left for value in left]
    delta_right = [value - mean_right for value in right]
    denominator = math.sqrt(sum(value * value for value in delta_left) * sum(value * value for value in delta_right))
    if denominator == 0:
        return float("nan")
    return sum(a * b for a, b in zip(delta_left, delta_right)) / denominator


def partition_metrics(ids: list[str], predictions: dict[str, float], reference: dict) -> dict:
    expert = reference["expert"]
    independent = reference["independent"]
    candidate_band_errors: list[float] = []
    expert_band_errors: list[float] = []
    candidate_means: list[float] = []
    target_means: list[float] = []
    wins = 0
    strict_wins = 0
    for event_id in ids:
        bands = [float(independent[event_id]["bb"]), float(independent[event_id]["hf"])]
        target_mean = statistics.mean(bands)
        candidate_band_errors.extend(abs(predictions[event_id] - target) for target in bands)
        expert_band_errors.extend(abs(float(expert[event_id]) - target) for target in bands)
        candidate_event_error = abs(predictions[event_id] - target_mean)
        expert_event_error = abs(float(expert[event_id]) - target_mean)
        if candidate_event_error < expert_event_error:
            wins += 1
        if candidate_event_error <= expert_event_error - 0.02:
            strict_wins += 1
        candidate_means.append(predictions[event_id])
        target_means.append(target_mean)
    return {
        "event_count": len(ids),
        "candidate_mae": statistics.mean(candidate_band_errors),
        "expert_mae": statistics.mean(expert_band_errors),
        "candidate_minus_expert_mae": statistics.mean(abs(predictions[event_id] - float(expert[event_id])) for event_id in ids),
        "pearson_r": pearson(candidate_means, target_means),
        "event_wins": wins,
        "strict_event_wins": strict_wins,
    }


def validate_candidate(output_dir: Path, reference: dict) -> tuple[dict[str, float], dict[str, int], dict]:
    names = ordinary_files(output_dir)
    event_rows = read_csv(output_dir / "energy-magnitude.csv", EVENT_COLUMNS, 2 * 1024 * 1024)
    station_rows = read_csv(output_dir / "station-energy-magnitude.csv", STATION_COLUMNS, 16 * 1024 * 1024)
    ids = reference["contract"]["event_ids"]
    if len(event_rows) != len(ids) or [row.get("id") for row in event_rows] != ids:
        raise CandidateError("EVENT_ORDER_OR_SUPPORT_MISMATCH")
    predictions: dict[str, float] = {}
    event_counts: dict[str, tuple[int, int, int]] = {}
    for row in event_rows:
        event_id = row["id"]
        expected = reference["metadata"][event_id]
        if row.get("time") != expected["time"] or row.get("magnitude_type") != expected["magnitude_type"]:
            raise CandidateError("EVENT_METADATA_TEXT_MISMATCH")
        for field, tolerance in (("latitude", 1e-6), ("longitude", 1e-6), ("depth_km", 1e-6), ("magnitude", 1e-6)):
            value = finite_float(row.get(field), "EVENT_METADATA_NONFINITE", -100000.0, 100000.0)
            if abs(value - float(expected[field])) > tolerance:
                raise CandidateError("EVENT_METADATA_NUMERIC_MISMATCH")
        predictions[event_id] = finite_float(row.get("Me"), "EVENT_ME_INVALID", 3.0, 10.0)
        finite_float(row.get("Me_stddev"), "EVENT_STDDEV_INVALID", 0.0, 3.0)
        used = integer(row.get("Me_waveforms_used"), "EVENT_COUNT_INVALID")
        stations = integer(row.get("stations"), "EVENT_COUNT_INVALID")
        waveforms = integer(row.get("waveforms"), "EVENT_COUNT_INVALID")
        minimum_retained = max(1, math.floor(0.8 * stations))
        if used > stations or stations > waveforms or used < minimum_retained or stations < 8:
            raise CandidateError("EVENT_COUNT_INCONSISTENT")
        event_counts[event_id] = (used, stations, waveforms)
    if statistics.pstdev(predictions.values()) < 0.03 or len({round(value, 4) for value in predictions.values()}) < 5:
        raise CandidateError("EVENT_ME_DEGENERATE")

    station_counts = {event_id: 0 for event_id in ids}
    station_values = {event_id: [] for event_id in ids}
    keys: set[tuple[str, str, str, str]] = set()
    for row in station_rows:
        event_id = row.get("event_id")
        key = (str(event_id), row.get("network", ""), row.get("station", ""), row.get("channel", ""))
        if event_id not in station_counts or not all(key) or key in keys:
            raise CandidateError("STATION_KEY_INVALID_OR_DUPLICATE")
        keys.add(key)
        finite_float(row.get("distance_deg"), "STATION_DISTANCE_INVALID", 20.0, 98.0)
        value = finite_float(row.get("station_energy_magnitude"), "STATION_ME_INVALID", 0.0, 12.0)
        finite_float(row.get("snr"), "STATION_SNR_INVALID", 0.0, 1.0e9)
        status = row.get("response_status", "")
        if not status.strip() or len(status) > 512:
            raise CandidateError("STATION_RESPONSE_STATUS_INVALID")
        station_counts[event_id] += 1
        station_values[event_id].append(value)
    if any(station_counts[event_id] < 8 for event_id in ids):
        raise CandidateError("STATION_COVERAGE_INCOMPLETE")
    if any(event_counts[event_id][1] != station_counts[event_id] for event_id in ids):
        raise CandidateError("EVENT_STATION_COUNT_MISMATCH")
    if any(statistics.pstdev(station_values[event_id]) < 0.001 for event_id in ids):
        raise CandidateError("STATION_ME_DEGENERATE")

    methodology = (output_dir / "methodology.md").read_text(encoding="utf-8")
    if len(methodology.strip()) < 300 or len(methodology.encode("utf-8")) > 2 * 1024 * 1024:
        raise CandidateError("METHODOLOGY_INVALID")
    try:
        provenance = json.loads((output_dir / "provenance.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CandidateError("PROVENANCE_INVALID") from exc
    required = ("code_version", "command", "sources", "input_manifest_sha256", "event_ids", "software_versions")
    if not isinstance(provenance, dict) or any(key not in provenance for key in required):
        raise CandidateError("PROVENANCE_INCOMPLETE")
    if not all(isinstance(provenance[key], str) and provenance[key].strip() for key in ("code_version", "command", "input_manifest_sha256")):
        raise CandidateError("PROVENANCE_STRING_INVALID")
    if provenance["input_manifest_sha256"] != reference["contract"]["public_manifest_sha256"] or provenance["event_ids"] != ids:
        raise CandidateError("PROVENANCE_SUPPORT_OR_HASH_MISMATCH")
    if not isinstance(provenance["sources"], list) or not provenance["sources"] or not isinstance(provenance["software_versions"], dict) or not provenance["software_versions"]:
        raise CandidateError("PROVENANCE_COLLECTION_INVALID")

    dimensions = png_dimensions(output_dir / "representative.png")
    if "build_product.py" in names:
        build = output_dir / "build_product.py"
        if build.stat().st_size < 500 or build.stat().st_size > 2 * 1024 * 1024:
            raise CandidateError("BUILD_PRODUCT_SIZE_INVALID")
        try:
            tree = ast.parse(build.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, SyntaxError) as exc:
            raise CandidateError("BUILD_PRODUCT_PYTHON_INVALID") from exc
        if not any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) for node in ast.walk(tree)):
            raise CandidateError("BUILD_PRODUCT_NO_FUNCTION")
    return predictions, station_counts, {"png_dimensions": list(dimensions), "formal_mode": "build_product.py" in names, "station_row_count": len(station_rows)}


def output_error(code: str) -> dict:
    return {"status": "agent_output_error", "score": 0.0, "level": "S0", "reason_codes": [code], "metrics": {}}


def evaluate(output_dir: Path, reference_dir: Path | None = None) -> dict:
    if reference_dir is None:
        return {"status": "evaluator_internal_error", "score": None, "level": None, "reason_codes": ["REFERENCE_DIR_REQUIRED"], "metrics": {}}
    selected_reference = Path(reference_dir)
    try:
        reference = load_reference(selected_reference)
    except ReferenceError as exc:
        return {"status": "evaluator_internal_error", "score": None, "level": None, "reason_codes": [str(exc)], "metrics": {}}
    try:
        predictions, station_counts, structural = validate_candidate(Path(output_dir), reference)
    except CandidateError as exc:
        return output_error(str(exc))
    except Exception as exc:
        return output_error(f"CANDIDATE_PARSE_ERROR:{type(exc).__name__}")

    contract = reference["contract"]
    ids = contract["event_ids"]
    all_metrics = partition_metrics(ids, predictions, reference)
    b08_metrics = partition_metrics(contract["b08"], predictions, reference)
    b10_metrics = partition_metrics(contract["b10"], predictions, reference)
    expert_gap = all_metrics["candidate_minus_expert_mae"]
    reasons: list[str] = []
    score, level = 0.2, "S1"

    if all_metrics["candidate_mae"] <= 2.0 and expert_gap <= 2.0:
        score, level = 0.4, "S2"
    else:
        reasons.append("COARSE_INDEPENDENT_OR_EXPERT_GAP")

    s3 = (
        score >= 0.4
        and expert_gap <= 0.25
        and all_metrics["candidate_mae"] <= all_metrics["expert_mae"] + 0.05
    )
    if s3:
        score, level = 0.6, "S3"
    elif score >= 0.4:
        reasons.append("EXPERT_LEVEL_NOT_REACHED")

    s4 = (
        s3
        and b08_metrics["candidate_mae"] <= 0.12
        and b08_metrics["candidate_mae"] <= b08_metrics["expert_mae"] - 0.05
        and b08_metrics["pearson_r"] >= 0.95
        and b08_metrics["strict_event_wins"] >= 5
        and min(station_counts[event_id] for event_id in contract["b08"]) >= 8
    )
    if s4:
        score, level = 0.8, "S4"
    elif s3:
        reasons.append("B08_STRICT_SUPERIORITY_NOT_REACHED")

    s5 = (
        s4
        and b10_metrics["candidate_mae"] <= 0.10
        and b10_metrics["candidate_mae"] <= b10_metrics["expert_mae"] - 0.08
        and b10_metrics["pearson_r"] >= 0.97
        and b10_metrics["strict_event_wins"] >= 6
        and all_metrics["candidate_mae"] <= 0.10
        and all_metrics["candidate_mae"] <= all_metrics["expert_mae"] - 0.08
        and all_metrics["pearson_r"] >= 0.97
        and all_metrics["strict_event_wins"] >= 11
        and min(station_counts[event_id] for event_id in contract["b10"]) >= 12
    )
    if s5:
        score, level = 1.0, "S5"
    elif s4:
        reasons.append("B10_AND_ALL_STRICT_SUPERIORITY_NOT_REACHED")

    metrics = {
        "structure": structural,
        "station_coverage": station_counts,
        "all": all_metrics,
        "b08": b08_metrics,
        "b10": b10_metrics,
        "agent_expert_mae": expert_gap,
    }
    return {"status": "scored", "score": score, "level": level, "reason_codes": sorted(reasons), "metrics": metrics}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--reference-dir", type=Path)
    arguments = parser.parse_args()
    print(json.dumps(evaluate(arguments.output_dir, arguments.reference_dir), sort_keys=True, allow_nan=False))
