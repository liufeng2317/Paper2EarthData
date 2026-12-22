"""Construct the tower-sampled VISEA daily ET product and review figure."""
from __future__ import annotations

import csv
import json
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from netCDF4 import Dataset, date2num

from edp_io import input_path, output_path, params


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

FOREST = {1, 2, 3, 4, 5}
ARID = {6, 7, 8, 9, 10, 16}


def finite(a):
    return np.asarray(np.ma.filled(a, np.nan), dtype=float)


def last_valid(a):
    """Last finite temporal value per pixel, never crossing a site boundary."""
    out = np.full(a.shape[1:], np.nan)
    for k in range(a.shape[0]):
        good = np.isfinite(a[k])
        out[good] = a[k][good]
    return out


def fill_sitewise(a, default, counts, key):
    """Fill a 3-D site/y/x state with its own site's median, then a fixed default."""
    z = a.copy()
    n_spatial = n_default = 0
    for s in range(z.shape[0]):
        bad = ~np.isfinite(z[s])
        if not bad.any():
            continue
        med = np.nanmedian(z[s])
        if np.isfinite(med):
            z[s][bad] = med
            n_spatial += int(bad.sum())
        else:
            z[s][bad] = default
            n_default += int(bad.sum())
    counts[key] = {"site_spatial_median": n_spatial, "fixed_physical_default": n_default}
    return z


def sat_vp_kpa(tc):
    return 0.6108 * np.exp(17.27 * tc / (tc + 237.3))


def slope_pa_k(tk):
    tc = tk - 273.15
    return 4098.0 * sat_vp_kpa(tc) / (tc + 237.3) ** 2 * 1000.0


def harmonic_mean(tday, tnight, hday, hnight):
    """Mean of a one-harmonic curve peaking at the daytime MODIS view."""
    c = np.cos(2.0 * np.pi * ((hnight - hday) % 24.0) / 24.0)
    den = max(1.0 - c, 0.25)
    amp = np.clip((tday - tnight) / den, -20.0, 30.0)
    return float(np.clip(tday - amp, min(tday, tnight) - 3.0, max(tday, tnight) + 3.0))


def extraterrestrial_mean_wm2(lat_deg, doy=258):
    phi = np.deg2rad(lat_deg)
    dr = 1.0 + 0.033 * np.cos(2.0 * np.pi * doy / 365.0)
    dec = 0.409 * np.sin(2.0 * np.pi * doy / 365.0 - 1.39)
    x = np.clip(-np.tan(phi) * np.tan(dec), -1.0, 1.0)
    ws = np.arccos(x)
    ra_mj = (24.0 * 60.0 / np.pi) * 0.0820 * dr * (
        ws * np.sin(phi) * np.sin(dec) + np.cos(phi) * np.cos(dec) * np.sin(ws)
    )
    return max(ra_mj / 0.0864, 1.0)


def edge_candidates(fv, td, min_span):
    """Compare endpoint-envelope and OLS warm-edge definitions."""
    order = np.argsort(fv)
    f, t = fv[order], td[order]
    span = float(np.ptp(f))
    lo, hi = np.quantile(f, [0.25, 0.75])
    low_t = t[f <= lo]
    high_t = t[f >= hi]
    warm = float(np.nanquantile(low_t, 0.80))
    cold = float(np.nanquantile(high_t, 0.20))
    envelope = (cold, warm)
    if span > 1e-6:
        slope, intercept = np.polyfit(f, t, 1)
        ols = (float(intercept + slope), float(intercept))
    else:
        # Degenerate vegetation support cannot define a regression edge.
        ols = (float(np.nanmax(t)), float(np.nanmin(t)))

    def score(pair):
        c0, w0 = pair
        thermal = w0 - c0
        in_range = (np.nanmin(t) - 5 <= c0 <= np.nanmax(t) + 5 and
                    np.nanmin(t) - 5 <= w0 <= np.nanmax(t) + 8)
        return (2 if thermal > 0 else -4) + (2 if span >= min_span else -2) + (1 if in_range else -2)

    scores = [score(envelope), score(ols)]
    pick = int(np.argmax(scores))
    cold, warm = (envelope, ols)[pick]
    if span < min_span or warm <= cold + 0.5:
        cold = float(np.nanquantile(t, 0.15))
        warm = float(np.nanquantile(t, 0.85))
        pick = 2
    cold = float(np.clip(cold, np.nanmin(t) - 2, np.nanmax(t) + 2))
    warm = float(np.clip(max(warm, cold + 0.5), cold + 0.5, np.nanmax(t) + 8))
    return cold, warm, pick, span


