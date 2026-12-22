"""Bounded REA reference: the authors' REA method (REAmethod.m with the paper's capped reliabilities, as
reconciled in method_reference/method_contract.json) applied to the bounded inputs (public_a, 2001-2020).

The published author product was fused over 1982-2020, which the bounded inputs cannot reproduce: the article's
own sensitivity analysis shows that the fusion period mainly shifts EOS. This reference is what the authors'
method yields on the inputs the task supplies, and is the evaluator's anchor. Decisions fixed before any candidate
was scored:

- D2: within one source and year, an EOS on or before that source's SOS is invalid and removed (the season cannot
  end before it starts; VIPPHEN and GIMMS4g carry ~20% early-year EOS values, the author product has none).
- D3: natural variability uses the method contract's 5-calendar-year moving window (the authors' 30-year window
  on 1982-2020 degenerates on 14-year records: the moving mean is constant and epsilon is 0).
- Everything else follows the method contract: date decoding, nodata, annual land-cover exclusion
  (IGBP 12, 14, 15, 16, 17), OLS detrending on finite years, capped RB/RD with m = n = 1, 50 iterations, B fixed
  to the initial mean, D to the previous estimate, uncertainty from the final weights, Qflag as the union count.

    python build_bounded_reference.py --input <public_a> --output reference/bounded_reference [--window 5]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

import numpy as np
import rasterio

YEARS = list(range(2001, 2021))
EXCLUDED_LAND_COVER = [12, 14, 15, 16, 17]
SOURCES = {  # name: (folder, sos file, eos file, years available)
    "mcd12q2": ("mcd12q2", "greenup_{y}_raw.tif", "dormancy_{y}_raw.tif", range(2001, 2021)),
    "vipphen": ("vipphen", "sos_{y}.tif", "eos_{y}.tif", range(2001, 2015)),
    "gimms3g": ("gimms3g_method3", "sos_{y}.tif", "eos_{y}.tif", range(2001, 2015)),
    "gimms4g": ("gimms4g", "sos_{y}.tif", "eos_{y}.tif", range(2001, 2021)),
}
M = N = 1
REMOVED: dict[str, int] = {}  # EOS on or before SOS removed per source (D2)
ITERATIONS = 50


def _read(path: Path) -> np.ndarray:
    with rasterio.open(path) as r:
        a = r.read(1).astype("float64")
        nd = r.nodata
    if nd is not None:
        a[a == nd] = np.nan
    return a


def load_source(root: Path, name: str) -> dict[str, np.ndarray]:
    """(year, y, x) DOY arrays for SOS and EOS, NaN where unavailable."""
    folder, fs, fe, yrs = SOURCES[name]
    out = {v: np.full((len(YEARS), 200, 400), np.nan) for v in ("sos", "eos")}
    for y in yrs:
        t = YEARS.index(y)
        for v, f in (("sos", fs), ("eos", fe)):
            a = _read(root / folder / f.format(y=y))
            if name == "mcd12q2":  # days since 1970-01-01 -> DOY of the product year
                a = a - (dt.date(y, 1, 1) - dt.date(1970, 1, 1)).days + 1
            if name == "gimms4g":
                a[a == 0] = np.nan
            if name == "vipphen":
                a[a < 0] = np.nan
            a[(a < 1) | (a > 366)] = np.nan
            out[v][t] = a
    late = out["eos"] <= out["sos"]
    REMOVED[name] = int(late.sum())
    out["eos"][late] = np.nan  # D2
    return out


def land_cover_allowed(root: Path) -> np.ndarray:
    lc = np.stack([_read(root / "mcd12q1" / f"lc_type1_{y}.tif") for y in YEARS])
    return np.isfinite(lc) & ~np.isin(lc, EXCLUDED_LAND_COVER)


def natural_variability(x: np.ndarray, window: int) -> np.ndarray:
    """epsilon per pixel: max - min of the centred moving mean of OLS-detrended residuals (finite years only)."""
    t = np.arange(len(YEARS), dtype=float)[:, None, None] * np.ones_like(x)
    ok = np.isfinite(x)
    n = ok.sum(0)
    tm = np.where(ok, t, 0).sum(0) / np.maximum(n, 1)
    xm = np.where(ok, x, 0).sum(0) / np.maximum(n, 1)
    sxx = np.where(ok, (t - tm) ** 2, 0).sum(0)
    sxy = np.where(ok, (t - tm) * (x - xm), 0).sum(0)
    slope = np.where(sxx > 0, sxy / np.where(sxx > 0, sxx, 1), 0.0)
    resid = np.where(ok, x - (xm + slope * (t - tm)), np.nan)
    resid[np.abs(resid) < 1e-12] = 0.0
    half = window // 2
    mm = np.full_like(x, np.nan)
    for i in range(len(YEARS)):
        lo, hi = max(0, i - half), min(len(YEARS), i + half + 1)
        seg = resid[lo:hi]
        cnt = np.isfinite(seg).sum(0)
        mean = np.where(cnt > 0, np.nansum(seg, 0) / np.maximum(cnt, 1), np.nan)
        mm[i] = np.where(ok[i], mean, np.nan)  # kept only where the source-year was available
    eps = np.nanmax(mm, 0) - np.nanmin(mm, 0)
    eps[n < 2] = np.nan
    return eps


def rea(xs: np.ndarray, eps: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """xs: (source, year, y, x); eps: (source, y, x). Returns estimate, uncertainty, final weights."""
    avail = np.isfinite(xs) & np.isfinite(eps)[:, None]
    x0 = np.where(avail, xs, 0.0)
    cnt = avail.sum(0)
    f0 = np.where(cnt > 0, x0.sum(0) / np.maximum(cnt, 1), np.nan)
    e = np.broadcast_to(eps[:, None], xs.shape)
    rb = np.where(avail, np.minimum(1.0, e / np.maximum(np.abs(xs - f0), 1.0)), 0.0)
    f = f0
    for _ in range(ITERATIONS):
        rd = np.where(avail, np.minimum(1.0, e / np.maximum(np.abs(xs - f), 1.0)), 0.0)
        r = np.where(avail, (rb ** M * rd ** N) ** (1.0 / (M * N)), 0.0)
        s = r.sum(0)
        f = np.where(s > 0, (r * x0).sum(0) / np.where(s > 0, s, 1), np.nan)
    unc = np.where(s > 0, np.sqrt((r * np.where(avail, (xs - np.nan_to_num(f)) ** 2, 0)).sum(0) / np.where(s > 0, s, 1)), np.nan)
    return f, unc, r


def build(root: Path, out: Path, window: int) -> dict:
    allowed = land_cover_allowed(root)
    data = {s: load_source(root, s) for s in SOURCES}
    res, weights = {}, {}
    for v in ("sos", "eos"):
        xs = np.stack([np.where(allowed, data[s][v], np.nan) for s in SOURCES])
        eps = np.stack([natural_variability(xs[i], window) for i in range(len(SOURCES))])
        f, unc, r = rea(xs, eps)
        f[~allowed], unc[~allowed] = np.nan, np.nan
        res[v], res[f"{v}_uncertainty"], weights[v] = f, unc, r
    contributing = ((weights["sos"] > 0) & np.isfinite(res["sos"])[None]) | ((weights["eos"] > 0) & np.isfinite(res["eos"])[None])
    res["qflag"] = np.where(allowed, contributing.sum(0), 0).astype(float)
    out.mkdir(parents=True, exist_ok=True)
    profile = {"driver": "GTiff", "width": 400, "height": 200, "count": len(YEARS), "crs": "EPSG:4326",
               "transform": rasterio.transform.from_origin(0.0, 55.0, 0.05, 0.05)}
    for k, a in res.items():
        dtype, nodata = ("uint8", None) if k == "qflag" else ("float32", -9999.0)
        arr = np.where(np.isfinite(a), a, 0 if nodata is None else nodata).astype(dtype)
        with rasterio.open(out / f"rea_{k}_2001_2020.tif", "w", dtype=dtype, nodata=nodata, **profile) as w:
            w.write(arr)
    summary = {"window_years": window, "years": [YEARS[0], YEARS[-1]], "excluded_land_cover": EXCLUDED_LAND_COVER,
               "eos_on_or_before_sos_removed": dict(REMOVED),
               "mean_doy": {v: float(np.nanmean(res[v])) for v in ("sos", "eos")},
               "eos_on_or_before_sos_in_reference": int((res["eos"] <= res["sos"]).sum()),
               "mean_weight_share": {v: {s: float(np.nanmean(np.where(weights[v].sum(0) > 0, weights[v][i] / np.where(weights[v].sum(0) > 0, weights[v].sum(0), 1), np.nan)))
                                         for i, s in enumerate(SOURCES)} for v in ("sos", "eos")}}
    (out / "build_summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    return summary


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, type=Path, help="the bounded public_a directory")
    ap.add_argument("--output", required=True, type=Path)
    ap.add_argument("--window", type=int, default=5)
    ap.add_argument("--m", type=int, default=1, help="validation variants only; the reference uses 1")
    ap.add_argument("--n", type=int, default=1, help="validation variants only; the reference uses 1")
    ap.add_argument("--iterations", type=int, default=50, help="validation variants only; the reference uses 50")
    a = ap.parse_args()
    global M, N, ITERATIONS
    M, N, ITERATIONS = a.m, a.n, a.iterations
    print(json.dumps(build(a.input, a.output, a.window), indent=1))


if __name__ == "__main__":
    main()
