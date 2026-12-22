from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from datetime import date, datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from edp_io import input_path, output_path, params


P = params({
    "formal_sigma_filter_m": 0.02,
    "wrms_rejection_multiple": 3.0,
    "maximum_clip_iterations": 20,
    "days_per_year": 365.25,
    "figure_dpi": 160,
})

COMPONENTS = ("north", "east", "up")
CSV_COLUMNS = [
    "station_id", "north_mm_per_year", "east_mm_per_year", "up_mm_per_year",
    "north_uncertainty_mm_per_year", "east_uncertainty_mm_per_year",
    "up_uncertainty_mm_per_year", "n_observations", "first_date", "last_date",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def verify_public_manifest(path: Path, root: Path) -> dict:
    if not path.exists():
        return {"available": False, "verified_files": 0}
    manifest = json.loads(path.read_text(encoding="utf-8"))
    entries = manifest.get("files_without_this_manifest", [])
    for item in entries:
        rel = Path(item["path"])
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError(f"unsafe public-manifest path: {item['path']}")
        candidate = root / rel
        if not candidate.is_file():
            raise ValueError(f"public-manifest file missing: {item['path']}")
        if candidate.stat().st_size != item["bytes"]:
            raise ValueError(f"public-manifest size mismatch: {item['path']}")
        if sha256_file(candidate) != item["sha256"]:
            raise ValueError(f"public-manifest SHA-256 mismatch: {item['path']}")
    return {
        "available": True,
        "schema_version": manifest.get("schema_version"),
        "case_id": manifest.get("case_id"),
        "verified_files": len(entries),
        "dataset_doi": manifest.get("dataset_doi"),
    }


def input_snapshot_label(root: Path, public_verification: dict) -> str:
    """Return a stable label for the two shipped, manifest-identified snapshots."""
    case_id = public_verification.get("case_id")
    if case_id == "solid_earth/frednet_gnss_velocity_igs20_v01":
        return "reproduction_igb14_2002_2022"
    if case_id == "frednet_one_station_sample":
        return "sample_input"
    return root.name


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def read_stations(path: Path) -> list[dict[str, str]]:
    rows = read_csv_rows(path)
    if not rows:
        raise ValueError("station_manifest.csv is empty")
    seen = set()
    for row in rows:
        station = row.get("station_id", "")
        if not re.fullmatch(r"[A-Z0-9]{4}", station):
            raise ValueError(f"invalid station identifier: {station!r}")
        if station in seen:
            raise ValueError(f"duplicate station identifier: {station}")
        seen.add(station)
        rel = Path(row.get("pos_file", ""))
        if rel.is_absolute() or ".." in rel.parts or rel.name != str(rel):
            raise ValueError(f"invalid position filename for {station}")
    return rows


def read_offsets(path: Path, stations: set[str]) -> dict[str, list[date]]:
    result = {station: [] for station in stations}
    for row in read_csv_rows(path):
        station = row.get("station_id", "")
        if station not in stations:
            raise ValueError(f"offset references unknown station: {station}")
        result[station].append(date.fromisoformat(row["offset_date"]))
    return {station: sorted(set(values)) for station, values in result.items()}


def date_to_mjd(day: date) -> float:
    return float(day.toordinal() - 678576)


def parse_position(path: Path, contract: dict) -> dict:
    lines = path.read_text(encoding="utf-8").splitlines()
    exact_header = contract["header"]["exact_line"]
    try:
        header_index = lines.index(exact_header)
    except ValueError as exc:
        raise ValueError(f"required PBO column header absent in {path.name}") from exc
    raw_rows = [line for line in lines[header_index + 1:] if line.strip()]
    indices = contract["data_rows"]["field_indices_zero_based"]
    expected_fields = contract["data_rows"]["exact_field_count"]
    numeric_indices = contract["data_rows"]["validation"]["numeric_field_indices"]
    date_pattern = re.compile(contract["data_rows"]["validation"]["date_regex"])
    time_pattern = re.compile(contract["data_rows"]["validation"]["time_regex"])
    solution_pattern = re.compile(contract["data_rows"]["validation"]["solution_regex"])
    tolerance = contract["data_rows"]["validation"]["modified_julian_date_tolerance_days"]
    dates, values, sigmas = [], [], []
    for row_number, line in enumerate(raw_rows, start=1):
        fields = line.split()
        if len(fields) != expected_fields:
            raise ValueError(f"{path.name} data row {row_number} has {len(fields)} fields")
        if not date_pattern.fullmatch(fields[indices["date_yyyymmdd"]]):
            raise ValueError(f"{path.name} invalid date token on data row {row_number}")
        if not time_pattern.fullmatch(fields[indices["time_hhmmss"]]):
            raise ValueError(f"{path.name} invalid time token on data row {row_number}")
        if not solution_pattern.fullmatch(fields[indices["solution"]]):
            raise ValueError(f"{path.name} invalid solution token on data row {row_number}")
        try:
            numeric = {index: float(fields[index]) for index in numeric_indices}
            day = datetime.strptime(fields[0], "%Y%m%d").date()
        except ValueError as exc:
            raise ValueError(f"{path.name} malformed data row {row_number}") from exc
        time_token = fields[indices["time_hhmmss"]]
        seconds = int(time_token[0:2]) * 3600 + int(time_token[2:4]) * 60 + int(time_token[4:6])
        expected_mjd = date_to_mjd(day) + seconds / 86400.0
        if math.isfinite(numeric[indices["modified_julian_date"]]) and abs(
            numeric[indices["modified_julian_date"]] - expected_mjd
        ) > tolerance:
            raise ValueError(f"{path.name} MJD/date mismatch on data row {row_number}")
        dates.append(day)
        values.append([numeric[indices[f"{component}_m"]] for component in COMPONENTS])
        sigmas.append([numeric[indices[f"{component}_sigma_m"]] for component in COMPONENTS])
    if not dates:
        raise ValueError(f"no observations in {path.name}")
    if len(set(dates)) != len(dates):
        raise ValueError(f"duplicate dates in {path.name}")
    order = np.argsort(np.array([d.toordinal() for d in dates]))
    return {
        "dates": np.array(dates, dtype=object)[order],
        "values": np.asarray(values, dtype=float)[order],
        "sigmas": np.asarray(sigmas, dtype=float)[order],
        "reference_frame": parse_reference_frame(lines),
    }


def parse_reference_frame(lines: list[str]) -> str:
    prefix = "PBO Station Position Time Series. Reference Frame :"
    for line in lines:
        if line.startswith(prefix):
            frame = line.split(":", 1)[1].strip()
            if frame:
                return frame
    raise ValueError("position file does not declare a reference frame")


def design_matrix(dates: np.ndarray, offset_dates: list[date]) -> tuple[np.ndarray, list[date], date]:
    origin = dates[0]
    time_years = np.array([(day - origin).days / P["days_per_year"] for day in dates])
    columns = [
        np.ones(len(dates)), time_years,
        np.sin(2.0 * np.pi * time_years), np.cos(2.0 * np.pi * time_years),
        np.sin(4.0 * np.pi * time_years), np.cos(4.0 * np.pi * time_years),
    ]
    effective = []
    signatures = set()
    for epoch in sorted(offset_dates):
        indicator = np.array([day >= epoch for day in dates], dtype=float)
        signature = indicator.tobytes()
        if indicator.min() == indicator.max() or signature in signatures:
            continue
        signatures.add(signature)
        columns.append(indicator)
        effective.append(epoch)
    return np.column_stack(columns), effective, origin


def weighted_fit(X: np.ndarray, y: np.ndarray, sigma: np.ndarray) -> dict:
    weighted_X = X / sigma[:, None]
    weighted_y = y / sigma
    beta, _, rank, _ = np.linalg.lstsq(weighted_X, weighted_y, rcond=None)
    if rank != X.shape[1]:
        raise ValueError(f"rank-deficient fit ({rank} of {X.shape[1]})")
    residual = y - X @ beta
    weights = 1.0 / np.square(sigma)
    wrms = math.sqrt(float(np.sum(weights * np.square(residual)) / np.sum(weights)))
    degrees_freedom = len(y) - X.shape[1]
    if degrees_freedom <= 0:
        raise ValueError("insufficient degrees of freedom")
    reduced_chi_square = float(np.sum(np.square(residual / sigma)) / degrees_freedom)
    covariance = np.linalg.inv(weighted_X.T @ weighted_X) * reduced_chi_square
    trend_se = math.sqrt(max(0.0, float(covariance[1, 1])))
    return {"beta": beta, "residual": residual, "wrms": wrms, "trend_se": trend_se}


def fit_station(parsed: dict, offset_dates: list[date]) -> dict:
    values, sigmas, dates = parsed["values"], parsed["sigmas"], parsed["dates"]
    finite = np.all(np.isfinite(values), axis=1) & np.all(np.isfinite(sigmas), axis=1)
    sigma_ok = np.all((sigmas > 0.0) & (sigmas <= P["formal_sigma_filter_m"]), axis=1)
    eligible = finite & sigma_ok
    X, effective_offsets, origin = design_matrix(dates, offset_dates)
    minimum = X.shape[1] + 1
    if int(eligible.sum()) < minimum:
        raise ValueError(f"only {eligible.sum()} eligible observations for {X.shape[1]} parameters")
    retained = eligible.copy()
    clip_iterations = 0
    converged = False
    fits = None
    for iteration in range(P["maximum_clip_iterations"] + 1):
        fits = [weighted_fit(X[retained], values[retained, j], sigmas[retained, j]) for j in range(3)]
        retained_indices = np.flatnonzero(retained)
        reject_local = np.zeros(len(retained_indices), dtype=bool)
        for fit in fits:
            reject_local |= np.abs(fit["residual"]) > P["wrms_rejection_multiple"] * fit["wrms"]
        if not reject_local.any():
            converged = True
            break
        if iteration == P["maximum_clip_iterations"]:
            break
        if len(retained_indices) - int(reject_local.sum()) < minimum:
            raise ValueError("WRMS rejection would leave insufficient observations")
        retained[retained_indices[reject_local]] = False
        clip_iterations += 1
    if not converged or fits is None:
        raise RuntimeError("synchronized WRMS clipping did not converge")
    prediction = np.column_stack([X @ fit["beta"] for fit in fits])
    return {
        "dates": dates, "values": values, "sigmas": sigmas, "eligible": eligible,
        "retained": retained, "prediction": prediction, "fits": fits,
        "effective_offsets": effective_offsets, "origin": origin,
        "clip_iterations": clip_iterations, "converged": converged,
    }


def make_velocity_figure(rows: list[dict], path: Path) -> None:
    stations = [row["station_id"] for row in rows]
    y = np.arange(len(rows))
    colors = {"north": "#b2182b", "east": "#2166ac", "up": "#1b7837"}
    fig, axes = plt.subplots(1, 3, figsize=(13.5, max(6.0, 0.36 * len(rows))), sharey=True)
    for axis, component in zip(axes, COMPONENTS):
        velocity = np.array([row[f"{component}_mm_per_year"] for row in rows])
        uncertainty = np.array([row[f"{component}_uncertainty_mm_per_year"] for row in rows])
        axis.errorbar(velocity, y, xerr=uncertainty, fmt="o", ms=4, color=colors[component],
                      ecolor=colors[component], capsize=2, linewidth=1)
        axis.axvline(0, color="0.55", linewidth=0.8)
        axis.set_title(component.capitalize())
        axis.set_xlabel("Velocity (mm/year), ±1σ")
        axis.grid(axis="x", color="0.9", linewidth=0.7)
    axes[0].set_yticks(y, stations)
    axes[0].invert_yaxis()
    fig.suptitle("FReDNet long-term velocities in IGb14")
    fig.tight_layout()
    fig.savefig(path, dpi=P["figure_dpi"], metadata={"Software": "FReDNet executable data product"})
    plt.close(fig)


def deterministic_subset(count: int) -> list[int]:
    if count <= 3:
        return list(range(count))
    return sorted(set((0, count // 2, count - 1)))


def make_diagnostics_figure(stations: list[str], results: dict[str, dict], path: Path) -> None:
    selected = [stations[index] for index in deterministic_subset(len(stations))]
    fig, axes = plt.subplots(len(selected), 3, figsize=(15, 3.25 * len(selected)), squeeze=False)
    colors = {"north": "#b2182b", "east": "#2166ac", "up": "#1b7837"}
    for row_index, station in enumerate(selected):
        fit = results[station]
        plot_dates = [datetime.combine(day, datetime.min.time()) for day in fit["dates"]]
        wrms_rejected = fit["eligible"] & ~fit["retained"]
        unusable = ~fit["eligible"]
        for component_index, component in enumerate(COMPONENTS):
            axis = axes[row_index, component_index]
            valid_y = np.isfinite(fit["values"][:, component_index])
            axis.plot(np.array(plot_dates)[fit["retained"]], fit["values"][fit["retained"], component_index] * 1000,
                      ".", ms=1.5, alpha=0.45, color=colors[component], label="retained")
            mask = wrms_rejected & valid_y
            axis.plot(np.array(plot_dates)[mask], fit["values"][mask, component_index] * 1000,
                      "x", ms=4, mew=0.8, color="#d73027", label="WRMS rejected")
            mask = unusable & valid_y
            axis.plot(np.array(plot_dates)[mask], fit["values"][mask, component_index] * 1000,
                      ".", ms=2.5, color="#fdae61", label="sigma/unusable")
            axis.plot(plot_dates, fit["prediction"][:, component_index] * 1000,
                      color="black", linewidth=1.0, label="fit")
            for offset in fit["effective_offsets"]:
                axis.axvline(offset, color="#762a83", linestyle="--", linewidth=0.8,
                             label="listed offset" if offset == fit["effective_offsets"][0] else None)
            axis.set_title(f"{station} — {component}")
            axis.set_ylabel("Displacement (mm)")
            axis.grid(color="0.92", linewidth=0.6)
    unique = {}
    for axis in axes.flat:
        handles, labels = axis.get_legend_handles_labels()
        unique.update(zip(labels, handles))
    fig.suptitle("Deterministic fit diagnostics subset", y=0.998)
    fig.legend(unique.values(), unique.keys(), loc="upper center", bbox_to_anchor=(0.5, 0.975),
               ncol=max(1, len(unique)), frameon=False)
    fig.tight_layout(rect=(0, 0, 1, 0.925))
    fig.savefig(path, dpi=P["figure_dpi"], metadata={"Software": "FReDNet executable data product"})
    plt.close(fig)


def main() -> None:
    station_manifest_path = input_path("station_manifest.csv")
    root = station_manifest_path.parent
    positions_root = input_path("positions")
    public_verification = verify_public_manifest(input_path("public_manifest.json"), root)
    method_contract = json.loads(input_path("method_contract.json").read_text(encoding="utf-8"))
    format_contract = json.loads(input_path("input_format_contract.json").read_text(encoding="utf-8"))
    required = method_contract["required_static_values"]
    for key in ("formal_sigma_filter_m", "wrms_rejection_multiple", "maximum_clip_iterations"):
        if P[key] != required[key]:
            raise ValueError(f"parameter {key} conflicts with authoritative method contract")
    station_rows = read_stations(station_manifest_path)
    station_ids = [row["station_id"] for row in station_rows]
    offsets = read_offsets(input_path("station_offsets.csv"), set(station_ids))
    table_rows, diagnostics, fit_results, frames = [], {}, {}, set()
    for station_row in station_rows:
        station = station_row["station_id"]
        parsed = parse_position(positions_root / station_row["pos_file"], format_contract)
        frames.add(parsed["reference_frame"])
        fitted = fit_station(parsed, offsets[station])
        fit_results[station] = fitted
        n_input = len(fitted["dates"])
        n_after = int(fitted["eligible"].sum())
        n_observations = int(fitted["retained"].sum())
        retained_dates = fitted["dates"][fitted["retained"]]
        row = {"station_id": station}
        for index, component in enumerate(COMPONENTS):
            row[f"{component}_mm_per_year"] = float(fitted["fits"][index]["beta"][1] * 1000)
            row[f"{component}_uncertainty_mm_per_year"] = float(fitted["fits"][index]["trend_se"] * 1000)
        row.update(n_observations=n_observations, first_date=retained_dates[0].isoformat(),
                   last_date=retained_dates[-1].isoformat())
        table_rows.append(row)
        diagnostics[station] = {
            "n_input": n_input,
            "n_after_sigma_filter": n_after,
            "n_observations": n_observations,
            "n_rejected_sigma": n_input - n_after,
            "n_rejected_wrms": n_after - n_observations,
            "clip_iterations": fitted["clip_iterations"],
            "converged": fitted["converged"],
            "final_wrms_mm": {component: float(fitted["fits"][j]["wrms"] * 1000)
                              for j, component in enumerate(COMPONENTS)},
            "listed_offset_dates": [value.isoformat() for value in offsets[station]],
            "effective_offset_dates": [value.isoformat() for value in fitted["effective_offsets"]],
        }
    if len(frames) != 1:
        raise ValueError(f"inconsistent reference frames: {sorted(frames)}")
    with output_path("velocity_estimates.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(table_rows)
    method = dict(required)
    method.update({
        "schema_version": method_contract["schema_version"],
        "input_snapshot": input_snapshot_label(root, public_verification),
        "reference_frame": next(iter(frames)),
        "time_basis": f"elapsed days from each station's first input epoch divided by {P['days_per_year']}",
        "seasonal_terms": ["annual sine and cosine", "semiannual sine and cosine"],
        "shared_valid_day_mask": True,
        "public_manifest_verification": public_verification,
        "station_diagnostics": diagnostics,
    })
    output_path("method.json").write_text(json.dumps(method, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    make_velocity_figure(table_rows, output_path("velocity_summary.png"))
    make_diagnostics_figure(station_ids, fit_results, output_path("fit_diagnostics.png"))


if __name__ == "__main__":
    main()