def f_temp(tk, p):
    if tk <= p[0] or tk >= p[2]:
        return 0.02
    exponent = (p[2] - p[1]) / (p[1] - p[0])
    val = ((tk - p[0]) / (p[1] - p[0])) * ((p[2] - tk) / (p[2] - p[1])) ** exponent
    return float(np.clip(val, 0.02, 1.0))


def omega(delta, gamma, rc, ra):
    return 1.0 / (1.0 + gamma / (delta + gamma) * max(rc, 0.0) / max(ra, 1.0))


def omega_star(delta, gamma, ra, q, vpd_pa, rho, cp):
    rstar = (delta + gamma) * rho * cp * max(vpd_pa, 10.0) / (
        max(delta, 1.0) * gamma * max(q, 5.0)
    )
    return omega(delta, gamma, rstar, ra)


def calc_site(s, site_lat, target, lc_code, fveg, ndvi, lst_day, lst_night,
              day_hour, night_hour, emiss, albedo, ssrd, patch_lat, patch_lon, diagnostics):
    # Article specifies 5x5: choose the 25 nearest native pixels to the tower.
    d2 = (patch_lat - site_lat) ** 2 + (np.cos(np.deg2rad(site_lat)) * (patch_lon - target[1])) ** 2
    near = np.argsort(d2.ravel())[: int(P["edge_neighbour_count"])]
    f_near = fveg.ravel()[near]
    t_near = lst_day.ravel()[near]
    land_near = lc_code.ravel()[near] > 0
    ok = np.isfinite(f_near) & np.isfinite(t_near) & land_near
    if ok.sum() < 6:
        ok = np.isfinite(fveg.ravel()) & np.isfinite(lst_day.ravel()) & (lc_code.ravel() > 0)
        f_near, t_near = fveg.ravel(), lst_day.ravel()
        diagnostics["expanded_neighbourhood"] += 1
    ta_i, tmax_i, edge_pick, span = edge_candidates(f_near[ok], t_near[ok], P["edge_min_fveg_span"])
    diagnostics["edge_configuration_counts"][["endpoint_envelope", "ordinary_least_squares", "quantile_fallback"][edge_pick]] += 1
    diagnostics["fveg_span"].append(span)

    # Tower pixel is nearest native cell; all state and fallback remain within this site patch.
    ij = np.unravel_index(np.argmin(d2), d2.shape)
    fv = float(np.clip(fveg[ij], 0.0, 1.0))
    ts_i = float(lst_day[ij])
    tn = float(lst_night[ij])
    hd, hn = float(day_hour[ij]), float(night_hour[ij])
    eps_s = float(np.clip(emiss[ij], 0.85, 1.0))
    alb = float(np.clip(albedo[ij], 0.03, 0.70))
    code = int(lc_code[ij])
    if code < 0:
        code = 16

    ta_i = float(np.clip(ta_i, 220.0, 325.0))
    tmax_i = float(np.clip(max(tmax_i, ta_i + 0.5), ta_i + 0.5, 345.0))
    tsoil_i = ts_i if fv < 0.02 else (ts_i - fv * ta_i) / max(1.0 - fv, 0.02)
    tsoil_i = float(np.clip(tsoil_i, ta_i, tmax_i))
    ta_d = float(np.clip(harmonic_mean(ta_i, tn, hd, hn), 220.0, 325.0))
    ts_d = float(np.clip(harmonic_mean(ts_i, tn, hd, hn), 220.0, 330.0))
    tsoil_d = float(np.clip(ts_d if fv < 0.02 else (ts_d - fv * ta_d) / max(1.0 - fv, 0.02), ta_d, 335.0))

    rd_d = float(np.mean(np.clip(ssrd, 0.0, None)))
    hour_index = int(np.argmin(np.abs(np.arange(24) - hd)))
    rd_i = float(max(ssrd[hour_index], 1.0))
    ra_d = extraterrestrial_mean_wm2(site_lat)
    kt = float(np.clip(rd_d / ra_d, 0.0, 1.0))
    cloud = 1.0 - kt

    dew_k = min(tn, ta_d)
    if code in ARID:
        dew_k -= P["dewpoint_arid_offset_k"]
    ea_kpa = float(sat_vp_kpa(dew_k - 273.15))
    # Brutsaert's coefficient is dimensionally used with vapour pressure in hPa.
    eps_a = float(np.clip(1.24 * ((ea_kpa * 10.0) / ta_d) ** (1.0 / 7.0), 0.45, 1.0))
    lw_down_d = (1.0 + cloud) * eps_a * P["stefan_boltzmann"] * ta_d ** 4
    qveg_d = (1.0 - alb) * rd_d + lw_down_d - eps_s * P["stefan_boltzmann"] * ta_d ** 4
    qsoil_d = ((1.0 - P["soil_heat_fraction"]) * (1.0 - alb) * rd_d + lw_down_d
               - eps_s * P["stefan_boltzmann"] * tsoil_d ** 4)
    qveg_d, qsoil_d = max(qveg_d, 0.0), max(qsoil_d, 0.0)
    q_d = fv * qveg_d + (1.0 - fv) * qsoil_d

    # Instantaneous energy uses the target-day ERA5-Land hour nearest the carried MODIS view time.
    lw_down_i = (1.0 + cloud) * eps_a * P["stefan_boltzmann"] * ta_i ** 4
    qveg_i = max((1.0 - alb) * rd_i + lw_down_i - eps_s * P["stefan_boltzmann"] * ta_i ** 4, 5.0)
    qsoil_i = max((1.0 - P["soil_heat_fraction"]) * (1.0 - alb) * rd_i + lw_down_i
                  - eps_s * P["stefan_boltzmann"] * tsoil_i ** 4, 5.0)
    qsoil0_i = max((1.0 - P["soil_heat_fraction"]) * (1.0 - alb) * rd_i + lw_down_i
                   - eps_s * P["stefan_boltzmann"] * ta_i ** 4, 0.0)
    q_i = max(fv * qveg_i + (1.0 - fv) * qsoil_i, 5.0)

    di, dd, gamma = slope_pa_k(ta_i), slope_pa_k(ta_d), P["psychrometric_constant_pa_k"]
    vpd_i = max((sat_vp_kpa(ta_i - 273.15) - ea_kpa) * 1000.0, 10.0)
    vpd_d = max((sat_vp_kpa(ta_d - 273.15) - ea_kpa) * 1000.0, 10.0)
    rho, cp = P["air_density_kg_m3"], P["air_heat_capacity_j_kg_k"]
    ra_soil_i = np.clip(rho * cp * max(tmax_i - ta_i, 0.5) / qsoil_i, 5.0, 500.0)
    rtot_i = 107.0 / ((ta_i / 293.15) ** 1.75 * (101300.0 / P["pressure_pa"]))
    rc_soil_i = max(rtot_i - ra_soil_i, 1.0)
    ra_soil_d = np.clip(rho * cp * max(tmax_i - ta_i, 0.5) / max(qsoil_d, 5.0), 5.0, 500.0)
    rtot_d = 107.0 / ((ta_d / 293.15) ** 1.75 * (101300.0 / P["pressure_pa"]))
    rc_soil_d = max(rtot_d - ra_soil_d, 1.0)

    # Nishida wind chain (C7-C8) and land-cover-specific canopy aerodynamics (C4-C5).
    u1_soil = 1.0 / (0.0015 * ra_soil_i)
    shear = u1_soil * P["von_karman"] / np.log(1.0 / P["soil_roughness_m"])
    if code in FOREST:
        uveg = shear * np.log(50.0 / P["grass_roughness_m"]) / P["von_karman"]
        ra_veg_i = 1.0 / max(0.008 * uveg, 1e-4)
    else:
        uveg = shear * np.log(1.0 / P["grass_roughness_m"]) / P["von_karman"]
        ra_veg_i = 1.0 / max(0.003 * uveg, 1e-4)
    ra_veg_i = float(np.clip(ra_veg_i, 10.0, 1000.0))
    ra_veg_d = float(np.clip(ra_veg_i * np.sqrt(rd_i / max(rd_d, 1.0)), 10.0, 1000.0))
    rmin = P["stomatal_rmin_forest"] if code in FOREST else P["stomatal_rmin_crop"]
    f1_i = f_temp(ta_i, (P["stomatal_tmin_k"], P["stomatal_topt_k"], P["stomatal_tmax_k"]))
    f1_d = f_temp(ta_d, (P["stomatal_tmin_k"], P["stomatal_topt_k"], P["stomatal_tmax_k"]))
    f2_i = P["par_per_shortwave"] * rd_i / (P["par_per_shortwave"] * rd_i + P["par_absorption"])
    f2_d = P["par_per_shortwave"] * rd_d / (P["par_per_shortwave"] * rd_d + P["par_absorption"])
    rc_veg_i = 1.0 / (f1_i * f2_i / rmin + 1.0 / P["cuticle_resistance"])
    rc_veg_d = 1.0 / (f1_d * f2_d / rmin + 1.0 / P["cuticle_resistance"])

    base = P["priestley_taylor_alpha"] * di / (di + gamma * (1.0 + rc_veg_i / (2.0 * ra_veg_i)))
    dec_common = (dd / (dd + gamma)) * ((di + gamma) / di)
    corr_veg = dec_common * (omega_star(di, gamma, ra_veg_i, qveg_i, vpd_i, rho, cp) /
                             omega_star(dd, gamma, ra_veg_d, qveg_d, vpd_d, rho, cp)) * (
                             omega(dd, gamma, rc_veg_d, ra_veg_d) /
                             omega(di, gamma, rc_veg_i, ra_veg_i))
    ef_veg = float(np.clip(base * corr_veg, 0.0, P["ef_max"]))
    soil_base = ((tmax_i - tsoil_i) / max(tmax_i - ta_i, 0.5)) * (qsoil0_i / qsoil_i)
    corr_soil = dec_common * (omega_star(di, gamma, ra_soil_i, qsoil_i, vpd_i, rho, cp) /
                              omega_star(dd, gamma, ra_soil_d, qsoil_d, vpd_d, rho, cp)) * (
                              omega(dd, gamma, rc_soil_d, ra_soil_d) /
                              omega(di, gamma, rc_soil_i, ra_soil_i))
    ef_soil = float(np.clip(soil_base * corr_soil, 0.0, P["ef_max"]))

    if code == 0:
        ef = float(np.clip(P["priestley_taylor_alpha"] * dd / (dd + gamma), 0.0, P["ef_max"]))
        q_d = max((1.0 - alb) * rd_d + lw_down_d - eps_s * P["stefan_boltzmann"] * ts_d ** 4, 0.0)
    elif code == 15:
        ef = min(ef_soil, 0.15)  # frozen/snow surface: VISEA does not model sublimation well.
    else:
        ef = float(np.clip(fv * (qveg_i / q_i) * ef_veg + (1.0 - fv) * (qsoil_i / q_i) * ef_soil,
                           0.0, P["ef_max"]))
    et_raw = ef * q_d * 86400.0 / P["latent_heat_j_kg"]
    et = float(np.clip(et_raw, 0.0, P["et_max_mm_d"]))
    diagnostics["energy"].append({"q_daily_wm2": q_d, "ef_daily": ef, "et_raw_mm_d": et_raw,
                                  "fveg": fv, "ndvi": float(ndvi[ij]), "land_cover_code": code,
                                  "ta_daily_k": ta_d, "ts_daily_k": ts_d, "cloud_fraction": cloud})
    return et


