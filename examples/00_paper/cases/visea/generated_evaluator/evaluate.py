#!/usr/bin/env python3
"""Deterministic evaluator for the bounded VISEA daily ET task."""

import argparse
import json
import math
import os
import sys

# Avoid expensive/variable BLAS thread creation on shared runners.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")

import numpy as np
from netCDF4 import Dataset, num2date


LEVEL_SCORE = {"S0": 0.0, "S1": 0.2, "S2": 0.4,
               "S3": 0.6, "S4": 0.8, "S5": 1.0}


def clean_scalar(x):
    """Return a finite JSON number, or None."""
    try:
        y = float(x)
        return y if math.isfinite(y) else None
    except Exception:
        return None


def strings(a):
    """Normalize netCDF string/bytes arrays to a one-dimensional string list."""
    a = np.asarray(a)
    if a.ndim == 2 and a.dtype.kind in "SU":
        out = []
        for row in a:
            parts = []
            for v in row:
                if isinstance(v, bytes):
                    parts.append(v.decode("utf-8", "strict"))
                else:
                    parts.append(str(v))
            out.append("".join(parts).rstrip("\x00 "))
        return out
    out = []
    for v in a.reshape(-1):
        if isinstance(v, bytes):
            out.append(v.decode("utf-8", "strict").rstrip("\x00 "))
        else:
            out.append(str(v).rstrip("\x00 "))
    return out


def criterion(cid, level, metric, value, threshold, passed, source,
              judged=True, pairs=None, required=None):
    return {"id": cid, "level": level, "metric": metric,
            "value": clean_scalar(value) if isinstance(value, (int, float, np.number)) else value,
            "threshold": clean_scalar(threshold) if isinstance(threshold, (int, float, np.number)) else threshold,
            "passed": bool(passed), "pairs": pairs, "required": required,
            "source": source, "judged": bool(judged)}


def corr(x, y):
    if len(x) < 2 or np.std(x) <= 0 or np.std(y) <= 0:
        return float("nan")
    return float(np.corrcoef(x, y)[0, 1])


def bootstrap_author_uncertainty(a, o):
    """Fixed-seed, site bootstrap SEs; all 68 sites are independent units."""
    rng = np.random.default_rng(20241115)
    idx = rng.integers(0, len(a), size=(10000, len(a)))
    aa, oo = a[idx], o[idx]
    rms = np.sqrt(np.mean((aa - oo) ** 2, axis=1))
    ac = aa - aa.mean(axis=1, keepdims=True)
    oc = oo - oo.mean(axis=1, keepdims=True)
    den = np.sqrt(np.sum(ac * ac, axis=1) * np.sum(oc * oc, axis=1))
    rr = np.divide(np.sum(ac * oc, axis=1), den,
                   out=np.full(len(den), np.nan), where=den > 0)
    return float(np.std(rms, ddof=1)), float(np.nanstd(rr, ddof=1))


def load_references(refdir):
    with Dataset(os.path.join(refdir, "author_visea_et.nc"), "r") as d:
        author = np.asarray(d.variables["et_author"][:], dtype=float).reshape(-1)
    with Dataset(os.path.join(refdir, "independent_observations.nc"), "r") as d:
        observed = np.asarray(d.variables["et_observed"][:], dtype=float).reshape(-1)
    inp = os.path.join(refdir, "task_input", "visea_public_inputs.nc")
    with Dataset(inp, "r") as d:
        ids = strings(d.variables["site_id"][:])
        igbp = strings(d.variables["igbp"][:])
        lat = np.asarray(d.variables["latitude"][:], dtype=float).reshape(-1)
        lon = np.asarray(d.variables["longitude"][:], dtype=float).reshape(-1)
        sw = np.asarray(d.variables["ssrd_hourly"][:], dtype=float)
    # Incoming shortwave energy expressed as its latent-water equivalent.
    sw_equiv = np.mean(sw, axis=0) * 86400.0 / 2.45e6
    if not (len(author) == len(observed) == len(ids) == 68):
        raise ValueError("fixed references do not have the documented 68 sites")
    return author, observed, ids, igbp, lat, lon, sw_equiv


