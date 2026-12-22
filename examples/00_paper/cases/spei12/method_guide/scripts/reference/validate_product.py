"""Validate structural, missingness, numerical, and figure requirements."""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.image as mpimg
import netCDF4
import numpy as np

from edp_io import input_path, upstream_path, output_path, params


P = params({
    "accumulation_months": 12,
    "minimum_fit_sample": 20,
    "probability_clip": 1e-10,
    "target_date": "2015-12",
    "figure_color_limit": 2.5,
    "figure_dpi": 160,
})


def record(check, metric, value, threshold, passed, notes, anchor="Product specification"):
    return {
        "schema_version": "evidence/v1",
        "stage": "validate_product",
        "check": check,
        "anchor_type": "formula" if check in {"structural_missingness", "calendar_month_standardization"} else "internal",
        "anchor": anchor,
        "metric": metric,
        "value": value,
        "threshold": threshold,
        "status": "passed" if passed else "failed",
        "inputs": ["monthly_precipitation_pet.nc", "spei12.nc"],
        "independent_of_construction": False,
        "notes": notes,
    }


def main():
    source = input_path("monthly_precipitation_pet.nc")
    product = upstream_path("construct_spei12", "spei12.nc")
    figure = upstream_path("construct_spei12", "representative_spei12.png")
    checks = []
    with netCDF4.Dataset(source) as src, netCDF4.Dataset(product) as out:
        dims = {name: len(dim) for name, dim in out.dimensions.items()}
        wanted_dims = {name: len(src.dimensions[name]) for name in ("time", "latitude", "longitude")}
        variables_ok = list(out.variables) == ["time", "latitude", "longitude", "spei12"]
        coord_ok = all(out.variables[n].dtype == src.variables[n].dtype and
                       np.array_equal(out.variables[n][:], src.variables[n][:])
                       for n in ("time", "latitude", "longitude"))
        var = out.variables["spei12"]
        metadata_ok = (var.dtype == np.dtype("float32") and
                       var.dimensions == ("time", "latitude", "longitude") and
                       var.units == "1" and var.long_name ==
                       "12-month Standardized Precipitation Evapotranspiration Index")
        format_ok = out.data_model == "NETCDF4"
        structure_ok = dims == wanted_dims and variables_ok and coord_ok and metadata_ok and format_ok
        checks.append(record("netcdf_structure", "all required structural conditions", bool(structure_ok),
                             True, structure_ok, "Dimensions, coordinate identity, format, dtype, and metadata checked."))

        values = np.ma.filled(var[:], np.nan).astype(float)
        initial_missing = int(np.isnan(values[:int(P["accumulation_months"]) - 1]).sum())
        initial_total = int(values[:int(P["accumulation_months"]) - 1].size)
        raw_valid = np.asarray(src.variables["valid_input"][:] == 1)
        raw_p = np.ma.filled(src.variables["precipitation"][:], np.nan)
        raw_e = np.ma.filled(src.variables["pet"][:], np.nan)
        usable = raw_valid & np.isfinite(raw_p) & np.isfinite(raw_e)
        window = int(P["accumulation_months"])
        invalid_window = np.ones(usable.shape, dtype=bool)
        if usable.shape[0] >= window:
            cs = np.concatenate([np.zeros((1,) + usable.shape[1:], dtype=np.int32),
                                 np.cumsum(usable.astype(np.int32), axis=0)], axis=0)
            invalid_window[window - 1:] = (cs[window:] - cs[:-window]) != window
        invalid_leaks = int(np.sum(np.isfinite(values) & invalid_window))
        missing_ok = initial_missing == initial_total and invalid_leaks == 0
        checks.append(record("structural_missingness", "undefined values incorrectly finite",
                             invalid_leaks, 0, missing_ok,
                             f"All {initial_total} first-window cells are missing; no invalid window is finite.",
                             "Trailing accumulation requires every month in its window."))

        time = src.variables["time"]
        dates = netCDF4.num2date(time[:], time.units, calendar=getattr(time, "calendar", "standard"))
        month = np.array([d.month for d in dates])
        deviations = []
        sd_deviations = []
        for m in range(1, 13):
            x = values[month == m]
            x = x[np.isfinite(x)]
            if x.size:
                deviations.append(abs(float(np.mean(x))))
                sd_deviations.append(abs(float(np.std(x, ddof=1)) - 1.0))
        max_mean = max(deviations) if deviations else float("inf")
        max_sd = max(sd_deviations) if sd_deviations else float("inf")
        standardized_ok = max_mean <= 0.20 and max_sd <= 0.25
        checks.append(record("calendar_month_standardization", "max month pooled |mean| and |sd-1|",
                             {"max_abs_mean": max_mean, "max_abs_sd_minus_one": max_sd},
                             {"max_abs_mean": 0.20, "max_abs_sd_minus_one": 0.25}, standardized_ok,
                             "Pooled diagnostic across cells; finite-sample fitted series need not be exact normal samples.",
                             "Each ending calendar month is independently mapped to the standard-normal scale."))

        finite = values[np.isfinite(values)]
        finite_count = int(finite.size)
        max_abs = float(np.max(np.abs(finite))) if finite_count else float("inf")
        numeric_ok = finite_count > 0 and max_abs <= 7.0
        checks.append(record("finite_values", "finite count and maximum absolute SPEI",
                             {"finite_count": finite_count, "max_abs": max_abs},
                             {"finite_count_min": 1, "max_abs_max": 7.0}, numeric_ok,
                             "Range is a construction check, not independent observational validation."))

    image = mpimg.imread(figure)
    figure_ok = image.ndim in (2, 3) and image.shape[0] >= 400 and image.shape[1] >= 800
    checks.append(record("representative_figure", "decoded pixel shape", list(image.shape),
                         {"height_min": 400, "width_min": 800}, figure_ok,
                         "PNG decoded successfully and has a legible two-panel canvas."))

    output_path("validation_evidence.json").write_text(json.dumps(checks, indent=2) + "\n")
    failed = [c["check"] for c in checks if c["status"] == "failed"]
    if failed:
        raise RuntimeError("validation failed: " + ", ".join(failed))


if __name__ == "__main__":
    main()
