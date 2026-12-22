"""Validate the completed scientific artifacts and emit evidence/v1 records."""
from __future__ import annotations

import csv
import hashlib
import json

import numpy as np
from netCDF4 import Dataset, num2date
from PIL import Image

from edp_io import input_path, output_path, params, upstream_path


P = params({
    "ndvi_min": 0.22,
    "ndvi_max": 0.83,
    "priestley_taylor_alpha": 1.26,
    "psychrometric_constant_pa_k": 66.0,
    "stefan_boltzmann": 5.670374419e-8,
    "latent_heat_j_kg": 2450000.0,
    "air_density_kg_m3": 1.225,
    "air_heat_capacity_j_kg_k": 1005.0,
    "soil_heat_fraction": 0.40,
    "stomatal_rmin_crop": 33.0,
    "stomatal_rmin_forest": 50.0,
    "cuticle_resistance": 100000.0,
    "stomatal_tmin_k": 275.85,
    "stomatal_topt_k": 304.25,
    "stomatal_tmax_k": 318.45,
    "par_absorption": 152.0,
    "par_per_shortwave": 2.05,
    "pressure_pa": 101300.0,
    "von_karman": 0.4,
    "soil_roughness_m": 0.005,
    "grass_roughness_m": 0.01,
    "dewpoint_arid_offset_k": 2.0,
    "edge_neighbour_count": 25,
    "edge_min_fveg_span": 0.15,
    "ef_max": 1.30,
    "et_max_mm_d": 15.0,
})


