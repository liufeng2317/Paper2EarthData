from __future__ import annotations

import csv
import hashlib
import itertools
import json
import zipfile
from collections import Counter

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.cluster import KMeans

from edp_io import input_path, output_path, params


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

GROUPS = [
    "cereals", "corn", "rapeseed", "sunflower", "pulses", "root_crops",
    "forage_legumes", "temporary_grasslands",
]
GROUP_CODES = {
    "cereals": {"B11", "B12", "B13", "B14", "B15", "B18", "B19"},
    "corn": {"B16"},
    "rapeseed": {"B32"},
    "sunflower": {"B31"},
    "pulses": {"B33", "B41"},
    "root_crops": {"B21", "B22", "B23"},
    "forage_legumes": {"B51", "B52"},
    "temporary_grasslands": {"B53", "B55", "E20"},
}
ANNUAL_AGRICULTURAL_CODES = {
    f"B{i}" for i in (11, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 23,
                       31, 32, 33, 34, 35, 36, 37, 41, 42, 43, 44, 45,
                       51, 52, 53, 54, 55)
}
SUPPORT_CODES = ANNUAL_AGRICULTURAL_CODES | {"E20"}
SOURCE_FIELDS = ["point_id", "year", "nuts0", "nuts2", "nuts3", "th_lat", "th_long", "lc1"]


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def same_record(a, b):
    return all(a[k] == b[k] for k in SOURCE_FIELDS)


def load_source(path, member, years, selected_sites):
    observations = {}
    conflicts = set()
    year_counts, code_counts, missing = Counter(), Counter(), Counter()
    total = 0
    exact_duplicate_records = 0
    with zipfile.ZipFile(path) as zf:
        members = zf.namelist()
        if member not in members:
            raise ValueError(f"parameter-selected archive member {member!r} not found; found {members}")
        with zf.open(member) as raw:
            import io
            with io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as text:
                reader = csv.DictReader(text)
                absent = sorted(set(SOURCE_FIELDS) - set(reader.fieldnames or []))
                if absent:
                    raise ValueError(f"source columns missing: {absent}")
                selected_schema = [c for c in reader.fieldnames if c in SOURCE_FIELDS]
                for row in reader:
                    total += 1
                    year_counts[row["year"]] += 1
                    if row["year"] not in years:
                        continue
                    if selected_sites and row["point_id"] not in selected_sites:
                        continue
                    for field in SOURCE_FIELDS:
                        if row[field] in ("", "NA"):
                            missing[f"{row['year']}:{field}"] += 1
                    code_counts[f"{row['year']}:{row['lc1']}"] += 1
                    key = (row["point_id"], row["year"])
                    compact = {k: row[k] for k in SOURCE_FIELDS}
                    if key in observations:
                        if not same_record(observations[key], compact):
                            conflicts.add(row["point_id"])
                        else:
                            exact_duplicate_records += 1
                    else:
                        observations[key] = compact
    return observations, conflicts, {
        "archive_member": member,
        "csv_encoding": "utf-8-sig",
        "selected_source_schema": selected_schema,
        "total_rows_read": total,
        "year_counts": dict(sorted(year_counts.items())),
        "target_year_code_counts": dict(sorted(code_counts.items())),
        "missing_markers": ["", "NA"],
        "target_year_missing_counts": dict(sorted(missing.items())),
        "exact_duplicate_records_collapsed": exact_duplicate_records,
    }


def one_to_one_labels(centroids):
    # Exhaustive search is exact and small (8! assignments). Cluster c is assigned
    # feature permutation[c], maximizing the sum of its centroid affinities.
    best_score, best_perm = -np.inf, None
    for perm in itertools.permutations(range(len(GROUPS))):
        score = sum(float(centroids[c, perm[c]]) for c in range(len(GROUPS)))
        if score > best_score + 1e-15:
            best_score, best_perm = score, perm
    return {c: GROUPS[best_perm[c]] for c in range(len(GROUPS))}, best_score


def freq_string(v):
    return ("0", "0.3333333333333333", "0.6666666666666666", "1")[int(round(v * 3))]