def inspect_product(path, ids, igbp, lat, lon):
    """Read only the small, prescribed arrays and return checks plus ET."""
    checks, et = [], None
    if not os.path.isfile(path):
        checks.append(criterion("file_present", "S0", "requested NetCDF exists", 0, 1,
                                False, "Request: Expected Outputs"))
        return checks, et
    checks.append(criterion("file_present", "S0", "requested NetCDF exists", 1, 1,
                            True, "Request: Expected Outputs"))
    if os.path.getsize(path) > 100 * 1024 * 1024:
        checks.append(criterion("file_readable", "S0", "safe readable file size (bytes)",
                                os.path.getsize(path), 100 * 1024 * 1024, False,
                                "Evaluator safety bound; requested 68x1 product"))
        return checks, et
    try:
        d = Dataset(path, "r")
    except Exception:
        checks.append(criterion("file_readable", "S0", "NetCDF can be opened", 0, 1,
                                False, "Request: NetCDF4"))
        return checks, et
    try:
        is_nc4 = d.data_model in ("NETCDF4", "NETCDF4_CLASSIC")
        checks.append(criterion("file_readable", "S0", "NetCDF4 container", int(is_nc4), 1,
                                is_nc4, "Request: Daily ET Product"))
        dims_ok = ("time" in d.dimensions and "site" in d.dimensions and
                   len(d.dimensions["time"]) == 1 and len(d.dimensions["site"]) == 68)
        needed = {"et", "time", "site_id", "igbp", "latitude", "longitude"}
        vars_ok = needed.issubset(d.variables)
        et_shape_ok = vars_ok and d.variables["et"].dimensions == ("time", "site") and d.variables["et"].shape == (1, 68)
        core_ok = dims_ok and vars_ok and et_shape_ok
        checks.append(criterion("core_structure", "S0", "required dimensions/variables and et(time,site)",
                                int(core_ok), 1, core_ok, "Request: Daily ET Product"))
        if not core_ok:
            return checks, et

        v = d.variables["et"]
        float_ok = np.issubdtype(v.dtype, np.floating)
        coord_dims = (d.variables["site_id"].dimensions[0] == "site" and
                      d.variables["igbp"].dimensions[0] == "site" and
                      d.variables["latitude"].dimensions == ("site",) and
                      d.variables["longitude"].dimensions == ("site",) and
                      d.variables["time"].dimensions == ("time",))
        checks.append(criterion("variable_types_dimensions", "S1", "floating et and coordinate dimensions", int(float_ok and coord_dims), 1,
                                float_ok and coord_dims, "Request: Daily ET Product"))

        got_ids = strings(d.variables["site_id"][:])
        got_igbp = strings(d.variables["igbp"][:])
        id_ok = got_ids == ids and got_igbp == igbp
        checks.append(criterion("site_identity_order", "S1", "ordered site_id and IGBP matches", sum(x == y for x, y in zip(got_ids, ids)), 68,
                                id_ok, "Request: preserve exact site order and copy identifiers"))

        glat = np.asarray(d.variables["latitude"][:], dtype=float).reshape(-1)
        glon = np.asarray(d.variables["longitude"][:], dtype=float).reshape(-1)
        coord_err = max(float(np.max(np.abs(glat - lat))) if len(glat) == 68 else float("inf"),
                        float(np.max(np.abs(glon - lon))) if len(glon) == 68 else float("inf"))
        # 1e-4 degree admits coordinates stored as float32 (rounding <= 7.6e-6 degree
        # at |lon| <= 180) while staying far below the closest site spacing (0.0032 degree).
        coord_ok = len(glat) == len(glon) == 68 and np.isfinite(coord_err) and coord_err <= 1e-4
        checks.append(criterion("coordinates", "S1", "maximum absolute coordinate error (degrees)", coord_err, 1e-4,
                                coord_ok, "Request: coordinates copied; float32 storage precision"))

        units_ok = (getattr(v, "units", "") == "mm d-1" and
                    getattr(d.variables["latitude"], "units", "") == "degrees_north" and
                    getattr(d.variables["longitude"], "units", "") == "degrees_east")
        checks.append(criterion("units", "S1", "all three required unit strings match", int(units_ok), 1,
                                units_ok, "Request: Daily ET Product"))

        time_ok = False
        try:
            tv = d.variables["time"]
            units = getattr(tv, "units")
            cal = getattr(tv, "calendar", "standard")
            dt = num2date(np.asarray(tv[:]).reshape(-1)[0], units=units, calendar=cal)
            time_ok = (dt.year, dt.month, dt.day) == (2014, 9, 15)
        except Exception:
            pass
        checks.append(criterion("target_time", "S1", "decoded date is 2014-09-15", int(time_ok), 1,
                                time_ok, "Request: target date and no target-day MODIS"))

        attrs_ok = (getattr(d, "task_id", "") == "hydrology/visea_nrt_et_v03" and
                    getattr(d, "target_date", "") == "2014-09-15" and
                    getattr(d, "validation_fidelity", "") == "reconstructed" and
                    bool(str(getattr(d, "method", "")).strip()))
        checks.append(criterion("global_attributes", "S1", "four required global attributes", int(attrs_ok), 1,
                                attrs_ok, "Request: Daily ET Product"))

        raw = v[:]
        et = np.ma.filled(raw, np.nan).astype(float).reshape(-1)
        finite = int(np.count_nonzero(np.isfinite(et)))
        checks.append(criterion("complete_support", "S1", "finite site ET count", finite, 68,
                                finite == 68, "Request: finite ET for every site"))
        return checks, et
    except Exception:
        checks.append(criterion("product_arrays_readable", "S0", "required arrays can be decoded", 0, 1,
                                False, "Request: readable requested structure"))
        return checks, None
    finally:
        d.close()


