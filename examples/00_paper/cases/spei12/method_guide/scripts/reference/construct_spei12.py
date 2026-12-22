"""Construct the bounded monthly SPEI-12 NetCDF and representative figure."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import netCDF4
import numpy as np
from scipy.special import expit, gamma, ndtri

from edp_io import input_path, output_path, params


P = params({
    "accumulation_months": 12,
    "minimum_fit_sample": 20,
    "probability_clip": 1e-10,
    "target_date": "2015-12",
    "figure_color_limit": 2.5,
    "figure_dpi": 160,
})


def unbiased_pwms(x):
    """Return unbiased exceedance PWMs w0, w1, w2 used by SPEI equations."""
    x = np.sort(np.asarray(x, dtype=np.float64))
    n = x.size
    i = np.arange(n, dtype=np.float64)
    b0 = np.mean(x)
    reverse = n - 1.0 - i
    b1 = np.sum((reverse / (n - 1.0)) * x) / n
    b2 = np.sum((reverse * (reverse - 1.0) / ((n - 1.0) * (n - 2.0))) * x) / n
    return b0, b1, b2


def fit_log_logistic_lmom(x):
    """Fit three-parameter log-logistic using unbiased PWMs/L-moments."""
    b0, b1, b2 = unbiased_pwms(x)
    denominator = 6.0 * b1 - b0 - 6.0 * b2
    if not np.isfinite(denominator) or denominator == 0.0:
        return None
    beta = (2.0 * b1 - b0) / denominator
    if not np.isfinite(beta) or beta <= 1.0:
        return None
    g1 = gamma(1.0 + 1.0 / beta)
    g2 = gamma(1.0 - 1.0 / beta)
    alpha = (b0 - 2.0 * b1) * beta / (g1 * g2)
    origin = b0 - alpha * g1 * g2
    if not np.isfinite(alpha + origin) or alpha <= 0.0:
        return None
    return alpha, beta, origin


def trailing_sum(balance, usable, window):
    """Trailing sums that are defined only when every value in the window is usable."""
    nt = balance.shape[0]
    out = np.full(balance.shape, np.nan, dtype=np.float64)
    if nt < window:
        return out
    safe = np.where(usable, balance, 0.0)
    cs = np.concatenate([np.zeros((1,) + balance.shape[1:]), np.cumsum(safe, axis=0)], axis=0)
    cc = np.concatenate([np.zeros((1,) + balance.shape[1:], dtype=np.int32),
                         np.cumsum(usable.astype(np.int32), axis=0)], axis=0)
    sums = cs[window:] - cs[:-window]
    counts = cc[window:] - cc[:-window]
    out[window - 1:] = np.where(counts == window, sums, np.nan)
    return out


def standardize(accumulated, months):
    """Fit each cell and ending calendar month separately, then normal-score its CDF."""
    result = np.full(accumulated.shape, np.nan, dtype=np.float64)
    clip = float(P["probability_clip"])
    min_n = int(P["minimum_fit_sample"])
    for iy in range(accumulated.shape[1]):
        for ix in range(accumulated.shape[2]):
            series = accumulated[:, iy, ix]
            for month in range(1, 13):
                select = (months == month) & np.isfinite(series)
                x = series[select]
                if x.size < min_n:
                    continue
                fitted = fit_log_logistic_lmom(x)
                if fitted is None:
                    continue
                alpha, beta, origin = fitted
                positive = x - origin
                good = positive > 0.0
                if not np.any(good):
                    continue
                probability = np.full(x.shape, np.nan)
                probability[good] = expit(beta * (np.log(positive[good]) - np.log(alpha)))
                probability[good] = np.clip(probability[good], clip, 1.0 - clip)
                transformed = np.full(x.shape, np.nan)
                transformed[good] = ndtri(probability[good])
                result[np.flatnonzero(select), iy, ix] = transformed
    return result


def copy_coordinate(src, dst, name):
    vin = src.variables[name]
    vout = dst.createVariable(name, vin.dtype, vin.dimensions)
    vout[:] = vin[:]
    for attr in vin.ncattrs():
        if attr != "_FillValue":
            vout.setncattr(attr, vin.getncattr(attr))


def coordinate_edges(values):
    values = np.asarray(values, dtype=float)
    mid = (values[:-1] + values[1:]) / 2.0
    return np.concatenate([[values[0] - (mid[0] - values[0])], mid,
                           [values[-1] + (values[-1] - mid[-1])]])


def main():
    source = input_path("monthly_precipitation_pet.nc")
    nc_out = output_path("spei12.nc")
    png_out = output_path("representative_spei12.png")

    with netCDF4.Dataset(source) as ds:
        required = {"time", "latitude", "longitude", "precipitation", "pet", "valid_input"}
        missing = required.difference(ds.variables)
        if missing:
            raise ValueError("missing input variables: " + ", ".join(sorted(missing)))
        expected_dims = ("time", "latitude", "longitude")
        for name in ("precipitation", "pet", "valid_input"):
            if ds.variables[name].dimensions != expected_dims:
                raise ValueError(f"{name} must have dimensions {expected_dims}")
        time_var = ds.variables["time"]
        dates = netCDF4.num2date(time_var[:], time_var.units,
                                calendar=getattr(time_var, "calendar", "standard"))
        months = np.array([d.month for d in dates], dtype=np.int8)
        labels = np.array([f"{d.year:04d}-{d.month:02d}" for d in dates])
        precipitation = np.ma.filled(ds.variables["precipitation"][:], np.nan).astype(np.float64)
        pet = np.ma.filled(ds.variables["pet"][:], np.nan).astype(np.float64)
        valid = np.asarray(ds.variables["valid_input"][:] == 1)
        usable = valid & np.isfinite(precipitation) & np.isfinite(pet)
        balance = precipitation - pet
        accumulated = trailing_sum(balance, usable, int(P["accumulation_months"]))
        spei = standardize(accumulated, months)
        latitude = np.asarray(ds.variables["latitude"][:])
        longitude = np.asarray(ds.variables["longitude"][:])

        fill = np.float32(9.96921e36)
        with netCDF4.Dataset(nc_out, "w", format="NETCDF4") as out:
            out.createDimension("time", len(ds.dimensions["time"]))
            out.createDimension("latitude", len(ds.dimensions["latitude"]))
            out.createDimension("longitude", len(ds.dimensions["longitude"]))
            for name in ("time", "latitude", "longitude"):
                copy_coordinate(ds, out, name)
            var = out.createVariable("spei12", "f4", expected_dims, fill_value=fill,
                                     zlib=True, complevel=4, shuffle=True)
            var.units = "1"
            var.long_name = "12-month Standardized Precipitation Evapotranspiration Index"
            var[:] = np.ma.masked_invalid(spei.astype(np.float32))
            out.title = "Bounded 0.05-degree monthly SPEI-12 reconstruction"
            out.method = ("Trailing precipitation minus PET accumulated over 12 months; "
                          "calendar-month three-parameter log-logistic fits estimated with "
                          "unbiased probability-weighted moments; CDF transformed to standard normal")

    match = np.flatnonzero(labels == P["target_date"])
    if match.size != 1:
        raise ValueError(f"target_date {P['target_date']} is not uniquely present")
    target = int(match[0])
    count = np.sum(np.isfinite(spei), axis=(1, 2))
    mean = np.divide(np.nansum(spei, axis=(1, 2)), count,
                     out=np.full(spei.shape[0], np.nan), where=count > 0)
    py_dates = [d.strftime("%Y-%m-%d") for d in dates]
    py_dates = np.array(py_dates, dtype="datetime64[D]").astype(object)

    fig, (ax_map, ax_series) = plt.subplots(1, 2, figsize=(13.2, 5.1), constrained_layout=True)
    limit = float(P["figure_color_limit"])
    mesh = ax_map.pcolormesh(coordinate_edges(longitude), coordinate_edges(latitude),
                             np.ma.masked_invalid(spei[target]), cmap="RdBu", vmin=-limit,
                             vmax=limit, shading="flat")
    ax_map.set_title(f"SPEI-12, {P['target_date']}")
    ax_map.set_xlabel("Longitude (°E)")
    ax_map.set_ylabel("Latitude (°N)")
    ax_map.set_aspect("equal", adjustable="box")
    fig.colorbar(mesh, ax=ax_map, label="SPEI-12 (1)", shrink=0.88)

    ax_series.plot(py_dates, mean, color="#303030", linewidth=0.9)
    ax_series.axhline(0.0, color="#888888", linewidth=0.7)
    ax_series.scatter(py_dates[target], mean[target], s=45, color="#c51b7d", zorder=3,
                      label=P["target_date"])
    ax_series.set_title("Finite-cell monthly mean")
    ax_series.set_xlabel("Year")
    ax_series.set_ylabel("Mean SPEI-12 (1)")
    ax_series.xaxis.set_major_locator(mdates.YearLocator(5))
    ax_series.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax_series.grid(True, linewidth=0.35, alpha=0.45)
    ax_series.legend(frameon=False)
    fig.suptitle("Bounded-grid 12-month climatic water-balance index", fontsize=14)
    fig.savefig(png_out, dpi=int(P["figure_dpi"]), facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
