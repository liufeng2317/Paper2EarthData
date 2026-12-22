#!/usr/bin/env python3
"""Offline evaluator for the requested G3P reconstruction.

Only paths supplied on the command line are read.  All failures in delivered
products are converted to an S0 result rather than escaping as exceptions.
"""
import argparse
import json
import os
import re
import sys
import warnings

import numpy as np
import pandas as pd
from netCDF4 import Dataset, num2date


NC_NAME = "reconstructed_gwsa_g3p_200204_202309_monthly_05_degree.nc"
CSV_NAMES = ("validation_against_official_g3p.csv",
             "in_situ_validation_summary.csv")
LEVEL_SCORE = {"S0": 0.0, "S1": 0.2, "S2": 0.4, "S3": 0.6,
               "S4": 0.8, "S5": 1.0}
# A-C differences measured with the supplied components when the evaluator
# was written (13,279,050 cell-months).  Used only when the component files
# cannot be read and the comparison falls back to A.
RECORDED_AC = {"rmse": 3.444271, "mae": 0.449503, "r": 0.9988292}


def criterion(cid, level, metric, value, threshold, passed, source,
              pairs=None, required=None, judged=True):
    return {"id": cid, "level": level, "metric": metric,
            "value": value, "threshold": threshold, "passed": bool(passed),
            "pairs": pairs, "required": required, "source": source,
            "judged": bool(judged)}


def result(level, criteria, reasons):
    return {"score": LEVEL_SCORE[level], "level": level,
            "criteria": criteria, "reason_codes": sorted(set(reasons))}


def safe_float(x):
    x = float(x)
    return x if np.isfinite(x) else None


def locate_references(root):
    official = os.path.join(root,
        "gwsa_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc")
    base = os.path.join(root, "task_input", "G3P", "G3P_v1.12")
    components = {
        "tws": (os.path.join(base, "TWS", "tws_g3p_200204_202309_monthly_05_degree_costg_gravis.nc"), "tws"),
        "sws": (os.path.join(base, "SWS", "sws_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc"), "sws"),
        "swe": (os.path.join(base, "SWE", "swe_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc"), "swe"),
        "rzsm": (os.path.join(base, "RZSM", "rzsm_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc"), "rzsm"),
        "glacier": (os.path.join(base, "Glacier", "glacier_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc"), "glacier"),
    }
    if not os.path.isfile(official):
        raise FileNotFoundError("official reference product is absent")
    return official, components


def open_components(specs, months):
    """Open the five component files, or return None if any is unusable."""
    comps = {}
    try:
        for key, (path, vn) in specs.items():
            comps[key] = Cube(path, vn)
            if not all(m in comps[key].time_index for m in months):
                raise ValueError("component lacks an official month")
        return comps
    except Exception:
        for c in comps.values():
            try:
                c.close()
            except Exception:
                pass
        return None


def coord_name(ds, kind):
    aliases = {"time": ("time",), "lat": ("lat", "latitude"),
               "lon": ("lon", "longitude")}[kind]
    for name, var in ds.variables.items():
        std = str(getattr(var, "standard_name", "")).lower()
        if name.lower() in aliases or std in aliases:
            if var.ndim == 1:
                return name
    raise ValueError("missing one-dimensional %s coordinate" % kind)


def data_name(ds):
    for n, v in ds.variables.items():
        if n.lower() == "gwsa" and v.ndim == 3:
            return n
    candidates, others = [], []
    for n, v in ds.variables.items():
        desc = (n + " " + str(getattr(v, "standard_name", "")) + " " +
                str(getattr(v, "long_name", ""))).lower().replace("_", " ")
        if v.ndim != 3 or any(k in desc for k in ("uncert", "error", "sigma", "std")):
            continue
        others.append(n)
        if "groundwater" in desc and "anomal" in desc:
            candidates.append(n)
    if len(candidates) == 1:
        return candidates[0]
    # The request fixes no variable name: a single 3-D data variable is unambiguous.
    if not candidates and len(others) == 1:
        return others[0]
    raise ValueError("missing unambiguous 3-D groundwater-storage-anomaly variable")


