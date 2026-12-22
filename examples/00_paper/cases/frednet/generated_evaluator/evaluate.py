#!/usr/bin/env python3
"""Evaluate a FReDNet velocity-product reproduction.

The program deliberately emits JSON even for malformed submissions.  Reference
data are discovered only below --reference-dir and submission data only below
--output-dir.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd


LEVEL_SCORE = {f"S{i}": i / 5 for i in range(6)}
COLS = [
    "station_id", "north_mm_per_year", "east_mm_per_year", "up_mm_per_year",
    "north_uncertainty_mm_per_year", "east_uncertainty_mm_per_year",
    "up_uncertainty_mm_per_year", "n_observations", "first_date", "last_date",
]
COMP = ("north", "east", "up")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SID_RE = re.compile(r"^[A-Z0-9]{4}$")


def criterion(cid, level, metric, value, threshold, passed, source,
              pairs=None, required=None, judged=True):
    def clean(x):
        if isinstance(x, (np.bool_, bool)):
            return bool(x)
        if isinstance(x, (np.integer, int)):
            return int(x)
        if isinstance(x, (np.floating, float)):
            return float(x) if math.isfinite(float(x)) else None
        return x
    return {
        "id": cid, "level": level, "metric": metric, "value": clean(value),
        "threshold": clean(threshold), "passed": bool(passed), "pairs": pairs,
        "required": required, "source": source, "judged": bool(judged),
    }


def load_pos(path: Path):
    """Return dates, NEU, sigmas; strict enough to notice corrupt references."""
    skip = None
    with path.open("r", encoding="ascii") as f:
        for i, line in enumerate(f):
            if line.startswith("*YYYYMMDD"):
                skip = i + 1
                break
    if skip is None:
        raise ValueError(f"no data header in {path.name}")
    z = np.loadtxt(path, skiprows=skip, usecols=(0, 15, 16, 17, 18, 19, 20))
    z = np.atleast_2d(z)
    dates = pd.to_datetime(z[:, 0].astype(np.int64).astype(str), format="%Y%m%d")
    return dates, z[:, 1:4], z[:, 4:7]


def rebuild(reference_dir: Path):
    """Independent, literal implementation of the public method contract."""
    root = reference_dir / "task_input" / "reproduction_igb14_2002_2022"
    manifest = pd.read_csv(root / "station_manifest.csv", dtype=str)
    offsets = pd.read_csv(root / "station_offsets.csv", dtype=str)
    omap = {}
    for sid, group in offsets.groupby("station_id"):
        omap[sid] = list(pd.to_datetime(group["offset_date"]))
    rows = []
    bounds = {}
    for sid, fn in manifest.itertuples(index=False, name=None):
        dates, y, sigma = load_pos(root / "positions" / fn)
        # A shared usable-day mask is required by the request.  Non-positive
        # sigmas cannot define 1/sigma^2 weights.
        usable = (np.isfinite(y).all(axis=1) & np.isfinite(sigma).all(axis=1)
                  & (sigma > 0).all(axis=1) & (sigma <= 0.020).all(axis=1))
        n_input = len(dates)
        n_after = int(usable.sum())
        # Days whose formal sigma equals the 20 mm limit exactly: "greater
        # than" and "at least" readings of the filter differ only on these.
        ties = int(np.any(np.abs(sigma - 0.020) < 1e-12, axis=1).sum())
        origin = dates[0]
        t = np.asarray((dates - origin).total_seconds() / 86400.0 / 365.25)
        xcols = [np.ones(len(t)), t, np.sin(2*np.pi*t), np.cos(2*np.pi*t),
                 np.sin(4*np.pi*t), np.cos(4*np.pi*t)]
        for od in omap.get(sid, []):
            xcols.append(np.asarray(dates >= od, dtype=float))
        X = np.column_stack(xcols)
        iterations = 0
        converged = False
        while True:
            betas, residual, wrms = [], np.zeros_like(y), []
            for j in range(3):
                w = 1.0 / sigma[usable, j]**2
                xx, yy = X[usable], y[usable, j]
                sw = np.sqrt(w)
                b = np.linalg.lstsq(xx * sw[:, None], yy * sw, rcond=None)[0]
                betas.append(b)
                residual[:, j] = y[:, j] - X @ b
                wrms.append(float(np.sqrt(np.sum(w * residual[usable, j]**2) /
                                           np.sum(w))))
            reject = usable & np.any(np.abs(residual) > 3.0*np.asarray(wrms), axis=1)
            if not reject.any():
                converged = True
                break
            if iterations >= 20:
                break
            usable[reject] = False
            iterations += 1
        unc = []
        for j in range(3):
            w = 1.0 / sigma[usable, j]**2
            xx, rr = X[usable], residual[usable, j]
            normal_inv = np.linalg.inv(xx.T @ (w[:, None] * xx))
            dof = int(usable.sum()) - X.shape[1]
            scale = np.sum(w * rr**2) / dof
            unc.append(float(np.sqrt(normal_inv[1, 1] * scale) * 1000.0))
        kept_dates = dates[usable]
        row = {"station_id": sid, "n_input": n_input,
               "n_after_sigma_filter": n_after, "n_observations": int(usable.sum()),
               "n_rejected_sigma": n_input - n_after, "sigma_ties": ties,
               "n_rejected_wrms": n_after - int(usable.sum()),
               "clip_iterations": iterations, "converged": converged,
               "first_date": str(kept_dates.min().date()),
               "last_date": str(kept_dates.max().date())}
        for j, c in enumerate(COMP):
            row[f"{c}_mm_per_year"] = float(betas[j][1] * 1000.0)
            row[f"{c}_uncertainty_mm_per_year"] = unc[j]
            row[f"wrms_{c}_mm"] = wrms[j] * 1000.0
        rows.append(row)
        bounds[sid] = (str(dates.min().date()), str(dates.max().date()), n_input)
    return manifest["station_id"].tolist(), pd.DataFrame(rows), bounds


def static_method_ok(method):
    expected = {
        "algorithm": "offset-aware annual/semiannual 1/sigma^2 WLS with synchronized iterative 3-WRMS day rejection",
        "components": ["north", "east", "up"],
        "formal_sigma_filter_m": 0.02,
        "maximum_clip_iterations": 20,
        "uncertainty_method": "residual-scaled inverse WLS normal-matrix trend standard error",
        "units": {"input_displacement": "m", "input_sigma": "m",
                  "uncertainty": "mm/year", "velocity": "mm/year"},
        "wrms_rejection_multiple": 3.0,
    }
    if not isinstance(method, dict):
        return False
    # The contract does not say whether the static values sit at top level or
    # in a block of their own (e.g. a copy of required_static_values).
    blocks = [method] + [v for v in method.values() if isinstance(v, dict)]
    return any(all(blk.get(k) == v for k, v in expected.items()) for blk in blocks)


def find_diagnostics(method, stations):
    # The contract fixes the per-station fields and that the keys are the
    # station identifiers, but not the name of the block that holds them.
    # Take the station-keyed mapping (top level or one level down) that best
    # covers the manifest; a list of records with station_id is accepted too.
    if not isinstance(method, dict):
        return None
    wanted = set(stations)
    candidates = []
    for value in list(method.values()) + [w for v in method.values() if isinstance(v, dict)
                                          for w in v.values()]:
        if isinstance(value, list) and value and all(isinstance(r, dict) and "station_id" in r
                                                     for r in value):
            ids = [str(r["station_id"]) for r in value]
            if len(set(ids)) == len(ids):
                value = {str(r["station_id"]): r for r in value}
        if isinstance(value, dict) and value and all(isinstance(r, dict) for r in value.values()):
            overlap = len(wanted & set(map(str, value.keys())))
            fields = sum("n_observations" in r for r in value.values())
            if overlap:
                candidates.append((overlap, fields, value))
    if not candidates:
        return None
    return max(candidates, key=lambda c: c[:2])[2]


def half_resolution(cells):
    """Half the last printed digit of each cell (mm/year)."""
    def parse(x):
        mant, _, exp = str(x).strip().lower().partition("e")
        dec = len(mant.split(".", 1)[1]) if "." in mant else 0
        try:
            return dec, int(exp) if exp else 0, bool(exp)
        except ValueError:
            return dec, 0, bool(exp)
    parsed = [parse(x) for x in cells]
    # Plain decimals lose trailing zeros when written, so the finest
    # resolution of the column applies to all of its plain cells.
    fixed = max([d for d, _, sci in parsed if not sci] or [0])
    return np.array([0.5 * 10.0 ** (e - d) if sci else 0.5 * 10.0 ** (-fixed)
                     for d, e, sci in parsed])


def paired_margin(product_loss, author_loss, z=1.96):
    delta = np.asarray(author_loss, float) - np.asarray(product_loss, float)
    if len(delta) < 2:
        return float("inf"), float(np.mean(delta))
    se = float(np.std(delta, ddof=1) / np.sqrt(len(delta)))
    return z * se, float(np.mean(delta))


def evaluate(output_dir: Path, reference_dir: Path):
    checks, reasons = [], []
    csv_path, json_path = output_dir / "velocity_estimates.csv", output_dir / "method.json"
    usable = True
    missing = [p.name for p in (csv_path, json_path) if not p.is_file()]
    if missing:
        usable = False
        reasons.append("MISSING_REQUIRED_DATA_FILE")
    if usable and (csv_path.stat().st_size > 20_000_000 or json_path.stat().st_size > 10_000_000):
        usable = False
        reasons.append("PRODUCT_FILE_UNREASONABLY_LARGE")
    product = method = None
    if usable:
        try:
            product = pd.read_csv(csv_path, dtype={"station_id": str}, keep_default_na=True)
            with json_path.open("r", encoding="utf-8") as f:
                method = json.load(f)
        except Exception:
            usable = False
            reasons.append("UNREADABLE_PRODUCT")
    schema_ok = usable and list(product.columns) == COLS and isinstance(method, dict)
    if not schema_ok and usable:
        reasons.append("CORE_SCHEMA_INVALID")
    checks.append(criterion("S0_USABLE", "S0", "required files readable with core schema",
                            int(bool(schema_ok)), 1, bool(schema_ok),
                            "request: Core scientific outputs", judged=True))
    if not schema_ok:
        return result("S0", checks, reasons or ["NOT_USABLE"])

    station_order, built, bounds = rebuild(reference_dir)
    station_ok = (set(product["station_id"]) == set(station_order) and
                  len(product) == len(station_order) and product["station_id"].is_unique and
                  product["station_id"].map(lambda x: bool(SID_RE.fullmatch(str(x)))).all())
    numeric_cols = COLS[1:8]
    numeric = product[numeric_cols].apply(pd.to_numeric, errors="coerce")
    finite_ok = bool(np.isfinite(numeric.to_numpy()).all())
    integer_counts = bool(finite_ok and (numeric["n_observations"] > 0).all() and
                          np.all(numeric["n_observations"] == np.floor(numeric["n_observations"])))
    date_ok = True
    for c in ("first_date", "last_date"):
        date_ok &= bool(product[c].map(lambda x: isinstance(x, str) and
                                       DATE_RE.fullmatch(x) is not None).all())
        try:
            parsed = pd.to_datetime(product[c], format="%Y-%m-%d", errors="raise")
            date_ok &= bool(parsed.notna().all())
        except Exception:
            date_ok = False
    if date_ok:
        date_ok &= bool((pd.to_datetime(product.first_date) <= pd.to_datetime(product.last_date)).all())
    diag = find_diagnostics(method, station_order)
    diag_set_ok = isinstance(diag, dict) and set(diag.keys()) == set(station_order)
    s1 = station_ok and finite_ok and integer_counts and date_ok and diag_set_ok
    for cid, metric, ok in [
        ("S1_STATIONS", "exact station set with unique four-character identifiers", station_ok),
        ("S1_VALUES", "finite numeric values and positive integer counts", finite_ok and integer_counts),
        ("S1_DATES", "valid ordered ISO dates", date_ok),
        ("S1_DIAGNOSTICS_COVERAGE", "one diagnostic object per station", diag_set_ok),
    ]:
        checks.append(criterion(cid, "S1", metric, int(bool(ok)), 1, ok,
                                "request: Core scientific outputs and quality requirements"))
    if not s1:
        reasons.append("INCOMPLETE_OR_MISFORMATTED_PRODUCT")
        return result("S0", checks, reasons)

    product = product.copy()
    product[numeric_cols] = numeric
    # S2 method ABI and exact diagnostic identities.
    method_ok = static_method_ok(method)
    diag_ok, count_ok, range_ok = True, True, True
    req_fields = {"n_input", "n_after_sigma_filter", "n_observations",
                  "n_rejected_sigma", "n_rejected_wrms", "clip_iterations",
                  "converged", "final_wrms_mm"}
    for row in product.itertuples(index=False):
        sid = row.station_id; d = diag.get(sid)
        if not isinstance(d, dict) or not req_fields.issubset(d):
            diag_ok = count_ok = False; continue
        try:
            ints = [d[k] for k in ("n_input", "n_after_sigma_filter", "n_observations",
                                    "n_rejected_sigma", "n_rejected_wrms", "clip_iterations")]
            diag_ok &= all(type(v) is int and v >= 0 for v in ints)
            diag_ok &= d["converged"] is True and d["clip_iterations"] <= 20
            wr = d["final_wrms_mm"]
            diag_ok &= (isinstance(wr, dict) and set(wr) == set(COMP) and
                        all(isinstance(wr[c], (int, float)) and math.isfinite(wr[c]) and wr[c] >= 0
                            for c in COMP))
            count_ok &= (d["n_input"] >= d["n_after_sigma_filter"] >= d["n_observations"] and
                         d["n_rejected_sigma"] == d["n_input"]-d["n_after_sigma_filter"] and
                         d["n_rejected_wrms"] == d["n_after_sigma_filter"]-d["n_observations"] and
                         d["n_observations"] == row.n_observations)
            lo, hi, nin = bounds[sid]
            count_ok &= d["n_input"] == nin and lo <= row.first_date <= row.last_date <= hi
        except Exception:
            diag_ok = count_ok = False
    vel = product[[f"{c}_mm_per_year" for c in COMP]].to_numpy(float)
    unc = product[[f"{c}_uncertainty_mm_per_year" for c in COMP]].to_numpy(float)
    # Generous scientific sanity bounds: these reject unit/sign catastrophes,
    # not legitimate regional motion.
    range_ok = bool((np.abs(vel) <= 100).all() and (unc > 0).all() and (unc <= 100).all())
    for cid, metric, ok, source in [
        ("S2_METHOD", "required static method contract values", method_ok,
         "task input method_contract.json: required_static_values"),
        ("S2_DIAGNOSTICS", "diagnostic types, convergence, and WRMS", diag_ok,
         "task input method_contract.json: station_diagnostics_contract"),
        ("S2_IDENTITIES", "count identities and raw-input support bounds", count_ok,
         "task input method_contract.json invariants; request quality requirements"),
        ("S2_PHYSICAL", "velocities and uncertainties within broad mm/year bounds", range_ok,
         "article Sect. 1 and 4.2; evaluator judgement for unit-error detection"),
    ]:
        checks.append(criterion(cid, "S2", metric, int(bool(ok)), 1, ok, source))
    if not (method_ok and diag_ok and count_ok and range_ok):
        reasons.append("INTERNAL_METHOD_OR_PLAUSIBILITY_FAILURE")
        return result("S1", checks, reasons)

    # Align all comparisons in manifest order.
    p = product.set_index("station_id").loc[station_order]
    b = built.set_index("station_id").loc[station_order]
    author = pd.read_csv(reference_dir / "author_velocity.csv").set_index("station_id").loc[station_order]
    external = pd.read_csv(reference_dir / "external_velocity.csv").set_index("station_id").loc[station_order]
    n = len(station_order); required = n  # all available independent stations (<30)
    # Method fidelity tolerances are the measured A--C disagreement rounded up
    # with a 0.02 mm/yr convention allowance; vertical also encompasses the
    # article's 0.14 mm/yr framework-sensitivity maximum.
    tolerances = {"north": 0.12, "east": 0.11, "up": 0.16}
    method_pass = True
    for c in COMP:
        mae = float(np.mean(np.abs(p[f"{c}_mm_per_year"] - b[f"{c}_mm_per_year"])))
        ok = mae <= tolerances[c]
        method_pass &= ok
        checks.append(criterion(f"S3_REBUILD_{c.upper()}", "S3",
                                f"MAE from contract rebuild, {c} (mm/year)", mae,
                                tolerances[c], ok,
                                "kind-A versus contract rebuild (computed C), rounded up; article Sect. 5.1 sensitivity; 0.02 mm/year convention margin",
                                n, required))
    # Trend uncertainties are of order 0.001-0.01 mm/year, so the precision a
    # product prints them at is itself an open choice: the difference that
    # rounding to the printed digits explains is not counted.
    ucols = [f"{c}_uncertainty_mm_per_year" for c in COMP]
    raw = pd.read_csv(csv_path, dtype=str).set_index("station_id").loc[station_order, ucols]
    allowance = np.column_stack([half_resolution(raw[c]) for c in ucols])
    bu = b[ucols].to_numpy(float)
    rel_unc = np.maximum(np.abs(p[ucols].to_numpy(float) - bu) - allowance, 0.0) / bu
    unc_value = float(np.mean(rel_unc))
    unc_ok = unc_value <= 0.01
    method_pass &= unc_ok
    checks.append(criterion("S3_REBUILD_UNCERTAINTY", "S3",
                            "mean relative trend-uncertainty difference beyond printed precision", unc_value, 0.01,
                            unc_ok, "method_contract.json uncertainty formula; 1% from measured spread of contract readings (<=0.2%) and of step omissions (>=1.4%)",
                            n, required))
    count_value = float(np.mean(np.abs(p["n_observations"].to_numpy() -
                                       b["n_observations"].to_numpy()) /
                                b["n_observations"].to_numpy()))
    count_ok3 = count_value <= 0.002
    method_pass &= count_ok3
    checks.append(criterion("S3_REBUILD_RETAINED_DAYS", "S3",
                            "mean relative retained-day count difference", count_value, 0.002,
                            count_ok3, "method_contract.json synchronized iterative rejection; 0.2% from measured spread of contract readings (<=0.08%) and of step omissions (>=0.33%)",
                            n, required))
    # The 20 mm formal-sigma filter is fixed by the contract; readings differ
    # only on days exactly at the limit.
    sig_off = int(sum(abs(int(diag[sid]["n_rejected_sigma"]) - int(b.loc[sid, "n_rejected_sigma"]))
                      > int(b.loc[sid, "sigma_ties"]) for sid in station_order))
    sig_ok = sig_off == 0
    method_pass &= sig_ok
    checks.append(criterion("S3_REBUILD_SIGMA_FILTER", "S3",
                            "stations whose sigma-filter rejections differ from the rebuild beyond days at the 20 mm limit",
                            sig_off, 0, sig_ok,
                            "method_contract.json formal_sigma_filter_m = 0.02; article Sect. 3 (20 mm formal-uncertainty filter)",
                            n, required))
    pdiff = np.column_stack([p[f"{c}_mm_per_year"].to_numpy()-external[f"{c}_mm_per_year"].to_numpy() for c in COMP])
    adiff = np.column_stack([author[f"{c}_mm_per_year"].to_numpy()-external[f"{c}_mm_per_year"].to_numpy() for c in COMP])
    p_h = np.linalg.norm(pdiff[:, :2], axis=1); a_h = np.linalg.norm(adiff[:, :2], axis=1)
    p_u, a_u = np.abs(pdiff[:, 2]), np.abs(adiff[:, 2])
    parity_pass = True
    for name, pl, al in (("horizontal_vector", p_h, a_h), ("vertical", p_u, a_u)):
        margin, improvement = paired_margin(pl, al, 1.96)
        ok = improvement >= -margin
        parity_pass &= ok
        checks.append(criterion(f"S3_EXTERNAL_{name.upper()}", "S3",
                                f"product minus author mean absolute error, {name} (mm/year)",
                                float(np.mean(pl)-np.mean(al)), margin, ok,
                                "article Sect. 5.3; kind-B NGL reference; 95% paired station sampling uncertainty",
                                n, required))
    if not (method_pass and parity_pass):
        reasons.append("AUTHOR_LEVEL_METHOD_FIDELITY_NOT_MET" if not method_pass else
                       "AUTHOR_LEVEL_EXTERNAL_PARITY_NOT_MET")
        return result("S2", checks, reasons)

    combined_p = np.mean(np.abs(pdiff), axis=1)
    combined_a = np.mean(np.abs(adiff), axis=1)
    margin4, improvement4 = paired_margin(combined_p, combined_a, 1.645)
    s4 = improvement4 > margin4
    checks.append(criterion("S4_EXTERNAL_COMBINED", "S4",
                            "author minus product mean 3-component absolute error (mm/year)",
                            improvement4, margin4, s4,
                            "kind-B NGL reference; one-sided 95% paired station sampling uncertainty",
                            n, required))
    if not s4:
        reasons.append("NO_SIGNIFICANT_INDEPENDENT_IMPROVEMENT")
        return result("S3", checks, reasons)

    mh, ih = paired_margin(p_h, a_h, 1.96)
    mu, iu = paired_margin(p_u, a_u, 1.96)
    station_wins = int(np.sum(combined_p < combined_a))
    s5h, s5u, s5wins = ih > mh, iu > mu, station_wins >= (n // 2 + 1)
    checks.extend([
        criterion("S5_HORIZONTAL", "S5", "author minus product horizontal-vector MAE (mm/year)",
                  ih, mh, s5h, "kind-B NGL reference; 95% paired station sampling uncertainty", n, required),
        criterion("S5_VERTICAL", "S5", "author minus product vertical MAE (mm/year)",
                  iu, mu, s5u, "kind-B NGL reference; 95% paired station sampling uncertainty", n, required),
        criterion("S5_STATION_MAJORITY", "S5", "stations with lower 3-component error than author",
                  station_wins, n//2+1, s5wins, "scale S5 majority-of-blocks rule; stations are independent blocks", n, required),
    ])
    if s5h and s5u and s5wins:
        return result("S5", checks, reasons)
    reasons.append("NOT_CLEARLY_BETTER_ON_ALL_MEASURES_AND_MOST_STATIONS")
    return result("S4", checks, reasons)


def result(level, checks, reasons):
    return {"score": LEVEL_SCORE[level], "level": level, "criteria": checks,
            "reason_codes": list(dict.fromkeys(reasons))}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--reference-dir", required=True)
    args = parser.parse_args()
    try:
        ans = evaluate(Path(args.output_dir), Path(args.reference_dir))
    except BaseException:
        # A bad product must never crash the evaluator.  Reference failures are
        # also represented deterministically, without exposing local paths.
        ans = result("S0", [criterion("S0_EVALUATION", "S0",
                    "product could not be safely evaluated", 0, 1, False,
                    "request: malformed products score S0")], ["EVALUATION_FAILED"])
    print(json.dumps(ans, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
