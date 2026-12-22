"""Construct the sparse 2020 GNSS IWV product from the supplied public archive."""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import math
import platform
import sys
import tempfile
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import netCDF4
import numpy as np
import pandas as pd

from edp_io import input_path, output_path, params

P = params({
    "ztd_min_mm": 1000.0,
    "ztd_max_mm": 3000.0,
    "sigma_max_mm": 6.0,
    "sigma_median_multiplier": 2.0,
    "iqr_multiplier": 3.0,
    "ztd_window_days": 15,
    "max_qc_iterations": 12,
    "iwv_min_kg_m2": 0.0,
    "iwv_max_kg_m2": 100.0,
    "gravity_m_s2": 9.80665,
    "lapse_rate_k_m": 0.0065,
    "dry_air_gas_constant": 287.033,
    "water_vapour_gas_constant": 461.522,
    "k2_prime_k_hpa_inv": 22.1,
    "k3_k2_hpa_inv": 373900.0,
    "iwv_conversion_numerator": 100000.0,
    "zhd_coefficient": 2.2768,
    "zhd_latitude_coefficient": 0.00266,
    "zhd_height_coefficient": 2.8e-7,
    "horizontal_idw_power": 1.0,
})

EXPECTED_HASH = "ba1c59de5feac33ee2a2a57ff13aa1ff457fdd6047b79aa0d7e8e7b5ad01b43c"
COLUMNS = ["station", "timestamp_utc", "ztd_mm", "ztd_sigma_mm", "era5_zhd_mm",
           "era5_tm_k", "iwv_kg_m2", "qc_flag"]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_ztd_by_station(path: Path, wanted: set[str]) -> dict[str, pd.DataFrame]:
    """Read once in bounded chunks; retain only manifest stations with compact dtypes."""
    parts: dict[str, list[pd.DataFrame]] = defaultdict(list)
    for chunk in pd.read_csv(path, chunksize=500_000,
                             dtype={"station": "string", "ztd_mm": "float64", "ztd_sigma_mm": "float64"}):
        chunk = chunk[chunk.station.isin(wanted)]
        if chunk.empty:
            continue
        chunk["timestamp_utc"] = pd.to_datetime(chunk["timestamp_utc"], utc=True)
        for station, frame in chunk.groupby("station", sort=False, observed=True):
            parts[str(station)].append(frame.reset_index(drop=True))
    return {s: pd.concat(v, ignore_index=True).sort_values("timestamp_utc", kind="stable").reset_index(drop=True)
            for s, v in parts.items()}


def ztd_qc(frame: pd.DataFrame, target_days: np.ndarray) -> np.ndarray:
    """Article Sect. 2.2: range/formal-error checks and iterative daily 15 d 3-IQR check."""
    z = frame.ztd_mm.to_numpy(float)
    sig = frame.ztd_sigma_mm.to_numpy(float)
    finite = np.isfinite(z) & np.isfinite(sig)
    station_median = float(np.median(sig[finite])) if finite.any() else np.nan
    base = (finite & (z >= P["ztd_min_mm"]) & (z <= P["ztd_max_mm"]) &
            (sig >= 0) & (sig <= P["sigma_max_mm"]) &
            (sig <= P["sigma_median_multiplier"] * station_median))
    days = frame.timestamp_utc.to_numpy(dtype="datetime64[D]")
    half = P["ztd_window_days"] // 2
    keep = base.copy()
    # Only output days need decisions. Each day's full 15-day context is iteratively
    # screened to convergence, avoiding needless decisions for the rest of the year.
    for day in np.unique(target_days.astype("datetime64[D]")):
        context = base & (days >= day - np.timedelta64(half, "D")) & (days <= day + np.timedelta64(half, "D"))
        vals = z[context]
        lower, upper = -np.inf, np.inf
        for _ in range(P["max_qc_iterations"]):
            if vals.size < 4:
                break
            q1, q3 = np.quantile(vals, [0.25, 0.75], method="linear")
            iqr = q3 - q1
            lower, upper = q1 - P["iqr_multiplier"] * iqr, q3 + P["iqr_multiplier"] * iqr
            new_vals = vals[(vals >= lower) & (vals <= upper)]
            if new_vals.size == vals.size:
                break
            vals = new_vals
        target = base & (days == day)
        keep[target & ((z < lower) | (z > upper))] = False
    return keep