def main():
    source = input_path(P["input_archive"])
    years = [str(y) for y in P["survey_years"]]
    if len(years) != 3 or len(set(years)) != 3 or any(not y.isdigit() for y in years):
        raise ValueError("survey_years must contain exactly three distinct integer years")
    if years != sorted(years, key=int):
        raise ValueError("survey_years must be in increasing order")
    selected_sites = {str(v) for v in P["site_point_ids"]}
    if any(not v.isdigit() for v in selected_sites):
        raise ValueError("site_point_ids values must be numeric point identifiers")
    observations, conflicts, diag = load_source(
        source, P["archive_member"], set(years), selected_sites
    )
    lc1_fields = [f"lc1_{y}" for y in years]
    output_fields = [
        "point_id", "nuts0", "nuts2", "nuts3", "latitude", "longitude",
        *lc1_fields, *GROUPS, "crop_sequence_type",
    ]
    point_ids = sorted({p for p, _ in observations}, key=int)
    rows, x = [], []
    rejected = Counter()
    coordinate_disagreement = 0
    for pid in point_ids:
        if pid in conflicts:
            rejected["conflicting_duplicate_point"] += 1
            continue
        recs = [observations.get((pid, y)) for y in years]
        if any(r is None for r in recs):
            rejected["not_observed_all_three_years"] += 1
            continue
        codes = [r["lc1"] for r in recs]
        if not all(c in SUPPORT_CODES for c in codes):
            rejected["code_outside_support"] += 1
            continue
        if not any(c in ANNUAL_AGRICULTURAL_CODES for c in codes):
            rejected["no_annual_agricultural_information"] += 1
            continue
        coords = {(r["th_lat"], r["th_long"]) for r in recs}
        coordinate_disagreement += len(coords) > 1
        meta = recs[-1]  # coherent 2018 coordinate and NUTS snapshot
        vals = [sum(c in GROUP_CODES[g] for c in codes) / 3.0 for g in GROUPS]
        rows.append({
            "point_id": pid, "nuts0": meta["nuts0"], "nuts2": meta["nuts2"],
            "nuts3": meta["nuts3"], "latitude": meta["th_lat"], "longitude": meta["th_long"],
            **{field: code for field, code in zip(lc1_fields, codes)},
        })
        x.append(vals)
    X = np.asarray(x, dtype=float)
    if len(X) < P["n_clusters"] or len(np.unique(X, axis=0)) < P["n_clusters"]:
        raise ValueError("input support lacks enough distinct sequences for eight classes")
    feature_mean = X.mean(axis=0)
    feature_scale = X.std(axis=0)
    if np.any(feature_scale == 0):
        raise ValueError("at least one crop-group frequency has zero variance")
    Z = (X - feature_mean) / feature_scale
    model = KMeans(
        n_clusters=P["n_clusters"], random_state=P["random_seed"],
        n_init=P["kmeans_n_init"], algorithm="lloyd",
    ).fit(Z)
    assignment, affinity = one_to_one_labels(model.cluster_centers_)
    labels = [assignment[int(c)] for c in model.labels_]
    counts = Counter(labels)
    if set(counts) != set(GROUPS):
        raise RuntimeError("semantic assignment did not produce all eight labels")

    csv_path = output_path("lucas_crop_sequence_2012_2018.csv")
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=output_fields, lineterminator="\n")
        writer.writeheader()
        for row, vals, label in zip(rows, X, labels):
            out = dict(row)
            out.update({g: freq_string(v) for g, v in zip(GROUPS, vals)})
            out["crop_sequence_type"] = label
            writer.writerow(out)

    colors = {
        "cereals": "#d8a321", "corn": "#e76f51", "rapeseed": "#f4d35e",
        "sunflower": "#f8961e", "pulses": "#6a994e", "root_crops": "#9c6644",
        "forage_legumes": "#2a9d8f", "temporary_grasslands": "#3a86ff",
    }
    lon = np.asarray([float(r["longitude"]) for r in rows])
    lat = np.asarray([float(r["latitude"]) for r in rows])
    fig, ax = plt.subplots(figsize=(12.5, 10))
    for g in GROUPS:
        mask = np.asarray([v == g for v in labels])
        ax.scatter(lon[mask], lat[mask], s=4.2, c=colors[g], alpha=.78,
                   linewidths=0, label=f"{g.replace('_', ' ')} (n={counts[g]:,})", rasterized=True)
    dx, dy = max(np.ptp(lon) * .025, .5), max(np.ptp(lat) * .025, .5)
    ax.set_xlim(lon.min() - dx, lon.max() + dx)
    ax.set_ylim(lat.min() - dy, lat.max() + dy)
    ax.set_xlabel("Longitude (decimal degrees, WGS 84)")
    ax.set_ylabel("Latitude (decimal degrees, WGS 84)")
    ax.set_title(
        f"LUCAS crop-sequence point classes, {years[0]}–{years[-1]}\n"
        "Three sampled survey observations; no spatial interpolation"
    )
    ax.grid(True, color="#dddddd", linewidth=.45)
    ax.legend(loc="lower left", frameon=True, fontsize=9, markerscale=2.5, ncol=2)
    fig.tight_layout()
    fig.savefig(output_path("lucas_crop_sequence_map.png"), dpi=P["map_dpi"])
    plt.close(fig)

    cluster_evidence = []
    for c in range(P["n_clusters"]):
        raw_centroid = X[model.labels_ == c].mean(axis=0)
        cluster_evidence.append({
            "internal_cluster": c,
            "semantic_label": assignment[c],
            "count": int(np.sum(model.labels_ == c)),
            "raw_frequency_centroid": {g: round(float(v), 12) for g, v in zip(GROUPS, raw_centroid)},
            "standardized_centroid": {g: round(float(v), 12) for g, v in zip(GROUPS, model.cluster_centers_[c])},
        })
    record = {
        "record_type": "construction_provenance",
        "scope_parameters": {
            "input_archive": P["input_archive"],
            "archive_member": P["archive_member"],
            "site_point_ids": P["site_point_ids"],
            "survey_years": P["survey_years"],
        },
        "archive_sha256": sha256(source),
        **diag,
        "duplicate_policy": "collapse duplicates identical on selected source fields; exclude the entire point if any point-year records conflict",
        "duplicate_point_year_keys": diag["exact_duplicate_records_collapsed"] + len(conflicts),
        "conflicting_duplicate_points": len(conflicts),
        "identity": "numeric point_id, joined across the three parameter-selected survey years",
        "support_rule": "all three LC1 codes in B11-B55 enumerated annual/non-perennial agriculture or E20, with at least one B11-B55 code",
        "annual_agricultural_codes": sorted(ANNUAL_AGRICULTURAL_CODES),
        "e20_interpretation": "E20 is eligible only in a mixed sequence and contributes to temporary_grasslands",
        "rejected_point_counts": dict(rejected),
        "retained_points": len(rows),
        "retained_with_e20": sum("E20" in tuple(r[f] for f in lc1_fields) for r in rows),
        "retained_coordinate_disagreements_across_years": coordinate_disagreement,
        "metadata_rule": f"nuts0, nuts2, nuts3, th_lat and th_long copied verbatim from each retained point's {years[-1]} record",
        "crop_group_codes": {g: sorted(v) for g, v in GROUP_CODES.items()},
        "frequency_formula": f"count of matching LC1 codes among {', '.join(years)} divided by 3; no renormalization",
        "classifier": {
            "method": "scikit-learn KMeans on the complete 8-frequency matrix after per-feature z-standardization",
            "n_clusters": P["n_clusters"], "random_seed": P["random_seed"],
            "n_init": P["kmeans_n_init"], "algorithm": "lloyd",
            "feature_mean": {g: round(float(v), 12) for g, v in zip(GROUPS, feature_mean)},
            "feature_scale_population_sd": {g: round(float(v), 12) for g, v in zip(GROUPS, feature_scale)},
            "semantic_rule": "one-to-one assignment maximizing the sum of assigned standardized centroid feature enrichments; lexicographic permutation order breaks exact ties",
            "assignment_affinity_sum": round(float(affinity), 12),
            "inertia": round(float(model.inertia_), 12),
            "clusters": cluster_evidence,
            "semantic_class_counts": {g: counts[g] for g in GROUPS},
        },
        "coordinate_ranges": {"latitude": [float(lat.min()), float(lat.max())], "longitude": [float(lon.min()), float(lon.max())]},
    }
    output_path("construction_provenance.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