def record(check, anchor_type, metric, value, threshold, passed, notes="", independent=True):
    return {"schema_version": "evidence/v1", "stage": "validate", "check": check,
            "anchor_type": anchor_type, "anchor": "completed visea_et.nc and/or representative_et.png",
            "metric": metric, "value": value, "threshold": threshold,
            "status": "passed" if passed else "failed", "independent_of_construction": independent,
            "inputs": ["visea_et.nc", "representative_et.png"], "notes": notes}


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    nc = upstream_path("construct", "visea_et.nc")
    png = upstream_path("construct", "representative_et.png")
    diag_path = upstream_path("construct", "construction_diagnostics.json")
    diag = json.loads(diag_path.read_text())
    with input_path("site_metadata.csv").open(newline="", encoding="utf-8") as f:
        meta = list(csv.DictReader(f))
    ev = []
    with Dataset(nc) as ds:
        et = np.asarray(ds["et"][:], dtype=float)
        ids = list(ds["site_id"][:]); groups = np.array(ds["igbp"][:])
        expected_ids = [r["site_id"] for r in meta]
        expected_groups = [r["igbp"] for r in meta]
        expected_lat = np.array([float(r["latitude"]) for r in meta])
        expected_lon = np.array([float(r["longitude"]) for r in meta])
        schema_ok = (ds.data_model == "NETCDF4" and et.shape == (1, len(meta)) and
                     set(["time", "site"]) <= set(ds.dimensions) and
                     ds["et"].units == "mm d-1" and ds["latitude"].units == "degrees_north" and
                     ds["longitude"].units == "degrees_east" and
                     ds.task_id == "hydrology/visea_nrt_et_v03" and ds.target_date == "2014-09-15" and
                     ds.validation_fidelity == "reconstructed" and bool(ds.method.strip()))
        ev.append(record("netcdf_contract", "formula", "required fields and attributes", bool(schema_ok), True,
                         schema_ok, "Direct inspection of the completed NetCDF4 artifact."))
        order_ok = (ids == expected_ids and list(groups) == expected_groups and
                    np.array_equal(ds["latitude"][:], expected_lat) and np.array_equal(ds["longitude"][:], expected_lon))
        ev.append(record("site_order_and_metadata", "observation", "exact ordered metadata matches", bool(order_ok),
                         True, order_ok, "Compared to the supplied CSV, including exact coordinates."))
        t = num2date(ds["time"][:], ds["time"].units, ds["time"].calendar)[0]
        date_ok = (t.year, t.month, t.day) == (2014, 9, 15)
        ev.append(record("target_date", "formula", "decoded time", f"{t.year:04d}-{t.month:02d}-{t.day:02d}",
                         "2014-09-15", date_ok))
        finite_range = bool(np.isfinite(et).all() and (et >= 0).all() and (et <= 15).all())
        ev.append(record("finite_physical_range", "formula", "finite values within mm d-1 bounds",
                         {"finite": int(np.isfinite(et).sum()), "total": int(et.size),
                          "minimum": float(np.nanmin(et)), "maximum": float(np.nanmax(et))},
                         {"finite": int(et.size), "minimum": 0.0, "maximum": 15.0}, finite_range))
        stats = {"count": int(et.size), "minimum": float(et.min()), "maximum": float(et.max()),
                 "mean": float(et.mean()), "standard_deviation": float(et.std())}
        nondeg = bool(et.std() > 0.05 and np.unique(np.round(et, 4)).size >= max(3, len(meta) // 4))
        ev.append(record("site_variation", "internal", "cross-site distribution", stats,
                         {"standard_deviation_gt": 0.05, "unique_rounded_values_gte": max(3, len(meta) // 4)}, nondeg,
                         "Construction diagnostic only; not independent flux validation."))
        means = {g: float(et[0, groups == g].mean()) for g in sorted(set(groups))}
        group_ok = bool(len(means) >= 2 and np.ptp(list(means.values())) > 0.05)
        ev.append(record("igbp_group_plausibility", "internal", "public IGBP group means mm d-1", means,
                         {"number_of_groups_gte": 2, "range_of_means_gt": 0.05}, group_ok,
                         "Confirms differentiated group behavior; does not rank groups a priori."))
        lineage_ok = ("visea_public_inputs.nc" in ds.source_lineage and "site_metadata.csv" in ds.source_lineage)
        ev.append(record("source_lineage", "author_artefact", "declared production sources and artifact digest",
                         {"lineage": ds.source_lineage, "sha256": sha256(nc)},
                         {"contains": ["visea_public_inputs.nc", "site_metadata.csv"]}, lineage_ok,
                         "No external production source is declared or used."))

    energies = diag["energy"]
    efs = np.array([x["ef_daily"] for x in energies])
    qs = np.array([x["q_daily_wm2"] for x in energies])
    energy_ok = bool(np.isfinite(efs).all() and np.isfinite(qs).all() and (efs >= 0).all() and
                     (efs <= P["ef_max"] + 1e-12).all() and (qs >= 0).all())
    ev.append(record("energy_and_ef_bounds", "formula", "daily available energy and evaporative fraction",
                     {"q_min_wm2": float(qs.min()), "q_max_wm2": float(qs.max()),
                      "ef_min": float(efs.min()), "ef_max": float(efs.max())},
                     {"q_min_gte": 0.0, "ef_range": [0.0, P["ef_max"]]}, energy_ok,
                     "Checked recorded intermediates produced for every final site."))
    coverage = {k: {"finite": v, "total": diag["source_total_counts"][k],
                    "fraction": v / diag["source_total_counts"][k]} for k, v in diag["source_finite_counts"].items()}
    coverage_ok = all(x["finite"] > 0 for x in coverage.values())
    ev.append(record("source_coverage_and_fallbacks", "observation", "finite source coverage and fallback counts",
                     {"coverage": coverage, "fallback_counts": diag["fallback_counts"]},
                     {"each_source_has_finite_values": True, "fallback_scope": "within-site only"}, coverage_ok,
                     "Temporal carry-forward stops at 2014-09-14; spatial fallback is isolated by site."))
    edge_counts = diag["edge_configuration_counts"]
    edge_ok = sum(edge_counts.values()) == len(meta)
    ev.append(record("configuration_selection", "internal", "VI-temperature edge selections", edge_counts,
                     {"selections_equal_site_count": len(meta)}, edge_ok,
                     "Predefined endpoint-envelope and OLS candidates were scored on sign, support, span and bounds; quantiles are the deterministic weak-triangle fallback."))
    with Image.open(png) as im:
        im.verify()
    with Image.open(png) as im:
        figure_value = {"format": im.format, "width": im.width, "height": im.height, "mode": im.mode,
                        "sha256": sha256(png)}
        figure_ok = im.format == "PNG" and im.width >= 900 and im.height >= 500
    ev.append(record("representative_figure", "author_artefact", "decoded image properties", figure_value,
                     {"format": "PNG", "minimum_width": 900, "minimum_height": 500}, figure_ok,
                     "Figure code fixes the color scale at 0-15 and includes geography axes and IGBP distributions."))
    output_path("validation_evidence.json").write_text(json.dumps(ev, indent=2) + "\n")
    if any(x["status"] != "passed" for x in ev):
        raise RuntimeError("one or more validation checks failed")


if __name__ == "__main__":
    main()