def main():
    metadata = []
    with input_path("site_metadata.csv").open(newline="", encoding="utf-8") as f:
        metadata = list(csv.DictReader(f))
    counts = {}
    with Dataset(input_path("visea_public_inputs.nc")) as src:
        nsite = len(src.dimensions["site"])
        if len(metadata) != nsite:
            raise ValueError("site_metadata.csv and NetCDF site dimensions differ")
        if [r["site_id"] for r in metadata] != list(src["site_id"][:]):
            raise ValueError("site order differs between production inputs")
        raw_vars = ["lst_day", "lst_night", "day_view_time", "night_view_time", "emissivity_31",
                    "emissivity_32", "surface_reflectance_red", "surface_reflectance_nir",
                    "albedo_bsa_shortwave", "albedo_wsa_shortwave"]
        coverage = {v: int(np.isfinite(finite(src[v][:])).sum()) for v in raw_vars + ["ndvi_16day", "ssrd_hourly"]}
        totals = {v: int(np.prod(src[v].shape)) for v in raw_vars + ["ndvi_16day", "ssrd_hourly"]}
        state = {v: last_valid(finite(src[v][:])) for v in raw_vars}
        vi16 = last_valid(finite(src["ndvi_16day"][:]))
        red, nir = state["surface_reflectance_red"], state["surface_reflectance_nir"]
        ndvi_ref = np.where(np.isfinite(red + nir) & (np.abs(red + nir) > 1e-6), (nir - red) / (nir + red), np.nan)
        use_vi = ~np.isfinite(ndvi_ref)
        ndvi_ref[use_vi] = vi16[use_vi]
        counts["ndvi_16day_substitution"] = int(use_vi.sum())
        ndvi = fill_sitewise(ndvi_ref, P["ndvi_min"], counts, "ndvi")
        fveg = np.clip((ndvi - P["ndvi_min"]) / (P["ndvi_max"] - P["ndvi_min"]), 0.0, 1.0)
        lst_day = fill_sitewise(state["lst_day"], 290.0, counts, "lst_day")
        lst_night = fill_sitewise(state["lst_night"], 282.0, counts, "lst_night")
        day_hour = fill_sitewise(state["day_view_time"], 13.5, counts, "day_view_time")
        night_hour = fill_sitewise(state["night_view_time"], 1.5, counts, "night_view_time")
        e31 = fill_sitewise(state["emissivity_31"], 0.97, counts, "emissivity_31")
        e32 = fill_sitewise(state["emissivity_32"], 0.97, counts, "emissivity_32")
        emiss = (e31 + e32) / 2.0
        bsa = fill_sitewise(state["albedo_bsa_shortwave"], 0.18, counts, "albedo_bsa")
        wsa = fill_sitewise(state["albedo_wsa_shortwave"], 0.18, counts, "albedo_wsa")
        albedo = (bsa + wsa) / 2.0
        lc = np.asarray(src["land_cover_igbp"][:], dtype=int)
        ssrd = finite(src["ssrd_hourly"][:])
        plat, plon = finite(src["patch_latitude"][:]), finite(src["patch_longitude"][:])

    diagnostics = {"source_finite_counts": coverage, "source_total_counts": totals,
                   "fallback_counts": counts, "expanded_neighbourhood": 0,
                   "edge_configuration_counts": {"endpoint_envelope": 0, "ordinary_least_squares": 0,
                                                   "quantile_fallback": 0},
                   "fveg_span": [], "energy": []}
    values = np.empty(nsite, dtype=np.float32)
    for s, row in enumerate(metadata):
        target = (float(row["latitude"]), float(row["longitude"]))
        values[s] = calc_site(s, target[0], target, lc[s], fveg[s], ndvi[s], lst_day[s], lst_night[s],
                              day_hour[s], night_hour[s], emiss[s], albedo[s], ssrd[:, s], plat[s], plon[s], diagnostics)

    out = output_path("visea_et.nc")
    with Dataset(out, "w", format="NETCDF4") as ds:
        ds.createDimension("time", 1)
        ds.createDimension("site", nsite)
        tv = ds.createVariable("time", "f8", ("time",))
        tv.units = "days since 2014-09-15 00:00:00"
        tv.calendar = "proleptic_gregorian"
        tv.standard_name = "time"
        tv[:] = date2num([datetime(2014, 9, 15)], tv.units, tv.calendar)
        ev = ds.createVariable("et", "f4", ("time", "site"), zlib=True, complevel=4)
        ev.units = "mm d-1"
        ev.long_name = "daily terrestrial evapotranspiration"
        ev.coordinates = "latitude longitude igbp site_id"
        ev[0, :] = values
        sid = ds.createVariable("site_id", str, ("site",))
        ig = ds.createVariable("igbp", str, ("site",))
        lat = ds.createVariable("latitude", "f8", ("site",))
        lon = ds.createVariable("longitude", "f8", ("site",))
        sid[:] = np.array([r["site_id"] for r in metadata], dtype=object)
        ig[:] = np.array([r["igbp"] for r in metadata], dtype=object)
        lat[:] = [float(r["latitude"]) for r in metadata]
        lon[:] = [float(r["longitude"]) for r in metadata]
        lat.units, lon.units = "degrees_north", "degrees_east"
        lat.standard_name, lon.standard_name = "latitude", "longitude"
        ds.task_id = "hydrology/visea_nrt_et_v03"
        ds.target_date = "2014-09-15"
        ds.method = ("Deterministic two-source VISEA reconstruction: carried pre-target MODIS state, "
                     "VI-temperature endmembers, Jarvis/Priestley-Taylor evaporation fractions, and ERA5-Land energy.")
        ds.validation_fidelity = "reconstructed"
        ds.source_lineage = "visea_public_inputs.nc; site_metadata.csv; method description article.md"

    # Geographic review panel plus compact public-IGBP distribution panel.
    lats = np.array([float(r["latitude"]) for r in metadata])
    lons = np.array([float(r["longitude"]) for r in metadata])
    groups = np.array([r["igbp"] for r in metadata])
    fig = plt.figure(figsize=(13, 7.5), dpi=150, constrained_layout=True)
    gs = fig.add_gridspec(1, 2, width_ratios=(2.3, 1.0))
    ax = fig.add_subplot(gs[0, 0])
    ax.set_facecolor("#eaf2f8")
    ax.axhspan(-60, 80, color="#f4f1e8", alpha=0.65, zorder=0)
    sc = ax.scatter(lons, lats, c=values, cmap="viridis", vmin=0, vmax=15, s=62,
                    edgecolor="black", linewidth=0.45, zorder=3)
    ax.axhline(0, color="0.45", lw=0.6, ls="--")
    ax.axvline(0, color="0.45", lw=0.6, ls="--")
    ax.set(xlim=(-180, 180), ylim=(-60, 85), xlabel="Longitude (degrees east)",
           ylabel="Latitude (degrees north)", title="Tower-sampled daily evapotranspiration\n2014-09-15 · 68 sites")
    ax.set_xticks(np.arange(-180, 181, 60)); ax.set_yticks(np.arange(-60, 81, 20))
    ax.grid(color="white", lw=0.8)
    cb = fig.colorbar(sc, ax=ax, orientation="horizontal", pad=0.08, fraction=0.055)
    cb.set_label("ET (mm d$^{-1}$), fixed 0–15 scale")
    bx = fig.add_subplot(gs[0, 1])
    labels = sorted(set(groups))
    data = [values[groups == g] for g in labels]
    bx.boxplot(data, vert=False, tick_labels=labels, showfliers=False, patch_artist=True,
               boxprops={"facecolor": "#90c987", "alpha": 0.65}, medianprops={"color": "black"})
    rng = np.random.default_rng(0)
    for i, vals in enumerate(data, 1):
        bx.scatter(vals, i + rng.uniform(-0.12, 0.12, len(vals)), s=16, c=vals, cmap="viridis",
                   vmin=0, vmax=15, edgecolor="none", zorder=3)
    bx.set(xlim=(0, 15), xlabel="ET (mm d$^{-1}$)", ylabel="Public IGBP group",
           title="Distribution by site group")
    bx.grid(axis="x", color="0.88")
    fig.savefig(output_path("representative_et.png"), dpi=150)
    plt.close(fig)

    diagnostics["final_summary"] = {"count": int(nsite), "minimum": float(values.min()),
                                    "maximum": float(values.max()), "mean": float(values.mean()),
                                    "standard_deviation": float(values.std())}
    diagnostics["fveg_span_summary"] = {"minimum": float(np.min(diagnostics.pop("fveg_span"))),
                                        "median": float(np.median([e["fveg"] for e in diagnostics["energy"]]))}
    output_path("construction_diagnostics.json").write_text(json.dumps(diagnostics, indent=2) + "\n")


if __name__ == "__main__":
    main()
