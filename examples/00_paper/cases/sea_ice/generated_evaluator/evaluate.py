#!/usr/bin/env python3
"""Evaluator for the bounded 2020 Arctic sea-ice-age transition product."""

import argparse
import io
import json
import os
import shutil
import sys
import tarfile
import tempfile
import warnings
from datetime import datetime

import numpy as np
from netCDF4 import Dataset, num2date
from scipy.interpolate import RegularGridInterpolator
from scipy.ndimage import distance_transform_edt, gaussian_filter

warnings.filterwarnings("ignore")

PRODUCT = "sea_ice_age_2020-10-01.nc"
ARCHIVE = os.path.join("task_input", "public_a_open.tar.gz")
SHAPE = (1, 432, 432)
CORE = ("sea_ice_age", "conc_1yi", "conc_2yi", "status_flag")


class LenientTemporaryDirectory(tempfile.TemporaryDirectory):
    """TemporaryDirectory resilient to delayed directory entries on network filesystems."""
    def cleanup(self):
        if self._finalizer.detach():
            shutil.rmtree(self.name, ignore_errors=True)


def scalar(x):
    """Convert a numeric result into a finite JSON scalar."""
    try:
        x = float(x)
        return x if np.isfinite(x) else None
    except Exception:
        return None


def criterion(cid, level, metric, value, threshold, passed, source,
              pairs=None, required=None, judged=True):
    return {"id": cid, "level": level, "metric": metric,
            "value": scalar(value), "threshold": scalar(threshold),
            "passed": bool(passed), "pairs": pairs, "required": required,
            "source": source, "judged": bool(judged)}


def fail_output(code, detail_criteria=None):
    cs = detail_criteria or [criterion(
        "readable_core", "S0", "readable requested NetCDF with comparable core arrays",
        0, 1, False, "Request: Core scientific outputs", judged=True)]
    return {"score": 0, "level": "S0", "criteria": cs,
            "reason_codes": [code]}


def nc_array(v):
    a = v[:]
    if np.ma.isMaskedArray(a):
        return np.asarray(a.filled(np.nan))
    return np.asarray(a)


def extract_inputs(reference_dir, tmp):
    ap = os.path.join(reference_dir, ARCHIVE)
    wanted = []
    with tarfile.open(ap, "r:gz") as tf:
        for m in tf.getmembers():
            n = m.name.lstrip("./")
            if (n == "mesh/arctic_ease2_25km_grid.npz" or
                    n.startswith("sic/") or n.startswith("sid/")):
                if not m.isfile() or ".." in n.split("/"):
                    continue
                m.name = n
                wanted.append(m)
        tf.extractall(tmp, members=wanted)
    return os.path.join(tmp, "mesh", "arctic_ease2_25km_grid.npz")


def final_input(tmp):
    p = os.path.join(tmp, "sic", "ice_conc_nh_ease2-250_cdr-v3p0_202010011200.nc")
    with Dataset(p) as d:
        sic = nc_array(d.variables["ice_conc"])[0].astype(float) / 100.0
        flag = nc_array(d.variables["status_flag"])[0]
    land = np.isfinite(flag) & ((flag.astype(np.int64) & 1) != 0)
    valid = np.isfinite(sic)
    expected_status = np.full(sic.shape, 3, dtype=np.int8)
    expected_status[land] = 2
    expected_status[valid] = 1
    return sic, expected_status, land


def read_sic(tmp, date):
    p = os.path.join(tmp, "sic", "ice_conc_nh_ease2-250_cdr-v3p0_%s1200.nc" % date)
    with Dataset(p) as d:
        return nc_array(d.variables["ice_conc"])[0].astype(float) / 100.0


def nearest_fill(a):
    bad = ~np.isfinite(a)
    if not bad.any():
        return a
    if bad.all():
        return np.zeros_like(a)
    ind = distance_transform_edt(bad, return_distances=False, return_indices=True)
    return a[tuple(ind)]


def drift_interpolators(tmp, date):
    p = os.path.join(tmp, "sid", "ice_drift_nh_ease2-750_cdr-v1p0_24h-%s1200.nc" % date)
    with Dataset(p) as d:
        xc = nc_array(d.variables["xc"]).astype(float) * 1000.0
        yc = nc_array(d.variables["yc"]).astype(float) * 1000.0
        vals = []
        for name in ("dX", "dY"):
            a = nc_array(d.variables[name])[0].astype(float) * 1000.0
            a = gaussian_filter(nearest_fill(a), sigma=1.0)
            if yc[0] > yc[-1]:
                a = a[::-1]
            vals.append(a)
    yy = yc[::-1] if yc[0] > yc[-1] else yc
    return tuple(RegularGridInterpolator((yy, xc), a, bounds_error=False,
                                          fill_value=0.0) for a in vals)