def unit_factor(units):
    """Factor converting the declared GWSA unit to mm water equivalent, or None."""
    u = " ".join(str(units).strip().lower().replace("_", " ").split())
    if re.match(r"^kg ?(m-2|m\^-2|m\*\*-2|/ ?m2|/ ?m\^2)$", u):
        return 1.0
    m = re.match(r"^(millimet(?:er|re)s?|mm|centimet(?:er|re)s?|cm|met(?:er|re)s?|m)(?![a-z])(.*)$", u)
    if not m or any(k in m.group(2) for k in ("/", "-1", "per ")):
        return None
    word = m.group(1)
    if word.startswith(("mm", "millimet")):
        return 1.0
    if word.startswith(("cm", "centimet")):
        return 10.0
    return 1000.0


def ym_values(ds, tname):
    v = ds.variables[tname]
    units = getattr(v, "units", None)
    if not units:
        raise ValueError("time coordinate has no units")
    dates = num2date(v[:], units, calendar=getattr(v, "calendar", "standard"),
                    only_use_cftime_datetimes=True)
    return [(int(d.year), int(d.month)) for d in dates]


class Cube:
    def __init__(self, path, requested_var=None):
        self.ds = Dataset(path, "r")
        self.tn, self.yn, self.xn = (coord_name(self.ds, x) for x in ("time", "lat", "lon"))
        self.vn = requested_var if requested_var else data_name(self.ds)
        if self.vn not in self.ds.variables:
            raise ValueError("missing variable %s" % self.vn)
        self.v = self.ds.variables[self.vn]
        dims = self.v.dimensions
        for d in (self.tn, self.yn, self.xn):
            if d not in dims:
                raise ValueError("data variable does not use time/latitude/longitude dimensions")
        if self.v.ndim != 3:
            raise ValueError("GWSA variable is not three-dimensional")
        self.axis = {d: dims.index(d) for d in (self.tn, self.yn, self.xn)}
        self.lat = np.asarray(self.ds.variables[self.yn][:], float)
        self.lon = np.asarray(self.ds.variables[self.xn][:], float)
        self.ym = ym_values(self.ds, self.tn)
        self.time_index = {x: i for i, x in enumerate(self.ym)}
        # Read whole time chunks at once: a compressed chunk spanning many
        # months would otherwise be decompressed again for every month.
        try:
            ch = self.v.chunking()
            self.block = 1 if ch == "contiguous" else max(1, int(ch[self.axis[self.tn]]))
        except Exception:
            self.block = 1
        self.cache = (None, None)

    def slice(self, ti):
        key = [slice(None)] * 3
        if self.block > 1:
            start = (ti // self.block) * self.block
            if self.cache[0] != start:
                key[self.axis[self.tn]] = slice(start, start + self.block)
                self.cache = (None, None)
                blk = np.ma.filled(self.v[tuple(key)].astype(np.float32), np.nan)
                self.cache = (start, np.moveaxis(blk, self.axis[self.tn], 0))
            a = self.cache[1][ti - start].astype(float)
        else:
            key[self.axis[self.tn]] = ti
            a = np.ma.filled(self.v[tuple(key)], np.nan).astype(float, copy=False)
        remaining = [d for d in self.v.dimensions if d != self.tn]
        if remaining != [self.yn, self.xn]:
            a = a.T
        return a

    def close(self):
        self.ds.close()


def same_grid_and_reindex(prod, ref):
    if len(prod.lat) != len(ref.lat) or len(prod.lon) != len(ref.lon):
        raise ValueError("grid shape is not 360 by 720")
    yi = np.argsort(prod.lat)
    xi = np.argsort(((prod.lon + 180.0) % 360.0) - 180.0)
    ry = np.argsort(ref.lat)
    rx = np.argsort(((ref.lon + 180.0) % 360.0) - 180.0)
    if (not np.allclose(prod.lat[yi], ref.lat[ry], atol=1e-5, rtol=0) or
        not np.allclose(((prod.lon[xi]+180)%360)-180,
                        ((ref.lon[rx]+180)%360)-180, atol=1e-5, rtol=0)):
        raise ValueError("latitude/longitude values do not match the global 0.5 degree grid")
    # Return product indices ordered exactly like reference's native order.
    lat_lookup = {round(float(v), 5): i for i, v in enumerate(prod.lat)}
    lon_lookup = {round(float((v+180)%360-180), 5): i for i, v in enumerate(prod.lon)}
    yp = np.array([lat_lookup[round(float(v), 5)] for v in ref.lat])
    xp = np.array([lon_lookup[round(float((v+180)%360-180), 5)] for v in ref.lon])
    return yp, xp


def read_csv_check(path):
    # Schema is deliberately open in the request; a bounded read is sufficient
    # to establish that each delivered table is parseable.
    frame = pd.read_csv(path, nrows=100)
    if len(frame.columns) == 0:
        raise ValueError("CSV has no columns")
    return len(frame)


def centred_stats(p, c, base_rows):
    """RMSE, MAE and correlation of p against c after removing from each the
    cell mean over the 2002-04..2020-12 months where both are finite.

    p and c are (month, cell) arrays.  Removing the cell means makes the
    comparison independent of the anomaly reference (Eq. 6), which is judged
    separately by `anomaly_baseline`.
    """
    ok = np.isfinite(p) & np.isfinite(c)
    okb = ok & base_rows[:, None]
    nb = okb.sum(0)
    na = ok.sum(0)
    use_b = nb > 0
    cnt = np.where(use_b, nb, na).astype(float)
    sel = np.where(use_b[None, :], okb, ok)
    pz = np.where(ok, p, 0.0)
    cz = np.where(ok, c, 0.0)
    with np.errstate(invalid="ignore", divide="ignore"):
        mp = np.where(sel, pz, 0.0).sum(0) / cnt
        mc = np.where(sel, cz, 0.0).sum(0) / cnt
    keep = cnt > 0
    if not keep.any():
        return np.inf, np.inf, -1.0, 0, keep
    pa = (p[:, keep] - mp[keep])[ok[:, keep]]
    ca = (c[:, keep] - mc[keep])[ok[:, keep]]
    d = pa - ca
    rmse = float(np.sqrt(np.mean(d * d)))
    mae = float(np.mean(np.abs(d)))
    pa = pa - pa.mean()
    ca = ca - ca.mean()
    den = float(np.sqrt((pa @ pa) * (ca @ ca)))
    r = float(pa @ ca) / den if den > 0 else -1.0
    return rmse, mae, r, int(d.size), keep & (ok.any(0))


def evaluate(output_dir, reference_dir):
    criteria, reasons = [], []
    paths = [os.path.join(output_dir, NC_NAME)] + [os.path.join(output_dir, x) for x in CSV_NAMES]
    missing = [os.path.basename(p) for p in paths if not os.path.isfile(p)]
    criteria.append(criterion("files_present", "S0", "requested_files_present",
                              len(paths)-len(missing), len(paths), not missing,
                              "Request: Expected Outputs"))
    if missing:
        return result("S0", criteria, ["MISSING_REQUESTED_FILE"])

    prod = ref = None
    comps = None
    try:
        official_path, component_specs = locate_references(reference_dir)
        prod, ref = Cube(paths[0]), Cube(official_path, "gwsa")
        yp, xp = same_grid_and_reindex(prod, ref)
        # The official months must all be present; a regular monthly axis that
        # also carries the GRACE gap months (or later months) is accepted, and
        # only the official months are compared.
        if len(set(prod.ym)) != len(prod.ym) or not all(m in prod.time_index for m in ref.ym):
            raise ValueError("monthly time support lacks official observation months")
        prod_ti = [prod.time_index[m] for m in ref.ym]
        factor = unit_factor(getattr(prod.v, "units", ""))
        if factor is None:
            raise ValueError("GWSA units are not a water-equivalent depth or kg m-2")
        csv_rows = [read_csv_check(p) for p in paths[1:]]
        criteria.append(criterion("product_readable", "S0", "readable_core_files", 3, 3, True,
                                  "Request: Expected Outputs"))
        criteria.append(criterion("netcdf_schema", "S1", "grid_time_variable_units_valid", 1, 1, True,
                                  "Request: Construction Workflow and Expected Outputs; article Table 1"))
        criteria.append(criterion("csv_nonempty", "S1", "official_comparison_csv_records", csv_rows[0], 1,
                                  csv_rows[0] > 0,
                                  "Request: Validation Requirements (in-situ table may be empty: no usable wells is allowed)"))
    except Exception:
        if prod:
            prod.close()
        if ref:
            ref.close()
        criteria.append(criterion("product_readable", "S0", "readable_core_files", 0, 3, False,
                                  "Request: Expected Outputs"))
        return result("S0", criteria, ["UNREADABLE_OR_MALFORMED_PRODUCT"])

    try:
        comps = open_components(component_specs, ref.ym)
        nt = len(ref.ym)
        # Cells finite in A in any month: the output support.
        union = np.zeros((len(ref.lat), len(ref.lon)), dtype=bool)
        for ti in range(nt):
            union |= np.isfinite(ref.slice(ti))
        ncell = int(union.sum())
        P = np.full((nt, ncell), np.nan, dtype=np.float32)
        C = np.full((nt, ncell), np.nan, dtype=np.float32)
        A = np.full((nt, ncell), np.nan, dtype=np.float32)

        n_ref = n_prod = n_outside = 0
        bad_range = 0
        for ti, ym in enumerate(ref.ym):
            p = prod.slice(prod_ti[ti])[np.ix_(yp, xp)] * factor
            a = ref.slice(ti)
            if comps is not None:
                maps = {k: c.slice(c.time_index[ym]) for k, c in comps.items()}
                cval = maps["tws"] - maps["sws"] - maps["swe"] - maps["rzsm"] - maps["glacier"]
            else:
                cval = a
            support = np.isfinite(a)
            fp = np.isfinite(p)
            n_ref += int(support.sum())
            n_prod += int((support & fp).sum())
            n_outside += int((~support & fp).sum())
            bad_range += int((fp & (np.abs(p) > 2000.0)).sum())
            P[ti] = np.where(support, p, np.nan)[union]
            C[ti] = cval[union]
            A[ti] = a[union]

        base_rows = np.array([m <= (2020, 12) for m in ref.ym])
        yy, xx = np.where(union)
        # 30-degree blocks are much larger than the 250 km filter scale.
        latblock = ((ref.lat[yy] + 90)//30).astype(int)
        lonblock = ((((ref.lon[xx]+180)%360)-180 + 180)//30).astype(int)

        def blocks(cellmask):
            return len(set(zip(latblock[cellmask].tolist(), lonblock[cellmask].tolist())))

        coverage = n_prod / n_ref if n_ref else 0.0
        outside_fraction = n_outside / max(n_ref, 1)
        criteria.append(criterion("required_support", "S1", "fraction_of_required_land_cell_months_finite",
                                  safe_float(coverage), 0.999, coverage >= 0.999,
                                  "Article Sections 2.3.1 and 2.3.4 (output mask and all land cells)"))
        criteria.append(criterion("mask_consistency", "S2", "finite_values_outside_output_support_fraction",
                                  safe_float(outside_fraction), 0.005, outside_fraction <= 0.005,
                                  "Article Sections 2.3.1 and 2.3.4"))
        criteria.append(criterion("physical_range", "S2", "values_with_abs_gwsa_over_2000_mm",
                                  bad_range, 0, bad_range == 0,
                                  "Physical plausibility judgement; generous global water-equivalent bound"))
        Pb = P[base_rows].astype(float)
        nb = np.isfinite(Pb).sum(0)
        with np.errstate(invalid="ignore", divide="ignore"):
            means = np.where(nb > 0, np.nansum(Pb, 0) / np.maximum(nb, 1), np.nan)
        del Pb
        has_mean = np.isfinite(means)
        baseline_bias = float(np.median(np.abs(means[has_mean]))) if has_mean.any() else np.inf
        base_pairs = blocks(has_mean)
        criteria.append(criterion("anomaly_baseline", "S2", "median_cell_abs_2002_04_to_2020_12_mean_mm",
                                  safe_float(baseline_bias), 4.0, baseline_bias <= 4.0 and base_pairs >= 30,
                                  "Article Section 2.3.2 Eq. 6 (period 04/2002-12/2020); 4 mm admits "
                                  "component-wise re-anomalisation (measured 2.75 mm) and rejects a "
                                  "full-period mean (measured 4.96 mm)",
                                  pairs=base_pairs, required=30))

        rmse, mae, r, n, cells = centred_stats(P, C, base_rows)
        if comps is not None:
            base_rmse, base_mae, base_r, _, _ = centred_stats(A, C, base_rows)
            target = "direct component residual C"
        else:
            base_rmse, base_mae, base_r = RECORDED_AC["rmse"], RECORDED_AC["mae"], RECORDED_AC["r"]
            target = "official product A (component files unreadable; recorded A-C differences)"
        # The A-C discrepancy measures legitimate processing/rounding choices.
        rmse_limit = 1.25*base_rmse + 0.25
        mae_limit = 1.25*base_mae + 0.10
        corr_limit = max(0.95, base_r - 0.002)
        pairs = blocks(cells) if n else 0
        criteria.append(criterion("method_rmse", "S3", "centred_rmse_to_component_residual_mm",
                                  safe_float(rmse), safe_float(rmse_limit), rmse <= rmse_limit,
                                  "Article Eq. 1 and Sections 2.3.3-2.3.4; threshold = 1.25*(A-C RMSE)+0.25 mm; "
                                  "cell means over 2002-04..2020-12 removed; target: " + target,
                                  pairs=pairs, required=30))
        criteria.append(criterion("method_mae", "S3", "centred_mae_to_component_residual_mm",
                                  safe_float(mae), safe_float(mae_limit), mae <= mae_limit,
                                  "Article Eq. 1; threshold = 1.25*(A-C MAE)+0.10 mm; cell means removed",
                                  pairs=pairs, required=30))
        criteria.append(criterion("spatiotemporal_pattern", "S3", "centred_correlation_to_component_residual",
                                  safe_float(r), safe_float(corr_limit), r >= corr_limit,
                                  "Article Sections 3.1-3.3; threshold = max(0.95, A-C correlation-0.002)",
                                  pairs=pairs, required=30))
        criteria.append(criterion("independent_improvement", "S4", "independent_reference_available",
                                  0, 1, False, "scale.json: independent_support count is zero",
                                  pairs=0, required=30, judged=False))
        criteria.append(criterion("broad_independent_improvement", "S5", "independent_blocks_available",
                                  0, 30, False, "scale.json: no independent reference read by evaluator",
                                  pairs=0, required=30, judged=False))

        s1 = all(c["passed"] for c in criteria if c["level"] == "S1" and c["judged"])
        s2 = s1 and all(c["passed"] for c in criteria if c["level"] == "S2" and c["judged"])
        s3 = s2 and pairs >= 30 and all(c["passed"] for c in criteria if c["level"] == "S3" and c["judged"])
        if not s1:
            reasons.append("INCOMPLETE_REQUESTED_SUPPORT")
            level = "S0"
        elif not s2:
            reasons.append("INTERNAL_OR_PHYSICAL_CHECK_FAILED")
            level = "S1"
        elif not s3:
            reasons.append("METHOD_AGREEMENT_BELOW_AUTHOR_LEVEL")
            level = "S2"
        else:
            reasons.append("NO_INDEPENDENT_REFERENCE_FOR_IMPROVEMENT")
            level = "S3"
        return result(level, criteria, reasons)
    except Exception:
        criteria.append(criterion("comparison_completed", "S0", "comparison_pipeline_completed",
                                  0, 1, False, "Evaluator defensive-read requirement"))
        return result("S0", criteria, ["UNREADABLE_OR_MALFORMED_PRODUCT"])
    finally:
        for x in [prod, ref] + list((comps or {}).values()):
            try:
                if x: x.close()
            except Exception:
                pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--reference-dir", required=True)
    args = ap.parse_args()
    warnings.filterwarnings("ignore")
    try:
        ans = evaluate(os.path.abspath(args.output_dir), os.path.abspath(args.reference_dir))
    except Exception:
        ans = result("S0", [], ["EVALUATION_INPUT_ERROR"])
    print(json.dumps(ans, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
