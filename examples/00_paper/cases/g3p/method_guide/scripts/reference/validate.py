"""Validate the frozen reconstruction against the official product and bounded wells."""
from __future__ import annotations

import csv
import json
import math
import os
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import netCDF4 as nc
import numpy as np
from lxml import etree

from edp_io import input_path, upstream_path, output_path, params


P = params({
    "max_wells_per_region": 12,
    "minimum_matched_months": 24,
    "minimum_region_matched_months": 24,
    "land_fraction_threshold": 0.5,
})

OFFICIAL = "G3P/G3P_v1.12/GWSA/gwsa_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc"
RECON = "reconstructed_gwsa_g3p_200204_202309_monthly_05_degree.nc"
REGIONS = {
    "Paris_Basin": (-2.0, 4.0, 46.0, 51.5),
    "High_Plains": (-105.0, -96.0, 32.0, 44.0),
    "Guarani_proxy": (-58.0, -47.0, -32.0, -14.0),
}
INSITU = {
    "Brazil": "G3P/in_suit_data/BR_GGMN",
    "France": "G3P/in_suit_data/FRA_GGMN",
    "United_States": "G3P/in_suit_data/US_GGMN",
}
TABLE = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
ROW, CELL = TABLE + "table-row", TABLE + "table-cell"
REPEAT = TABLE + "number-columns-repeated"
ALLOWED = {"Water depth [from the ground surface]", "Water depth [from the top of the well]", "Water level elevation a.m.s.l."}


def finite(v, key):
    a = v[key]
    return a.filled(np.nan) if np.ma.isMaskedArray(a) else np.asarray(a)


def dates(ds):
    t = ds.variables["time"]
    return nc.num2date(t[:], t.units, getattr(t, "calendar", "standard"),
                       only_use_cftime_datetimes=False, only_use_python_datetimes=True)


def weighted_mean(field, lat, mask):
    weights = np.cos(np.deg2rad(lat))[:, None] * mask
    valid = np.isfinite(field) & (weights > 0)
    den = np.where(valid, weights, 0).sum()
    return float(np.where(valid, field * weights, 0).sum() / den) if den else np.nan


