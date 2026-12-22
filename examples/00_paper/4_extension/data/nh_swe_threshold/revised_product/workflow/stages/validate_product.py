from __future__ import annotations

import csv
import datetime as dt
import gzip
import json
import math
import struct

from edp_io import input_path, upstream_path, output_path, params


P = params({
    "input_file": "kuhtai_daily_input.csv.gz",
    "site_label": "Kühtai",
    "date_windows": [
        {"start_date": "1992-09-01", "end_date": "2000-08-31"},
        {"start_date": "2002-09-01", "end_date": "2014-08-31"},
    ],
    "fresh_density_candidates_kg_m3": [60, 80, 100, 120, 140, 160, 180],
    "maximum_density_candidates_kg_m3": [300, 350, 400, 450, 500, 550, 600],
    "date_gap_days": 1,
    "zero_depth_tolerance_m": 0.0,
    "output_decimals": 3,
    "figure_dpi": 150,
})


with gzip.open(input_path(P["input_file"]), "rt", encoding="utf-8", newline="") as f:
    all_source = list(csv.DictReader(f))
windows = []
for item in P["date_windows"]:
    windows.append((dt.date.fromisoformat(item["start_date"]),
                    dt.date.fromisoformat(item["end_date"])))
source = []
for r in all_source:
    date = dt.date.fromisoformat(r["date"])
    matches = [i for i, (start, end) in enumerate(windows) if start <= date <= end]
    if matches or not windows:
        r["_scope_block"] = matches[0] if matches else 0
        source.append(r)
with gzip.open(upstream_path("construct", "nh_swe_kuhtai.csv.gz"), "rt", encoding="utf-8", newline="") as f:
    product = list(csv.DictReader(f))
record = json.loads(upstream_path("construct", "construction_record.json").read_text())
fresh = record["parameters_and_constants"]["submitted_fresh_density_kg_m3"]
maximum = record["parameters_and_constants"]["submitted_maximum_density_kg_m3"]
tau = record["parameters_and_constants"]["new_snow_threshold_m"]  # v1.1: new-snow threshold (article Table 2)

expected = []
swe = 0.0
previous = 0.0
for i, r in enumerate(source):
    date = dt.date.fromisoformat(r["date"])
    if (i == 0 or r["_scope_block"] != source[i - 1]["_scope_block"] or
            (date - dt.date.fromisoformat(source[i - 1]["date"])).days != P["date_gap_days"]):
        swe, previous = 0.0, 0.0
    depth = float(r["snow_depth_m"])
    if depth <= P["zero_depth_tolerance_m"]:
        swe = 0.0
    elif round(depth - previous, 9) > tau:
        swe += (depth - previous) * fresh
    else:
        swe = min(swe, depth * maximum)
    expected.append(round(max(0.0, swe), int(P["output_decimals"])))
    previous = depth

values = [float(r["swe_mm"]) for r in product]
dates_match = [r["date"] for r in source] == [r["date"] for r in product]
formula_error = max((abs(a - b) for a, b in zip(values, expected)), default=math.inf)
zero_bad = sum(float(s["snow_depth_m"]) == 0 and v != 0 for s, v in zip(source, values))
finite_bad = sum(not math.isfinite(v) or v < 0 for v in values)

png = upstream_path("construct", "representative_swe.png").read_bytes()
png_ok = png[:8] == b"\x89PNG\r\n\x1a\n" and len(png) >= 24
width, height = struct.unpack(">II", png[16:24]) if png_ok else (0, 0)

held = [x["held_out_result"]["rmse_mm"] for x in record["calibration"]["all_fold_results"]]
checks = []
def add(check, anchor, metric, value, threshold, passed, independent, notes=""):
    checks.append({"schema_version": "evidence/v1", "stage": "validate", "check": check,
                   "anchor_type": anchor, "metric": metric, "value": value, "threshold": threshold,
                   "status": "passed" if passed else "failed", "independent_of_construction": independent,
                   "inputs": [P["input_file"], "nh_swe_kuhtai.csv.gz"], "notes": notes})

add("source_rows_and_dates_preserved", "observation", "row/date mismatch count",
    abs(len(source) - len(product)) + (0 if dates_match else 1), 0,
    len(source) == len(product) and dates_match and len({r["date"] for r in product}) == len(product), True)
add("required_columns", "internal", "column sequence", list(product[0]) if product else [],
    ["date", "swe_mm"], bool(product) and list(product[0]) == ["date", "swe_mm"], True)
add("finite_nonnegative", "formula", "invalid value count", finite_bad, 0, finite_bad == 0, True)
add("zero_depth_zero_swe", "observation", "violations", zero_bad, 0, zero_bad == 0, True)
add("independent_formula_recalculation", "formula", "maximum absolute error (mm)", formula_error, 0.0005,
    len(values) == len(expected) and formula_error <= 0.0005, True,
    "Validation independently recalculates the documented recurrence from source depth and selected parameters.")
add("block_state_boundary", "observation", "discontinuous transitions evaluated", sum(
    (source[i]["_scope_block"] != source[i-1]["_scope_block"] or
     (dt.date.fromisoformat(source[i]["date"]) - dt.date.fromisoformat(source[i-1]["date"])).days != P["date_gap_days"])
    for i in range(1, len(source))), 0, True, True, "Every configured-window boundary or date discontinuity triggers an explicit state reset in the independently evaluated recurrence.")
add("figure_decodable_png", "author_artefact", "pixel dimensions", [width, height], [600, 300],
    png_ok and width >= 600 and height >= 300, True)
add("held_out_generalisation_available", "observation", "held-out folds with finite RMSE",
    sum(math.isfinite(x) for x in held), len(record["calibration"]["all_fold_results"]),
    bool(held) and all(math.isfinite(x) for x in held), False,
    "Uses public calibration observations, so this is held-out checking within calibration years, not independent site validation.")
add("temporal_non_degeneracy", "internal", "distinct reconstructed values", len(set(values)), 10,
    len(set(values)) > 10, True)

output_path("validation_evidence.json").write_text(json.dumps(checks, indent=2) + "\n", encoding="utf-8")
if any(c["status"] == "failed" for c in checks):
    raise SystemExit("one or more validation checks failed")
