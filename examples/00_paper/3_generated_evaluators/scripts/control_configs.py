"""The control configuration of each dataset: data form, the files and variables to perturb, the
independent unit, the time axis, which families apply, and how secondary files follow the perturbed primary one.

    PYTHONPATH=. python -m examples.00_paper.3_generated_evaluators.scripts.control_configs   # -> examples/00_paper/3_generated_evaluators/data/validation_tests/controls/<key>.json

Written from the task request and the base product before any control is built. Families:
  constant      every value of a variable set to its mean over the product (categorical: the most common value or row)
  climatology   each unit's time mean (series and grids with a time axis)
  smooth        a strong moving mean along time (series) or space (grids)
  bias, noise, scale   added k * sd, added Gaussian k * sd, multiplied by a factor (sd: the variable over the product)
  time_shift    values moved by k steps along time within each unit
  space_shift   a grid moved by k cells
  drop_units    a share of the independent units removed (rows dropped; grid cells set to missing)
  reassign      a share of the units take the whole record of another unit (categorical tables; keeps rows consistent)
  flip          a share of the flags inverted
  input_copy    a variable of the task's input of the same quantity used as the product (a naive construction)
Strengths (weak, medium, strong): bias and noise 0.1, 0.5, 2 sd; scale 1.02, 1.1, 1.5; time_shift 1, 3, 12 steps;
space_shift 1, 3, 10 cells; drop_units, reassign and flip 0.1, 0.3, 0.7; monthly series shift by 1, 3, 6 months (12
would return the same season). Held-out controls use the midpoints (0.3 and 1 sd; 1.05 and 1.25; 2 and 6 steps or
cells, 2 and 5 months; 0.2 and 0.5) and another seed.
Invariance controls: the product rewritten as read; the primary variables stored at single precision; an attribute
added (NetCDF, GeoTIFF, GeoPackage); rows shuffled only where the task fixes no order."""
from __future__ import annotations

import json

from .config import ROOT, TESTS

CONT = ["constant", "bias", "noise", "scale", "drop_units"]
SERIES = CONT + ["climatology", "smooth", "time_shift"]
GRID = SERIES + ["space_shift"]

BEACH_TILES = sorted(p.name[len("deltadtm_v1_1_native1as_"):] for p in
                     (ROOT / "examples/00_paper/cases/beach_topo/data/input/deltadtm_target_tiles").glob("*.tif"))

