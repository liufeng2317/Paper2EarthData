from __future__ import annotations

import json
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import netCDF4
import numpy as np
from scipy.interpolate import RegularGridInterpolator
from scipy.ndimage import distance_transform_edt

from edp_io import input_path, output_path, params


P = params({
    "initialization_time": "2020-09-15T12:00:00Z",
    "target_time": "2020-10-01T12:00:00Z",
    "survivor_age_years": 1.0,
    "year_days": 365.2425,
})


def dt64(value):
    return np.datetime64(str(value).replace("Z", ""), "s")


def nc_times(var):
    values = netCDF4.num2date(var[:], var.units, getattr(var, "calendar", "standard"),
                             only_use_cftime_datetimes=False)
    return [np.datetime64(v.replace(tzinfo=None), "s") for v in np.asarray(values).ravel()]


def decoded(var):
    """Use the netCDF library's CF mask/scale decoding exactly once."""
    var.set_auto_maskandscale(True)
    return np.ma.filled(var[:], np.nan).astype(np.float64)


def align_indices(source, target):
    source = np.asarray(source, dtype=np.float64)
    target = np.asarray(target, dtype=np.float64)
    idx = np.abs(source[:, None] - target[None, :]).argmin(axis=0)
    if not np.allclose(source[idx], target, rtol=0, atol=0.1):
        raise ValueError("source coordinates do not coincide with supplied target mesh")
    return idx


def read_sic(path, target_x, target_y):
    with netCDF4.Dataset(path) as ds:
        t = nc_times(ds.variables["time"])[0]
        x = decoded(ds.variables["xc"]) * 1000.0  # metadata unit km -> m, once
        y = decoded(ds.variables["yc"]) * 1000.0
        ix, iy = align_indices(x, target_x), align_indices(y, target_y)
        sic_percent = decoded(ds.variables["ice_conc"])[0]
        sic = sic_percent[np.ix_(iy, ix)] / 100.0  # decoded % -> fraction, once
        flag_var = ds.variables["status_flag"]
        flag_var.set_auto_maskandscale(False)
        flags = np.asarray(flag_var[0], dtype=np.int16)[np.ix_(iy, ix)]
        land = ((flags & 1) != 0) | ((flags & 2) != 0)
        valid = np.isfinite(sic) & ~land
        sic = np.where(valid, np.clip(sic, 0.0, 1.0), np.nan)
    return t, sic, land, valid


def nearest_fill(a):
    valid = np.isfinite(a)
    if not valid.any():
        raise ValueError("drift component contains no valid observations")
    indices = distance_transform_edt(~valid, return_distances=False, return_indices=True)
    return a[tuple(indices)]


def read_drift(path):
    with netCDF4.Dataset(path) as ds:
        ref = nc_times(ds.variables["time"])[0]
        bounds = nc_times(ds.variables[ds.variables["time"].bounds])[0:2]
        x = decoded(ds.variables["xc"]) * 1000.0
        y = decoded(ds.variables["yc"]) * 1000.0
        dx = decoded(ds.variables["dX"])[0] * 1000.0  # metadata unit km -> m, once
        dy = decoded(ds.variables["dY"])[0] * 1000.0
    if ref != bounds[1]:
        raise ValueError(f"drift reference time is not its decoded interval end: {path.name}")
    return bounds[0], bounds[1], x, y, nearest_fill(dx), nearest_fill(dy)


def advect_forward(field, x, y, drift):
    """Equal-area conservative cell-mass remap, followed later by SIC conditioning."""
    _, _, xd, yd, dx, dy = drift
    fx = RegularGridInterpolator((yd, xd), dx, bounds_error=False, fill_value=None)
    fy = RegularGridInterpolator((yd, xd), dy, bounds_error=False, fill_value=None)
    yy, xx = np.meshgrid(y, x, indexing="ij")
    pts = np.column_stack((np.clip(yy.ravel(), yd[0], yd[-1]),
                           np.clip(xx.ravel(), xd[0], xd[-1])))
    dest_x = xx.ravel() + fx(pts)
    dest_y = yy.ravel() + fy(pts)
    mass = np.nan_to_num(field, nan=0.0).ravel()
    j = (dest_x - x[0]) / (x[1] - x[0])
    i = (dest_y - y[0]) / (y[1] - y[0])
    j0, i0 = np.floor(j).astype(int), np.floor(i).astype(int)
    wx, wy = j - j0, i - i0
    out = np.zeros(field.shape, dtype=np.float64)
    for oi, oj, w in ((0, 0, (1-wy)*(1-wx)), (0, 1, (1-wy)*wx),
                      (1, 0, wy*(1-wx)), (1, 1, wy*wx)):
        ii, jj = i0 + oi, j0 + oj
        keep = (mass > 0) & (ii >= 0) & (ii < len(y)) & (jj >= 0) & (jj < len(x))
        np.add.at(out, (ii[keep], jj[keep]), mass[keep] * w[keep])
    return out


