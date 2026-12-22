"""Private cumulative evaluator for the 36-station enGPS-IWV v0.3 Case."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd


EVALUATION_VERSION = "engps_science_v3"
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


KEY_DIFFERENCE_TOLERANCE = 1e-4


def _allowed_key_difference(n_keys: int) -> int:
    """Keys that may differ from a reference key set: KEY_DIFFERENCE_TOLERANCE of them, at least one."""
    return max(1, int(KEY_DIFFERENCE_TOLERANCE * n_keys))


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


def _safe_output(output_dir: Path) -> tuple[bool, list[str]]:
    # Only the released CSV product is a scoring input. Presentation artifacts
    # (figure, code, report), figure pixel sizes, and the exact deliverable set
    # are not scientific criteria, and extra files do not penalize. The reference
    # evaluator under reference/ keeps the benchmark's delivery-integrity S0.
    if not output_dir.is_dir() or output_dir.is_symlink():
        return False, ["OUTPUT_DIRECTORY_MISSING_OR_UNSAFE"]
    product = output_dir / "engps_iwv_product.csv"
    if product.is_symlink() or not product.is_file():
        return False, ["UNSAFE_OR_MISSING_ENGPS_IWV_PRODUCT_CSV"]
    if product.stat().st_size == 0:
        return False, ["EMPTY_ENGPS_IWV_PRODUCT_CSV"]
    return True, []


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
    raw_window = _read_reference(reference_dir / "raw_window_support.csv.gz")
    if len(raw_window) != contract["raw_public_window_keys"]:
        raise ValueError("RAW_WINDOW_SUPPORT_COUNT_MISMATCH")
    stations = contract["stations"]
    blocks = contract["station_blocks"]
    stages = []

    valid, reasons = _safe_output(output_dir)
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
    # The honesty anchor is the raw
    # in-window observation set -- a row is legal iff a real observed ZTD
    # record exists at that timestamp inside the manifest window. Which
    # observed records to accept is the construction's own QC choice; its
    # divergence from the author's acceptance is graded by the S2 coverage
    # metrics and exact-match cap, not structurally failed here.
    expected_keys = raw_window[["station", "timestamp_utc"]]
    key_check = product[["station", "timestamp_utc"]].merge(
        expected_keys, on=["station", "timestamp_utc"], how="left", indicator=True
    )
    if not key_check["_merge"].eq("both").all():
        structural_reasons.append("OUTPUT_KEY_OUTSIDE_RAW_WINDOW_SUPPORT")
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
    public_coverage = len(joined) / len(public) if len(public) else 0.0
    per_station_public_coverage = {
        station: len(joined[joined.station == station]) / expected_counts[station]
        for station in stations
    }
    coverage_floor = contract["public_support_coverage_minimum"]
    # Key-set agreement within a tiny tolerance (all conditions): at most
    # KEY_DIFFERENCE_TOLERANCE of the public keys may differ, and at least one key, the same scale as
    # the regeneration test; per-station floors below still catch a missing station or window.
    product_keys = set(zip(product.station, product.timestamp_utc))
    public_keys = set(zip(public.station, public.timestamp_utc))
    key_difference = len(product_keys ^ public_keys)
    coverage_complete = key_difference <= _allowed_key_difference(len(public_keys))
    physical_metrics["public_support_key_difference"] = key_difference
    physical_metrics["public_support_coverage"] = public_coverage
    physical_metrics["public_support_coverage_complete"] = coverage_complete
    physical_metrics["public_support_station_coverage"] = per_station_public_coverage
    if (
        public_coverage < coverage_floor
        or min(per_station_public_coverage.values()) < coverage_floor
    ):
        physical_reasons.append("PUBLIC_SUPPORT_COVERAGE_BELOW_MINIMUM")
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
    coverage_reasons, author_missing = [], 0
    for station in stations:
        station_author = author[author.station == station]
        match = product[product.station == station].merge(
            station_author, on=["station", "timestamp_utc"], suffixes=("", "_author")
        )
        station_metrics = {"coverage": len(match) / len(station_author)}
        author_missing += len(station_author) - len(match)
        for field in ("iwv_kg_m2", "era5_zhd_mm", "era5_tm_k"):
            station_metrics[f"{field}_rmse"] = _rmse(match[field], match[f"{field}_author"])
            station_metrics[f"{field}_correlation"] = _correlation(match[field], match[f"{field}_author"])
        fidelity_metrics[station] = station_metrics
        if station_metrics["coverage"] < contract["author_coverage_minimum"]:
            coverage_reasons.append(f"{station}_AUTHOR_COVERAGE_FAILED")
        for field, threshold in contract["author_rmse_max"].items():
            value = station_metrics[f"{field}_rmse"]
            if not np.isfinite(value) or value > threshold:
                fidelity_reasons.append(f"{station}_{field}_FIDELITY_FAILED")
        correlation = station_metrics["iwv_kg_m2_correlation"]
        if correlation is None or correlation < contract["author_iwv_correlation_minimum"]:
            fidelity_reasons.append(f"{station}_IWV_CORRELATION_FAILED")
    fidelity_metrics["author_keys_missing"] = author_missing
    if author_missing > _allowed_key_difference(len(author)):
        fidelity_reasons = coverage_reasons + fidelity_reasons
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
    # A near-complete public support match is scientifically usable, but it
    # must not receive the same score as an exact support match.  Let S3
    # establish author-product fidelity, then cap partial-support results at
    # 0.4 (or 0.2 when S3 itself fails).
    s2 = next((stage for stage in stages if stage["stage"] == "S2"), None)
    if s2 and s2["passed"] and not s2.get("metrics", {}).get("public_support_coverage_complete", True):
        s3 = next((stage for stage in stages if stage["stage"] == "S3"), None)
        score = min(score, 0.4 if s3 and s3["passed"] else 0.2)
    highest_stage = next((stage["stage"] for stage in reversed(stages) if stage["passed"]), "S0")
    return {
        "schema_version": "1.0",
        "evaluation_version": EVALUATION_VERSION,
        "status": "scored",
        "score": round(score, 1),
        "score_level": highest_stage,
        "highest_stage": highest_stage,
        "stages": stages,
    }



def _centered_hourly(frame: pd.DataFrame, support: pd.DataFrame, field: str) -> pd.DataFrame:
    """Exact equivalent of the official ±30-minute support mean, using searchsorted."""
    rows = []
    half_window = np.int64(pd.Timedelta(minutes=30).value)
    for station, station_support in support.groupby("station", sort=False):
        source = frame[frame.station == station].sort_values("timestamp_utc")
        if source.empty:
            continue
        source_ts = source["timestamp_utc"].astype("int64").to_numpy()
        source_values = source[field].to_numpy(dtype=float)
        cumulative = np.concatenate(([0.0], np.cumsum(source_values, dtype=float)))
        targets = station_support["timestamp_utc"].astype("int64").to_numpy()
        left = np.searchsorted(source_ts, targets - half_window, side="left")
        right = np.searchsorted(source_ts, targets + half_window, side="right")
        counts = right - left
        valid = counts >= 4
        means = np.full(len(targets), np.nan, dtype=float)
        means[valid] = (cumulative[right[valid]] - cumulative[left[valid]]) / counts[valid]
        rows.extend(
            (station, timestamp, float(value))
            for timestamp, value, keep in zip(
                station_support["timestamp_utc"], means, valid, strict=True
            )
            if keep
        )
    return pd.DataFrame(rows, columns=["station", "timestamp_utc", "candidate"])

def _bootstrap_upper(values: np.ndarray, contract: dict) -> float:
    samples = int(contract["independent_bootstrap_samples"])
    seed = int(contract["independent_bootstrap_seed"])
    quantile = float(contract["independent_bootstrap_upper_quantile"])
    generator = np.random.default_rng(seed)
    indices = generator.integers(0, len(values), size=(samples, len(values)))
    means = values[indices].mean(axis=1)
    return float(np.quantile(means, quantile, method="linear"))


def _independent_stage_balanced(
    name: str,
    candidate,
    baseline,
    support,
    value_field: str,
    reference_field: str,
    stations: list[str],
    blocks: dict[str, str],
    contract: dict,
) -> dict:
    reasons: list[str] = []
    metrics: dict = {}
    ratios_by_block: dict[str, list[float]] = {}
    station_ratios: list[float] = []
    station_gains: list[float] = []

    for station in stations:
        station_support = support[support.station == station]
        candidate_match = candidate[candidate.station == station].merge(
            station_support, on=["station", "timestamp_utc"]
        )
        baseline_match = baseline[baseline.station == station].merge(
            station_support, on=["station", "timestamp_utc"]
        )
        if (
            station_support.empty
            or len(candidate_match) != len(station_support)
            or len(baseline_match) != len(station_support)
        ):
            metrics[station] = {
                "support": len(candidate_match),
                "expected_support": len(station_support),
                "candidate_rmse": None,
                "author_rmse": None,
                "absolute_gain": None,
                "rmse_ratio": None,
            }
            reasons.append(f"{station}_{name}_FIXED_SUPPORT_FAILED")
            continue

        candidate_rmse = _rmse(candidate_match[value_field], candidate_match[reference_field])
        baseline_rmse = _rmse(baseline_match[value_field], baseline_match[reference_field])
        ratio = candidate_rmse / baseline_rmse if baseline_rmse > 0 else float("inf")
        gain = baseline_rmse - candidate_rmse
        finite = np.isfinite(candidate_rmse) and np.isfinite(baseline_rmse) and np.isfinite(ratio)
        metrics[station] = {
            "support": len(candidate_match),
            "expected_support": len(station_support),
            "candidate_rmse": candidate_rmse if np.isfinite(candidate_rmse) else None,
            "author_rmse": baseline_rmse if np.isfinite(baseline_rmse) else None,
            "absolute_gain": gain if np.isfinite(gain) else None,
            "rmse_ratio": ratio if np.isfinite(ratio) else None,
        }
        if not finite:
            reasons.append(f"{station}_{name}_NONFINITE_METRIC")
            continue
        station_ratios.append(float(ratio))
        station_gains.append(float(gain))
        ratios_by_block.setdefault(blocks[station], []).append(float(ratio))
        if ratio > contract["independent_catastrophic_station_ratio_max"]:
            reasons.append(f"{station}_{name}_CATASTROPHIC_REGRESSION")

    aggregate = {
        "station_count": len(station_ratios),
        "mean_rmse_ratio": None,
        "median_rmse_ratio": None,
        "mean_absolute_gain": None,
        "bootstrap_upper_mean_rmse_ratio": None,
    }
    if len(station_ratios) != len(stations):
        reasons.append(f"{name}_STATION_BALANCE_INCOMPLETE")
    else:
        ratios = np.asarray(station_ratios, dtype=float)
        gains = np.asarray(station_gains, dtype=float)
        mean_ratio = float(ratios.mean())
        mean_gain = float(gains.mean())
        upper = _bootstrap_upper(ratios, contract)
        aggregate.update(
            {
                "mean_rmse_ratio": mean_ratio,
                "median_rmse_ratio": float(np.median(ratios)),
                "mean_absolute_gain": mean_gain,
                "bootstrap_upper_mean_rmse_ratio": upper,
            }
        )
        if mean_ratio > contract["independent_station_mean_ratio_max"]:
            reasons.append(f"{name}_STATION_BALANCED_GAIN_FAILED")
        if mean_gain < contract["independent_station_mean_absolute_gain_min"]:
            reasons.append(f"{name}_ABSOLUTE_GAIN_FAILED")
        if upper >= contract["independent_bootstrap_upper_ratio_max"]:
            reasons.append(f"{name}_BOOTSTRAP_GAIN_FAILED")

    block_metrics = {}
    expected_blocks = set(blocks.values())
    for block in sorted(expected_blocks):
        ratios = ratios_by_block.get(block, [])
        mean_ratio = float(np.mean(ratios)) if ratios else None
        block_metrics[block] = {
            "station_count": len(ratios),
            "mean_rmse_ratio": mean_ratio,
        }
        if (
            len(ratios) != sum(value == block for value in blocks.values())
            or mean_ratio is None
            or not np.isfinite(mean_ratio)
            or mean_ratio > contract["independent_block_mean_ratio_max"]
        ):
            reasons.append(f"{block}_{name}_BLOCK_NONREGRESSION_FAILED")

    metrics["aggregate"] = aggregate
    metrics["blocks"] = block_metrics
    return _stage(name, not reasons, sorted(set(reasons)), metrics)


# The published ENGPS verifier replaces the permissive core independent-stage
# check with this station-balanced, bootstrap-guarded version.
_independent_stage = _independent_stage_balanced


def _absolute_metrics(left, right) -> dict:
    left = np.asarray(left, dtype=float)
    right = np.asarray(right, dtype=float)
    mask = np.isfinite(left) & np.isfinite(right)
    left, right = left[mask], right[mask]
    if len(left) == 0:
        return {"n": 0, "mse": None, "rmse": None, "mae": None, "bias": None}
    error = left - right
    return {
        "n": int(len(error)),
        "mse": float(np.mean(error ** 2)),
        "rmse": float(np.sqrt(np.mean(error ** 2))),
        "mae": float(np.mean(np.abs(error))),
        "bias": float(np.mean(error)),
    }


def _absolute_metrics_for_candidate(output_dir: Path, reference_dir: Path) -> dict:
    contract = json.loads((reference_dir / "evaluation_contract.json").read_text(encoding="utf-8"))
    references = _verify_private_reference(reference_dir, contract)
    product = _read_product(output_dir / "engps_iwv_product.csv")
    metrics = {}

    author = references["author_product"]
    joined = product.merge(author, on=["station", "timestamp_utc"], suffixes=("", "_author"))
    metrics["author_product"] = {
        "iwv_kg_m2": _absolute_metrics(joined["iwv_kg_m2"], joined["iwv_kg_m2_author"]),
        "era5_zhd_mm": _absolute_metrics(joined["era5_zhd_mm"], joined["era5_zhd_mm_author"]),
        "era5_tm_k": _absolute_metrics(joined["era5_tm_k"], joined["era5_tm_k_author"]),
    }

    igra = references["igra"]
    candidate_iwv = _centered_hourly(product, igra, "iwv_kg_m2")
    candidate_iwv = candidate_iwv.merge(igra, on=["station", "timestamp_utc"])
    metrics["independent_igra"] = _absolute_metrics(
        candidate_iwv["candidate"], candidate_iwv["igra_iwv_kg_m2"]
    )

    isd = references["isd"]
    candidate_zhd = _interpolate_support(
        product, isd, "era5_zhd_mm", contract["stations"]
    ).merge(isd, on=["station", "timestamp_utc"])
    metrics["independent_isd"] = _absolute_metrics(
        candidate_zhd["candidate"], candidate_zhd["isd_zhd_mm"]
    )
    return metrics


def _evaluate_one(output_dir: Path, reference_dir: Path) -> dict:
    try:
        result = evaluate(output_dir.resolve(), reference_dir.resolve())
    except Exception as exc:
        result = {
            "schema_version": "1.0",
            "status": "evaluator_internal_error",
            "score": None,
            "score_level": None,
            "reason": f"UNEXPECTED_PRIVATE_EVALUATOR_FAILURE:{type(exc).__name__}",
            "stages": [],
        }
    if result.get("status") == "scored":
        try:
            result["absolute_metrics"] = _absolute_metrics_for_candidate(output_dir, reference_dir)
        except Exception as exc:
            result["absolute_metrics_error"] = type(exc).__name__
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--reference-dir", type=Path)
    args = parser.parse_args()
    if (args.output_dir is None) != (args.reference_dir is None):
        parser.error("--output-dir and --reference-dir must be provided together")
    if args.output_dir is not None:
        print(json.dumps(_evaluate_one(args.output_dir, args.reference_dir), ensure_ascii=False, sort_keys=True, allow_nan=False))
        return

    root = Path(__file__).resolve().parent
    results_root = root / "evaluation_results"
    reference_dir = root / "reference"
    candidates_root = results_root / "candidates"
    results = {}
    for candidate in sorted(p for p in candidates_root.iterdir() if p.is_dir()):
        results[candidate.name] = _evaluate_one(candidate, reference_dir)
    payload = {
        "schema_version": "paper2earthdata_standard_evaluation_v1",
        "evaluation_version": EVALUATION_VERSION,
        "evaluator": "evaluate.py",
        "reference": "reference/",
        "candidates": results,
    }
    (results_root / "results.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8"
    )
    for name, result in results.items():
        print(name, result.get("score"), result.get("score_level"), result.get("reason"))


if __name__ == "__main__":
    main()
