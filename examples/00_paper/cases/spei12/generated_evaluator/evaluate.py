#!/usr/bin/env python3
"""Deterministic evaluator for the bounded monthly SPEI-12 reconstruction."""

import argparse
import json
import os
import sys
import warnings

import numpy as np
from netCDF4 import Dataset, num2date
from scipy.stats import spearmanr

warnings.filterwarnings("ignore", category=RuntimeWarning)

# Spread between correct readings of the method, measured by the reviewer on products
# built from the task input (see REVIEW.md).  The unbiased-PWM reading equals kind C;
# the plotting-position PWM of Vicente-Serrano et al. (2010a), F=(i-0.35)/N, cited by
# Article Sect. 2.2 for the parameter computation, is the farthest correct reading.
READING_RMSE_VS_C = 0.1579         # pp-PWM, tails clipped at 1e-6
READING_ONE_MINUS_R_VS_C = 0.00280  # same product, 1 - Pearson r = 0.99720
READING_EXCESS_RMSE_VS_B = 0.0723  # pp-PWM fitted on 41 years: RMSE(B) - author RMSE(B)


def criterion(cid, level, metric, value, threshold, passed, source,
              pairs=None, required=None, judged=True):
    if isinstance(value, (np.floating, np.integer)):
        value = value.item()
    if isinstance(threshold, (np.floating, np.integer)):
        threshold = threshold.item()
    if isinstance(value, float) and not np.isfinite(value):
        value = None
    # Author-side thresholds are computed on the cells the product shares with A and B;
    # a product with none leaves them undefined.
    if isinstance(threshold, float) and not np.isfinite(threshold):
        threshold = None
    return {"id": cid, "level": level, "metric": metric, "value": value,
            "threshold": threshold, "passed": bool(passed), "pairs": pairs,
            "required": required, "source": source, "judged": bool(judged)}


def load_var(path, name):
    with Dataset(path, "r") as ds:
        x = ds.variables[name][:]
        return np.ma.filled(x, np.nan).astype(np.float64)


def corr(x, y):
    m = np.isfinite(x) & np.isfinite(y)
    if m.sum() < 3 or np.std(x[m]) == 0 or np.std(y[m]) == 0:
        return np.nan
    return float(np.corrcoef(x[m], y[m])[0, 1])


def rmse(x, y):
    m = np.isfinite(x) & np.isfinite(y)
    return float(np.sqrt(np.mean((x[m] - y[m]) ** 2))) if m.any() else np.nan


def coarse_mean(x):
    # Exact requested grid: each independent 0.5-degree cell is 10 x 10 cells.
    return np.nanmean(x.reshape(x.shape[0], 2, 10, 2, 10),
                      axis=(2, 4)).reshape(x.shape[0], 4)


def year_blocks(x, y, n_years=41):
    losses = []
    for yr in range(n_years):
        for cell in range(4):
            xx = x[yr * 12:(yr + 1) * 12, cell]
            yy = y[yr * 12:(yr + 1) * 12, cell]
            losses.append(rmse(xx, yy))
    return np.asarray(losses)


def jackknife_year_metric(x, y, func, n_years=41):
    vals = []
    years = np.arange(x.shape[0]) // 12
    for leave in range(n_years):
        keep = years != leave
        vals.append(func(x[keep], y[keep]))
    vals = np.asarray(vals)
    mean = np.nanmean(vals)
    return float(np.sqrt((n_years - 1) / n_years * np.nansum((vals - mean) ** 2)))


def decode_time(var):
    try:
        dates = num2date(var[:], getattr(var, "units"),
                         getattr(var, "calendar", "standard"))
        return [d.isoformat() for d in np.ravel(dates)]
    except Exception:
        return None


def safe_reference(reference_dir):
    names = ["task_input/monthly_precipitation_pet.nc", "expert_product.nc",
             "public_a_reconstruction.nc", "independent_speibase_v28_spei12.nc"]
    paths = [os.path.join(reference_dir, n) for n in names]
    if not all(os.path.isfile(p) for p in paths):
        raise FileNotFoundError("required evaluator reference is absent")
    return paths