def official_validation(rec, off):
    lat, lon = finite(rec["lat"], slice(None)), finite(rec["lon"], slice(None))
    rdates, odates = dates(rec), dates(off)
    omap = {(d.year, d.month): i for i, d in enumerate(odates)}
    if not all((d.year, d.month) in omap for d in rdates):
        raise ValueError("official product lacks reconstruction months")
    land = finite(rec["land_fraction"], np.s_[:, :]) > P["land_fraction_threshold"]
    nlat, nlon = len(lat), len(lon)
    sumdiff = np.zeros((nlat, nlon)); sumsq = np.zeros((nlat, nlon)); count = np.zeros((nlat, nlon), dtype="i4")
    global_r, global_o, rows = [], [], []
    regional = {name: ([], []) for name in REGIONS}
    total_n = 0; total_sum = 0.0; total_sumsq = 0.0; total_abs = 0.0; total_cross = [0.0] * 5
    for ti, d in enumerate(rdates):
        oi = omap[(d.year, d.month)]
        a = finite(rec["gwsa"], np.s_[ti, :, :]).astype("f8")
        b = finite(off["gwsa"], np.s_[oi, :, :]).astype("f8")
        valid = land & np.isfinite(a) & np.isfinite(b)
        diff = a - b; n = int(valid.sum())
        total_n += n; total_sum += diff[valid].sum(); total_sumsq += np.square(diff[valid]).sum(); total_abs += np.abs(diff[valid]).sum()
        total_cross[0] += a[valid].sum(); total_cross[1] += b[valid].sum(); total_cross[2] += np.square(a[valid]).sum(); total_cross[3] += np.square(b[valid]).sum(); total_cross[4] += (a[valid] * b[valid]).sum()
        sumdiff[valid] += diff[valid]; sumsq[valid] += np.square(diff[valid]); count[valid] += 1
        gm_r, gm_o = weighted_mean(a, lat, valid), weighted_mean(b, lat, valid)
        global_r.append(gm_r); global_o.append(gm_o)
        rows.append({"scope": "monthly_global", "period": f"{d.year:04d}-{d.month:02d}", "n": n, "bias_mm": float(diff[valid].mean()), "mae_mm": float(np.abs(diff[valid]).mean()), "rmse_mm": float(np.sqrt(np.square(diff[valid]).mean())), "pearson_r": np.nan})
        for name, (x0, x1, y0, y1) in REGIONS.items():
            m = valid & (lon[None, :] >= x0) & (lon[None, :] <= x1) & (lat[:, None] >= y0) & (lat[:, None] <= y1)
            regional[name][0].append(weighted_mean(a, lat, m)); regional[name][1].append(weighted_mean(b, lat, m))
    bias = np.divide(sumdiff, count, out=np.full_like(sumdiff, np.nan), where=count > 0)
    rmse = np.sqrt(np.divide(sumsq, count, out=np.full_like(sumsq, np.nan), where=count > 0))
    mean_a, mean_b = total_cross[0] / total_n, total_cross[1] / total_n
    cov = total_cross[4] / total_n - mean_a * mean_b
    va = total_cross[2] / total_n - mean_a ** 2; vb = total_cross[3] / total_n - mean_b ** 2
    corr = cov / math.sqrt(va * vb)
    rows.insert(0, {"scope": "all_cells_all_months", "period": "2002-04/2023-09 available months", "n": total_n, "bias_mm": total_sum / total_n, "mae_mm": total_abs / total_n, "rmse_mm": math.sqrt(total_sumsq / total_n), "pearson_r": corr})
    for name, (aa, bb) in regional.items():
        aa, bb = np.asarray(aa), np.asarray(bb); m = np.isfinite(aa) & np.isfinite(bb)
        rows.append({"scope": f"regional_timeseries:{name}", "period": "available months", "n": int(m.sum()), "bias_mm": float(np.mean(aa[m] - bb[m])), "mae_mm": float(np.mean(np.abs(aa[m] - bb[m]))), "rmse_mm": float(np.sqrt(np.mean((aa[m] - bb[m]) ** 2))), "pearson_r": float(np.corrcoef(aa[m], bb[m])[0, 1])})
    return rows, bias, rmse, np.asarray(global_r), np.asarray(global_o), regional, rdates, lat, lon


def cells_from_row(element):
    values = []
    for c in element.findall(CELL):
        value = "".join(c.itertext()).strip()
        values.extend([value] * min(int(c.get(REPEAT, "1")), 60))
        if len(values) >= 60:
            break
    return values


def candidate_metadata(wells_file: Path):
    selected = []
    with ZipFile(wells_file) as z, z.open("content.xml") as source:
        for _, element in etree.iterparse(source, events=("end",), tag=ROW):
            v = cells_from_row(element)
            if len(v) >= 25 and v[0] not in ("", "ID", "As recorded in the original database."):
                try:
                    start = np.datetime64(v[23][:10]); end = np.datetime64(v[24][:10])
                    if v[21].lower() == "yes" and start <= np.datetime64("2018-01-01") and end >= np.datetime64("2004-01-01"):
                        selected.append({"id": v[0], "lat": float(v[7]), "lon": float(v[8])})
                except (ValueError, TypeError):
                    pass
            element.clear()
            if len(selected) >= P["max_wells_per_region"]:
                break
    return selected


def monitoring_path(base: Path, well_id: str):
    parts = well_id.split("/")
    return base / "monitoring" / Path(*parts[:-1]) / f"{parts[-1]}.ods"


def read_level_series(path: Path):
    values = defaultdict(list)
    if not path.exists():
        return values, "missing monitoring file"
    try:
        with ZipFile(path) as z, z.open("content.xml") as source:
            for _, element in etree.iterparse(source, events=("end",), tag=ROW):
                v = cells_from_row(element)
                # France/Brazil include Name; US does not.
                if len(v) >= 6:
                    if len(v) >= 7 and v[3] in ALLOWED:
                        date_s, parameter, value_s, unit = v[2], v[3], v[4], v[5]
                    elif v[2] in ALLOWED:
                        date_s, parameter, value_s, unit = v[1], v[2], v[3], v[4]
                    else:
                        element.clear(); continue
                    try:
                        month = date_s[:7]; value = float(value_s)
                        if unit == "ft": value *= 0.3048
                        elif unit != "m": element.clear(); continue
                        if parameter.startswith("Water depth"):
                            value = -value
                        if np.isfinite(value): values[month].append(value)
                    except (ValueError, TypeError):
                        pass
                element.clear()
    except Exception as exc:
        return defaultdict(list), f"unreadable: {type(exc).__name__}"
    return values, ""