def evaluate(outdir, refdir):
    criteria = []
    try:
        a, o, ids, groups, lat, lon, sw_equiv = load_references(refdir)
    except Exception:
        # Fixed reference failures are evaluator deployment failures, but still emit schema.
        return {"score": 0.0, "level": "S0", "criteria": [],
                "reason_codes": ["REFERENCE_UNREADABLE"]}

    path = os.path.join(outdir, "visea_et.nc")
    base, p = inspect_product(path, ids, groups, lat, lon)
    criteria.extend(base)
    s0_ok = all(c["passed"] for c in criteria if c["level"] == "S0") and p is not None
    if not s0_ok:
        reasons = ["MISSING_PRODUCT"] if not os.path.isfile(path) else ["UNREADABLE_OR_MALFORMED_PRODUCT"]
        return {"score": 0.0, "level": "S0", "criteria": criteria, "reason_codes": reasons}

    s1_ok = all(c["passed"] for c in criteria if c["level"] == "S1")
    if not s1_ok:
        return {"score": 0.0, "level": "S0", "criteria": criteria,
                "reason_codes": ["REQUESTED_FORM_OR_COVERAGE_FAILED"]}

    # S2: exact requested physical range, non-degeneracy, and conservative energy closure.
    in_range = bool(np.all((p >= 0.0) & (p <= 15.0)))
    criteria.append(criterion("physical_range", "S2", "fraction in [0,15] mm d-1",
                              np.mean((p >= 0) & (p <= 15)), 1.0, in_range,
                              "Request: Selection and Quality Rules"))
    sd = float(np.std(p))
    criteria.append(criterion("nondegenerate_sites", "S2", "across-site population standard deviation (mm d-1)",
                              sd, 0.05, sd >= 0.05,
                              "Request: non-degenerate variation; evaluator judgement",
                              True, len(p), 30))
    ratios = p / np.maximum(sw_equiv, 1e-12)
    energy_ratio = float(np.max(ratios))
    # Eq. 12's (1+Cloud) longwave term lets Q exceed incoming shortwave: literal
    # rebuilds of the method reach 1.58 (towers 1.18), so 2.0 bounds them with margin.
    criteria.append(criterion("daily_energy_bound", "S2", "maximum ET / incoming-shortwave water equivalent",
                              energy_ratio, 2.0, energy_ratio <= 2.0,
                              "Article Sect. 2.1 Eqs. 3, 11-17; bound from measured maximum (1.58) of method rebuilds plus margin"))
    s2_ok = all(c["passed"] for c in criteria if c["level"] == "S2")
    if not s2_ok:
        return {"score": 0.2, "level": "S1", "criteria": criteria,
                "reason_codes": [c["id"].upper() + "_FAILED" for c in criteria if c["level"] == "S2" and not c["passed"]]}

    n = len(p)
    ar_rmse = float(np.sqrt(np.mean((a - o) ** 2)))
    ar_r = corr(a, o)
    se_rmse, se_r = bootstrap_author_uncertainty(a, o)
    s3_rmse_limit = ar_rmse + 1.96 * se_rmse
    s3_r_limit = ar_r - 1.96 * se_r
    s4_rmse_limit = max(0.0, ar_rmse - 1.96 * se_rmse)
    s5_r_limit = min(1.0, ar_r + 1.96 * se_r)
    pr_rmse = float(np.sqrt(np.mean((p - o) ** 2)))
    pr_r = corr(p, o)

    criteria.append(criterion("tower_rmse_author_level", "S3", "RMSE vs independent tower ET (mm d-1)",
                              pr_rmse, s3_rmse_limit, pr_rmse <= s3_rmse_limit,
                              "Reference kinds A+B; 95% fixed-seed site-bootstrap uncertainty", True, n, 30))
    criteria.append(criterion("tower_spatial_correlation_author_level", "S3", "Pearson r vs independent tower ET",
                              pr_r, s3_r_limit, math.isfinite(pr_r) and pr_r >= s3_r_limit,
                              "Article Sect. 2.2/Fig. 6 uses R; reference kinds A+B with 95% site-bootstrap uncertainty", True, n, 30))

    # Relative distance to the author product, stabilized at 0.5 mm/d. Reported only:
    # rebuilds of the method with different open choices differ from A by 1.1-2.9
    # (and are uncorrelated with A), more than naive NDVI/radiation proxies do.
    method_nrmse = float(np.sqrt(np.mean(((p - a) / np.maximum(a, 0.5)) ** 2)))
    criteria.append(criterion("author_relative_difference", "S3",
                              "stabilized relative RMSE vs author product",
                              method_nrmse, None, True,
                              "Reference kind A; diagnostic only: measured spread between method readings exceeds any separating tolerance", False, n, 30))
    criteria.append(criterion("author_absolute_difference", "S3", "RMSE vs author product (mm d-1)",
                              np.sqrt(np.mean((p - a) ** 2)), None, True,
                              "Reference kind A; diagnostic only because open choices need not reproduce A", False, n, 30))
    s3_ok = all(c["passed"] for c in criteria if c["level"] == "S3" and c["judged"])
    if not s3_ok:
        return {"score": 0.4, "level": "S2", "criteria": criteria,
                "reason_codes": [c["id"].upper() + "_FAILED" for c in criteria if c["level"] == "S3" and c["judged"] and not c["passed"]]}

    s4_pass = pr_rmse <= s4_rmse_limit
    criteria.append(criterion("tower_rmse_significantly_better", "S4", "RMSE vs tower ET (mm d-1)",
                              pr_rmse, s4_rmse_limit, s4_pass,
                              "Scale S4; reference A+B, 1.96 bootstrap-SE improvement", True, n, 30))
    if not s4_pass:
        return {"score": 0.6, "level": "S3", "criteria": criteria,
                "reason_codes": ["RMSE_NOT_SIGNIFICANTLY_BETTER_THAN_AUTHOR"]}

    r_better = math.isfinite(pr_r) and pr_r >= s5_r_limit
    criteria.append(criterion("tower_correlation_significantly_better", "S5", "Pearson r vs tower ET",
                              pr_r, s5_r_limit, r_better,
                              "Scale S5 and article Sect. 2.2; A+B, 1.96 bootstrap-SE improvement", True, n, 30))
    eligible = []
    wins = 0
    for g in sorted(set(groups)):
        q = np.asarray(groups) == g
        if int(np.sum(q)) >= 3:
            eligible.append(g)
            if np.sqrt(np.mean((p[q] - o[q]) ** 2)) < np.sqrt(np.mean((a[q] - o[q]) ** 2)):
                wins += 1
    need = len(eligible) // 2 + 1
    criteria.append(criterion("majority_landcover_blocks_better", "S5", "IGBP blocks with lower RMSE than author",
                              wins, need, wins >= need,
                              "Scale S5 'most blocks'; groups with >=3 independent sites", True,
                              int(sum(np.sum(np.asarray(groups) == g) for g in eligible)), 30))
    s5_ok = r_better and wins >= need
    if not s5_ok:
        return {"score": 0.8, "level": "S4", "criteria": criteria,
                "reason_codes": [c["id"].upper() + "_FAILED" for c in criteria if c["level"] == "S5" and not c["passed"]]}
    return {"score": 1.0, "level": "S5", "criteria": criteria, "reason_codes": []}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--reference-dir", required=True)
    args = ap.parse_args()
    try:
        result = evaluate(args.output_dir, args.reference_dir)
    except BaseException:
        # A hostile/malformed delivery must still receive a valid score.
        result = {"score": 0.0, "level": "S0", "criteria": [],
                  "reason_codes": ["UNEXPECTED_PRODUCT_READ_ERROR"]}
    sys.stdout.write(json.dumps(result, allow_nan=False, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