def bounded_rebuild(tmp, x, y):
    """A defensible back-trajectory reading of article Sects. 2.6, 3.3, 3.5."""
    dates = ["20200915", "20200916", "20200917", "20200918", "20200919",
             "20200920", "20200921", "20200922", "20200923", "20200924",
             "20200925", "20200926", "20200927", "20200928", "20200929",
             "20200930", "20201001"]
    sics = [read_sic(tmp, q) for q in dates]
    X, Y = np.meshgrid(x, y)
    px, py = X.copy(), Y.copy()
    survivor = np.full(X.shape, np.inf)
    yasc = y[::-1]
    for j in range(16, 0, -1):
        si = RegularGridInterpolator((yasc, x), sics[j][::-1], method="linear",
                                     bounds_error=False, fill_value=np.nan)
        pts = np.column_stack((py.ravel(), px.ravel()))
        survivor = np.minimum(survivor, si(pts).reshape(X.shape))
        fx, fy = drift_interpolators(tmp, dates[j])
        px -= fx(pts).reshape(X.shape)
        py -= fy(pts).reshape(X.shape)
    si = RegularGridInterpolator((yasc, x), sics[0][::-1], method="linear",
                                 bounds_error=False, fill_value=np.nan)
    pts = np.column_stack((py.ravel(), px.ravel()))
    survivor = np.minimum(survivor, si(pts).reshape(X.shape))
    return np.clip(survivor, 0.0, 1.0)


def published_survivor(reference_dir):
    p = os.path.join(reference_dir, "private_c.nc")
    with Dataset(p) as d:
        parts = [nc_array(d.variables["conc_%dyi" % i])[0].astype(float)
                 for i in range(2, 8)]
    a = np.stack(parts)
    out = np.nansum(a, axis=0)
    out[np.all(~np.isfinite(a), axis=0)] = np.nan
    return out


def metadata_text(d):
    bits = []
    for k, v in d.__dict__.items():
        bits.append(str(k) + " " + str(v))
    for n in CORE:
        if n in d.variables:
            bits.extend(str(v) for v in d.variables[n].__dict__.values())
    return " ".join(bits).lower()


