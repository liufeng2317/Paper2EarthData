#!/usr/bin/env python3
"""Grade a reconstructed LUCAS crop-sequence point product.

The program is deliberately self contained.  It only reads the two directories
given on the command line and emits one JSON document.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from typing import Any

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from sklearn.metrics import adjusted_rand_score


FILE = "lucas_crop_sequence_2012_2018.csv"
COLS = [
    "point_id", "nuts0", "nuts2", "nuts3", "latitude", "longitude",
    "lc1_2012", "lc1_2015", "lc1_2018", "cereals", "corn",
    "rapeseed", "sunflower", "pulses", "root_crops", "forage_legumes",
    "temporary_grasslands", "crop_sequence_type",
]
FEATURES = [
    "cereals", "corn", "rapeseed", "sunflower", "pulses", "root_crops",
    "forage_legumes", "temporary_grasslands",
]
CLASSES = [
    "cereals", "rapeseed and cereals", "sunflower and cereals",
    "pulses and cereals", "root crops and cereals",
    "forage legumes and cereals", "temporary grasslands", "corn and cereals",
]
GROUP_CLASSES = ["cereals", "corn and cereals", "rapeseed and cereals", "sunflower and cereals", "pulses and cereals",
                 "root crops and cereals", "forage legumes and cereals", "temporary grasslands"]   # in FEATURES order
CODE_GROUPS = {
    "cereals": {"B11", "B12", "B13", "B14", "B15", "B18", "B19"},
    "corn": {"B16"}, "rapeseed": {"B32"}, "sunflower": {"B31"},
    "pulses": {"B33", "B41"},
    "root_crops": {"B21", "B22", "B23"},
    "forage_legumes": {"B51", "B52"},
    "temporary_grasslands": {"B53", "B55", "E20"},
}
LEVEL_SCORE = {"S0": 0.0, "S1": 0.2, "S2": 0.4, "S3": 0.6,
               "S4": 0.8, "S5": 1.0}
# Frequencies are k/3; the nearest wrong value (mapping error, renormalization) is >= 1/6 away,
# so decimal rounding of the CSV (2 places: error <= 0.005) is accepted as presentation.
FREQ_TOL = 0.01
# Lowest ARI of a legitimate rebuild (standardized PCA/Ward or k-means, any support reading) was
# 0.803; the threshold leaves twice that deviation from identity: 1 - 2 * (1 - 0.803) = 0.606.
ARI_THRESHOLD = 0.60


def criterion(cid: str, level: str, metric: str, value: Any, threshold: Any,
              passed: bool, source: str, pairs: int | None = None,
              required: int | None = None, judged: bool = True) -> dict[str, Any]:
    def clean(x: Any) -> Any:
        if isinstance(x, (np.integer,)): return int(x)
        if isinstance(x, (np.floating,)): x = float(x)
        if isinstance(x, float) and not math.isfinite(x): return None
        return x
    return {"id": cid, "level": level, "metric": metric,
            "value": clean(value), "threshold": clean(threshold),
            "passed": bool(passed), "pairs": pairs, "required": required,
            "source": source, "judged": bool(judged)}


def output(level: str, criteria: list[dict[str, Any]], reasons: list[str]) -> None:
    print(json.dumps({"score": LEVEL_SCORE[level], "level": level,
                      "criteria": criteria, "reason_codes": reasons},
                     allow_nan=False, separators=(",", ":")))


def strings(s: pd.Series) -> pd.Series:
    return s.astype("string").str.strip()


def canonical_ids(s: pd.Series) -> pd.Series:
    """Integral numeric IDs as plain integer strings, so 26401962.0 matches 26401962."""
    num = pd.to_numeric(s, errors="coerce")
    ok = num.notna() & np.isfinite(num) & (num == np.floor(num)) & (num.abs() < 2 ** 53)
    out = strings(s)
    out[ok] = num[ok].astype("int64").astype(str)
    return out


def jackknife_se(values: np.ndarray, statistic) -> float:
    values = np.asarray(values, dtype=float)
    n = len(values)
    if n < 2: return 0.0
    leave = np.array([statistic(np.delete(values, i)) for i in range(n)])
    return float(np.sqrt((n - 1) / n * np.sum((leave - leave.mean()) ** 2)))


def rmse(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(x))))


def geo_errors(frame: pd.DataFrame, euro: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    """Return 28 geography RMSEs and an 8-vector of crop RMSEs in area shares."""
    rows = []
    for geo, record in euro["geographies"].items():
        part = frame if geo == "EU" else frame[frame["nuts0"] == geo]
        if part.empty:
            rows.append([np.nan] * len(FEATURES)); continue
        area = float(record["arable_land_mean"])
        rows.append([float(part[f].mean()) - float(record["observed"][f]) / area
                     for f in FEATURES])
    matrix = np.asarray(rows, dtype=float)
    return np.sqrt(np.mean(matrix ** 2, axis=1)), np.sqrt(np.mean(matrix ** 2, axis=0))


def lpis_tvs(frame: pd.DataFrame, lpis: dict[str, Any]) -> np.ndarray:
    result = []
    for block in lpis["blocks"]:
        part = frame[frame["nuts3"] == block["public_a_nuts3"]]
        proportions = (part["crop_sequence_type"].value_counts(normalize=True)
                       .reindex(CLASSES, fill_value=0.0).to_numpy(float))
        target = np.asarray(block["target_proportions"], dtype=float)
        result.append(0.5 * np.abs(proportions - target).sum())
    return np.asarray(result)


def main() -> None:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--reference-dir", required=True)
    try:
        args = ap.parse_args()
    except BaseException:
        output("S0", [criterion("readable", "S0", "arguments", 0, 1, False,
                                "request: evaluator invocation")],
               ["INVALID_ARGUMENTS"])
        return

    checks: list[dict[str, Any]] = []
    reasons: list[str] = []
    product_path = os.path.join(args.output_dir, FILE)
    try:
        if not os.path.isfile(product_path):
            raise FileNotFoundError(FILE)
        # Strings are retained exactly enough to catch identifiers such as leading-zero codes.
        product = pd.read_csv(product_path, low_memory=False)
        # human review: the request's "same eight semantic labels" may be read as the eight crop-group names
        if "crop_sequence_type" in product.columns and set(product["crop_sequence_type"].dropna()) <= set(FEATURES):
            product["crop_sequence_type"] = product["crop_sequence_type"].map(dict(zip(FEATURES, GROUP_CLASSES)))
        if product.columns.tolist() != COLS:
            checks.append(criterion("schema", "S0", "exact ordered columns", 0, 1,
                                    False, "request: Core scientific outputs"))
            output("S0", checks, ["WRONG_SCHEMA"]); return
        if len(product) == 0:
            raise ValueError("empty table")
        author = pd.read_csv(os.path.join(args.reference_dir, "crop_sequence_product.csv"),
                             low_memory=False)
        euro = json.load(open(os.path.join(args.reference_dir, "eurostat_support.json"),
                              encoding="utf-8"))
        lpis = json.load(open(os.path.join(args.reference_dir, "lpis_targets.json"),
                              encoding="utf-8"))
    except BaseException as exc:
        checks.append(criterion("readable", "S0", "readable nonempty requested CSV", 0, 1,
                                False, "request: Core scientific outputs"))
        output("S0", checks, ["MISSING_OR_UNREADABLE_PRODUCT"]); return

    checks.append(criterion("schema", "S0", "exact ordered columns", 1, 1, True,
                            "request: Core scientific outputs"))

    # Normalize identifiers/codes without forgiving missing values.
    for c in ["point_id", "nuts0", "nuts2", "nuts3", "lc1_2012", "lc1_2015",
              "lc1_2018", "crop_sequence_type"]:
        product[c] = strings(product[c])
        author[c] = strings(author[c])
    product["point_id"] = canonical_ids(product["point_id"])
    author["point_id"] = canonical_ids(author["point_id"])
    numeric_ok = True
    for c in ["latitude", "longitude"] + FEATURES:
        product[c] = pd.to_numeric(product[c], errors="coerce")
        numeric_ok &= bool(np.isfinite(product[c].to_numpy(float)).all())
    pid_num = pd.to_numeric(product["point_id"], errors="coerce")
    id_ok = bool(pid_num.notna().all() and np.isfinite(pid_num).all() and
                 np.all(np.equal(pid_num, np.floor(pid_num))))
    complete = bool(not product.isna().any().any() and
                    all((strings(product[c]) != "").all() for c in product.select_dtypes(include=["string"]).columns))
    checks.append(criterion("complete_values", "S1", "finite and nonmissing required values",
                            int(complete and numeric_ok and id_ok), 1,
                            complete and numeric_ok and id_ok,
                            "request: Scientific quality requirements"))

    unique_sorted = bool(id_ok and product["point_id"].is_unique and
                         np.all(np.diff(pid_num.to_numpy(float)) > 0))
    checks.append(criterion("keys_order", "S1", "unique numeric IDs in increasing order",
                            int(unique_sorted), 1, unique_sorted,
                            "request: Core scientific outputs"))

    # The core shared by all careful readings: three B codes, each in one of the eight groups.
    # E20 inclusion is optional, and the request lets ungrouped codes participate in support
    # ("may"), so points carrying an ungrouped code are optional too.
    years = ["lc1_2012", "lc1_2015", "lc1_2018"]
    grouped_codes = set().union(*CODE_GROUPS.values())
    core_mask = np.logical_and.reduce([author[y].str.startswith("B") & author[y].isin(grouped_codes)
                                       for y in years])
    core_ids = set(author.loc[core_mask, "point_id"])
    prod_ids = set(product["point_id"])
    core_fraction = len(core_ids & prod_ids) / max(1, len(core_ids))
    checks.append(criterion("core_coverage", "S1", "fraction of unambiguous all-grouped B11-B55 support",
                            core_fraction, 0.99, core_fraction >= 0.99,
                            "article Sect. 2.3.1; request: Three-survey point support and ungrouped codes 'may participate'"))

    merged = product.merge(author, on="point_id", how="left", suffixes=("", "_ref"),
                           indicator=True)
    common = merged["_merge"] == "both"
    unmatched_fraction = float((~common).mean())
    checks.append(criterion("source_identity", "S1", "fraction of IDs absent from source-backed reference",
                            unmatched_fraction, 0.005, unmatched_fraction <= 0.005,
                            "request: no invented points; 0.5% allowance for open support choices"))
    provenance_ok = bool(common.any())
    if provenance_ok:
        m = merged.loc[common]
        for c in ["nuts0", "nuts2", "nuts3"] + years:
            provenance_ok &= bool((m[c] == m[c + "_ref"]).all())
        for c in ["latitude", "longitude"]:
            provenance_ok &= bool(np.allclose(m[c], m[c + "_ref"], rtol=0, atol=5e-8))
    checks.append(criterion("source_fields", "S1", "source fields agree on matched IDs",
                            int(provenance_ok), 1, provenance_ok,
                            "request: use source coordinates, codes and identifiers; numerical precision 5e-8"))
    if not all(c["passed"] for c in checks if c["level"] == "S1"):
        reasons = ["INCOMPLETE_OR_NON_SOURCE_SUPPORT"]
        output("S0", checks, reasons); return

    # S2: exact frequency arithmetic from the stated mapping.
    expected = np.zeros((len(product), len(FEATURES)), dtype=float)
    for j, feature in enumerate(FEATURES):
        expected[:, j] = sum(product[y].isin(CODE_GROUPS[feature]).to_numpy(float)
                             for y in years) / 3.0
    got = product[FEATURES].to_numpy(float)
    freq_error = float(np.max(np.abs(got - expected)))
    freq_ok = bool(freq_error <= FREQ_TOL)
    checks.append(criterion("frequency_mapping", "S2", "maximum absolute frequency error",
                            freq_error, FREQ_TOL, freq_ok,
                            "article Sect. 2.3.1 and Table 2; request: presentation must not invalidate, "
                            "tolerance admits 2-decimal rounding and is far below the 1/6 smallest error"))
    physical = bool(((got >= -FREQ_TOL) & (got <= 1 + FREQ_TOL)).all() and
                    (got.sum(axis=1) <= 1 + FREQ_TOL).all() and
                    product["latitude"].between(30, 72).all() and
                    product["longitude"].between(-32, 45).all())
    checks.append(criterion("physical_constraints", "S2", "all rows obey range and closure rules",
                            int(physical), 1, physical,
                            "article Sect. 2.3.1; request: frequency values and finite coordinates"))
    label_set_ok = set(product["crop_sequence_type"]) == set(CLASSES)
    deterministic = bool((product.groupby(FEATURES, dropna=False)["crop_sequence_type"]
                          .nunique() <= 1).all())
    checks.append(criterion("deterministic_classes", "S2", "eight labels and one label per feature vector",
                            int(label_set_ok and deterministic), 1,
                            label_set_ok and deterministic,
                            "request: Deterministic crop-sequence classification"))

    semantic_ok = False
    if label_set_ok:
        centroids = product.groupby("crop_sequence_type")[FEATURES].mean().reindex(CLASSES).to_numpy()
        prototypes = np.zeros((8, 8)); prototypes[0, 0] = 1; prototypes[6, 7] = 1
        for ci, fi in [(1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (7, 1)]:
            prototypes[ci, [0, fi]] = 0.5
        cost = ((centroids[:, None, :] - prototypes[None, :, :]) ** 2).sum(axis=2)
        row, col = linear_sum_assignment(cost)
        semantic_ok = bool(np.array_equal(col[np.argsort(row)], np.arange(8)))
    checks.append(criterion("semantic_affinity", "S2", "declared labels are optimal one-to-one centroid affinities",
                            int(semantic_ok), 1, semantic_ok,
                            "request: semantic assignment by documented affinity rule; squared-distance audit"))
    if not all(c["passed"] for c in checks if c["level"] == "S2"):
        output("S1", checks, ["INTERNAL_OR_SEMANTIC_INCONSISTENCY"]); return

    # S3 author-method agreement: partition similarity tolerates the measured spread of
    # standardized-PCA/Ward and k-means rebuilds over all support readings, not raw-feature
    # clustering or rule-based labelling (both measured at ARI <= 0.54).
    common_labels = merged.loc[common, ["crop_sequence_type", "crop_sequence_type_ref"]]
    ari = float(adjusted_rand_score(common_labels["crop_sequence_type_ref"],
                                    common_labels["crop_sequence_type"]))
    ari_ok = ari >= ARI_THRESHOLD
    checks.append(criterion("method_partition", "S3", "adjusted Rand agreement with author partition",
                            ari, ARI_THRESHOLD, ari_ok,
                            "article Sect. 2.3.2 (FactoMineR PCA, Ward HCPC); threshold = 1 - 2 x largest "
                            "deviation of a legitimate rebuild (min ARI 0.803)",
                            len(common_labels), 30))

    prod_geo, prod_crop = geo_errors(product, euro)
    auth_geo, auth_crop = geo_errors(author, euro)
    valid_geo = np.isfinite(prod_geo)
    n_geo = int(valid_geo.sum())
    prod_global = rmse(prod_geo[valid_geo]) if n_geo else math.inf
    auth_global = rmse(auth_geo)
    geo_se = jackknife_se(auth_geo, rmse)
    euro_s3_threshold = auth_global + 1.96 * geo_se
    euro_s3_ok = n_geo == len(auth_geo) and prod_global <= euro_s3_threshold
    checks.append(criterion("eurostat_author_level", "S3", "geography-balanced share RMSE",
                            prod_global, euro_s3_threshold, euro_s3_ok,
                            "article Sect. 3.2.2; author error plus 95% jackknife uncertainty",
                            n_geo, len(auth_geo)))

    prod_tv = lpis_tvs(product, lpis); auth_tv = lpis_tvs(author, lpis)
    prod_tv_mean, auth_tv_mean = float(prod_tv.mean()), float(auth_tv.mean())
    tv_se = jackknife_se(auth_tv, np.mean)
    lpis_s3_threshold = auth_tv_mean + 1.96 * tv_se
    lpis_s3_ok = prod_tv_mean <= lpis_s3_threshold
    checks.append(criterion("lpis_author_level", "S3", "mean block total-variation distance",
                            prod_tv_mean, lpis_s3_threshold, lpis_s3_ok,
                            "article Sect. 3.2.1; author error plus 95% jackknife uncertainty",
                            len(prod_tv), len(auth_tv)))
    if not all(c["passed"] for c in checks if c["level"] == "S3"):
        failed = [c["id"].upper() for c in checks if c["level"] == "S3" and not c["passed"]]
        output("S2", checks, failed); return

    # S4: a statistically resolved improvement in the primary frequency measure.
    s4_threshold = max(0.0, auth_global - 1.96 * geo_se)
    s4_ok = prod_global < s4_threshold
    checks.append(criterion("eurostat_better", "S4", "geography-balanced share RMSE",
                            prod_global, s4_threshold, s4_ok,
                            "scale S4; author error minus 95% jackknife uncertainty",
                            n_geo, len(auth_geo)))
    if not s4_ok:
        output("S3", checks, ["NO_RESOLVED_INDEPENDENT_IMPROVEMENT"]); return

    # S5: improve the other main measure and most independent LPIS blocks.
    s5_tv_threshold = max(0.0, auth_tv_mean - 1.96 * tv_se)
    tv_better = prod_tv_mean < s5_tv_threshold
    checks.append(criterion("lpis_clearly_better", "S5", "mean block total-variation distance",
                            prod_tv_mean, s5_tv_threshold, tv_better,
                            "scale S5; author error minus 95% jackknife uncertainty",
                            len(prod_tv), len(auth_tv)))
    block_wins = 0
    for value, base, block in zip(prod_tv, auth_tv, lpis["blocks"]):
        if value <= base - float(block["required_gain"]): block_wins += 1
    block_ok = block_wins >= 4
    checks.append(criterion("lpis_most_blocks", "S5", "blocks with at least 25% attainable gain",
                            block_wins, 4, block_ok,
                            "scale S5; lpis_targets required_gain (25% of attainable improvement)",
                            len(prod_tv), len(auth_tv)))
    if tv_better and block_ok:
        output("S5", checks, []); return
    output("S4", checks, ["NOT_BETTER_ON_ALL_MAIN_MEASURES_OR_MOST_BLOCKS"])


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        # Products are adversarial inputs; the evaluator must still return a valid score.
        output("S0", [criterion("evaluator_guard", "S0", "product could be evaluated", 0, 1,
                                False, "request: malformed products must score rather than crash")],
               ["MALFORMED_PRODUCT"])
