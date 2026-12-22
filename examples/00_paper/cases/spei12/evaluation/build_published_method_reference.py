"""Second reconstruction reference for the paper condition: the SPEI as published.

The article (Gebrechorkos et al., 2023) fits a three-parameter log-logistic distribution by the
L-moment procedure and refers to Vicente-Serrano et al. (2010a) for the parameter computation.
It does not name the probability-weighted-moment estimator; the base request fixes the unbiased
one (``public_a_reconstruction.nc``). This script builds the reconstruction with the estimator of
the cited paper, from its published formulas (written here from Vicente-Serrano et al., 2010a,
J. Climate 23, 1696-1718, eqs. 3-8 and the Abramowitz-Stegun approximation they use):

    F_i = (i - 0.35) / n                      plotting position, ascending i = 1..n
    w_s = (1/n) * sum (1 - F_i)**s * x_(i)    s = 0, 1, 2
    beta  = (2 w1 - w0) / (6 w1 - w0 - 6 w2)
    alpha = (w0 - 2 w1) beta / (G(1 + 1/beta) G(1 - 1/beta))
    gamma = w0 - alpha G(1 + 1/beta) G(1 - 1/beta)
    F(x)  = [1 + (alpha / (x - gamma))**beta]**-1
    P = 1 - F;  W = sqrt(-2 ln P) for P <= 0.5;  SPEI = W - (C0 + C1 W + C2 W^2)/(1 + d1 W + d2 W^2 + d3 W^3)
    for P > 0.5: P -> 1 - P and the sign of SPEI is reversed.

Everything else follows the base request (water balance, right-aligned 12-month sum, fitting per
cell and calendar month on all finite values, invalid fits NaN), so the two references differ only
in what the article leaves to its citation. The base request's probability clip ([1e-10, 1 - 1e-10]) is
a convention of the request, not of the paper or the cited method, and is not applied; a value whose
probability is exactly 0 or 1 (x <= gamma, or beyond double precision) is undefined and left NaN.

    python build_published_method_reference.py <input monthly_precipitation_pet.nc> <reference dir>

Writes ``public_a_reconstruction_published_method.nc`` beside the base reference (gitignored).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import netCDF4
import numpy as np

C0, C1, C2 = 2.515517, 0.802853, 0.010328
D1, D2, D3 = 1.432788, 0.189269, 0.001308
OUT = "public_a_reconstruction_published_method.nc"


def fit(sample: np.ndarray):
    x = np.sort(sample[np.isfinite(sample)])
    n = x.size
    if n < 4 or np.ptp(x) == 0:
        return None
    f = (np.arange(1, n + 1) - 0.35) / n
    w0, w1, w2 = (float(np.mean((1.0 - f) ** s * x)) for s in (0, 1, 2))
    den = 6 * w1 - w0 - 6 * w2
    if den == 0:
        return None
    beta = (2 * w1 - w0) / den
    if not np.isfinite(beta) or beta <= 1:  # G(1 - 1/beta) needs beta > 1
        return None
    g = math.gamma(1 + 1 / beta) * math.gamma(1 - 1 / beta)
    alpha = (w0 - 2 * w1) * beta / g
    gamma = w0 - alpha * g
    if not (np.isfinite(alpha) and np.isfinite(gamma)) or alpha <= 0:
        return None
    return alpha, beta, gamma


def spei(x: np.ndarray, alpha: float, beta: float, gamma: float) -> np.ndarray:
    out = np.full(x.shape, np.nan)
    ok = np.isfinite(x)
    above = ok & (x > gamma)
    cdf = np.zeros(x.shape)
    cdf[above] = 1.0 / (1.0 + (alpha / (x[above] - gamma)) ** beta)
    p = 1.0 - cdf
    upper = p > 0.5
    q = np.where(upper, 1.0 - p, p)
    defined = ok & (q > 0)
    with np.errstate(divide="ignore", invalid="ignore"):
        w = np.sqrt(-2.0 * np.log(q))
        z = w - (C0 + C1 * w + C2 * w * w) / (1 + D1 * w + D2 * w * w + D3 * w ** 3)
    out[defined] = np.where(upper, -z, z)[defined]
    return out


def main(src: Path, ref_dir: Path) -> None:
    with netCDF4.Dataset(src) as ds:
        pr = np.asarray(ds["precipitation"][:], dtype=np.float64)
        pet = np.asarray(ds["pet"][:], dtype=np.float64)
        valid = np.asarray(ds["valid_input"][:])
        coords = {k: (ds[k][:], ds[k].dtype, {a: ds[k].getncattr(a) for a in ds[k].ncattrs()})
                  for k in ("time", "latitude", "longitude")}
    d = np.where(valid == 1, pr - pet, np.nan)
    acc = np.full(d.shape, np.nan)
    for t in range(11, d.shape[0]):
        acc[t] = d[t - 11:t + 1].sum(axis=0)  # any NaN member gives NaN
    result = np.full(d.shape, np.nan)
    months = np.arange(d.shape[0]) % 12
    for m in range(12):
        idx = np.where(months == m)[0]
        for i in range(d.shape[1]):
            for j in range(d.shape[2]):
                series = acc[idx, i, j]
                params = fit(series)
                if params is not None:
                    result[idx, i, j] = spei(series, *params)
    out = ref_dir / OUT
    with netCDF4.Dataset(out, "w") as ds:
        for name, size in (("time", d.shape[0]), ("latitude", d.shape[1]), ("longitude", d.shape[2])):
            ds.createDimension(name, size)
        for name, (values, dtype, attrs) in coords.items():
            v = ds.createVariable(name, dtype, (name,))
            v.setncatts(attrs)
            v[:] = values
        v = ds.createVariable("spei12", "f4", ("time", "latitude", "longitude"), fill_value=np.float32(np.nan))
        v[:] = result.astype(np.float32)
        ds.method = "SPEI-12 per Vicente-Serrano et al. (2010a): plotting-position PWM log-logistic fit"
    print(f"{out}: finite {int(np.isfinite(result).sum())}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
