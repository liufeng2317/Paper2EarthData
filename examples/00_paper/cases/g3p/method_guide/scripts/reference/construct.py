"""Construct GWSA from the supplied, already filtered G3P components."""
from __future__ import annotations

import csv
from datetime import datetime, timezone

import netCDF4 as nc
import numpy as np

from edp_io import input_path, output_path, params


P = params({
    "land_fraction_threshold": 0.5,
    "compression_level": 4,
    "latitude_chunk_size": 30,
})

FILES = {
    "tws": ("G3P/G3P_v1.12/TWS/tws_g3p_200204_202309_monthly_05_degree_costg_gravis.nc", "tws", "std_tws_grid"),
    "sws": ("G3P/G3P_v1.12/SWS/sws_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc", "sws", "std"),
    "swe": ("G3P/G3P_v1.12/SWE/swe_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc", "swe", "std"),
    "rzsm": ("G3P/G3P_v1.12/RZSM/rzsm_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc", "rzsm", "std"),
    "glacier": ("G3P/G3P_v1.12/Glacier/glacier_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc", "glacier", "std"),
}
MASK_FILE = "G3P/land_ocean_mask/land_ocean_mask_fraction_05deg_based_on_esa_150m_land_ocean_mask_without_greenland_antarctic_region.nc"


def month_keys(ds: nc.Dataset) -> list[tuple[int, int]]:
    t = ds.variables["time"]
    dates = nc.num2date(t[:], t.units, getattr(t, "calendar", "standard"),
                       only_use_cftime_datetimes=False, only_use_python_datetimes=True)
    return [(d.year, d.month) for d in dates]


def finite_array(variable, key):
    value = variable[key]
    if np.ma.isMaskedArray(value):
        return value.filled(np.nan).astype("f8", copy=False)
    return np.asarray(value, dtype="f8")


