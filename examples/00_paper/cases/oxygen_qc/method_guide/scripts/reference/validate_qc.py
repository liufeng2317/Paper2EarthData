"""Independently validate structure, identities, flag logic, and profile closure."""
from __future__ import annotations

import csv
import json
import math
from collections import OrderedDict

from edp_io import input_path, upstream_path, output_path, params


P = params({
    "instrument_type": "argo",
    "argo_stuck_std_umol_kg": 1.0,
    "argo_excessive_flag_fraction": 0.15,
    "minimum_profile_levels": 7,
    "deep_supersaturation_limit_percent": 100.0,
    "supersaturation_transition_depth_m": 200.0,
})


def table(path):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def support_range(name):
    with input_path(name).open(encoding="utf-8") as handle:
        coordinates = [float(line.split()[0]) for line in handle if line.strip()]
    return min(coordinates), max(coordinates)


def evidence(check, anchor_type, metric, value, threshold, status, notes=""):
    row = {"schema_version": "evidence/v1", "stage": "validate", "check": check,
           "anchor_type": anchor_type, "metric": metric, "value": value, "threshold": threshold,
           "status": status, "independent_of_construction": True,
           "inputs": ["paired_profiles.csv", "qc_flags.csv", "qc_summary.csv"]}
    if notes:
        row["notes"] = notes
    return row


def main():
    source = table(input_path("paired_profiles.csv"))
    flags = table(upstream_path("construct", "qc_flags.csv"))
    summary = table(upstream_path("construct", "qc_summary.csv"))
    records = []
    expected_columns = ["profile_id", "level_index"] + [f"qc_{i}" for i in range(1, 11)] + ["iap_bad"]
    records.append(evidence("flag_schema", "internal", "exact ordered columns",
                            list(flags[0]) if flags else [], expected_columns,
                            "passed" if flags and list(flags[0]) == expected_columns else "failed"))
    source_keys = [(r["profile_id"], r["level_index"]) for r in source]
    flag_keys = [(r["profile_id"], r["level_index"]) for r in flags]
    records.append(evidence("row_identity_and_order", "observation", "matching ordered keys",
                            sum(a == b for a, b in zip(source_keys, flag_keys)), len(source_keys),
                            "passed" if source_keys == flag_keys and len(source) == len(flags) else "failed"))
    binary_columns = [f"qc_{i}" for i in range(1, 11)] + ["iap_bad"]
    invalid = sum(v not in ("0", "1") for r in flags for v in (r[c] for c in binary_columns))
    records.append(evidence("binary_flags", "internal", "non-binary cells", invalid, 0,
                            "passed" if invalid == 0 else "failed"))
    mismatch = sum(int(r["iap_bad"]) != int(any(int(r[f"qc_{q}"]) for q in (2, 3, 4, 7, 8, 9))) for r in flags)
    records.append(evidence("iap_bad_formula", "formula", "formula mismatches", mismatch, 0,
                            "passed" if mismatch == 0 else "failed"))
    disabled_nonzero = sum(int(r[c]) for r in flags for c in ("qc_1", "qc_8", "qc_9"))
    records.append(evidence("disabled_checks_zero", "author_artefact", "nonzero disabled flags", disabled_nonzero, 0,
                            "passed" if disabled_nonzero == 0 else "failed",
                            "qc_1 lacks GEBCO; qc_8 and qc_9 lack published local climatological fence fields."))

    grouped = OrderedDict()
    for row in flags:
        grouped.setdefault(row["profile_id"], []).append(row)
    expected_summary = [(pid, len(rows), sum(int(r["iap_bad"]) for r in rows)) for pid, rows in grouped.items()]
    actual_summary = [(r["profile_id"], int(r["n_levels"]), int(r["n_iap_bad"])) for r in summary]
    fraction_bad = 0
    for row in summary:
        expected = int(row["n_iap_bad"]) / int(row["n_levels"])
        if not math.isclose(float(row["iap_bad_fraction"]), expected, rel_tol=0, abs_tol=1e-15):
            fraction_bad += 1
    closure = expected_summary == actual_summary and fraction_bad == 0
    records.append(evidence("profile_summary_closure", "formula", "profiles with count/fraction mismatch",
                            (0 if closure else 1), 0, "passed" if closure else "failed"))

    missing_oxygen = [i for i, r in enumerate(source) if not r["oxygen_umol_kg"].strip()]
    missing_unflagged = sum(int(flags[i]["qc_2"]) == 0 for i in missing_oxygen)
    records.append(evidence("missing_oxygen_policy", "observation", "missing oxygen rows not rejected by qc_2",
                            missing_unflagged, 0, "passed" if missing_unflagged == 0 else "failed",
                            f"Input contains {len(missing_oxygen)} missing oxygen values; no imputation is performed."))
    depth_range = support_range("public_support/global_oxygen_limits_vs_depth_1m.dat")
    temp_range = support_range("public_support/global_oxygen_limits_vs_temperature_on_1_degree.dat")
    spike_range = support_range("public_support/spike_threshold_vs_depth_1m.dat")
    outside = 0
    for row in source:
        try:
            depth = float(row["depth_m"])
            temp = float(row["temperature_c"])
        except (TypeError, ValueError):
            continue
        outside += not (depth_range[0] <= depth <= depth_range[1])
        outside += not (spike_range[0] <= depth <= spike_range[1])
        outside += not (temp_range[0] <= temp <= temp_range[1])
    records.append(evidence("support_coverage", "author_artefact", "observation-coordinate/table pairs outside enabled support ranges",
                            outside, 0, "passed" if outside == 0 else "failed",
                            f"Depth support is {depth_range} m (spike {spike_range} m); temperature support is {temp_range} C."))
    output_path("validation_evidence.json").write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    failed = [r["check"] for r in records if r["status"] == "failed"]
    if failed:
        raise SystemExit("validation failures: " + ", ".join(failed))


if __name__ == "__main__":
    main()