def saturation_vapour_hpa(t: np.ndarray) -> np.ndarray:
    water = 6.112 * np.exp(17.502 * (t - 273.16) / (t - 32.19))
    ice = 6.112 * np.exp(22.587 * (t - 273.16) / (t + 0.7))
    mix = np.clip((t - 250.16) / (273.16 - 250.16), 0, 1) ** 2
    return np.where(t >= 273.16, water, np.where(t <= 250.16, ice, ice + (water - ice) * mix))


def station_pressure(height: np.ndarray, temp: np.ndarray, levels: np.ndarray, hs: float) -> np.ndarray:
    """ICAO-adjust pressures from the bottom or two vertically bracketing levels."""
    order = np.argsort(height)
    h, t, p = height[order], temp[order], levels[order]
    def adjust(k: int) -> float:
        base = 1.0 - P["lapse_rate_k_m"] * (hs - h[k]) / t[k]
        if base <= 0:
            return np.nan
        exponent = P["gravity_m_s2"] / (P["lapse_rate_k_m"] * P["dry_air_gas_constant"])
        return p[k] * base ** exponent
    if hs <= h[0]:
        return adjust(0)
    if hs >= h[-1]:
        return adjust(len(h) - 1)
    k = int(np.searchsorted(h, hs))
    if abs(h[k] - hs) < 1e-9:
        return p[k]
    a, b = k - 1, k
    pa, pb = adjust(a), adjust(b)
    wa, wb = 1.0 / (h[a] - hs) ** 2, 1.0 / (h[b] - hs) ** 2
    return (wa * pa + wb * pb) / (wa + wb)


def profile_tm(height: np.ndarray, temp: np.ndarray, rh_pct: np.ndarray, hs: float) -> float:
    """Trapezoidal form of Eq. 4 from station altitude through the 1 hPa profile top."""
    order = np.argsort(height)
    h, t, rh = height[order], temp[order], rh_pct[order]
    e = saturation_vapour_hpa(t) * np.clip(rh, 0, 100) / 100.0
    if hs <= h[0]:
        ts = t[0] - P["lapse_rate_k_m"] * (hs - h[0])
        es = saturation_vapour_hpa(np.array([ts]))[0] * np.clip(rh[0], 0, 100) / 100.0
        hh, tt, ee = np.r_[hs, h], np.r_[ts, t], np.r_[es, e]
    elif hs < h[-1]:
        k = int(np.searchsorted(h, hs))
        f = (hs - h[k - 1]) / (h[k] - h[k - 1])
        ts = t[k - 1] + f * (t[k] - t[k - 1])
        es = e[k - 1] + f * (e[k] - e[k - 1])
        hh, tt, ee = np.r_[hs, h[k:]], np.r_[ts, t[k:]], np.r_[es, e[k:]]
    else:
        return np.nan
    numerator = np.trapz(ee / tt, hh)
    denominator = np.trapz(ee / tt ** 2, hh)
    return numerator / denominator if denominator > 0 else np.nan


def great_circle_km(lat1: float, lon1: float, lat2: np.ndarray, lon2: np.ndarray) -> np.ndarray:
    a1, a2 = np.deg2rad(lat1), np.deg2rad(lat2)
    dl = np.deg2rad(((lon2 - lon1 + 180) % 360) - 180)
    x = np.sin((a2 - a1) / 2) ** 2 + np.cos(a1) * np.cos(a2) * np.sin(dl / 2) ** 2
    return 6371.0088 * 2 * np.arcsin(np.sqrt(np.clip(x, 0, 1)))


