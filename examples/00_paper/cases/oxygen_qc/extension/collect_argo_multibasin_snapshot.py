"""Collect a deterministic multi-basin BGC-Argo oxygen-profile snapshot.

Run this staging utility with network access; the agent sessions stay offline and
use only the completed snapshot written by this script.
"""

from __future__ import annotations

import csv
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import shutil
import sys
from urllib.request import ProxyHandler, build_opener

import numpy as np
import xarray as xr


EXAMPLE_DIR = Path(__file__).resolve().parent
LEGACY_SNAPSHOT_DIR = (
    EXAMPLE_DIR / "data" / "future_snapshots" / "argo_multibasin_spatial_snapshot"
)
SNAPSHOT_DIR = (
    EXAMPLE_DIR / "data" / "future_snapshots" / "argo_multibasin_spatial_snapshot_v2"
)
INDEX_PATH = SNAPSHOT_DIR / "source_index" / "argo_synthetic-profile_index.txt"
SOURCE_BASE_URL = (
    "https://argo-gdac-sandbox.s3.eu-west-3.amazonaws.com/pub/dac/"
)
INDEX_URL = (
    "https://argo-gdac-sandbox.s3.eu-west-3.amazonaws.com/"
    "pub/idx/argo_synthetic-profile_index.txt"
)
SUPPORT_SOURCE = EXAMPLE_DIR / "data" / "reproduction_north_atlantic" / "public_support"
TIME_START = "20180101000000"
TIME_END = "20231231235959"
TARGET_PER_REGION = 12
DOWNLOAD_BATCH_SIZE = 24
DOWNLOAD_WORKERS = 12
MIN_FINITE_DOXY = 20
MIN_MAX_PRESSURE_DBAR = 200.0
REQUIRED_PARAMETERS = ("PRES", "TEMP", "PSAL", "DOXY")


REGIONS = {
    "north_atlantic": {
        "label": "North Atlantic",
        "bounds": "0 <= latitude <= 70 and -80 <= longitude < 20",
        "centroid": (35.0, -30.0),
    },
    "south_atlantic": {
        "label": "South Atlantic",
        "bounds": "-60 <= latitude < 0 and -70 <= longitude < 20",
        "centroid": (-30.0, -25.0),
    },
    "north_pacific": {
        "label": "North Pacific",
        "bounds": "0 <= latitude <= 70 and (longitude >= 120 or longitude < -100)",
        "centroid": (35.0, 180.0),
    },
    "south_pacific": {
        "label": "South Pacific",
        "bounds": "-60 <= latitude < 0 and (longitude >= 120 or longitude < -70)",
        "centroid": (-30.0, -150.0),
    },
    "indian_ocean": {
        "label": "Indian Ocean",
        "bounds": "-60 <= latitude < 25 and 20 <= longitude < 120",
        "centroid": (-20.0, 70.0),
    },
    "southern_ocean": {
        "label": "Southern Ocean",
        "bounds": "latitude < -60",
        "centroid": (-72.0, 0.0),
    },
}

COMMON_LEVEL_FIELDS = (
    "profile_id",
    "level_index",
    "platform_number",
    "cycle_number",
    "profile_time",
    "latitude",
    "longitude",
    "ocean_region",
    "pressure_dbar",
    "depth_m",
    "temperature_c",
    "salinity_psu",
    "oxygen_umol_kg",
    "source_pressure_adjusted_qc",
    "source_temperature_adjusted_qc",
    "source_salinity_adjusted_qc",
    "source_oxygen_adjusted_qc",
)

PROFILE_LEVEL_FIELDS = COMMON_LEVEL_FIELDS
OXYGEN_OBSERVATION_FIELDS = COMMON_LEVEL_FIELDS

INVENTORY_FIELDS = (
    "profile_id",
    "source_file",
    "source_index_path",
    "platform_number",
    "cycle_number",
    "profile_time",
    "latitude",
    "longitude",
    "ocean_region",
    "parameter_data_mode",
    "n_pressure_levels",
    "n_oxygen_observations",
    "n_missing_temperature_for_oxygen",
    "n_missing_salinity_for_oxygen",
    "source_oxygen_qc_counts_json",
    "max_pressure_dbar",
)