CONFIGS = {
    "beach_topo": {"form": "grid", "unit": "beach cell", "nodata": -9999,
                   "primary": {"files": BEACH_TILES, "variables": {"elevation": "m (EGM2008)"}},
                   "families": CONT + ["smooth", "input_copy"], "smooth": "5 x 5 cells",
                   "only": "the DeltaDTM-void beach cells (the reconstruction); the DeltaDTM-valid cells keep the task "
                           "input's values, as the request requires",
                   "secondary": {"run_report.json": "unchanged"},
                   "input_copy": {"source": "the DeltaDTM of the task input", "variable": "DeltaDTM", "as": "elevation",
                                  "note": "each void beach cell takes the DeltaDTM of the nearest valid beach cell of "
                                          "its tile (the backshore carried seaward): no label or feature used"},
                   "held_out": "each void beach cell takes the median ICESat-2 label of its tile (of all labels where "
                               "the tile has none): no feature used"},
    "barium": {"form": "points", "unit": "sample_id",
               "primary": {"file": "product.parquet", "variables": {"barium_nmol_kg": "nmol kg-1"}},
               "families": CONT + ["input_copy"], "clip_min": 0.0,
               "secondary": {"ba_star_nmol_kg": "shifted by the same change as barium (Ba* is barium minus a linear "
                                                "function of silicate)",
                             "barite_saturation": "scaled by the ratio of new to old barium (proportional to [Ba])"},
               "input_copy": {"source": "the WOA18 silicate of the task input at each key", "variable": "i_an",
                              "as": "barium_nmol_kg",
                              "note": "the article's Ba-Si relation (Ba = 0.54 Si + 39.3): no regression on the "
                                      "training data"},
               "held_out": "each key takes the mean barium of its depth level (no horizontal structure)"},
    "bec": {"form": "points", "unit": "query_id",
            "primary": {"file": "bec_southern_ocean_sss_corrected.parquet", "variables": {"corrected_sss_psu": "psu"}},
            "families": CONT,
            "note": "no input-copy baseline: the task input's author_sss equals the author product value by value (prior "
                    "check), so a copy is the author product itself, at author level by definition"},
    "engps": {"form": "station_series", "unit": "station", "time": "timestamp_utc",
              "primary": {"file": "engps_iwv_product.csv", "variables": {"iwv_kg_m2": "kg m-2"}},
              "families": SERIES, "smooth": "1 day per station",
              "fixed": ["ztd_mm", "ztd_sigma_mm", "era5_zhd_mm", "era5_tm_k", "qc_flag"]},
    "frednet": {"form": "points", "unit": "station_id",
                "primary": {"file": "velocity_estimates.csv",
                            "variables": {"north_mm_per_year": "mm/yr", "east_mm_per_year": "mm/yr", "up_mm_per_year": "mm/yr"}},
                "families": CONT, "secondary": {"method.json": "copied unchanged"}},
    "fluxnet_et": {"form": "station_series", "unit": "site_id", "time": "date",
                   "primary": {"file": "daily_le_prolonged.csv.gz", "variables": {"le_w_m2": "W m-2"}},
                   "families": SERIES + ["input_copy"], "smooth": "31 days per site",
                   "climatology": "day-of-year mean per site",
                   "input_copy": {"source": "the training labels of the task input (2000-2014)",
                                  "variable": "le_training_w_m2", "as": "le_w_m2",
                                  "note": "each site's day-of-year mean of its training labels: no predictor used"}},
    "g3p": {"form": "grid", "unit": "cell", "time": "time", "space": ["lat", "lon"],
            "primary": {"file": "reconstructed_gwsa_g3p_200204_202309_monthly_05_degree.nc", "variables": {"gwsa": "mm"}},
            "families": GRID + ["input_copy"], "smooth": "5 x 5 cells",
            "input_copy": {"source": "TWS component (task input)", "variable": "tws", "as": "gwsa",
                           "note": "total water storage taken as groundwater: no component removed"},
            "fixed": ["land_fraction", "uncertainty"]},
    "gcnet": {"form": "station_series", "unit": "station_id", "time": "timestamp",
              "primary": {"file": "gcnet_multistation_hourly.csv",
                          "variables": {"TA2": "degC", "P": "hPa", "RH1": "%", "VW2": "m s-1", "DW2": "degree"}},
              "families": SERIES, "smooth": "1 day per station", "circular": ["DW2"]},
    "geofon": {"form": "catalogue", "unit": "id",
               "primary": {"file": "energy-magnitude.csv", "variables": {"Me": "magnitude"}},
               "families": ["constant", "bias", "noise", "drop_units", "input_copy"],
               "input_copy": {"source": "the event's moment magnitude (column magnitude, Mw)", "variable": "magnitude", "as": "Me",
                              "note": "Mw taken as the energy magnitude"},
               "secondary": {"station-energy-magnitude.csv": "station_energy_magnitude shifted by the same per-event change as Me; rows of dropped events removed"}},
    "lakes": {"form": "polygons", "unit": "lake_id", "time": "year",
              "primary": {"file": "greenland_lake_annual_inventory.gpkg", "variables": {"area_km2": "km2"}},
              "families": ["noise", "scale", "drop_units"],
              "geometry": "polygons scaled about their centroid by the square root of the area factor; area_km2 recomputed "
                          "from the geometry (the product requires geometry-derived areas); noise: one log-normal area "
                          "factor per lake with sigma k / 2",
              "secondary": {"greenland_lake_area_change.csv": "recomputed from the perturbed inventory: lakes in at least two years, OLS slope of area on year, larger or smaller where |slope| >= 0.05 km2/yr (the base product's threshold), else stable"},
              "note": "constant and climatology do not apply to an inventory; a shift of years leaves the required year "
                      "support (2016-2023) and is a format error, not a degradation; no precision control (areas derive "
                      "from the geometry)"},
    "lucas": {"form": "points", "unit": "point_id",
              "primary": {"file": "lucas_crop_sequence_2012_2018.csv",
                          "record": ["lc1_2012", "lc1_2015", "lc1_2018", "cereals", "corn", "rapeseed", "sunflower", "pulses",
                                     "root_crops", "forage_legumes", "temporary_grasslands", "crop_sequence_type"]},
              "families": ["constant", "reassign", "drop_units"],
              "constant": "every point takes the most common record",
              "fixed": ["point_id", "nuts0", "nuts2", "nuts3", "latitude", "longitude"]},
    "nh_swe": {"form": "station_series", "unit": "the station (one)", "time": "date",
               "primary": {"file": "nh_swe_kuhtai.csv.gz", "variables": {"swe_mm": "mm"}},
               "families": SERIES, "smooth": "31 days", "climatology": "day-of-year mean", "drop_units": "days set to missing",
               "clip_min": 0.0},
    "oxygen_qc": {"form": "profiles", "unit": "profile_id and level_index",
                  "primary": {"file": "qc_flags.csv", "flags": ["qc_1", "qc_2", "qc_3", "qc_4", "qc_5", "qc_6", "qc_7", "qc_8",
                                                                "qc_9", "qc_10", "iap_bad"]},
                  "families": ["constant", "flip", "drop_units"],
                  "constant": "all levels good (0) and, as a second control, all bad (1)",
                  "derived": "iap_bad = qc_2 or qc_3 or qc_4 or qc_7 or qc_8 or qc_9 (the task's definition) after flipping",
                  "secondary": {"qc_summary.csv": "recomputed from the perturbed flags"}},
    "rea": {"form": "grid", "unit": "pixel", "time": "band (year 2001-2020)", "nodata": -9999,
            "primary": {"files": ["rea_sos_2001_2020.tif", "rea_eos_2001_2020.tif"], "variables": {"sos": "day of year", "eos": "day of year"}},
            "families": GRID, "smooth": "5 x 5 pixels", "secondary": {"rea_sos_uncertainty_2001_2020.tif": "unchanged",
                                                                     "rea_eos_uncertainty_2001_2020.tif": "unchanged",
                                                                     "rea_qflag_2001_2020.tif": "unchanged; 255 where a pixel is dropped"},
            "clip": [1, 366]},
    "sea_ice": {"form": "grid", "unit": "cell", "space": ["y", "x"],
                "primary": {"file": "sea_ice_age_2020-10-01.nc", "variables": {"conc_2yi": "1"}},
                "derived": "conc_1yi = (conc_1yi + conc_2yi of the base product) - conc_2yi, both clipped to [0, the total], "
                           "so that the classes still sum to the observed concentration",
                "families": CONT + ["smooth", "space_shift"], "smooth": "5 x 5 cells", "clip": [0.0, 1.0],
                "fixed": ["sea_ice_age", "status_flag", "Lambert_Azimuthal_Equal_Area"]},
    "spei12": {"form": "grid", "unit": "cell", "time": "time", "space": ["latitude", "longitude"],
               "primary": {"file": "spei12.nc", "variables": {"spei12": "1"}},
               "families": GRID, "smooth": "3 x 3 cells"},
    "twstore": {"form": "grid", "unit": "cell", "time": "time", "space": ["lat", "lon"],
                "primary": {"file": "twstore_monthly_1984_2020.nc", "variables": {"twsa": "mm"}},
                "families": GRID, "smooth": "5 x 5 cells",
                "fixed": ["valid_land", "region_id", "superregion_id", "cell_id", "cell_area", "twsa_variance"]},
    "visea": {"form": "points", "unit": "site", "time": "time (one day)",
              "primary": {"file": "visea_et.nc", "variables": {"et": "mm d-1"}},
              "families": CONT, "clip_min": 0.0, "fixed": ["site_id", "igbp", "latitude", "longitude"]},
}
# a simple method per data form for the held-out controls only, never seen by a generation session
HELD_OUT_METHOD = {
    "points": "each unit takes the value of its nearest other unit (by coordinates where given, else by order)",
    "station_series": "each station takes the series of another station (cyclic order)",
    "grid": "inverse-distance interpolation from a regular 1-in-4 subsample of the cells",
    "catalogue": "each event takes the median value of all events",
    "profiles": "flags of one profile copied to the other",
    "polygons": "each year's inventory replaced by the previous year's",
}


