#!/usr/bin/env python3
"""Evaluate a Kühtai daily SWE product against the supplied references."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import sys
from collections import defaultdict
from pathlib import Path


PRODUCT_NAME = "nh_swe_kuhtai.csv.gz"
EXPECTED_COLUMNS = {"date", "swe_mm"}
ROW_LIMIT = 10000
# The task fixes SWE in millimetres but not the decimals. Rounding to whole mm moves each
# value, hence each RMSE, by at most 0.5 mm, so a reference level is met within that.
PRECISION_MARGIN_MM = 0.5
EPS = 1e-9


def result(stage: str, passed: bool, reasons: list[str], metrics: dict) -> dict:
    return {"stage": stage, "passed": bool(passed), "reasons": reasons, "metrics": metrics}


def open_csv(path: Path):
    """Open a UTF-8 CSV, requiring gzip when the suffix says .gz."""
    if path.suffix == ".gz":
        with path.open("rb") as raw:
            if raw.read(2) != b"\x1f\x8b":
                raise ValueError("the required .gz product is not gzip-compressed")
        return gzip.open(path, "rt", encoding="utf-8-sig", newline="")
    return path.open("rt", encoding="utf-8-sig", newline="")


def read_rows(path: Path, required: set[str]) -> tuple[list[str], list[dict[str, str]]]:
    with open_csv(path) as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("CSV has no header")
        names = list(reader.fieldnames)
        if len(names) != len(set(names)):
            raise ValueError("CSV has duplicate column names")
        if not required.issubset(names):
            raise ValueError("CSV is missing required named columns")
        rows = []
        for row in reader:
            rows.append(row)
            if len(rows) > ROW_LIMIT:
                raise ValueError("CSV exceeds the safe row limit")
    return names, rows


def ref_file(reference_dir: Path, name: str) -> Path:
    direct = reference_dir / "data" / name
    if direct.is_file():
        return direct
    alternate = reference_dir / name
    if alternate.is_file():
        return alternate
    raise FileNotFoundError(f"reference file is unavailable: {name}")


def finite_float(value: str, label: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} contains a non-numeric value") from exc
    if not math.isfinite(number):
        raise ValueError(f"{label} contains a non-finite value")
    return number


def rmse(errors: list[float]) -> float:
    return math.sqrt(sum(x * x for x in errors) / len(errors))


def quality_metrics(
    dates: list[str], swe: list[float], input_rows: list[dict[str, str]]
) -> dict[str, float | int]:
    from datetime import date

    depth = [finite_float(r["snow_depth_m"], "reference snow depth") for r in input_rows]
    positive = [i for i, h in enumerate(depth) if h > 0.0]

    accumulation_count = 0
    accumulation_consistent = 0
    # Positive-depth days after the new snow module has fired (an increase > tau) since
    # the last snow-free day. Before that, the article (Sect. 3.2) can be read as leaving
    # sub-tau depth to the scaling module with no snow layer, i.e. zero SWE.
    layered: list[int] = []
    has_layer = False
    for i in range(len(swe)):
        consecutive = False
        if i > 0:
            # Input consists of two blocks. Never compare state across their gap.
            previous_year, previous_month, previous_day = map(int, dates[i - 1].split("-"))
            year, month, day = map(int, dates[i].split("-"))
            consecutive = (
                date(year, month, day) - date(previous_year, previous_month, previous_day)
            ).days == 1
        if not consecutive or depth[i] <= 0.0:
            has_layer = False
        if consecutive and depth[i] - depth[i - 1] > 0.024:  # article Sect. 3.2: tau = 2.4 cm
            has_layer = True
            accumulation_count += 1
            if swe[i] + EPS >= swe[i - 1]:
                accumulation_consistent += 1
        if has_layer and depth[i] > 0.0:
            layered.append(i)

    densities = [swe[i] / depth[i] for i in layered]
    density_ok = sum(40.0 <= d <= 610.0 for d in densities)
    positive_swe = sum(swe[i] > EPS for i in layered)

    return {
        "positive_depth_days": len(positive),
        "layered_snow_days": len(layered),
        "positive_swe_fraction": positive_swe / len(layered),
        "plausible_bulk_density_fraction": density_ok / len(densities),
        "accumulation_events": accumulation_count,
        "nondecreasing_accumulation_fraction": (
            accumulation_consistent / accumulation_count if accumulation_count else 0.0
        ),
    }


def validation_metrics(
    candidate_by_date: dict[str, float], observation_rows: list[dict[str, str]]
) -> dict[str, dict[str, float | int]]:
    grouped: dict[str, list[tuple[str, int, float, float]]] = defaultdict(list)
    for row in observation_rows:
        date = row["date"]
        if date not in candidate_by_date:
            continue
        observed = (row["observed_swe_mm"] or "").strip()
        if observed == "" or observed.lower() in {"nan", "na"}:
            continue  # a missing observation is not a pair, and not zero SWE
        grouped[row["evaluation_split"]].append(
            (
                date,
                int(row["snow_year_start"]),
                finite_float(observed, "independent observed SWE"),
                candidate_by_date[date],
            )
        )

    output: dict[str, dict[str, float | int]] = {}
    for split, pairs in grouped.items():
        errors = [predicted - observed for _, _, observed, predicted in pairs]

        years: dict[int, list[tuple[float, float]]] = defaultdict(list)
        for _, year, observed, predicted in pairs:
            years[year].append((observed, predicted))
        peak_errors = [max(p for _, p in values) - max(o for o, _ in values) for values in years.values()]
        # Only the gate quantities are kept. Bias and NSE are not gates, and together with
        # the product's own series they disclose held-out observation means and variance.
        output[split] = {
            "daily_pairs": len(pairs),
            "snow_years": len(years),
            "daily_rmse_mm": rmse(errors),
            "peak_rmse_mm": rmse(peak_errors),
        }
    return output


def reference_predictions(path: Path, value_column: str) -> dict[str, float]:
    _, rows = read_rows(path, {"date", value_column})
    return {r["date"]: finite_float(r[value_column], value_column) for r in rows}


def performance_passes(candidate: dict, threshold: dict, margin_mm: float = 0.0) -> bool:
    for split in ("primary", "transfer"):
        if split not in candidate or split not in threshold:
            return False
        for metric in ("daily_rmse_mm", "peak_rmse_mm"):
            if candidate[split][metric] > threshold[split][metric] + margin_mm + 1e-7:
                return False
    return True


def rounded_metrics(metrics: dict) -> dict:
    rounded = {}
    for split, values in metrics.items():
        rounded[split] = {
            key: (round(value, 6) if isinstance(value, float) else value)
            for key, value in values.items()
        }
    # Daily pairs are autocorrelated; the independent units are the snow years.
    rounded["daily_pairs"] = sum(int(values["daily_pairs"]) for values in metrics.values())
    rounded["snow_years"] = sum(int(values["snow_years"]) for values in metrics.values())
    return rounded


def evaluate(output_dir: Path, reference_dir: Path) -> dict:
    stages: list[dict] = []
    product_path = output_dir / PRODUCT_NAME
    if not product_path.is_file():
        stages.append(result("S1", False, ["The required product data file was not found."], {}))
        for name in ("S2", "S3", "S4", "S5"):
            stages.append(result(name, False, ["An earlier cumulative stage did not pass."], {}))
        return {"score": 0.0, "score_level": "S0", "stages": stages}

    try:
        input_names, input_rows = read_rows(
            ref_file(reference_dir, "public_a.csv.gz"), {"date", "snow_depth_m"}
        )
        del input_names
        names, product_rows = read_rows(product_path, EXPECTED_COLUMNS)
    except Exception as exc:
        stages.append(result("S1", False, [f"The product could not be read: {exc}."], {}))
        for name in ("S2", "S3", "S4", "S5"):
            stages.append(result(name, False, ["An earlier cumulative stage did not pass."], {}))
        return {"score": 0.0, "score_level": "S0", "stages": stages}

    expected_dates = [r["date"] for r in input_rows]
    dates = [r["date"] for r in product_rows]
    s1_reasons: list[str] = []
    structure_ok = set(names) == EXPECTED_COLUMNS and len(names) == 2
    if not structure_ok:
        s1_reasons.append("The CSV columns do not match the required named fields.")
    dates_ok = dates == expected_dates
    if not dates_ok:
        s1_reasons.append("Rows do not contain every supplied date exactly once in source order.")

    values_ok = True
    swe: list[float] = []
    try:
        swe = [finite_float(r["swe_mm"], "swe_mm") for r in product_rows]
    except ValueError as exc:
        values_ok = False
        s1_reasons.append(str(exc) + ".")
    nonnegative_ok = values_ok and all(x >= 0.0 for x in swe)
    if values_ok and not nonnegative_ok:
        s1_reasons.append("SWE contains negative values.")
    zero_depth_days = sum(finite_float(r["snow_depth_m"], "snow depth") == 0.0 for r in input_rows)
    zero_rule_ok = (
        values_ok
        and len(swe) == len(input_rows)
        and all(
            abs(swe[i]) <= 1e-6
            for i, row in enumerate(input_rows)
            if finite_float(row["snow_depth_m"], "snow depth") == 0.0
        )
    )
    if values_ok and len(swe) == len(input_rows) and not zero_rule_ok:
        s1_reasons.append("SWE is not zero on every zero-snow-depth day.")
    s1_ok = structure_ok and dates_ok and values_ok and nonnegative_ok and zero_rule_ok
    if s1_ok:
        s1_reasons.append("The compressed CSV has the complete dated series and valid SWE values.")
    stages.append(
        result(
            "S1",
            s1_ok,
            s1_reasons,
            {
                "rows": len(product_rows),
                "columns": names,
                "zero_depth_days": zero_depth_days,
            },
        )
    )

    if s1_ok:
        physical = quality_metrics(dates, swe, input_rows)
        s2_ok = (
            physical["positive_swe_fraction"] >= 0.999
            and physical["plausible_bulk_density_fraction"] >= 0.99
            and physical["nondecreasing_accumulation_fraction"] >= 0.99
        )
        s2_reasons = [
            (
                "SWE is physically consistent with depth, density, and accumulation events."
                if s2_ok
                else "One or more depth, density, or accumulation consistency checks failed."
            )
        ]
        stages.append(result("S2", s2_ok, s2_reasons, physical))
    else:
        s2_ok = False
        stages.append(result("S2", False, ["An earlier cumulative stage did not pass."], {}))

    candidate = dict(zip(dates, swe)) if s1_ok else {}
    try:
        _, observations = read_rows(
            ref_file(reference_dir, "private_b.csv.gz"),
            {"date", "snow_year_start", "observed_swe_mm", "evaluation_split"},
        )
        measured = validation_metrics(candidate, observations) if s1_ok else {}
        author = validation_metrics(
            reference_predictions(ref_file(reference_dir, "private_c.csv.gz"), "author_swe_mm"),
            observations,
        )
        alpine = validation_metrics(
            reference_predictions(
                ref_file(reference_dir, "original_alpine_parameters.csv.gz"), "swe_mm"
            ),
            observations,
        )
    except Exception as exc:
        # A broken evaluator installation must still emit the promised JSON shape.
        measured, author, alpine = {}, {}, {}
        reference_error = str(exc)
    else:
        reference_error = ""

    reported = rounded_metrics(measured) if measured else {}
    s3_ok = s2_ok and bool(measured) and performance_passes(measured, author, PRECISION_MARGIN_MM)
    s3_reason = (
        "Held-out daily and annual-peak errors meet the published-method level in both periods."
        if s3_ok
        else "Held-out daily or annual-peak error does not meet the published-method level in both periods."
    )
    if reference_error:
        s3_reason = "The held-out assessment could not be completed."
    stages.append(result("S3", s3_ok, [s3_reason], reported))

    # Materially closer: nearer the site-suited benchmark than the author level on every
    # measure, i.e. at or below the midpoint between the two reference errors.
    midpoint = {
        split: {
            metric: 0.5 * (author[split][metric] + alpine[split][metric])
            for metric in ("daily_rmse_mm", "peak_rmse_mm")
        }
        for split in ("primary", "transfer")
        if split in author and split in alpine
    }
    s4_ok = s3_ok and performance_passes(measured, midpoint)
    stages.append(
        result(
            "S4",
            s4_ok,
            [
                (
                    "All held-out daily and annual-peak errors improve materially on the published-method level."
                    if s4_ok
                    else "The required material improvement is not present for every held-out error measure."
                )
            ],
            reported,
        )
    )

    s5_ok = s4_ok and performance_passes(measured, alpine, PRECISION_MARGIN_MM)
    stages.append(
        result(
            "S5",
            s5_ok,
            [
                (
                    "Held-out performance reaches the strong site-suited benchmark in both periods."
                    if s5_ok
                    else "Held-out performance does not reach the strong site-suited benchmark on every measure."
                )
            ],
            reported,
        )
    )

    passed_count = 0
    for item in stages:
        if item["passed"] and passed_count == int(item["stage"][1:]) - 1:
            passed_count += 1
        else:
            break
    score = round(0.2 * passed_count, 1)
    return {"score": score, "score_level": f"S{passed_count}", "stages": stages}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--reference-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        payload = evaluate(args.output_dir, args.reference_dir)
    except Exception as exc:  # preserve the one-JSON-object interface on unexpected failures
        payload = {
            "score": 0.0,
            "score_level": "S0",
            "stages": [
                result("S1", False, [f"Evaluation failed safely: {exc}."], {}),
                *[
                    result(name, False, ["An earlier cumulative stage did not pass."], {})
                    for name in ("S2", "S3", "S4", "S5")
                ],
            ],
        }
    json.dump(payload, sys.stdout, separators=(",", ":"), allow_nan=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
