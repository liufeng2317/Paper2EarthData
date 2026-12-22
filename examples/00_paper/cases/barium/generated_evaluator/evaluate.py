#!/usr/bin/env python3
"""Offline evaluator for the global dissolved-barium product."""

import argparse
import json
import math
import os
import sys

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq


EXPECTED_COLUMNS = [
    "sample_id",
    "barium_nmol_kg",
    "ba_star_nmol_kg",
    "barite_saturation",
]
EXPECTED_ROWS = 3_302_075
# Eq. (3) Ksp constants are in the unsupplied Supplement. Relative allowance on the
# key-local Omega/Ba factor: the article's largest offset between thermodynamic
# models (0.21 at Omega ~ 1, Appendix A) plus the measured spread of unit and
# pressure conventions (up to 0.11 relative); checked on 99% of keys so that
# low-salinity cells, where Ksp* fits are extrapolated, may differ further.
OMEGA_REL_TOL = 0.30
OMEGA_KEY_QUANTILE = 99.0
# S3: relative allowance over the author's profile error, measured as the spread of
# held-out profile MAE/MAPE between defensible GPR readings (kernel, ARD, 80/100%
# training) in leave-one-cruise-out tests on the training table (0.17-0.24 on
# three of four cruises with >=30 profiles; 0.14-0.15 pooled).
S3_REL_MARGIN = 0.25


def criterion(cid, level, metric, value, threshold, passed, source,
              pairs=None, required=None, judged=True):
    """Create a JSON-safe criterion record."""
    def clean(x):
        if isinstance(x, (np.integer,)):
            return int(x)
        if isinstance(x, (np.floating, float)):
            return float(x) if math.isfinite(float(x)) else None
        return x

    return {
        "id": cid, "level": level, "metric": metric,
        "value": clean(value), "threshold": clean(threshold),
        "passed": bool(passed), "pairs": clean(pairs),
        "required": clean(required), "source": source,
        "judged": bool(judged),
    }


def result(level_num, criteria, reasons):
    return {
        "score": round(level_num * 0.2, 1),
        "level": "S%d" % level_num,
        "criteria": criteria,
        "reason_codes": reasons,
    }


def fail_s0(cid, reason, metric, value=0, threshold=1):
    c = criterion(cid, "S1", metric, value, threshold, False,
                  "Request: Required product", None, None)
    return result(0, [c], [reason])


def read_product(path):
    pf = pq.ParquetFile(path)
    schema = pf.schema_arrow
    names = schema.names
    types = [schema.field(i).type for i in range(len(schema))]
    expected_types = [pa.int64(), pa.float64(), pa.float64(), pa.float64()]
    schema_ok = (names == EXPECTED_COLUMNS and types == expected_types)
    rows_ok = pf.metadata.num_rows == EXPECTED_ROWS
    if not schema_ok or not rows_ok:
        return None, schema_ok, rows_ok, pf.metadata.num_rows
    table = pf.read(columns=EXPECTED_COLUMNS, use_threads=True)
    return table.to_pandas(), True, True, pf.metadata.num_rows


def interpolate(product_ids, product_ba, ref):
    lo = ref["lower_sample_id"].to_numpy(dtype=np.int64)
    hi = ref["upper_sample_id"].to_numpy(dtype=np.int64)
    ilo = np.searchsorted(product_ids, lo)
    ihi = np.searchsorted(product_ids, hi)
    if (np.any(ilo >= len(product_ids)) or np.any(ihi >= len(product_ids)) or
            np.any(product_ids[ilo] != lo) or np.any(product_ids[ihi] != hi)):
        raise ValueError("reference keys do not map to product keys")
    w = ref["upper_weight"].to_numpy(dtype=float)
    return product_ba[ilo] * (1.0 - w) + product_ba[ihi] * w


def block_errors(ref, pred):
    y = ref["truth_barium_nmol_kg"].to_numpy(dtype=float)
    work = pd.DataFrame({
        "block": ref["block_id"].astype(str).to_numpy(),
        "ae": np.abs(pred - y),
        "ape": 100.0 * np.abs(pred - y) / y,
    })
    return work.groupby("block", sort=True)[["ae", "ape"]].mean()