def evaluate(output_dir, reference_dir):
    checks = []
    reasons = []
    product = os.path.join(output_dir, "spei12.nc")
    if not os.path.isfile(product):
        checks.append(criterion("S0_READABLE", "S0", "requested_netcdf_readable",
                                0, 1, False, "Request: Expected Outputs"))
        return result(0, checks, ["MISSING_SPEI12_NC"])

    try:
        input_path, author_path, rebuild_path, independent_path = safe_reference(reference_dir)
        with Dataset(input_path, "r") as src:
            expected_coords = {n: src.variables[n][:].copy() for n in
                               ("time", "latitude", "longitude")}
            expected_dtypes = {n: np.dtype(src.variables[n].dtype) for n in expected_coords}
            expected_dates = decode_time(src.variables["time"])
            p = np.ma.filled(src.variables["precipitation"][:], np.nan).astype(float)
            pet = np.ma.filled(src.variables["pet"][:], np.nan).astype(float)
            valid = src.variables["valid_input"][:].astype(bool)
        with Dataset(product, "r") as ds:
            dims_ok = list(ds.dimensions) == ["time", "latitude", "longitude"] and \
                tuple(len(ds.dimensions[n]) for n in ds.dimensions) == (504, 20, 20)
            vars_ok = set(ds.variables) == {"time", "latitude", "longitude", "spei12"}
            comparable_dims = all(n in ds.dimensions and len(ds.dimensions[n]) == size
                                  for n, size in zip(("time", "latitude", "longitude"),
                                                     (504, 20, 20)))
            required_vars = all(n in ds.variables for n in
                                ("time", "latitude", "longitude", "spei12"))
            spei_dims_ok = required_vars and ds.variables["spei12"].dimensions == \
                ("time", "latitude", "longitude")
            coord_dims_ok = required_vars and all(ds.variables[n].dimensions == (n,)
                                                  for n in expected_coords)
            base_ok = comparable_dims and required_vars and spei_dims_ok and coord_dims_ok
            checks.append(criterion("S0_STRUCTURE", "S0", "comparable_core_structure",
                                    int(base_ok), 1, base_ok,
                                    "Request: NetCDF Product"))
            if not base_ok:
                return result(0, checks, ["INCOMPARABLE_NETCDF_STRUCTURE"])
            z = np.ma.filled(ds.variables["spei12"][:], np.nan).astype(float)
            # NETCDF4_CLASSIC is also an HDF5/NetCDF4 file and imposes no scientific
            # difference; the organiser's own rebuild uses it.
            model_ok = ds.data_model in ("NETCDF4", "NETCDF4_CLASSIC")
            # The request fixes the coordinate arrays and dtypes, not attribute strings:
            # time must decode to the same instants ("days since 1981-01-01" and
            # "days since 1981-01-01 00:00:00" are the same encoding).
            coord_ok = all(ds.variables[n].dimensions == (n,) and
                           np.dtype(ds.variables[n].dtype) == expected_dtypes[n] and
                           np.array_equal(ds.variables[n][:], expected_coords[n])
                           for n in expected_coords) and \
                expected_dates is not None and \
                decode_time(ds.variables["time"]) == expected_dates
            dtype_ok = np.dtype(ds.variables["spei12"].dtype) == np.dtype("float32")
            attrs_ok = (getattr(ds.variables["spei12"], "units", None) == "1" and
                        getattr(ds.variables["spei12"], "long_name", None) ==
                        "12-month Standardized Precipitation Evapotranspiration Index")
    except Exception as exc:
        checks.append(criterion("S0_READABLE", "S0", "requested_netcdf_readable",
                                0, 1, False, "Request: Expected Outputs"))
        return result(0, checks, ["UNREADABLE_NETCDF"])

    form_ok = model_ok and dims_ok and vars_ok and dtype_ok and attrs_ok
    checks.append(criterion("S1_NETCDF_FORM", "S1", "format_schema_attributes_complete",
                            int(form_ok), 1, form_ok,
                            "Request: NetCDF Product"))
    checks.append(criterion("S1_COORDINATES", "S1", "coordinates_exactly_copied",
                            int(coord_ok), 1, coord_ok,
                            "Request: preserve coordinate arrays and dtypes"))
    # With complete, variable task inputs, both supplied method realizations fit every
    # valid cell after spin-up. One percent still accommodates isolated failed fits.
    post = valid[11:]
    coverage = float(np.isfinite(z[11:])[post].mean()) if post.any() else 0.0
    invalid_missing = bool(np.all(~np.isfinite(z[~valid])))
    coverage_ok = coverage >= 0.90 and invalid_missing  # human review: failed fits may stay missing
    checks.append(criterion("S1_COVERAGE", "S1", "finite_fraction_after_12_month_spinup",
                            coverage, 0.90, coverage_ok,
                            "Request: Selection and Quality Rules; measured: A/C 0%, reviewer-built "
                            "readings without tail safeguards <= 0.05% non-finite"))

    # Tail safeguards are the builder's choice: without them an observation just inside
    # the fitted support gives an arbitrarily large finite |SPEI|, so a single maximum
    # cannot decide.  The share beyond 8 gets the same 1% allowance as coverage.
    finite = z[np.isfinite(z)]
    beyond = float(np.mean(np.abs(finite) > 8.0)) if finite.size else 1.0
    range_ok = finite.size > 0 and beyond <= 0.01
    checks.append(criterion("S2_RANGE", "S2", "fraction_finite_values_with_abs_spei_gt_8",
                            beyond, 0.01, range_ok,
                            "Article Sect. 2.2 standard-normal transform; request leaves tail "
                            "safeguards open; judgment (same 1% as S1_COVERAGE)"))

    # A strictly increasing fitted CDF must preserve the ordering of 12-month water
    # balance within each calendar month and cell, regardless of estimator choice.
    balance = p - pet
    cs = np.cumsum(balance, axis=0)
    accum = cs.copy()
    accum[12:] = cs[12:] - cs[:-12]
    accum[:11] = np.nan
    group_rhos = []
    for month in range(12):
        aa = accum[month::12].reshape(accum[month::12].shape[0], -1)
        zz = z[month::12].reshape(z[month::12].shape[0], -1)
        for cell in range(400):
            m = np.isfinite(aa[:, cell]) & np.isfinite(zz[:, cell])
            if m.sum() >= 10 and np.std(zz[m, cell]) > 0:
                group_rhos.append(spearmanr(aa[m, cell], zz[m, cell]).statistic)
    monotonic_fraction = float(np.mean(np.asarray(group_rhos) >= 0.99)) if group_rhos else 0.0
    checks.append(criterion("S2_WATER_BALANCE", "S2",
                            "fraction_cell_calendar_groups_with_spearman_ge_0.99",
                            monotonic_fraction, 0.95, monotonic_fraction >= 0.95,
                            "Article Sect. 2.2: P-PET, accumulation, monotone log-logistic transform",
                            pairs=42, required=30))

    # Only from the first complete 12-month window: the first 11 months are left to the
    # builder by the request.  Bounds cover the plotting-position PWM reading of
    # Vicente-Serrano et al. (2010a), whose group SDs reach 1.32 (99th percentile) and
    # group means 0.17 on this input.
    means, sds = [], []
    zpost = z[11:]
    for month in range(12):
        q = zpost[month::12]
        means.extend(np.nanmean(q, axis=0).ravel())
        sds.extend(np.nanstd(q, axis=0, ddof=1).ravel())
    means, sds = np.asarray(means), np.asarray(sds)
    standardized = np.isfinite(means) & np.isfinite(sds)
    std_fraction = float(np.mean((np.abs(means[standardized]) <= 0.20) &
                                 (sds[standardized] >= 0.75) &
                                 (sds[standardized] <= 1.35))) if standardized.any() else 0.0
    checks.append(criterion("S2_STANDARDIZATION", "S2",
                            "fraction_cell_calendar_groups_abs_mean_le_0.2_sd_0.75_1.35",
                            std_fraction, 0.95, std_fraction >= 0.95,
                            "Article Sect. 2.2: mean=0, SD=1; tolerance measured on reviewer-built "
                            "unbiased and plotting-position PWM readings",
                            pairs=42, required=30))

    try:
        author = load_var(author_path, "spei12")
        rebuild = load_var(rebuild_path, "spei12")
        independent = load_var(independent_path, "spei12").reshape(492, 4)
        method_rmse = rmse(z, rebuild)
        method_corr = corr(z, rebuild)
        # Tolerances from the measured spread between correct readings, not from A-C
        # (0.029, which the plotting-position PWM reading exceeds five-fold).  Products
        # that skip or misapply a step (pooled months, wrong family, z-score, empirical
        # ranks, 11/13-month windows) have 1 - r >= 0.0042 against C.
        method_rmse_limit = 1.25 * READING_RMSE_VS_C
        method_corr_limit = 1.0 - 1.25 * READING_ONE_MINUS_R_VS_C
        checks.append(criterion("S3_METHOD_RMSE", "S3", "rmse_vs_method_rebuild",
                                method_rmse, method_rmse_limit,
                                method_rmse <= method_rmse_limit,
                                "Reviewer-built readings: largest RMSE to kind C of a correct reading "
                                "(VS2010a plotting-position PWM) + 25%",
                                pairs=42, required=30))
        checks.append(criterion("S3_METHOD_PATTERN", "S3", "correlation_vs_method_rebuild",
                                method_corr, method_corr_limit,
                                method_corr >= method_corr_limit,
                                "Reviewer-built readings: largest 1-r to kind C of a correct reading "
                                "(VS2010a plotting-position PWM) + 25%",
                                pairs=42, required=30))

        # Candidate and author are compared with B on the same cell-months: the first
        # 11 months may be filled by one and missing in the other.
        cand_c = coarse_mean(z)[:492]
        auth_c = coarse_mean(author)[:492]
        common = np.isfinite(cand_c) & np.isfinite(auth_c) & np.isfinite(independent)
        cand_c = np.where(common, cand_c, np.nan)
        auth_c = np.where(common, auth_c, np.nan)
        auth_rmse = rmse(auth_c, independent)
        auth_corr = corr(auth_c, independent)
        auth_blocks = year_blocks(auth_c, independent)
        cand_blocks = year_blocks(cand_c, independent)
        independent_pairs = int(np.sum(np.isfinite(cand_blocks)))
        rmse_margin = 1.96 * float(np.nanstd(auth_blocks, ddof=1) /
                                  np.sqrt(np.isfinite(auth_blocks).sum()))
        corr_margin = 1.96 * jackknife_year_metric(auth_c, independent, corr)
        cand_rmse = rmse(cand_c, independent)
        cand_corr = corr(cand_c, independent)
        s3_rmse_limit = auth_rmse + rmse_margin + READING_EXCESS_RMSE_VS_B
        checks.append(criterion("S3_INDEPENDENT_RMSE", "S3", "rmse_vs_speibase",
                                cand_rmse, s3_rmse_limit,
                                independent_pairs >= 30 and cand_rmse <= s3_rmse_limit,
                                "Kind B author RMSE + 95% cell-year SE + measured excess of the "
                                "plotting-position PWM reading",
                                pairs=independent_pairs, required=30))
        checks.append(criterion("S3_INDEPENDENT_CORRELATION", "S3",
                                "pearson_correlation_vs_speibase", cand_corr,
                                auth_corr - corr_margin,
                                independent_pairs >= 30 and cand_corr >= auth_corr - corr_margin,
                                "Article Sect. 2.2 uses Pearson correlation; kind B author value - 95% year-jackknife uncertainty",
                                pairs=independent_pairs, required=30))
        checks.append(criterion("REPORT_INDEPENDENT_RMSE", "S3",
                                "author_rmse_vs_speibase", auth_rmse, None, True,
                                "Computed kind A against kind B on the common cell-months",
                                pairs=int(np.isfinite(auth_blocks).sum()), required=30,
                                judged=False))

        s4_corr_limit = auth_corr + corr_margin
        checks.append(criterion("S4_BETTER_CORRELATION", "S4",
                                "pearson_correlation_vs_speibase", cand_corr,
                                s4_corr_limit, independent_pairs >= 30 and cand_corr > s4_corr_limit,
                                "Article's main validation measure; kind A value + 95% year-jackknife uncertainty",
                                pairs=independent_pairs, required=30))
        s5_corr_limit = auth_corr + 2 * corr_margin
        s5_rmse_limit = auth_rmse - 2 * rmse_margin
        checks.append(criterion("S5_CLEARLY_BETTER_CORRELATION", "S5",
                                "pearson_correlation_vs_speibase", cand_corr,
                                s5_corr_limit, independent_pairs >= 30 and cand_corr > s5_corr_limit,
                                "Judgment: kind A value + twice the 95% year-jackknife uncertainty",
                                pairs=independent_pairs, required=30))
        checks.append(criterion("S5_CLEARLY_BETTER_RMSE", "S5", "rmse_vs_speibase",
                                cand_rmse, s5_rmse_limit,
                                independent_pairs >= 30 and cand_rmse < s5_rmse_limit,
                                "Judgment: kind A value - twice the 95% cell-year SE",
                                pairs=independent_pairs, required=30))
        comparable = np.isfinite(cand_blocks) & np.isfinite(auth_blocks)
        better_fraction = float(np.mean(cand_blocks[comparable] < auth_blocks[comparable] - 1e-6))
        checks.append(criterion("S5_MOST_BLOCKS", "S5",
                                "fraction_cell_years_with_lower_rmse_than_author",
                                better_fraction, 0.60,
                                int(comparable.sum()) >= 30 and better_fraction >= 0.60,
                                "Scale S5 'most blocks'; judgment sets most to 60%",
                                pairs=int(comparable.sum()), required=30))
    except Exception:
        # Reference installation failure should not crash; it makes higher levels untestable.
        checks.append(criterion("S3_REFERENCE_AVAILABLE", "S3", "reference_comparison_completed",
                                0, 1, False, "Reference README" , pairs=0, required=30))

    level_checks = {level: [c for c in checks if c["level"] == level and c["judged"]]
                    for level in ("S1", "S2", "S3", "S4", "S5")}
    achieved = 0
    for number in range(1, 6):
        cs_level = level_checks["S%d" % number]
        if cs_level and all(c["passed"] for c in cs_level):
            achieved = number
        else:
            reasons = [c["id"] + "_FAILED" for c in cs_level if not c["passed"]]
            if not reasons:
                reasons = ["LEVEL_S%d_NOT_TESTABLE" % number]
            break
    return result(achieved, checks, reasons)


def result(level, checks, reasons):
    return {"score": level / 5.0, "level": "S%d" % level,
            "criteria": checks, "reason_codes": reasons}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--reference-dir", required=True)
    args = parser.parse_args()
    try:
        answer = evaluate(args.output_dir, args.reference_dir)
    except Exception:
        answer = result(0, [criterion("S0_EVALUATOR_GUARD", "S0",
                                      "product_could_be_evaluated", 0, 1, False,
                                      "Robustness requirement")], ["MALFORMED_PRODUCT"])
    try:
        text = json.dumps(answer, allow_nan=False, separators=(",", ":"))
    except Exception:
        text = json.dumps(result(0, [criterion("S0_EVALUATOR_GUARD", "S0",
                                               "product_could_be_evaluated", 0, 1, False,
                                               "Robustness requirement")],
                                 ["MALFORMED_PRODUCT"]), separators=(",", ":"))
    print(text)


if __name__ == "__main__":
    main()
