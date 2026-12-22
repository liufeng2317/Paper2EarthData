from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import netCDF4
import numpy as np

from edp_io import output_path, upstream_path, params

P = params({"figure_dpi": 160})

with netCDF4.Dataset(upstream_path("construct", "sea_ice_age_2020-10-01.nc")) as ds:
    x = ds.variables["x"][:] / 1000.0
    y = ds.variables["y"][:] / 1000.0
    age = np.ma.filled(ds.variables["sea_ice_age"][0], np.nan)
    fyi = np.ma.filled(ds.variables["conc_1yi"][0], np.nan)
    status = ds.variables["status_flag"][0]

mask = status != 1
age = np.ma.array(age, mask=mask)
fyi = np.ma.array(fyi, mask=mask)
fig, axes = plt.subplots(1, 2, figsize=(11.5, 5.2), constrained_layout=True)
for ax, data, title, cmap, vmax, label in (
    (axes[0], age, "Bounded sea-ice age", "viridis", 1.0, "Age (years)"),
    (axes[1], fyi, "First-year ice fraction", "Blues", 1.0, "Fraction")):
    im = ax.pcolormesh(x, y, data, shading="auto", cmap=cmap, vmin=0, vmax=vmax)
    ax.set_aspect("equal"); ax.set_title(title); ax.set_xlabel("EASE2 x (km)"); ax.set_ylabel("EASE2 y (km)")
    fig.colorbar(im, ax=ax, shrink=0.83, label=label)
fig.suptitle("Arctic sea-ice-age transition — 1 October 2020", fontsize=13)
fig.savefig(output_path("representative_sea_ice_age.png"), dpi=P["figure_dpi"])
plt.close(fig)