def evaluate(output_dir, reference_dir):
    product = os.path.join(output_dir, PRODUCT)
    if not os.path.isfile(product):
        return fail_output("MISSING_NETCDF")
    try:
        if os.path.getsize(product) > 1_000_000_000:
            return fail_output("NETCDF_TOO_LARGE")
        d = Dataset(product, "r")
    except Exception:
        return fail_output("UNREADABLE_NETCDF")

    cs, reasons = [], []
    try:
        dims_ok = all(k in d.dimensions and len(d.dimensions[k]) == n
                      for k, n in (("time", 1), ("y", 432), ("x", 432)))
        vars_ok = all(n in d.variables for n in ("x", "y", "time") + CORE)
        shapes_ok = vars_ok and all(d.variables[n].dimensions == ("time", "y", "x")
                                    and d.variables[n].shape == SHAPE for n in CORE)
        if not (dims_ok and vars_ok and shapes_ok):
            d.close()
            return fail_output("INCOMPARABLE_STRUCTURE")
        x = nc_array(d.variables["x"]).astype(float)
        y = nc_array(d.variables["y"]).astype(float)
        age = nc_array(d.variables["sea_ice_age"])[0].astype(float)
        c1 = nc_array(d.variables["conc_1yi"])[0].astype(float)
        c2 = nc_array(d.variables["conc_2yi"])[0].astype(float)
        st = nc_array(d.variables["status_flag"])[0]
        fraction_units = ("1", "fraction", "unitless", "dimensionless")
        units_ok = (str(getattr(d.variables["x"], "units", "")).lower() in ("m", "meter", "metre", "meters", "metres") and
                    str(getattr(d.variables["y"], "units", "")).lower() in ("m", "meter", "metre", "meters", "metres") and
                    str(getattr(d.variables["sea_ice_age"], "units", "")).lower() in ("year", "years", "yr") and
                    str(getattr(d.variables["conc_1yi"], "units", "")).strip().lower() in fraction_units and
                    str(getattr(d.variables["conc_2yi"], "units", "")).strip().lower() in fraction_units)
        integer_flag = np.issubdtype(d.variables["status_flag"].dtype, np.integer)
        try:
            tv = d.variables["time"]
            dt = num2date(tv[:][0], tv.units, getattr(tv, "calendar", "standard"))
            time_ok = (dt.year, dt.month, dt.day) == (2020, 10, 1)
        except Exception:
            time_ok = False
        gm = d.variables.get("Lambert_Azimuthal_Equal_Area")
        projection_ok = bool(gm is not None and
            str(getattr(gm, "grid_mapping_name", "")).lower() == "lambert_azimuthal_equal_area" and
            abs(float(getattr(gm, "latitude_of_projection_origin", -999)) - 90) < 1e-8 and
            abs(float(getattr(gm, "longitude_of_projection_origin", -999))) < 1e-8 and
            all(getattr(d.variables[n], "grid_mapping", "") == "Lambert_Azimuthal_Equal_Area"
                for n in ("sea_ice_age", "conc_1yi", "conc_2yi")))
        text = metadata_text(d)
        metadata_ok = (("source" in text or "lineage" in text) and
                       ("method" in text or "advection" in text) and
                       "age" in text and ("definition" in text or "formed" in text or "surviv" in text) and
                       all(word in text for word in ("nominal", "land", "invalid")))
    except Exception:
        d.close()
        return fail_output("UNREADABLE_CORE_VALUES")
    finally:
        try:
            d.close()
        except Exception:
            pass

    try:
        with LenientTemporaryDirectory(prefix="sea_ice_eval_") as tmp:
            meshp = extract_inputs(reference_dir, tmp)
            mesh = np.load(meshp)
            xref, yref = mesh["x"].astype(float), mesh["y"].astype(float)
            sic, expected_st, sic_land = final_input(tmp)
            grid_error = max(float(np.max(np.abs(x - xref))),
                             float(np.max(np.abs(y - yref))))
            grid_ok = grid_error <= 0.01
            cs.append(criterion("structure", "S1", "required dimensions, variables, and array order", 1, 1,
                                True, "Request: Core scientific outputs"))
            cs.append(criterion("grid", "S1", "maximum x/y coordinate error (m)", grid_error, 0.01,
                                grid_ok, "Request: preserve supplied mesh; numerical precision"))
            cs.append(criterion("cf_time_projection", "S1", "valid date and required CF LAEA mapping", int(time_ok and projection_ok), 1,
                                time_ok and projection_ok, "Request: Core scientific outputs"))
            cs.append(criterion("units_metadata", "S1", "required units, integer flag, lineage/method/age definition", int(units_ok and integer_flag and metadata_ok), 1,
                                units_ok and integer_flag and metadata_ok, "Request: Core scientific outputs and Scientific construction"))

            # Rules every reading shares: land follows the final SIC land bit, nominal cells only where the
            # final SIC decodes, finite values exactly on nominal cells and NaN on land/invalid cells.
            # Which valid-SIC cells a builder leaves invalid (article Sect. 3.2 domain, Sect. 4.3 land
            # spill-over masking) is open; ice_coverage bounds it instead of requiring one mask.
            status_integral = bool(np.all(np.isfinite(st)) and np.all(st == np.round(st)))
            sti = st.astype(np.int64) if status_integral else np.zeros(st.shape, dtype=np.int64)
            sic_valid = np.isfinite(sic)
            finite_all = np.isfinite(age) & np.isfinite(c1) & np.isfinite(c2)
            nan_all = ~np.isfinite(age) & ~np.isfinite(c1) & ~np.isfinite(c2)
            cell_ok = (np.isin(sti, (1, 2, 3)) & ((sti == 2) == sic_land) & ~((sti == 1) & ~sic_valid) &
                       np.where(sti == 1, finite_all, nan_all))
            cs.append(criterion("coverage_status", "S1", "fraction of cells with consistent status and numeric missingness",
                                np.mean(cell_ok), 1.0, status_integral and bool(np.all(cell_ok)),
                                "Request: status flags; land/invalid missing; open water valid"))
            nominal = (sti == 1) & sic_valid
            ice = sic_valid & (sic > 0.15)
            ice_cov = float(np.mean(nominal[ice])) if ice.any() else 0.0
            cs.append(criterion("ice_coverage", "S1", "fraction of final-day ice cells (SIC > 0.15) that are nominal",
                                ice_cov, 0.70, ice_cov >= 0.70,
                                "Request: coverage; article Sects. 2.6/3.2/4.3 (15% extent, mesh domain, masking); "
                                "judgement below measured readings (authors 0.839, article domain 0.761)"))

            s1 = all(c["passed"] for c in cs if c["level"] == "S1" and c["judged"])
            if not s1:
                reasons.extend(["S1_" + c["id"].upper() for c in cs if c["level"] == "S1" and not c["passed"]])

            tol = 5e-4
            range_ok = (np.all((c1[nominal] >= -tol) & (c1[nominal] <= 1 + tol)) and
                        np.all((c2[nominal] >= -tol) & (c2[nominal] <= 1 + tol)) and
                        np.all(age[nominal] >= -tol))
            max_range_violation = max(float(np.max(np.maximum(-c1[nominal], c1[nominal]-1))),
                                      float(np.max(np.maximum(-c2[nominal], c2[nominal]-1))),
                                      float(np.max(-age[nominal]))) if nominal.any() else np.inf
            cs.append(criterion("physical_ranges", "S2", "maximum fraction/age bound violation", max(0, max_range_violation), tol,
                                range_ok, "Request: fractions in [0,1], age nonnegative; packing precision"))
            # Two fractions each packed at the authors' 0.001 step (reference file) can miss the 0.0001-step
            # SIC by up to 0.001; 0.0015 keeps a float32 margin above that.
            ctol = 1.5e-3
            closure = np.abs(c1[nominal] + c2[nominal] - sic[nominal])
            closure_max = float(np.max(closure)) if closure.size else np.inf
            cs.append(criterion("sic_closure", "S2", "maximum |conc_1yi+conc_2yi-final SIC|", closure_max, ctol,
                                closure_max <= ctol, "Request: Scientific construction; article Eq. (1); authors' 0.001 packing step"))
            ow = nominal & (sic == 0)
            ow_err = float(np.max(np.abs(np.concatenate((age[ow], c1[ow], c2[ow]))))) if ow.any() else 0.0
            cs.append(criterion("open_water", "S2", "maximum absolute value in valid open water", ow_err, tol,
                                ow_err <= tol, "Request: valid open-water cells have zero fractions and age"))
            # Age bounds shared by weighted-mean (actual or Eq. 11 integer), oldest-class and dominant-class
            # definitions: positive where survivors exist; where survivors dominate an ice cell, at least the
            # survivor share (survivors are at least one year old; 0.01 covers 0.001 packing at SIC >= 0.15);
            # at most 7 years (largest class age in Eq. 11).
            survivor = nominal & (c2 > tol)
            total = c1 + c2
            share = np.where(total > 0, c2 / np.where(total > 0, total, 1.0), 0.0)
            dominated = survivor & (c2 >= c1) & (total >= 0.15)
            age_rule = (np.where(survivor, age > 0, True) & np.where(dominated, age >= share - 0.01, True) &
                        (age <= 7.0 + tol))
            age_frac = float(np.mean(age_rule[nominal])) if nominal.any() else 0.0
            cs.append(criterion("age_semantics", "S2", "fraction of nominal cells with age consistent with class ages",
                                age_frac, 1.0, nominal.any() and bool(np.all(age_rule[nominal])),
                                "Request: survivors at least one year, new ice younger; article Eq. (11) class ages 1-7; definition is builder-stated"))
            s2 = s1 and all(c["passed"] for c in cs if c["level"] == "S2" and c["judged"])
            if s1 and not s2:
                reasons.extend(["S2_" + c["id"].upper() for c in cs if c["level"] == "S2" and not c["passed"]])

            # Independent comparison units are a fixed 75 km lattice (every third 25 km cell).
            rebuild = bounded_rebuild(tmp, xref, yref)
            pub = published_survivor(reference_dir)
            lattice = np.zeros((432, 432), dtype=bool)
            lattice[1::3, 1::3] = True
            common = lattice & nominal & (sic > 0.15) & np.isfinite(rebuild) & np.isfinite(pub) & np.isfinite(c2)
            pairs = int(common.sum())
            if pairs:
                mae = float(np.mean(np.abs(c2[common] - rebuild[common])))
                pv, av = c2[common], pub[common]
                corr = float(np.corrcoef(pv, av)[0, 1]) if np.std(pv) > 0 and np.std(av) > 0 else -1.0
                denom = float(np.sum(rebuild[common]))
                area_rel = abs(float(np.sum(pv)) - denom) / denom if denom > 0 else np.inf
            else:
                mae, corr, area_rel = np.inf, -1.0, np.inf
            enough = pairs >= 30
            cs.append(criterion("bounded_advection", "S3", "MAE of survivor fraction versus bounded rebuild", mae, 0.18,
                                enough and mae <= 0.18, "Article Sects. 2.6, 3.3, 3.5 and 3.7; measured A/rebuild difference", pairs, 30))
            cs.append(criterion("author_spatial_pattern", "S3", "correlation of survivor fraction with published classes 2-7", corr, 0.80,
                                enough and corr >= 0.80, "Article Eqs. (1)-(4); measured A/rebuild correlation with ambiguity margin", pairs, 30))
            cs.append(criterion("survivor_extent", "S3", "relative survivor-area difference versus bounded rebuild", area_rel, 0.25,
                                enough and area_rel <= 0.25, "Article Eqs. (5)-(9); measured published/rebuild area difference plus method margin", pairs, 30))
            # Persistence (survivors left where they were on 15 September, capped by final SIC) is the
            # construction without advection. On the comparison cells the drift changes by more than 0.1,
            # the product must remove a share of persistence's error against the bounded rebuild.
            static = np.minimum(np.nan_to_num(read_sic(tmp, "20200915")), np.nan_to_num(sic))
            moved = common & (np.abs(rebuild - static) > 0.1)
            mpairs = int(moved.sum())
            if mpairs:
                skill = 1.0 - (float(np.mean(np.abs(c2[moved] - rebuild[moved]))) /
                               float(np.mean(np.abs(static[moved] - rebuild[moved]))))
            else:
                skill = -np.inf
            cs.append(criterion("advection_skill", "S3", "1 - MAE(product)/MAE(persistence) versus bounded rebuild on drift-changed cells",
                                skill, 0.30, mpairs >= 30 and skill >= 0.30,
                                "Article Sects. 3.1, 3.3-3.5; measured: method readings 0.49-0.99, authors 0.43 (SE 0.06), no-advection 0-0.11, drift x3 0.23",
                                mpairs, 30))
            cs.append(criterion("age_reference", "S3", "age-value comparison", None, None, True,
                                "Request permits builder-stated age definition; A has seven historical classes", pairs, 30, judged=False))
            s3 = s2 and all(c["passed"] for c in cs if c["level"] == "S3" and c["judged"])
            if s2 and not s3:
                reasons.extend(["S3_" + c["id"].upper() for c in cs if c["level"] == "S3" and c["judged"] and not c["passed"]])
    except Exception as reference_error:
        # Reference failure must not crash on a product. Structural/product checks remain useful,
        # but author level cannot be established.
        reasons.append("REFERENCE_COMPARISON_UNAVAILABLE")
        s1 = all(c["passed"] for c in cs if c["level"] == "S1" and c["judged"]) if cs else False
        s2 = False
        s3 = False

    cs.append(criterion("independent_improvement", "S4", "improvement over authors against independent observations",
                        None, None, True, "Reference README and scale.json: no kind-B reference", 0, 0, judged=False))
    cs.append(criterion("independent_block_superiority", "S5", "superiority on every measure and most independent blocks",
                        None, None, True, "Reference README and scale.json: no kind-B reference", 0, 0, judged=False))

    if s3:
        level, score = "S3", 0.6
        reasons.append("CEILING_NO_INDEPENDENT_REFERENCE")
    elif s2:
        level, score = "S2", 0.4
    elif s1:
        level, score = "S1", 0.2
    else:
        level, score = "S0", 0
    if not reasons and level != "S3":
        reasons = ["LEVEL_REQUIREMENTS_NOT_MET"]
    return {"score": score, "level": level, "criteria": cs,
            "reason_codes": reasons}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output-dir", required=True)
    p.add_argument("--reference-dir", required=True)
    a = p.parse_args()
    try:
        ans = evaluate(a.output_dir, a.reference_dir)
    except Exception:
        ans = fail_output("EVALUATION_GUARD_FAILURE")
    print(json.dumps(ans, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