def region_for(latitude: float, longitude: float) -> str | None:
    """Assign one of six non-overlapping extension regions."""
    if latitude < -60:
        return "southern_ocean"
    if -60 <= latitude < 25 and 20 <= longitude < 120:
        return "indian_ocean"
    if 0 <= latitude <= 70 and -80 <= longitude < 20:
        return "north_atlantic"
    if -60 <= latitude < 0 and -70 <= longitude < 20:
        return "south_atlantic"
    if 0 <= latitude <= 70 and (longitude >= 120 or longitude < -100):
        return "north_pacific"
    if -60 <= latitude < 0 and (longitude >= 120 or longitude < -70):
        return "south_pacific"
    return None


def great_circle_degrees(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    cosine = (
        math.sin(lat1) * math.sin(lat2)
        + math.cos(lat1) * math.cos(lat2) * math.cos(lon1 - lon2)
    )
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def parse_index() -> tuple[list[str], dict[str, list[dict[str, object]]]]:
    if not INDEX_PATH.is_file():
        raise SystemExit(f"Missing downloaded GDAC index: {INDEX_PATH}")

    header_lines: list[str] = []
    rows_by_region = {region: [] for region in REGIONS}
    with INDEX_PATH.open(encoding="utf-8", newline="") as handle:
        for line in handle:
            if line.startswith("#"):
                header_lines.append(line.rstrip("\n"))
                continue
            fieldnames = next(csv.reader([line]))
            reader = csv.DictReader(handle, fieldnames=fieldnames)
            for row in reader:
                try:
                    date = row["date"]
                    latitude = float(row["latitude"])
                    longitude = float(row["longitude"])
                except (KeyError, TypeError, ValueError):
                    continue
                if not (TIME_START <= date <= TIME_END):
                    continue
                region = region_for(latitude, longitude)
                if region is None:
                    continue
                parameters = row["parameters"].split()
                modes = row["parameter_data_mode"].strip()
                if not all(name in parameters for name in REQUIRED_PARAMETERS):
                    continue
                if len(modes) != len(parameters):
                    continue
                doxy_mode = modes[parameters.index("DOXY")]
                if doxy_mode not in {"A", "D"}:
                    continue
                parts = row["file"].split("/")
                if len(parts) < 3:
                    continue
                rows_by_region[region].append(
                    {
                        **row,
                        "latitude": latitude,
                        "longitude": longitude,
                        "region": region,
                        "platform_number": parts[1],
                        "doxy_mode": doxy_mode,
                    }
                )
            break
    return header_lines, rows_by_region


def one_candidate_per_platform(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    midpoint = datetime(2021, 1, 1, tzinfo=timezone.utc)
    best: dict[str, dict[str, object]] = {}
    for row in rows:
        platform = str(row["platform_number"])
        profile_time = datetime.strptime(str(row["date"]), "%Y%m%d%H%M%S").replace(
            tzinfo=timezone.utc
        )
        priority = (
            0 if row["doxy_mode"] == "D" else 1,
            abs((profile_time - midpoint).total_seconds()),
            str(row["file"]),
        )
        existing = best.get(platform)
        if existing is None or priority < existing["_priority"]:
            best[platform] = {**row, "_priority": priority}
    return list(best.values())


def spatial_order(
    candidates: list[dict[str, object]], region: str
) -> list[dict[str, object]]:
    remaining = sorted(
        candidates, key=lambda row: (str(row["platform_number"]), str(row["file"]))
    )
    centroid = REGIONS[region]["centroid"]
    first = min(
        remaining,
        key=lambda row: (
            great_circle_degrees(
                (float(row["latitude"]), float(row["longitude"])), centroid
            ),
            str(row["platform_number"]),
        ),
    )
    ordered = [first]
    remaining.remove(first)
    while remaining:
        chosen = max(
            remaining,
            key=lambda row: (
                min(
                    great_circle_degrees(
                        (float(row["latitude"]), float(row["longitude"])),
                        (float(item["latitude"]), float(item["longitude"])),
                    )
                    for item in ordered
                ),
                str(row["platform_number"]),
                str(row["file"]),
            ),
        )
        ordered.append(chosen)
        remaining.remove(chosen)
    return ordered


def download_file(relative_path: str, destination: Path) -> None:
    if destination.is_file() and destination.stat().st_size > 0:
        return
    opener = build_opener(ProxyHandler({}))
    request_url = SOURCE_BASE_URL + relative_path
    with opener.open(request_url, timeout=120) as response:
        payload = response.read()
    if not payload:
        raise RuntimeError(f"Empty download: {request_url}")
    temporary = destination.with_suffix(destination.suffix + ".part")
    temporary.write_bytes(payload)
    temporary.replace(destination)


def numeric_profile_array(dataset: xr.Dataset, name: str) -> np.ndarray:
    if name not in dataset:
        raise ValueError(f"Missing {name}")
    value = dataset[name]
    if "N_PROF" in value.dims:
        value = value.isel(N_PROF=0)
    return np.asarray(value.values, dtype=float).reshape(-1)


def qc_profile_array(dataset: xr.Dataset, name: str, expected_size: int) -> np.ndarray:
    """Return normalized one-character source QC values without interpreting them."""
    if name not in dataset:
        return np.full(expected_size, "", dtype=object)
    value = dataset[name]
    if "N_PROF" in value.dims:
        value = value.isel(N_PROF=0)
    raw = np.asarray(value.values).reshape(-1)
    if raw.size != expected_size:
        raise ValueError(f"{name} has {raw.size} values; expected {expected_size}")
    normalized = []
    for item in raw:
        if isinstance(item, bytes):
            text = item.decode("ascii", errors="ignore")
        else:
            text = str(item)
        normalized.append(text.strip())
    return np.asarray(normalized, dtype=object)


def pressure_to_depth(pressure: np.ndarray, latitude: float) -> np.ndarray:
    """UNESCO/Saunders pressure-to-depth approximation, positive downward."""
    x = math.sin(math.radians(latitude)) ** 2
    gravity = 9.780318 * (1.0 + (5.2788e-3 + 2.36e-5 * x) * x)
    gravity = gravity + 1.092e-6 * pressure
    numerator = (
        (((-1.82e-15 * pressure + 2.279e-10) * pressure - 2.2512e-5) * pressure)
        + 9.72659
    ) * pressure
    return numerator / gravity


def normalize_profile(
    path: Path, candidate: dict[str, object]
) -> tuple[
    dict[str, object], list[dict[str, object]], list[dict[str, object]]
]:
    with xr.open_dataset(path, decode_cf=True, mask_and_scale=True) as dataset:
        pressure_attributes = dict(dataset["PRES_ADJUSTED"].attrs)
        pressure = numeric_profile_array(dataset, "PRES_ADJUSTED")
        temperature = numeric_profile_array(dataset, "TEMP_ADJUSTED")
        salinity = numeric_profile_array(dataset, "PSAL_ADJUSTED")
        oxygen = numeric_profile_array(dataset, "DOXY_ADJUSTED")
        pressure_qc = qc_profile_array(dataset, "PRES_ADJUSTED_QC", len(pressure))
        temperature_qc = qc_profile_array(dataset, "TEMP_ADJUSTED_QC", len(pressure))
        salinity_qc = qc_profile_array(dataset, "PSAL_ADJUSTED_QC", len(pressure))
        oxygen_qc = qc_profile_array(dataset, "DOXY_ADJUSTED_QC", len(pressure))

    lengths = {len(pressure), len(temperature), len(salinity), len(oxygen)}
    if len(lengths) != 1:
        raise ValueError("Adjusted parameter arrays have inconsistent lengths")
    pressure_min = float(pressure_attributes.get("valid_min", 0.0))
    pressure_max = float(pressure_attributes.get("valid_max", 12000.0))
    pressure_valid = (
        np.isfinite(pressure)
        & (pressure >= pressure_min)
        & (pressure <= pressure_max)
    )
    if not pressure_valid.any():
        raise ValueError("No finite adjusted pressure levels")
    oxygen_valid = pressure_valid & np.isfinite(oxygen)
    n_oxygen_observations = int(oxygen_valid.sum())
    max_pressure = float(np.nanmax(pressure[pressure_valid]))
    if n_oxygen_observations < MIN_FINITE_DOXY:
        raise ValueError(f"Only {n_oxygen_observations} finite adjusted DOXY levels")
    if max_pressure < MIN_MAX_PRESSURE_DBAR:
        raise ValueError(f"Maximum pressure is only {max_pressure:.1f} dbar")

    latitude = float(candidate["latitude"])
    longitude = float(candidate["longitude"])
    source_level_indices = np.flatnonzero(pressure_valid)
    depth = pressure_to_depth(pressure[source_level_indices], latitude)
    source_stem = Path(str(candidate["file"])).stem
    profile_id = source_stem
    cycle_token = source_stem.rsplit("_", 1)[-1]
    cycle_number = int("".join(ch for ch in cycle_token if ch.isdigit()) or 0)
    profile_time = datetime.strptime(str(candidate["date"]), "%Y%m%d%H%M%S").replace(
        tzinfo=timezone.utc
    ).isoformat().replace("+00:00", "Z")

    profile_levels: list[dict[str, object]] = []
    oxygen_observations: list[dict[str, object]] = []
    for depth_position, source_level_index in enumerate(source_level_indices):
        row = {
            "profile_id": profile_id,
            "level_index": int(source_level_index),
            "platform_number": str(candidate["platform_number"]),
            "cycle_number": cycle_number,
            "profile_time": profile_time,
            "latitude": latitude,
            "longitude": longitude,
            "ocean_region": str(candidate["region"]),
            "pressure_dbar": finite_or_blank(pressure[source_level_index]),
            "depth_m": finite_or_blank(depth[depth_position]),
            "temperature_c": finite_or_blank(temperature[source_level_index]),
            "salinity_psu": finite_or_blank(salinity[source_level_index]),
            "oxygen_umol_kg": finite_or_blank(oxygen[source_level_index]),
            "source_pressure_adjusted_qc": pressure_qc[source_level_index],
            "source_temperature_adjusted_qc": temperature_qc[source_level_index],
            "source_salinity_adjusted_qc": salinity_qc[source_level_index],
            "source_oxygen_adjusted_qc": oxygen_qc[source_level_index],
        }
        profile_levels.append(row)
        if oxygen_valid[source_level_index]:
            oxygen_observations.append(dict(row))

    oxygen_qc_counts: dict[str, int] = {}
    for row in oxygen_observations:
        code = str(row["source_oxygen_adjusted_qc"] or "missing")
        oxygen_qc_counts[code] = oxygen_qc_counts.get(code, 0) + 1

    inventory = {
        "profile_id": profile_id,
        "source_file": path.name,
        "source_index_path": str(candidate["file"]),
        "platform_number": str(candidate["platform_number"]),
        "cycle_number": cycle_number,
        "profile_time": profile_time,
        "latitude": latitude,
        "longitude": longitude,
        "ocean_region": str(candidate["region"]),
        "parameter_data_mode": str(candidate["parameter_data_mode"]),
        "n_pressure_levels": len(profile_levels),
        "n_oxygen_observations": len(oxygen_observations),
        "n_missing_temperature_for_oxygen": sum(
            not np.isfinite(temperature[int(row["level_index"])])
            for row in oxygen_observations
        ),
        "n_missing_salinity_for_oxygen": sum(
            not np.isfinite(salinity[int(row["level_index"])])
            for row in oxygen_observations
        ),
        "source_oxygen_qc_counts_json": json.dumps(
            oxygen_qc_counts, sort_keys=True, separators=(",", ":")
        ),
        "max_pressure_dbar": max_pressure,
    }
    return inventory, profile_levels, oxygen_observations


def finite_or_blank(value: float) -> float | str:
    return float(value) if np.isfinite(value) else ""


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_csv(path: Path, fields: tuple[str, ...], rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_compressed_csv(
    path: Path, fields: tuple[str, ...], rows: list[dict[str, object]]
) -> None:
    with path.open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed:
            with io.TextIOWrapper(compressed, encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(
                    handle, fieldnames=fields, lineterminator="\n"
                )
                writer.writeheader()
                writer.writerows(rows)


def write_contract(
    header_lines: list[str], inventory: list[dict[str, object]]
) -> None:
    update_line = next(
        (line for line in header_lines if line.startswith("# Date of update")), ""
    )
    contract = {
        "schema_version": "argo_oxygen_multibasin_selection.v2",
        "extension_axis": "spatial_coverage",
        "source": {
            "provider": "Argo GDAC synchronized on AWS Open Data",
            "argo_doi": "10.17882/42182",
            "index_url": INDEX_URL,
            "source_base_url": SOURCE_BASE_URL,
            "index_update_line": update_line,
            "index_sha256": sha256(INDEX_PATH),
        },
        "common_time_start_utc": "2018-01-01T00:00:00Z",
        "common_time_end_utc": "2023-12-31T23:59:59Z",
        "target_profile_count_per_region": TARGET_PER_REGION,
        "require_distinct_platforms_within_region": True,
        "require_distinct_platforms_globally": True,
        "required_parameters": list(REQUIRED_PARAMETERS),
        "eligibility": {
            "doxy_data_modes": ["A", "D"],
            "minimum_finite_adjusted_doxy_levels": MIN_FINITE_DOXY,
            "minimum_maximum_adjusted_pressure_dbar": MIN_MAX_PRESSURE_DBAR,
        },
        "selection_policy": (
            "Choose one profile nearest the common-period midpoint per eligible platform, "
            "preferring delayed-mode DOXY; order platforms by deterministic greedy "
            "great-circle coverage from the declared region centroid; admit the first "
            "12 profiles that pass source-file validation."
        ),
        "regions": [
            {
                "id": region,
                "label": definition["label"],
                "bounds": definition["bounds"],
                "selection_centroid": definition["centroid"],
            }
            for region, definition in REGIONS.items()
        ],
        "selected_profiles": [row["profile_id"] for row in inventory],
        "normalized_tables": {
            "profile_levels.csv.gz": (
                "All source levels having valid adjusted pressure; retained for "
                "source provenance and not used as the oxygen-QC observation domain."
            ),
            "oxygen_observations.csv.gz": (
                "The QC observation domain: source levels having valid adjusted "
                "pressure and finite DOXY_ADJUSTED, with original source level indices."
            ),
        },
        "source_qc_policy": (
            "All finite DOXY_ADJUSTED observations are retained regardless of their "
            "source adjusted-QC code. Adjusted source QC codes are preserved as "
            "provenance; they do not define new QC targets and are not used to "
            "manufacture output flags."
        ),
        "pressure_to_depth": (
            "UNESCO/Saunders polynomial approximation with latitude-dependent gravity; "
            "pressure in dbar and positive depth in metres."
        ),
    }
    (SNAPSHOT_DIR / "selection_contract.json").write_text(
        json.dumps(contract, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def write_manifest() -> None:
    relative_paths = [
        "profile_levels.csv.gz",
        "oxygen_observations.csv.gz",
        "profile_inventory.csv",
        "selection_contract.json",
        "README.md",
        "collection_rejections.json",
        "source_index/argo_synthetic-profile_index.txt",
    ]
    relative_paths.extend(
        f"public_support/{path.name}"
        for path in sorted((SNAPSHOT_DIR / "public_support").glob("*"))
        if path.is_file()
    )
    relative_paths.extend(
        f"source_profiles/{path.name}"
        for path in sorted((SNAPSHOT_DIR / "source_profiles").glob("*.nc"))
    )
    files = []
    for relative_path in relative_paths:
        path = SNAPSHOT_DIR / relative_path
        files.append(
            {
                "relative_path": relative_path,
                "size_bytes": path.stat().st_size,
                "sha256": sha256(path),
            }
        )
    manifest = {
        "schema_version": "argo_oxygen_multibasin_snapshot.v2",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_dataset": "Argo GDAC BGC synthetic profiles",
        "source_doi": "10.17882/42182",
        "profile_count": TARGET_PER_REGION * len(REGIONS),
        "region_count": len(REGIONS),
        "pressure_level_count": sum(
            1
            for _ in read_compressed_csv_rows(SNAPSHOT_DIR / "profile_levels.csv.gz")
        ),
        "oxygen_observation_count": sum(
            1
            for _ in read_compressed_csv_rows(
                SNAPSHOT_DIR / "oxygen_observations.csv.gz"
            )
        ),
        "files": files,
    }
    (SNAPSHOT_DIR / "snapshot_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def read_compressed_csv_rows(path: Path):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        yield from csv.DictReader(handle)


def finalize_snapshot(
    header_lines: list[str],
    inventory: list[dict[str, object]],
    profile_levels: list[dict[str, object]],
    oxygen_observations: list[dict[str, object]],
    rejected: list[dict[str, str]],
) -> None:
    write_csv(SNAPSHOT_DIR / "profile_inventory.csv", INVENTORY_FIELDS, inventory)
    write_compressed_csv(
        SNAPSHOT_DIR / "profile_levels.csv.gz", PROFILE_LEVEL_FIELDS, profile_levels
    )
    write_compressed_csv(
        SNAPSHOT_DIR / "oxygen_observations.csv.gz",
        OXYGEN_OBSERVATION_FIELDS,
        oxygen_observations,
    )
    write_contract(header_lines, inventory)
    (SNAPSHOT_DIR / "collection_rejections.json").write_text(
        json.dumps(rejected, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (SNAPSHOT_DIR / "README.md").write_text(
        "# Frozen multi-basin BGC-Argo oxygen snapshot v2\n\n"
        "This snapshot contains the same 72 spatially selected adjusted BGC-Argo "
        "synthetic profiles as the frozen v1 snapshot. `profile_levels.csv.gz` "
        "retains every level with valid adjusted pressure for provenance. "
        "`oxygen_observations.csv.gz` is the scientific QC domain and contains "
        "only levels with finite `DOXY_ADJUSTED`, retaining original source level "
        "indices and adjusted source QC codes. Source QC codes are provenance, not "
        "new-QC target labels. See `selection_contract.json` for the exact source, "
        "period, bounds, eligibility, table semantics and selection method.\n",
        encoding="utf-8",
    )
    write_manifest()
    print(
        f"Wrote {len(inventory)} profiles, {len(profile_levels)} pressure levels and "
        f"{len(oxygen_observations)} oxygen observations"
    )
    print(f"Snapshot ready: {SNAPSHOT_DIR}")


def derive_from_legacy_snapshot() -> bool:
    """Re-normalize the existing immutable selection without network access."""
    legacy_inventory_path = LEGACY_SNAPSHOT_DIR / "profile_inventory.csv"
    legacy_index_path = (
        LEGACY_SNAPSHOT_DIR / "source_index" / "argo_synthetic-profile_index.txt"
    )
    legacy_source_dir = LEGACY_SNAPSHOT_DIR / "source_profiles"
    if not (
        legacy_inventory_path.is_file()
        and legacy_index_path.is_file()
        and legacy_source_dir.is_dir()
    ):
        return False

    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(legacy_index_path, INDEX_PATH)
    header_lines = []
    with INDEX_PATH.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.startswith("#"):
                break
            header_lines.append(line.rstrip("\n"))

    with legacy_inventory_path.open(encoding="utf-8", newline="") as handle:
        legacy_inventory = list(csv.DictReader(handle))

    source_dir = SNAPSHOT_DIR / "source_profiles"
    inventory: list[dict[str, object]] = []
    profile_levels: list[dict[str, object]] = []
    oxygen_observations: list[dict[str, object]] = []
    for legacy_row in legacy_inventory:
        source_path = legacy_source_dir / legacy_row["source_file"]
        profile_time = datetime.fromisoformat(
            legacy_row["profile_time"].replace("Z", "+00:00")
        )
        candidate = {
            "file": legacy_row["source_index_path"],
            "platform_number": legacy_row["platform_number"],
            "date": profile_time.strftime("%Y%m%d%H%M%S"),
            "latitude": float(legacy_row["latitude"]),
            "longitude": float(legacy_row["longitude"]),
            "region": legacy_row["ocean_region"],
            "parameter_data_mode": legacy_row["parameter_data_mode"],
        }
        row, levels, observations = normalize_profile(source_path, candidate)
        if row["profile_id"] != legacy_row["profile_id"]:
            raise RuntimeError(
                f"Profile identity changed while deriving v2: {legacy_row['profile_id']}"
            )
        shutil.copy2(source_path, source_dir / source_path.name)
        inventory.append(row)
        profile_levels.extend(levels)
        oxygen_observations.extend(observations)

    rejection_path = LEGACY_SNAPSHOT_DIR / "collection_rejections.json"
    rejected = json.loads(rejection_path.read_text()) if rejection_path.is_file() else []
    finalize_snapshot(
        header_lines, inventory, profile_levels, oxygen_observations, rejected
    )
    return True


def main() -> None:
    source_dir = SNAPSHOT_DIR / "source_profiles"
    candidate_cache = SNAPSHOT_DIR.parent / ".argo_candidate_cache"
    support_dir = SNAPSHOT_DIR / "public_support"
    source_dir.mkdir(parents=True, exist_ok=True)
    candidate_cache.mkdir(parents=True, exist_ok=True)
    support_dir.mkdir(parents=True, exist_ok=True)
    for source in sorted(SUPPORT_SOURCE.glob("*")):
        if source.is_file():
            shutil.copy2(source, support_dir / source.name)

    if derive_from_legacy_snapshot():
        return

    header_lines, rows_by_region = parse_index()
    inventory: list[dict[str, object]] = []
    profile_levels: list[dict[str, object]] = []
    oxygen_observations: list[dict[str, object]] = []
    rejected: list[dict[str, str]] = []
    selected_platforms: set[str] = set()
    for region in REGIONS:
        candidates = one_candidate_per_platform(rows_by_region[region])
        ordered = spatial_order(candidates, region)
        accepted = 0
        print(f"{region}: {len(ordered)} eligible distinct platforms")
        for batch_start in range(0, len(ordered), DOWNLOAD_BATCH_SIZE):
            batch = ordered[batch_start : batch_start + DOWNLOAD_BATCH_SIZE]
            download_errors: dict[str, str] = {}
            with ThreadPoolExecutor(max_workers=DOWNLOAD_WORKERS) as executor:
                futures = {}
                for candidate in batch:
                    relative_path = str(candidate["file"])
                    destination = candidate_cache / Path(relative_path).name
                    future = executor.submit(download_file, relative_path, destination)
                    futures[future] = relative_path
                for future in as_completed(futures):
                    relative_path = futures[future]
                    try:
                        future.result()
                    except Exception as exc:
                        download_errors[relative_path] = str(exc)

            for candidate in batch:
                relative_path = str(candidate["file"])
                destination = candidate_cache / Path(relative_path).name
                try:
                    if str(candidate["platform_number"]) in selected_platforms:
                        continue
                    if relative_path in download_errors:
                        raise RuntimeError(download_errors[relative_path])
                    row, levels, observations = normalize_profile(destination, candidate)
                except Exception as exc:  # rejection is recorded and bounded
                    rejected.append(
                        {
                            "region": region,
                            "source_index_path": relative_path,
                            "reason": str(exc),
                        }
                    )
                    print(f"  reject {relative_path}: {exc}", file=sys.stderr)
                    continue
                shutil.copy2(destination, source_dir / destination.name)
                inventory.append(row)
                profile_levels.extend(levels)
                oxygen_observations.extend(observations)
                selected_platforms.add(str(candidate["platform_number"]))
                accepted += 1
                print(
                    f"  accept {row['profile_id']} ({row['n_pressure_levels']} "
                    f"pressure levels, {row['n_oxygen_observations']} oxygen observations)"
                )
                if accepted == TARGET_PER_REGION:
                    break
            if accepted == TARGET_PER_REGION:
                break
        if accepted != TARGET_PER_REGION:
            raise SystemExit(
                f"Only {accepted}/{TARGET_PER_REGION} valid profiles for {region}; "
                "snapshot_manifest.json was not created"
            )

    selected_source_files = {str(row["source_file"]) for row in inventory}
    for source_path in source_dir.glob("*.nc"):
        if source_path.name not in selected_source_files:
            shutil.move(str(source_path), candidate_cache / source_path.name)
    finalize_snapshot(
        header_lines, inventory, profile_levels, oxygen_observations, rejected
    )


if __name__ == "__main__":
    main()