def main():
    init, target = dt64(P["initialization_time"]), dt64(P["target_time"])
    with tempfile.TemporaryDirectory(prefix="sea_ice_source_") as td:
        root = Path(td)
        with tarfile.open(input_path("public_a_open.tar.gz"), "r:gz") as tf:
            tf.extractall(root, filter="data")
        mesh = np.load(root / "mesh" / "arctic_ease2_25km_grid.npz")
        x, y = mesh["x"].astype(np.float64), mesh["y"].astype(np.float64)
        if x.ndim != 1 or y.ndim != 1 or len(x) != len(y):
            raise ValueError("target mesh must contain one-dimensional x and y coordinates")

        sic_by_time = {}
        land_by_time = {}
        valid_by_time = {}
        for path in sorted((root / "sic").glob("*.nc")):
            t, sic, land, valid = read_sic(path, x, y)
            if t in sic_by_time:
                raise ValueError(f"duplicate SIC reference time {t}")
            sic_by_time[t], land_by_time[t], valid_by_time[t] = sic, land, valid
        if init not in sic_by_time or target not in sic_by_time:
            raise ValueError("decoded SIC times do not include initialization and target")

        drifts = [read_drift(p) for p in sorted((root / "sid").glob("*.nc"))]
        selected = [d for d in drifts if d[0] >= init and d[1] <= target]
        selected.sort(key=lambda d: d[0])
        if len(selected) != 16 or selected[0][0] != init or selected[-1][1] != target:
            raise ValueError("requested chronology is not exactly 16 decoded displacement intervals")
        for left, right in zip(selected[:-1], selected[1:]):
            if left[1] != right[0]:
                raise ValueError("gap or overlap in decoded displacement intervals")

        survivor = np.where(valid_by_time[init], sic_by_time[init], 0.0)
        for drift in selected:
            end = drift[1]
            if end not in sic_by_time:
                raise ValueError(f"no SIC record at decoded drift end {end}")
            transported = advect_forward(survivor, x, y, drift)
            observed, valid = sic_by_time[end], valid_by_time[end]
            survivor = np.where(valid, np.minimum(np.maximum(transported, 0.0), observed), 0.0)

        final_sic = sic_by_time[target]
        final_land, final_valid = land_by_time[target], valid_by_time[target]
        conc_2yi = np.where(final_valid, survivor, np.nan)
        conc_1yi = np.where(final_valid, final_sic - survivor, np.nan)
        conc_1yi = np.where(final_valid, np.maximum(conc_1yi, 0.0), np.nan)
        elapsed_years = float((target - init) / np.timedelta64(1, "D")) / P["year_days"]
        age = np.full(final_sic.shape, np.nan, dtype=np.float64)
        ice = final_valid & (final_sic > 0)
        age[final_valid & ~ice] = 0.0
        age[ice] = (conc_1yi[ice] * elapsed_years + conc_2yi[ice] * P["survivor_age_years"]) / final_sic[ice]
        status = np.where(final_land, 2, np.where(final_valid, 1, 3)).astype(np.int8)

        out = output_path("sea_ice_age_2020-10-01.nc")
        with netCDF4.Dataset(out, "w", format="NETCDF4") as ds:
            ds.createDimension("time", 1); ds.createDimension("y", len(y)); ds.createDimension("x", len(x))
            tv = ds.createVariable("time", "f8", ("time",)); tv.units = "seconds since 1970-01-01 00:00:00 UTC"
            tv.calendar = "standard"; tv.standard_name = "time"; tv.axis = "T"
            target_py = datetime.fromisoformat(P["target_time"].replace("Z", "+00:00"))
            tv[:] = target_py.timestamp()
            xv = ds.createVariable("x", "f4", ("x",)); yv = ds.createVariable("y", "f4", ("y",))
            xv[:] = mesh["x"]; yv[:] = mesh["y"]
            for v, axis, name in ((xv, "X", "projection_x_coordinate"), (yv, "Y", "projection_y_coordinate")):
                v.units = "m"; v.axis = axis; v.standard_name = name
            crs = ds.createVariable("Lambert_Azimuthal_Equal_Area", "i4")
            crs.assignValue(0)
            crs.grid_mapping_name = str(mesh["grid_mapping_name"])
            crs.latitude_of_projection_origin = float(mesh["latitude_of_projection_origin"])
            crs.longitude_of_projection_origin = float(mesh["longitude_of_projection_origin"])
            crs.false_easting = 0.0; crs.false_northing = 0.0
            crs.semi_major_axis = 6378137.0; crs.inverse_flattening = 298.257223563
            for name, data, units, long_name in (
                ("sea_ice_age", age, "years", "concentration-weighted bounded sea ice age"),
                ("conc_1yi", conc_1yi, "1", "fractional concentration of ice formed after 2020-09-15 minimum"),
                ("conc_2yi", conc_2yi, "1", "fractional concentration of ice surviving from 2020-09-15 minimum")):
                v = ds.createVariable(name, "f4", ("time", "y", "x"), fill_value=np.float32(np.nan),
                                      zlib=True, complevel=4)
                v[0] = data.astype(np.float32); v.units = units; v.long_name = long_name
                v.grid_mapping = "Lambert_Azimuthal_Equal_Area"; v.coordinates = "time y x"
                if name.startswith("conc_"): v.valid_min = np.float32(0); v.valid_max = np.float32(1)
            sv = ds.createVariable("status_flag", "i1", ("time", "y", "x"), zlib=True, complevel=4)
            sv[0] = status; sv.long_name = "product cell status"; sv.flag_values = np.array([1,2,3], dtype=np.int8)
            sv.flag_meanings = "nominal land invalid"; sv.grid_mapping = "Lambert_Azimuthal_Equal_Area"
            ds.Conventions = "CF-1.8, ACDD-1.3"
            ds.title = "Bounded Arctic sea-ice-age transition, 15 September to 1 October 2020"
            ds.source = "OSI SAF OSI-455 daily sea-ice drift and SIC CDR v3.0 in public_a_open.tar.gz"
            ds.source_lineage = "Only the supplied local archive and article method description were used."
            ds.method = ("Daily 25 km equal-area conservative bilinear forward remapping of the initialized SIC "
                         "using decoded 75 km SID, nearest-filled across missing drift vectors, followed each day "
                         "by capping surviving concentration at decoded observed SIC. First-year concentration is "
                         "the exact non-negative residual of target SIC.")
            ds.age_definition = (f"Concentration-weighted age: ice formed after initialization is assigned the "
                                 f"{elapsed_years:.10f}-year transition duration (an upper-bound age), and the "
                                 f"surviving class is assigned {P['survivor_age_years']:.1f} year as a lower-bound "
                                 "representative age. The surviving class means second-year-or-older; older classes "
                                 "are not recovered. Valid open water has age zero.")
            ds.chronology = "Initialization 2020-09-15 12:00 UTC; 16 contiguous decoded 24 h SID bounds; target 2020-10-01 12:00 UTC."
            ds.mask_handling = ("Final SIC land/lake bits map to land; other finite target SIC cells are nominal; "
                                "missing non-land SIC is invalid. Numeric fields are NaN for land and invalid cells.")
            ds.drift_mask_handling = ("Missing drift components are nearest-neighbour filled on the 75 km grid "
                                      "before linear interpolation; edge queries are clipped to the drift-grid extent.")
            ds.interpretation = ("Conditional bounded transition product; not a direct observation of age and not "
                                 "evidence of long-term climate behaviour.")
            ds.history = "Created deterministically by workflow/stages/construct.py"

        output_path("construction_record.json").write_text(json.dumps({
            "initialization": str(init), "target": str(target), "transition_count": len(selected),
            "intervals": [[str(d[0]), str(d[1])] for d in selected],
            "elapsed_age_years": elapsed_years,
            "final_valid_cells": int(final_valid.sum()), "final_land_cells": int(final_land.sum()),
            "final_invalid_cells": int((~final_valid & ~final_land).sum())
        }, indent=2) + "\n")


if __name__ == "__main__":
    main()