def main() -> None:
    datasets = {name: nc.Dataset(input_path(spec[0])) for name, spec in FILES.items()}
    mask_ds = nc.Dataset(input_path(MASK_FILE))
    try:
        tws = datasets["tws"]
        lat = np.asarray(tws.variables["lat"][:], dtype="f4")
        lon = np.asarray(tws.variables["lon"][:], dtype="f4")
        time = np.asarray(tws.variables["time"][:])
        mask_lat = np.asarray(mask_ds.variables["lat"][:], dtype="f4")
        mask_lon = np.asarray(mask_ds.variables["lon"][:], dtype="f4")
        land_fraction = finite_array(mask_ds.variables["land_fraction"], np.s_[:, :])
        if land_fraction.shape != (lat.size, lon.size):
            raise ValueError("land mask grid differs from TWS grid")
        if np.array_equal(lat, mask_lat[::-1]):
            land_fraction = land_fraction[::-1, :]
            mask_alignment = "latitude reversed to match north-to-south component grid"
        elif np.array_equal(lat, mask_lat):
            mask_alignment = "coordinates already aligned"
        else:
            raise ValueError("land mask latitude coordinates cannot be aligned to TWS")
        if not np.array_equal(lon, mask_lon):
            raise ValueError("land mask longitude coordinates differ from TWS")

        keys = {name: month_keys(ds) for name, ds in datasets.items()}
        lookup = {name: {key: i for i, key in enumerate(values)} for name, values in keys.items()}
        target_keys = keys["tws"]
        for name, ds in datasets.items():
            if not (np.array_equal(lat, ds.variables["lat"][:]) and
                    np.array_equal(lon, ds.variables["lon"][:])):
                raise ValueError(f"{name} grid differs from TWS grid")
            missing = sorted(set(target_keys) - set(keys[name]))
            if missing:
                raise ValueError(f"{name} lacks target months: {missing[:5]}")
            units = getattr(ds.variables[FILES[name][1]], "units", "")
            if units.lower() != "mm":
                raise ValueError(f"{name} storage units are {units!r}, expected 'mm'")

        out_path = output_path("reconstructed_gwsa_g3p_200204_202309_monthly_05_degree.nc")
        out = nc.Dataset(out_path, "w", format="NETCDF4")
        try:
            out.createDimension("time", len(time))
            out.createDimension("lat", len(lat))
            out.createDimension("lon", len(lon))
            tv = out.createVariable("time", tws.variables["time"].dtype, ("time",))
            yv = out.createVariable("lat", "f4", ("lat",))
            xv = out.createVariable("lon", "f4", ("lon",))
            lf = out.createVariable("land_fraction", "f4", ("lat", "lon"), zlib=True,
                                    complevel=P["compression_level"], fill_value=np.float32(np.nan))
            chunks = (1, min(P["latitude_chunk_size"], len(lat)), min(180, len(lon)))
            kwargs = dict(zlib=True, complevel=P["compression_level"], shuffle=True,
                          chunksizes=chunks, fill_value=np.float32(np.nan))
            gv = out.createVariable("gwsa", "f4", ("time", "lat", "lon"), **kwargs)
            uv = out.createVariable("uncertainty", "f4", ("time", "lat", "lon"), **kwargs)
            tv[:] = time
            yv[:] = lat
            xv[:] = lon
            lf[:] = land_fraction.astype("f4")
            for attr in ("standard_name", "units", "calendar", "axis"):
                if hasattr(tws.variables["time"], attr):
                    setattr(tv, attr, getattr(tws.variables["time"], attr))
            yv.setncatts({"standard_name": "latitude", "long_name": "latitude", "units": "degrees_north", "axis": "Y"})
            xv.setncatts({"standard_name": "longitude", "long_name": "longitude", "units": "degrees_east", "axis": "X"})
            lf.setncatts({"standard_name": "land_area_fraction", "units": "1", "valid_min": 0.0, "valid_max": 1.0})
            gv.setncatts({
                "standard_name": "groundwater_storage_anomaly",
                "long_name": "reconstructed groundwater storage anomaly",
                "units": "mm",
                "formula": "TWSA - SWSA - SWEA - RZSMA - glacier_mass_anomaly",
                "component_filtering": "Supplied WSC inputs already carry the 250-km Gaussian filtering; no second filter applied",
            })
            uv.setncatts({
                "long_name": "propagated groundwater storage anomaly standard uncertainty",
                "units": "mm",
                "formula": "sqrt(std_tws_grid^2 + std_sws^2 + std_swe^2 + std_rzsm^2 + std_glacier^2)",
            })
            out.setncatts({
                "title": "Independently reconstructed G3P-comparable groundwater storage anomaly",
                "Conventions": "CF-1.8",
                "source": "Residual of supplied G3P v1.12 component products; official GWSA not used in construction",
                "method_reference": "input/article.md, equations 1 and 7 and sections 2.3.1-2.3.5",
                "land_mask": f"land_fraction > {P['land_fraction_threshold']}; supplied mask excludes Greenland and Antarctica",
                "land_mask_alignment": mask_alignment,
                "history": f"created {datetime.now(timezone.utc).isoformat()} by workflow/stages/construct.py",
            })

            land = land_fraction > P["land_fraction_threshold"]
            for ti, key in enumerate(target_keys):
                for y0 in range(0, len(lat), P["latitude_chunk_size"]):
                    y1 = min(y0 + P["latitude_chunk_size"], len(lat))
                    sl = np.s_[y0:y1, :]
                    result = finite_array(tws.variables[FILES["tws"][1]], np.s_[ti, y0:y1, :])
                    variance = finite_array(tws.variables[FILES["tws"][2]], np.s_[ti, y0:y1, :]) ** 2
                    valid = np.isfinite(result) & np.isfinite(variance)
                    for name in ("sws", "swe", "rzsm", "glacier"):
                        ci = lookup[name][key]
                        value = finite_array(datasets[name].variables[FILES[name][1]], np.s_[ci, y0:y1, :])
                        std = finite_array(datasets[name].variables[FILES[name][2]], np.s_[ci, y0:y1, :])
                        result -= value
                        variance += std ** 2
                        valid &= np.isfinite(value) & np.isfinite(std)
                    valid &= land[sl]
                    gv[ti, y0:y1, :] = np.where(valid, result, np.nan).astype("f4")
                    uv[ti, y0:y1, :] = np.where(valid, np.sqrt(variance), np.nan).astype("f4")
        finally:
            out.close()

        inv_path = output_path("component_inventory.csv")
        with inv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["component", "variable", "uncertainty_variable", "units", "n_time", "first_month", "last_month", "target_months_missing", "grid", "filter_state"])
            writer.writeheader()
            for name, ds in datasets.items():
                k = keys[name]
                writer.writerow({
                    "component": name.upper(), "variable": FILES[name][1], "uncertainty_variable": FILES[name][2],
                    "units": getattr(ds.variables[FILES[name][1]], "units", ""), "n_time": len(k),
                    "first_month": f"{k[0][0]:04d}-{k[0][1]:02d}", "last_month": f"{k[-1][0]:04d}-{k[-1][1]:02d}",
                    "target_months_missing": len(set(target_keys) - set(k)), "grid": f"{len(lat)}x{len(lon)}",
                    "filter_state": "gravity-derived TWS filtering" if name == "tws" else "supplied 250-km Gaussian filtered",
                })
            writer.writerow({"component": "LAND_MASK", "variable": "land_fraction", "uncertainty_variable": "", "units": "1", "n_time": 0, "first_month": "", "last_month": "", "target_months_missing": 0, "grid": f"{len(lat)}x{len(lon)}", "filter_state": mask_alignment})
    finally:
        for ds in datasets.values():
            ds.close()
        mask_ds.close()


if __name__ == "__main__":
    main()