def paired_threshold(differences):
    differences = np.asarray(differences, dtype=float)
    if len(differences) < 2:
        return -1e-12
    se95 = 1.96 * float(np.std(differences, ddof=1)) / math.sqrt(len(differences))
    return -max(se95, 1e-12)


def evaluate(output_dir, reference_dir):
    criteria = []
    reasons = []
    product_path = os.path.join(output_dir, "product.parquet")
    if not os.path.isfile(product_path):
        return fail_s0("s1_product_present", "PRODUCT_MISSING",
                       "required_file_present")

    try:
        product, schema_ok, rows_ok, nrows = read_product(product_path)
    except Exception:
        return fail_s0("s1_product_readable", "PRODUCT_UNREADABLE",
                       "parquet_readable")

    criteria.append(criterion(
        "s1_schema", "S1", "exact_column_names_order_and_types",
        int(schema_ok), 1, schema_ok, "Request: Required product", None, None))
    criteria.append(criterion(
        "s1_row_count", "S1", "row_count", nrows, EXPECTED_ROWS, rows_ok,
        "Request: Required product", None, None))
    if not schema_ok:
        return result(0, criteria, ["SCHEMA_MISMATCH"])
    if not rows_ok:
        return result(0, criteria, ["ROW_COUNT_MISMATCH"])

    try:
        keys = pd.read_parquet(os.path.join(reference_dir, "task_input",
                                            "prediction_keys.parquet"),
                               columns=["sample_id"])["sample_id"].to_numpy()
        ids = product["sample_id"].to_numpy()
        key_ok = bool(np.array_equal(ids, keys))
        vals = product[EXPECTED_COLUMNS[1:]].to_numpy(dtype=float, copy=False)
        finite_ok = bool(np.isfinite(vals).all())
    except Exception:
        return fail_s0("s1_comparable", "PRODUCT_UNREADABLE",
                       "product_arrays_readable")

    criteria.append(criterion(
        "s1_keys", "S1", "sample_ids_equal_keys_in_order", int(key_ok), 1,
        key_ok, "Request: prediction keys define exact support", None, None))
    criteria.append(criterion(
        "s1_finite", "S1", "all_output_values_finite", int(finite_ok), 1,
        finite_ok, "Request: Required product", None, None))
    if not key_ok:
        return result(0, criteria, ["KEY_MISMATCH"])
    if not finite_ok:
        return result(0, criteria, ["NONFINITE_VALUES"])

    # S2: rules apply to the complete grid, so these are exhaustive checks,
    # not estimates from independent pairs.
    ba = product["barium_nmol_kg"].to_numpy(dtype=float, copy=False)
    star = product["ba_star_nmol_kg"].to_numpy(dtype=float, copy=False)
    omega = product["barite_saturation"].to_numpy(dtype=float, copy=False)
    range_bad = ((ba < 0) | (ba > 250) | (star < -150) | (star > 150) |
                 (omega < 0) | (omega > 3))
    range_fraction = float(np.mean(range_bad))
    criteria.append(criterion(
        "s2_physical_ranges", "S2", "fraction_outside_requested_ranges",
        range_fraction, 0.0, range_fraction == 0.0,
        "Request: Quality and interpretation", None, None))

    try:
        author = pd.read_parquet(
            os.path.join(reference_dir, "expert_product.parquet"),
            columns=["sample_id", "author_barium_nmol_kg",
                     "author_ba_star_nmol_kg", "author_barite_saturation"])
        if not np.array_equal(author["sample_id"].to_numpy(), ids):
            raise ValueError("author reference keys differ")
        aba = author["author_barium_nmol_kg"].to_numpy(dtype=float)
        astar = author["author_ba_star_nmol_kg"].to_numpy(dtype=float)
        aomega = author["author_barite_saturation"].to_numpy(dtype=float)
        # The baseline is exactly 0.54*[Si]+39.3 (Eqs. 1-2). Recovering it
        # from A avoids reading a 185 MB NetCDF while imposing no author Ba.
        baseline = aba - astar
        star_max_error = float(np.max(np.abs(star - (ba - baseline))))
        # With T, S, pressure and sulfate fixed at a key, Eq. 3 is linear in Ba.
        local_omega_per_ba = aomega / aba
        expected_omega = ba * local_omega_per_ba
        with np.errstate(divide="ignore", invalid="ignore"):
            rel_dev = np.abs(omega - expected_omega) / expected_omega
        rel_dev = np.where(np.isfinite(rel_dev), rel_dev, np.inf)
        omega_rel_q = float(np.percentile(rel_dev, OMEGA_KEY_QUANTILE,
                                          method="higher"))
    except Exception:
        return fail_s0("reference_readable", "REFERENCE_UNREADABLE",
                       "required_reference_readable")

    star_ok = star_max_error <= 0.05
    omega_ok = omega_rel_q <= OMEGA_REL_TOL
    criteria.append(criterion(
        "s2_ba_star_identity", "S2", "maximum_absolute_Ba_star_residual_nmol_kg",
        star_max_error, 0.05, star_ok,
        "Article Eqs. (1)-(2); tolerance is numerical/rounding allowance",
        None, None))
    criteria.append(criterion(
        "s2_barite_identity", "S2",
        "p99_relative_deviation_of_Omega_per_Ba_from_key_local_Eq3_factor",
        omega_rel_q if math.isfinite(omega_rel_q) else 1e9, OMEGA_REL_TOL, omega_ok,
        "Article Eq. (3), Sect. 3.3; Appendix A thermodynamic-model offsets "
        "0.13-0.21 plus measured unit/pressure convention spread",
        None, None))
    s2_ok = range_fraction == 0.0 and star_ok and omega_ok
    if not s2_ok:
        if range_fraction != 0.0:
            reasons.append("PHYSICAL_RANGE_VIOLATION")
        if not star_ok:
            reasons.append("BA_STAR_INCONSISTENT")
        if not omega_ok:
            reasons.append("BARITE_INCONSISTENT")
        return result(1, criteria, reasons)

    # S3+: use station profiles as independent units. All finite GP17 values
    # are retained; Indian samples outside their grid depth support are not.
    try:
        gp = pd.read_parquet(os.path.join(reference_dir,
                                          "independent_gp17_reference.parquet"))
        ind = pd.read_parquet(os.path.join(reference_dir,
                                           "paper_withheld_reference.parquet"))
        ind = ind.loc[ind["strict_depth_interpolable"].astype(bool)].copy()
        gp_pred = interpolate(ids, ba, gp)
        ind_pred = interpolate(ids, ba, ind)
        gp_product = block_errors(gp, gp_pred)
        ind_product = block_errors(ind, ind_pred)
        gp_author = block_errors(gp, gp["author_barium_nmol_kg"].to_numpy())
        ind_author = block_errors(ind, ind["author_barium_nmol_kg"].to_numpy())
    except Exception:
        return fail_s0("reference_comparison", "REFERENCE_UNREADABLE",
                       "independent_reference_comparable")

    gp_n, ind_n = len(gp_product), len(ind_product)
    gp_mae = float(gp_product["ae"].mean())
    ind_mae = float(ind_product["ae"].mean())
    gp_limit = float(gp_author["ae"].mean() * (1.0 + S3_REL_MARGIN))
    ind_limit = float(ind_author["ae"].mean() * (1.0 + S3_REL_MARGIN))
    all_product = pd.concat([gp_product, ind_product], ignore_index=True)
    all_author = pd.concat([gp_author, ind_author], ignore_index=True)
    all_n = len(all_product)
    pooled_mape = float(all_product["ape"].mean())
    pooled_mape_limit = float(all_author["ape"].mean() * (1.0 + S3_REL_MARGIN))

    gp_pass = gp_mae <= gp_limit
    ind_pass = ind_mae <= ind_limit
    mape_pass = pooled_mape <= pooled_mape_limit
    criteria.append(criterion(
        "s3_gp17_profile_mae", "S3", "profile_balanced_MAE_nmol_kg",
        gp_mae, gp_limit, gp_pass,
        "GP17 kind-B reference; author profile MAE x 1.25 (measured spread between GPR readings)",
        gp_n, 30))
    criteria.append(criterion(
        "s3_indian_profile_mae", "S3", "profile_balanced_MAE_nmol_kg",
        ind_mae, ind_limit, ind_pass,
        "Article Sects. 3.2, 4.2 (MAE 4.3); kind-B Indian holdout; author profile MAE x 1.25 (measured spread between GPR readings)",
        ind_n, 30))
    criteria.append(criterion(
        "s3_pooled_profile_mape", "S3", "profile_balanced_MAPE_percent",
        pooled_mape, pooled_mape_limit, mape_pass,
        "Article abstract/Sect. 5.1 (MAPE 6.0%); both kind-B sets; author profile MAPE x 1.25 (measured spread between GPR readings)",
        all_n, 30))
    if not (gp_pass and ind_pass and mape_pass):
        if not gp_pass:
            reasons.append("GP17_ACCURACY_BELOW_AUTHOR_LEVEL")
        if not ind_pass:
            reasons.append("INDIAN_ACCURACY_BELOW_AUTHOR_LEVEL")
        if not mape_pass:
            reasons.append("PERCENT_ERROR_BELOW_AUTHOR_LEVEL")
        return result(2, criteria, reasons)

    # S4: paired profile improvement in the primary measure must exceed its
    # uncertainty, rather than merely have a smaller point estimate.
    mae_diff = all_product["ae"].to_numpy() - all_author["ae"].to_numpy()
    mae_gain_threshold = paired_threshold(mae_diff)
    mean_mae_diff = float(np.mean(mae_diff))
    s4_pass = mean_mae_diff <= mae_gain_threshold
    criteria.append(criterion(
        "s4_significant_mae_gain", "S4",
        "candidate_minus_author_profile_MAE_nmol_kg",
        mean_mae_diff, mae_gain_threshold, s4_pass,
        "Scale S4; paired 95% profile-level uncertainty on both kind-B sets",
        all_n, 30))
    if not s4_pass:
        return result(3, criteria, ["NO_SIGNIFICANT_MAE_IMPROVEMENT"])

    # S5: the second published main measure must also improve significantly,
    # and more than half of independent profiles must improve in primary MAE.
    mape_diff = all_product["ape"].to_numpy() - all_author["ape"].to_numpy()
    mape_gain_threshold = paired_threshold(mape_diff)
    mean_mape_diff = float(np.mean(mape_diff))
    s5_mape = mean_mape_diff <= mape_gain_threshold
    win_fraction = float(np.mean(mae_diff < -1e-12))
    s5_blocks = win_fraction > 0.5
    criteria.append(criterion(
        "s5_significant_mape_gain", "S5",
        "candidate_minus_author_profile_MAPE_percentage_points",
        mean_mape_diff, mape_gain_threshold, s5_mape,
        "Scale S5 and article Eqs. (4)-(5); paired 95% profile-level uncertainty",
        all_n, 30))
    criteria.append(criterion(
        "s5_profile_majority", "S5",
        "fraction_of_profiles_with_lower_MAE_than_author",
        win_fraction, 0.5, s5_blocks,
        "Scale S5: better in most independent blocks (station profiles)",
        all_n, 30))
    if s5_mape and s5_blocks:
        return result(5, criteria, [])
    if not s5_mape:
        reasons.append("NO_SIGNIFICANT_MAPE_IMPROVEMENT")
    if not s5_blocks:
        reasons.append("NOT_BETTER_IN_MOST_PROFILES")
    return result(4, criteria, reasons)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--reference-dir", required=True)
    args = parser.parse_args()
    try:
        answer = evaluate(args.output_dir, args.reference_dir)
    except Exception:
        # Product-dependent failures must never escape as evaluator crashes.
        answer = fail_s0("s1_evaluation", "PRODUCT_MALFORMED",
                         "product_safely_evaluable")
    print(json.dumps(answer, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