def era_hourly(nc_path: Path, manifest_row: pd.Series) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    with netCDF4.Dataset(nc_path) as ds:
        time_var = ds.variables["valid_time"]
        times = netCDF4.num2date(time_var[:], time_var.units, getattr(time_var, "calendar", "standard"),
                                 only_use_cftime_datetimes=False)
        epoch = np.array([x.replace(tzinfo=timezone.utc).timestamp() for x in times], dtype=float)
        levels = np.asarray(ds.variables["pressure_level"][:], float)
        z = np.asarray(ds.variables["z"][:], float) / P["gravity_m_s2"]
        r = np.asarray(ds.variables["r"][:], float)
        t = np.asarray(ds.variables["t"][:], float)
        lats = np.asarray(ds.variables["latitude"][:], float)
        lons = np.asarray(ds.variables["longitude"][:], float)
    grid_lat, grid_lon = np.meshgrid(lats, lons, indexing="ij")
    dist = great_circle_km(float(manifest_row.latitude), float(manifest_row.longitude), grid_lat.ravel(), grid_lon.ravel())
    if np.any(dist < 1e-9):
        weights = (dist < 1e-9).astype(float)
    else:
        weights = 1.0 / dist ** P["horizontal_idw_power"]
    weights /= weights.sum()
    ps, tm = np.empty(len(epoch)), np.empty(len(epoch))
    hs = float(manifest_row.geopotential_height_gpm)
    for it in range(len(epoch)):
        pg, tg = [], []
        for iy in range(len(lats)):
            for ix in range(len(lons)):
                pg.append(station_pressure(z[it, :, iy, ix], t[it, :, iy, ix], levels, hs))
                tg.append(profile_tm(z[it, :, iy, ix], t[it, :, iy, ix], r[it, :, iy, ix], hs))
        ps[it] = np.dot(weights, pg)
        tm[it] = np.dot(weights, tg)
    lat = math.radians(float(manifest_row.latitude))
    hor = float(manifest_row.orthometric_height_m)
    zhd = P["zhd_coefficient"] * ps / (1 - P["zhd_latitude_coefficient"] * math.cos(2 * lat)
                                             - P["zhd_height_coefficient"] * hor)
    return epoch, zhd, tm


def nc_member(station: str, row: pd.Series) -> str:
    start = pd.Timestamp(row.start_utc)
    return f"era5/{station}.{start.year}.{start.month:02d}.days{start.day:02d}-{pd.Timestamp(row.end_utc).day:02d}.era5_pressure_levels.nc"


def write_figure(product: pd.DataFrame, manifest: pd.DataFrame, path: Path) -> None:
    plot = product.copy()
    plot["month"] = plot.timestamp_utc.dt.month
    med = plot.groupby(["station", "month"], observed=True).iwv_kg_m2.median().unstack()
    lat = manifest.drop_duplicates("station").set_index("station").latitude
    med = med.loc[lat.sort_values(ascending=False).index]
    fig, ax = plt.subplots(figsize=(10.5, 13), constrained_layout=True)
    im = ax.imshow(med.to_numpy(), aspect="auto", cmap="viridis", vmin=0,
                   vmax=float(np.nanpercentile(med.to_numpy(), 98)))
    month_names = {1: "January", 4: "April", 7: "July", 10: "October"}
    ax.set_xticks(range(len(med.columns)), [month_names.get(int(m), str(m)) for m in med.columns])
    ax.set_yticks(range(len(med.index)), med.index, fontsize=6)
    ax.set_ylabel("GNSS station (north to south)")
    ax.set_title("Median five-minute GNSS IWV in the four 2020 windows")
    cb = fig.colorbar(im, ax=ax, pad=0.02); cb.set_label("IWV (kg m$^{-2}$)")
    fig.savefig(path, dpi=180); plt.close(fig)


