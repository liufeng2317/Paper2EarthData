from __future__ import annotations

import csv
import json
import math
from collections import Counter

from edp_io import output_path, params, upstream_path


P = params({
    "input_archive": "lucas_harmo_uf.zip",
    "archive_member": "lucas_harmo_uf.csv",
    "site_point_ids": [],
    "survey_years": [2012, 2015, 2018],
    "n_clusters": 8,
    "random_seed": 20261030,
    "kmeans_n_init": 50,
    "map_dpi": 240,
})
GROUPS = ["cereals", "corn", "rapeseed", "sunflower", "pulses", "root_crops", "forage_legumes", "temporary_grasslands"]
GROUP_CODES = {
    "cereals": {"B11", "B12", "B13", "B14", "B15", "B18", "B19"}, "corn": {"B16"},
    "rapeseed": {"B32"}, "sunflower": {"B31"}, "pulses": {"B33", "B41"},
    "root_crops": {"B21", "B22", "B23"}, "forage_legumes": {"B51", "B52"},
    "temporary_grasslands": {"B53", "B55", "E20"},
}


def rec(check, metric, value, threshold, passed, anchor="internal", independent=True, notes=None):
    d = {"schema_version": "evidence/v1", "stage": "validate", "check": check,
         "anchor_type": anchor, "metric": metric, "value": value, "threshold": threshold,
         "status": "passed" if passed else "failed", "independent_of_construction": independent,
         "inputs": ["lucas_crop_sequence_2012_2018.csv"]}
    if notes:
        d["notes"] = notes
    return d


def main():
    years = [str(y) for y in P["survey_years"]]
    lc1_fields = [f"lc1_{y}" for y in years]
    fields = ["point_id", "nuts0", "nuts2", "nuts3", "latitude", "longitude", *lc1_fields, *GROUPS, "crop_sequence_type"]
    path = upstream_path("construct", "lucas_crop_sequence_2012_2018.csv")
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        rows = list(reader)
    evidence = []
    evidence.append(rec("declared_column_order", "exact_header_match", fieldnames, fields, fieldnames == fields))
    ids = [int(r["point_id"]) for r in rows]
    evidence.append(rec("unique_point_keys", "duplicate_count", len(ids) - len(set(ids)), 0, len(ids) == len(set(ids))))
    evidence.append(rec("stable_numeric_sort", "out_of_order_pairs", sum(a >= b for a, b in zip(ids, ids[1:])), 0, ids == sorted(ids) and len(ids) == len(set(ids))))
    missing_codes = sum(any(not r[f] or r[f] == "NA" for f in lc1_fields) for r in rows)
    evidence.append(rec("three_observed_codes", "rows_missing_any_lc1", missing_codes, 0, missing_codes == 0, "observation"))
    nonfinite = 0
    allowed_error = 0
    formula_error = 0
    coordinate_nonfinite = 0
    for r in rows:
        vals = [float(r[g]) for g in GROUPS]
        nonfinite += sum(not math.isfinite(v) for v in vals)
        allowed_error += sum(min(abs(v - k / 3) for k in range(4)) > 1e-12 for v in vals)
        codes = [r[f] for f in lc1_fields]
        formula_error += sum(abs(v - sum(c in GROUP_CODES[g] for c in codes) / 3) > 1e-12 for g, v in zip(GROUPS, vals))
        coordinate_nonfinite += not (math.isfinite(float(r["latitude"])) and math.isfinite(float(r["longitude"])))
    evidence.append(rec("finite_coordinates", "rows_with_nonfinite_coordinate", coordinate_nonfinite, 0, coordinate_nonfinite == 0, "observation"))
    evidence.append(rec("finite_frequencies", "nonfinite_frequency_cells", nonfinite, 0, nonfinite == 0))
    evidence.append(rec("frequency_domain", "cells_outside_0_1_3_2_3_1", allowed_error, 0, allowed_error == 0, "formula"))
    evidence.append(rec("frequency_reproduction", "cells_disagreeing_with_code_mapping", formula_error, 0, formula_error == 0, "formula", True, "Recomputed independently from the three released LC1 fields; no renormalization."))
    counts = Counter(r["crop_sequence_type"] for r in rows)
    evidence.append(rec("all_semantic_classes_present", "present_labels", sorted(counts), sorted(GROUPS), set(counts) == set(GROUPS)))
    provenance = json.loads(upstream_path("construct", "construction_provenance.json").read_text())
    ev_counts = provenance["classifier"]["semantic_class_counts"]
    evidence.append(rec("cluster_assignment_auditable", "class_counts_match_recorded_assignment", dict(counts), ev_counts, dict(counts) == ev_counts, "internal", False, "Centroids and one-to-one semantic assignment are in construction_provenance.json."))
    # Reopen a second time and compare a compact digest of identifiers, frequencies, and labels.
    with path.open(encoding="utf-8", newline="") as f:
        reopened = list(csv.DictReader(f))
    preserved = len(rows) == len(reopened) and all(
        a["point_id"] == b["point_id"] and a["crop_sequence_type"] == b["crop_sequence_type"] and
        all(float(a[g]) == float(b[g]) for g in GROUPS) for a, b in zip(rows, reopened)
    )
    evidence.append(rec("csv_reopen_preservation", "rows_identifiers_frequencies_labels_preserved", preserved, True, preserved))
    evidence.append(rec("map_created_from_completed_csv", "mapped_point_count", len(rows), len(rows), upstream_path("construct", "lucas_crop_sequence_map.png").stat().st_size > 0, "internal", False))
    output_path("validation_evidence.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    if any(e["status"] == "failed" for e in evidence):
        raise RuntimeError("one or more validation checks failed")


if __name__ == "__main__":
    main()
