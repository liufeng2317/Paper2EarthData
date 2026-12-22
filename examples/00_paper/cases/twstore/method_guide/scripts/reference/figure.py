"""Create the required overview strictly from the completed NetCDF plus mode covariance."""
from __future__ import annotations

import json
import netCDF4
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from edp_io import input_path, upstream_path, output_path, params

P = params({"figure_dpi": 180, "trend_percentile": 98.0})


def main():
    nc = upstream_path("construct", "twstore_monthly_1984_2020.nc")
    modes = np.load(upstream_path("construct", "regional_pc_predictions.npz"))
    basis = pd.read_csv(input_path("regional_eof_basis.csv.gz"))
    with netCDF4.Dataset(nc) as ds:
        lat, lon = ds["lat"][:], ds["lon"][:]
        valid = ds["valid_land"][:].astype(bool)
        area = ds["cell_area"][:]
        cell_id = ds["cell_id"][:]
        dates = pd.to_datetime(netCDF4.num2date(ds["time"][:], ds["time"].units,
                                                ds["time"].calendar,
                                                only_use_cftime_datetimes=False))
        nt = len(dates); t = np.arange(nt, dtype=float) / 12.0; tc = t - t.mean()
        sy = np.zeros(valid.shape); sty = np.zeros(valid.shape)
        global_series = np.empty(nt)
        denom = float(area[valid].sum())
        for k in range(nt):
            y = np.ma.filled(ds["twsa"][k], np.nan)
            sy[valid] += y[valid]; sty[valid] += tc[k] * y[valid]
            global_series[k] = np.sum(y[valid] * area[valid]) / denom
        trend = np.full(valid.shape, np.nan)
        trend[valid] = (sty[valid] - tc.sum() * sy[valid] / nt) / np.sum(tc ** 2)

    # Exact shared-mode global variance, not an independence assumption over cells.
    mode_lookup = {(int(r), int(m)): i for i, (r, m) in enumerate(zip(modes["region_id"], modes["mode_id"]))}
    flat_area = area.ravel(); flat_cell = cell_id.ravel(); valid_flat = np.flatnonzero(valid.ravel())
    area_by_cell = {int(flat_cell[i]): float(flat_area[i]) for i in valid_flat}
    coeff = np.zeros(len(mode_lookup))
    for row in basis.itertuples(index=False):
        coeff[mode_lookup[(int(row.region_id), int(row.mode_id))]] += (area_by_cell[int(row.cell_id)] * row.eof_loading * np.sqrt(row.area_weight)) / denom
    global_sd = np.sqrt(np.maximum(modes["pc_variance"] @ (coeff ** 2), 0.0))
    climatology = pd.Series(global_series, index=dates).groupby(dates.month).mean()
    deseason = global_series - np.array([climatology[x] for x in dates.month])

    lim = float(np.nanpercentile(np.abs(trend[valid]), P["trend_percentile"]))
    fig, (ax0, ax1) = plt.subplots(2, 1, figsize=(10.5, 7.3), constrained_layout=True,
                                   gridspec_kw={"height_ratios": [1.35, 1]})
    mesh = ax0.pcolormesh(lon, lat, trend, cmap="RdBu", vmin=-lim, vmax=lim, shading="auto", rasterized=True)
    ax0.set(title="1984–2020 linear TWSA trend", xlabel="Longitude", ylabel="Latitude")
    cb = fig.colorbar(mesh, ax=ax0, pad=0.02); cb.set_label("mm yr$^{-1}$")
    ax1.fill_between(dates, deseason-global_sd, deseason+global_sd, color="#4C78A8", alpha=.25,
                     linewidth=0, label="±1 SD (shared EOF modes)")
    ax1.plot(dates, deseason, color="#1f4e79", lw=1.0, label="Area-weighted valid land")
    ax1.axhline(0, color="0.35", lw=.6)
    ax1.set(title="Global valid-land deseasonalized TWSA (1984–2020 monthly climatology)",
            xlabel="Time", ylabel="TWSA (mm)")
    ax1.legend(loc="upper left", frameon=False, ncol=2)
    fig.savefig(output_path("twstore_overview.png"), dpi=P["figure_dpi"])
    plt.close(fig)
    output_path("figure_diagnostics.json").write_text(json.dumps({
        "source_netcdf": "twstore_monthly_1984_2020.nc", "months": nt,
        "climatology_period": "1984-2020", "trend_scale_mm_per_year": lim,
        "global_twsa_min_mm": float(deseason.min()), "global_twsa_max_mm": float(deseason.max()),
        "global_sd_min_mm": float(global_sd.min()), "global_sd_max_mm": float(global_sd.max()),
        "uncertainty_method": "area aggregation in regional-mode space under independent-mode covariance"
    }, indent=1) + "\n")


if __name__ == "__main__": main()