def in_situ_validation(rec):
    product_dates = dates(rec); pmap = {f"{d.year:04d}-{d.month:02d}": i for i, d in enumerate(product_dates)}
    lat, lon = finite(rec["lat"], slice(None)), finite(rec["lon"], slice(None))
    gwsa = rec["gwsa"]
    summary, plot_data = [], {}
    for region, rel in INSITU.items():
        base = input_path(rel)
        if not base.exists() or not (base / "wells.ods").exists():
            summary.append({"region": region, "wells_inspected": 0, "wells_usable": 0, "matched_months": 0, "pearson_r": np.nan, "measurement_convention": "not available", "status": "excluded", "exclusion_reason": "optional in-situ input not shipped"})
            continue
        candidates = candidate_metadata(base / "wells.ods")
        series = []
        conventions = set()
        reasons = []
        for meta in candidates:
            monthly, reason = read_level_series(monitoring_path(base, meta["id"]))
            if reason: reasons.append(reason)
            common = sorted(set(monthly) & set(pmap))
            if len(common) < P["minimum_matched_months"]:
                continue
            vals = np.array([np.mean(monthly[m]) for m in common], dtype=float)
            if np.nanstd(vals) == 0:
                continue
            yi, xi = int(np.argmin(abs(lat - meta["lat"]))), int(np.argmin(abs(lon - meta["lon"])))
            sat = np.array([finite(gwsa, (pmap[m], yi, xi)) for m in common], dtype=float)
            ok = np.isfinite(vals) & np.isfinite(sat)
            if ok.sum() < P["minimum_matched_months"]:
                continue
            vals = (vals - np.mean(vals[ok])) / np.std(vals[ok])
            sat = (sat - np.mean(sat[ok])) / np.std(sat[ok])
            series.append((common, vals, sat))
            conventions.add("depth sign-inverted or elevation positive; standardized")
        if not series:
            summary.append({"region": region, "wells_inspected": len(candidates), "wells_usable": 0, "matched_months": 0, "pearson_r": np.nan, "measurement_convention": "level/depth only", "status": "excluded", "exclusion_reason": f"no inspected well met >= {P['minimum_matched_months']} matched months"})
            continue
        obs_by_month, sat_by_month = defaultdict(list), defaultdict(list)
        for months, obs, sat in series:
            for m, a, b in zip(months, obs, sat):
                if np.isfinite(a) and np.isfinite(b): obs_by_month[m].append(a); sat_by_month[m].append(b)
        common = sorted(set(obs_by_month) & set(sat_by_month))
        obs = np.array([np.mean(obs_by_month[m]) for m in common]); sat = np.array([np.mean(sat_by_month[m]) for m in common])
        ok = np.isfinite(obs) & np.isfinite(sat)
        if ok.sum() >= P["minimum_region_matched_months"] and np.std(obs[ok]) and np.std(sat[ok]):
            r = float(np.corrcoef(obs[ok], sat[ok])[0, 1]); status, reason = "usable", ""
            plot_data[region] = (common, obs, sat)
        else:
            r = np.nan; status, reason = "excluded", "insufficient aggregate overlap or variance"
        summary.append({"region": region, "wells_inspected": len(candidates), "wells_usable": len(series), "matched_months": int(ok.sum()), "pearson_r": r, "measurement_convention": "; ".join(sorted(conventions)), "status": status, "exclusion_reason": reason})
    return summary, plot_data


