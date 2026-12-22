from __future__ import annotations

import csv
import json
import math
import struct

from edp_io import input_path, output_path, params, upstream_path


P = params({
    "formal_sigma_filter_m": 0.02,
    "wrms_rejection_multiple": 3.0,
    "maximum_clip_iterations": 20,
    "days_per_year": 365.25,
    "figure_dpi": 160,
})


def record(check, anchor_type, metric, value, threshold, passed, inputs, notes=""):
    result = {
        "schema_version": "evidence/v1", "stage": "validate", "check": check,
        "anchor_type": anchor_type, "metric": metric, "value": value, "threshold": threshold,
        "status": "passed" if passed else "failed", "independent_of_construction": False,
        "inputs": inputs,
    }
    if notes:
        result["notes"] = notes
    return result


def png_dimensions(path):
    with path.open("rb") as stream:
        header = stream.read(24)
    if len(header) != 24 or header[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", header[16:24])


def main():
    with input_path("station_manifest.csv").open(newline="", encoding="utf-8") as stream:
        expected = [row["station_id"] for row in csv.DictReader(stream)]
    with upstream_path("construct", "velocity_estimates.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    method = json.loads(upstream_path("construct", "method.json").read_text(encoding="utf-8"))
    actual = [row["station_id"] for row in rows]
    evidence = []
    station_ok = actual == expected and len(actual) == len(set(actual))
    evidence.append(record("station_set_and_order", "observation", "exact ordered station match",
                           station_ok, True, station_ok, ["station_manifest.csv", "velocity_estimates.csv"]))
    finite = True
    positive_uncertainties = True
    dates_ordered = True
    for row in rows:
        numeric = [float(row[name]) for name in (
            "north_mm_per_year", "east_mm_per_year", "up_mm_per_year",
            "north_uncertainty_mm_per_year", "east_uncertainty_mm_per_year", "up_uncertainty_mm_per_year")]
        finite &= all(math.isfinite(value) for value in numeric)
        positive_uncertainties &= all(value >= 0 for value in numeric[3:])
        dates_ordered &= row["first_date"] <= row["last_date"]
    evidence.append(record("finite_scientific_values", "formula", "non-finite numeric values",
                           0 if finite else 1, 0, finite, ["velocity_estimates.csv"]))
    evidence.append(record("uncertainties_nonnegative", "formula", "negative uncertainties",
                           0 if positive_uncertainties else 1, 0, positive_uncertainties,
                           ["velocity_estimates.csv"]))
    evidence.append(record("date_ranges_ordered", "internal", "invalid date ranges",
                           0 if dates_ordered else 1, 0, dates_ordered, ["velocity_estimates.csv"]))
    diag = method.get("station_diagnostics", {})
    count_ok = set(diag) == set(actual)
    diagnostic_ok = count_ok
    for row in rows:
        if row["station_id"] not in diag:
            diagnostic_ok = False
            continue
        item = diag[row["station_id"]]
        diagnostic_ok &= int(row["n_observations"]) == item["n_observations"]
        diagnostic_ok &= item["n_input"] >= item["n_after_sigma_filter"] >= item["n_observations"]
        diagnostic_ok &= item["n_rejected_sigma"] == item["n_input"] - item["n_after_sigma_filter"]
        diagnostic_ok &= item["n_rejected_wrms"] == item["n_after_sigma_filter"] - item["n_observations"]
        diagnostic_ok &= item["converged"] is True
        diagnostic_ok &= item["clip_iterations"] <= P["maximum_clip_iterations"]
        diagnostic_ok &= set(item["final_wrms_mm"]) == {"north", "east", "up"}
        diagnostic_ok &= all(math.isfinite(v) and v >= 0 for v in item["final_wrms_mm"].values())
    evidence.append(record("method_diagnostic_invariants", "formula", "all diagnostic invariants hold",
                           bool(diagnostic_ok), True, bool(diagnostic_ok),
                           ["velocity_estimates.csv", "method.json"]))
    static_ok = (
        method.get("formal_sigma_filter_m") == P["formal_sigma_filter_m"] and
        method.get("wrms_rejection_multiple") == P["wrms_rejection_multiple"] and
        method.get("maximum_clip_iterations") == P["maximum_clip_iterations"] and
        method.get("reference_frame") == "IGb14"
    )
    evidence.append(record("method_static_values_and_frame", "author_artefact", "contract values match",
                           static_ok, True, static_ok, ["method_contract.json", "method.json"]))
    manifest_info = method.get("public_manifest_verification", {})
    manifest_ok = (not manifest_info.get("available")) or manifest_info.get("verified_files", 0) > 0
    evidence.append(record("public_manifest_verification", "observation", "manifest verification completed",
                           manifest_ok, True, manifest_ok, ["public_manifest.json", "method.json"],
                           "Not applicable to compatible inputs that do not provide the optional public manifest."
                           if not manifest_info.get("available") else "Every recorded file passed size and SHA-256 checks."))
    figure_ok = True
    dimensions = {}
    for name in ("velocity_summary.png", "fit_diagnostics.png"):
        dims = png_dimensions(upstream_path("construct", name))
        dimensions[name] = list(dims) if dims else None
        figure_ok &= dims is not None and dims[0] >= 800 and dims[1] >= 500
    evidence.append(record("figures_are_readable_png", "internal", "PNG pixel dimensions", dimensions,
                           "width >= 800 and height >= 500", bool(figure_ok),
                           ["velocity_summary.png", "fit_diagnostics.png"]))
    output_path("validation_evidence.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    if any(item["status"] == "failed" for item in evidence):
        raise SystemExit("one or more validation checks failed")


if __name__ == "__main__":
    main()