# exemptions decided in the prior check: checks the data or the product's definition cannot support;
# they apply to the hand-written and the generated evaluators alike
EXEMPTIONS = {
    "oxygen_qc": {"controls": ["constant"], "reason": "the public set's bad levels fall under checks that need a local "
                  "climatology the task does not supply: all-good flags reach the ceiling 0.6; detection is not assessable"},
    "g3p": {"families": ["bias"], "reason": "the product is an anomaly: each cell's time mean is a convention the article "
            "removes before comparison, so a constant bias is not observable"},
    "twstore": {"families": ["bias", "noise"], "controls": ["smooth"],
                "reason": "an anomaly product whose effective resolution is a few hundred kilometres (article): a constant "
                          "bias is removed by definition, and cell-scale noise and a 5 x 5 cell (about 250 km) smoothing lie "
                          "below the resolution the product resolves"},
}


def main() -> None:
    out = TESTS / "controls"
    out.mkdir(parents=True, exist_ok=True)
    for case, cfg in CONFIGS.items():
        ex = EXEMPTIONS.get(case, {})
        cfg = {"case": case, **{k: v for k, v in cfg.items() if k != "held_out"},
               "held_out_method": cfg.get("held_out", HELD_OUT_METHOD[cfg["form"]]),
               "exemptions": {"families": ex.get("families", []), "controls": ex.get("controls", []),
                              "reason": ex.get("reason", "")}}
        (out / f"{case}.json").write_text(json.dumps(cfg, indent=1) + "\n")
    print(len(CONFIGS), "configurations ->", out)


if __name__ == "__main__":
    main()