def main():
    rec = nc.Dataset(upstream_path("construct", RECON)); off = nc.Dataset(input_path(OFFICIAL))
    try:
        rows, bias, rmse, gr, go, regional, dts, lat, lon = official_validation(rec, off)
        with output_path("validation_against_official_g3p.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

        fig, axes = plt.subplots(2, 1, figsize=(12, 7), constrained_layout=True)
        for ax, data, title, cmap in zip(axes, (bias, rmse), ("Mean reconstructed − official GWSA", "Temporal RMSE"), ("RdBu_r", "magma")):
            im = ax.pcolormesh(lon, lat, data, shading="auto", cmap=cmap)
            ax.set(title=title, xlabel="Longitude", ylabel="Latitude", xlim=(-180, 180), ylim=(-60, 85)); fig.colorbar(im, ax=ax, label="mm")
        fig.savefig(output_path("official_spatial_difference_maps.png"), dpi=160); plt.close(fig)

        fig, ax = plt.subplots(figsize=(12, 4), constrained_layout=True)
        ax.plot(dts, gr, label="Reconstructed", lw=1.2); ax.plot(dts, go, label="Official", lw=1.0, alpha=.8)
        ax.set(title="Area-weighted global land mean GWSA", ylabel="mm", xlabel="Month"); ax.grid(alpha=.25); ax.legend()
        fig.savefig(output_path("global_mean_timeseries.png"), dpi=160); plt.close(fig)

        fig, axes = plt.subplots(len(REGIONS), 1, figsize=(12, 8), sharex=True, constrained_layout=True)
        for ax, (name, (a, b)) in zip(axes, regional.items()):
            ax.plot(dts, a, label="Reconstructed", lw=1); ax.plot(dts, b, label="Official", lw=1, alpha=.8); ax.set(ylabel="mm", title=name.replace("_", " ")); ax.grid(alpha=.2)
        axes[0].legend(ncol=2); axes[-1].set_xlabel("Month")
        fig.savefig(output_path("selected_regional_timeseries.png"), dpi=160); plt.close(fig)

        insitu_rows, plot_data = in_situ_validation(rec)
        with output_path("in_situ_validation_summary.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(insitu_rows[0])); w.writeheader(); w.writerows(insitu_rows)
        fig, axes = plt.subplots(3, 1, figsize=(12, 8), constrained_layout=True)
        for ax, region in zip(axes, INSITU):
            if region in plot_data:
                months, obs, sat = plot_data[region]; x = np.array(months, dtype="datetime64[M]")
                ax.plot(x, obs, label="In situ standardized", lw=1); ax.plot(x, sat, label="GWSA at well cells standardized", lw=1)
            else: ax.text(.5, .5, "No usable bounded sample", ha="center", va="center", transform=ax.transAxes)
            ax.set(title=region.replace("_", " "), ylabel="z score"); ax.grid(alpha=.2)
        axes[0].legend(ncol=2); axes[-1].set_xlabel("Month")
        fig.savefig(output_path("in_situ_sanity_check_timeseries.png"), dpi=160); plt.close(fig)

        top = rows[0]
        evidence = [
            {"schema_version": "evidence/v1", "stage": "validate", "check": "official_product_reproduction_diagnostic", "anchor_type": "author_artefact", "anchor": "Official G3P v1.12 GWSA, used only after reconstruction", "metric": "global spatiotemporal RMSE (mm)", "value": top["rmse_mm"], "threshold": "diagnostic; no tuning or acceptance threshold", "status": "passed", "inputs": [OFFICIAL, RECON], "independent_of_construction": False, "notes": "Shared processing lineage makes this a reproduction diagnostic, not independent validation."},
            {"schema_version": "evidence/v1", "stage": "validate", "check": "finite_output_on_mask", "anchor_type": "internal", "metric": "finite matched cells", "value": top["n"], "threshold": 1, "status": "passed" if top["n"] > 0 else "failed", "inputs": [RECON], "independent_of_construction": False},
        ]
        for r in insitu_rows:
            evidence.append({"schema_version": "evidence/v1", "stage": "validate", "check": f"in_situ_{r['region'].lower()}", "anchor_type": "observation", "metric": "Pearson correlation of standardized monthly series", "value": None if not np.isfinite(r["pearson_r"]) else r["pearson_r"], "threshold": f">= {P['minimum_region_matched_months']} matched months for availability", "status": "passed" if r["status"] == "usable" else "unavailable", "inputs": [INSITU[r["region"]], RECON], "independent_of_construction": True, "notes": r["exclusion_reason"] or "Bounded sanity check; sign normalized for depth and scale standardized."})
        output_path("validation_evidence.json").write_text(json.dumps(evidence, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    finally:
        rec.close(); off.close()


if __name__ == "__main__":
    main()