def main() -> None:
    archive = input_path("engps_iwv_public_a.zip")
    article = input_path("article.md")
    archive_hash = sha256(archive)
    article_hash = sha256(article)  # proves the supplied method description was in the run inputs
    with tempfile.TemporaryDirectory(prefix="engps_iwv_") as td:
        root = Path(td)
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(root)
        manifest = pd.read_csv(root / "station_manifest.csv", dtype={"station": "string", "window_id": "string"})
        manifest["start_utc"] = pd.to_datetime(manifest.start_utc, utc=True)
        manifest["end_utc"] = pd.to_datetime(manifest.end_utc, utc=True)
        ztd = read_ztd_by_station(root / "gps_ztd_sigma_igs14_2020.csv.gz", set(manifest.station))
        accepted = {}
        for s, f in ztd.items():
            sm = manifest[manifest.station == s]
            target_days = np.concatenate([pd.date_range(r.start_utc.normalize(), r.end_utc.normalize(), freq="D").to_numpy()
                                          for _, r in sm.iterrows()])
            accepted[s] = ztd_qc(f, target_days)
        output_frames, counts = [], []
        for _, row in manifest.sort_values(["station", "start_utc"]).iterrows():
            station = str(row.station)
            frame = ztd.get(station, pd.DataFrame(columns=["timestamp_utc", "ztd_mm", "ztd_sigma_mm"]))
            in_window = ((frame.timestamp_utc >= row.start_utc) & (frame.timestamp_utc <= row.end_utc)).to_numpy()
            input_count = int(in_window.sum())
            good = in_window & accepted.get(station, np.zeros(len(frame), bool))
            selected = frame.loc[good].copy()
            matched_count = 0
            final_count = 0
            if not selected.empty:
                ep, zhd_h, tm_h = era_hourly(root / nc_member(station, row), row)
                obs_ep = selected.timestamp_utc.astype("int64").to_numpy() / 1e9
                supported = (obs_ep >= ep.min()) & (obs_ep <= ep.max())
                selected = selected.loc[supported].copy()
                obs_ep = obs_ep[supported]
                matched_count = len(selected)
                zhd = np.interp(obs_ep, ep, zhd_h)
                tm = np.interp(obs_ep, ep, tm_h)
                # With refractivity constants expressed per hPa and ZWD in mm, the
                # standard rho_w/unit conversion reduces the Eq. 2 numerator to 1e5.
                pi = P["iwv_conversion_numerator"] / (P["water_vapour_gas_constant"] *
                            (P["k2_prime_k_hpa_inv"] + P["k3_k2_hpa_inv"] / tm))
                iwv = pi * (selected.ztd_mm.to_numpy(float) - zhd)
                physical = (np.isfinite(zhd) & np.isfinite(tm) & np.isfinite(iwv) &
                            (tm > 150) & (tm < 350) & (zhd > 0) &
                            (iwv >= P["iwv_min_kg_m2"]) & (iwv <= P["iwv_max_kg_m2"]))
                selected = selected.loc[physical].copy()
                selected["era5_zhd_mm"] = zhd[physical]
                selected["era5_tm_k"] = tm[physical]
                selected["iwv_kg_m2"] = iwv[physical]
                selected["qc_flag"] = "pass"
                selected["station"] = station
                output_frames.append(selected[COLUMNS])
                final_count = len(selected)
            counts.append({"station": station, "window_id": row.window_id,
                           "input_ztd_rows": input_count, "matched_rows": matched_count,
                           "final_rows": final_count, "ztd_qc_rejected": input_count - int(good.sum()),
                           "era5_unmatched": int(good.sum()) - matched_count,
                           "physical_rejected": matched_count - final_count})
        failed_keys = [c for c in counts if c["input_ztd_rows"] > 0 and c["final_rows"] == 0]
        if failed_keys:
            raise RuntimeError(f"non-empty source window produced no final rows: {failed_keys}")
        product = pd.concat(output_frames, ignore_index=True).sort_values(["station", "timestamp_utc"], kind="stable")
        product["timestamp_utc"] = product.timestamp_utc.dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        product.to_csv(output_path("engps_iwv_product.csv"), index=False, float_format="%.6f", columns=COLUMNS)
        product["timestamp_utc"] = pd.to_datetime(product.timestamp_utc, utc=True)
        write_figure(product, manifest, output_path("representative_iwv.png"))

    total = {k: sum(c[k] for c in counts) for k in ("input_ztd_rows", "matched_rows", "final_rows",
                                                     "ztd_qc_rejected", "era5_unmatched", "physical_rejected")}
    versions = (f"Python {platform.python_version()}; numpy {np.__version__}; pandas {pd.__version__}; "
                f"netCDF4 {netCDF4.__version__}; matplotlib {matplotlib.__version__}")
    lines = ["# Processing report", "", "## Provenance and reproducibility", "",
             f"- Archive SHA-256: `{archive_hash}` ({'matches expected' if archive_hash == EXPECTED_HASH else 'DOES NOT MATCH EXPECTED'})",
             f"- Method article SHA-256: `{article_hash}`", f"- Software: {versions}",
             "- Reproducible command: `python3 workflow/run.py --input input --output rerun`", "",
             "## Method", "",
             "The product follows article Sections 2.2–2.4 and Appendix C. ZTD is screened at 1000–3000 mm; formal uncertainty must be finite, non-negative, no greater than 6 mm, and no greater than twice the station's full-year median. A station-specific, iterative 3-IQR filter uses the 15-day window centred on each UTC day. No ZTD is interpolated or resampled.", "",
             "At every ERA5 grid node, pressure is vertically adjusted with the ICAO lapse-rate formula from the bottom level or inverse-square combined from the two bracketing levels. Tm is the trapezoidal height integral of e/T divided by e/T² from station height to 1 hPa; vapour pressure uses the article's mixed-phase Tetens formula. A station endpoint is linearly interpolated in height; below the bottom level, temperature follows the 0.0065 K m⁻¹ lapse rate and bottom-level RH is held constant. Four nodes are combined by inverse great-circle distance (power 1). Hourly ZHD and Tm are linearly interpolated only to accepted observed ZTD times within each `(station, window_id)` ERA5 support.", "",
             "ZHD uses the Saastamoinen/Davis expression in article Eq. 5 and orthometric station height. IWV uses Eqs. 1–3 with Rv=461.522 J kg⁻¹ K⁻¹, k2′=22.1 K hPa⁻¹, and k3=373900 K² hPa⁻¹. Because those refractivity constants are per hPa and ZWD is in mm, the standard liquid-water-density and Pa/hPa unit conversion gives a numerical Pi numerator of 100000 (yielding the established approximately 0.12–0.17 kg m⁻² mm⁻¹), rather than applying the article's 10⁶ expression without its implicit unit factors. Final IWV must be finite and within 0–100 kg m⁻². No additional short-window IWV IQR screen is applied because the supplied ERA5 profiles do not cover the article's required 15-day context; applying it to only three days would create an unsupported edge-biased deletion rule.", "",
             "## Counts and missingness", "",
             f"Totals: input={total['input_ztd_rows']:,}; matched after ZTD QC and ERA5 time support={total['matched_rows']:,}; final={total['final_rows']:,}; ZTD-QC rejected={total['ztd_qc_rejected']:,}; ERA5-unmatched={total['era5_unmatched']:,}; physical-range rejected={total['physical_rejected']:,}.", "",
             "Formal ZTD uncertainty is retained as supplied; it is used for acceptance but is not propagated to a total IWV uncertainty because ERA5 pressure/Tm covariance and representativeness uncertainty are not provided. Missing timestamps remain missing. The data are conditional on the supplied observations and profiles and do not imply continuous temporal or spatial coverage.", "",
             "## Station-window audit", "",
             "| station | window | input | matched | final | ZTD QC rejected | ERA5 unmatched | physical rejected |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for c in counts:
        lines.append(f"| {c['station']} | {c['window_id']} | {c['input_ztd_rows']} | {c['matched_rows']} | {c['final_rows']} | {c['ztd_qc_rejected']} | {c['era5_unmatched']} | {c['physical_rejected']} |")
    output_path("processing_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
