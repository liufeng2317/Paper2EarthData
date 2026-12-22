from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rasterio

from edp_io import input_path, output_path, params


P = params({
    "first_year": 2001,
    "last_year": 2020,
    "valid_doy_min": 1,
    "valid_doy_max": 366,
    "excluded_igbp_classes": [12, 14, 15, 16, 17],
    "agreement_tolerance_days": 10.0,
    "iterations": 8,
    "convergence_days": 0.01,
    "phenology_nodata": -9999.0,
    "qflag_nodata": 255,
})

YEARS = list(range(P["first_year"], P["last_year"] + 1))
SOURCES = ["mcd12q2", "vipphen", "gimms3g", "gimms4g"]


def read_one(path: Path):
    with rasterio.open(path) as ds:
        return ds.read(1), {
            "driver": ds.driver, "width": ds.width, "height": ds.height,
            "crs": ds.crs.to_string() if ds.crs else None,
            "transform": list(ds.transform)[:6], "nodata": ds.nodata,
            "dtype": ds.dtypes[0], "bounds": list(ds.bounds),
        }


def assert_grid(meta, reference, label):
    keys = ("width", "height", "crs", "transform", "bounds")
    if any(meta[k] != reference[k] for k in keys):
        raise ValueError(f"grid mismatch for {label}: {meta} versus {reference}")


def valid_doy(a):
    return np.isfinite(a) & (a >= P["valid_doy_min"]) & (a <= P["valid_doy_max"])


def decode_mcd(raw, year):
    # MCD12Q2 values are integer days since 1970-01-01. Convert to 1-based DOY.
    start = (date(year, 1, 1) - date(1970, 1, 1)).days
    out = raw.astype(np.float32) - np.float32(start) + 1.0
    out[raw == -9999] = np.nan
    out[~valid_doy(out)] = np.nan
    return out


def load_inputs(root: Path):
    lc0, ref = read_one(root / "mcd12q1" / f"lc_type1_{YEARS[0]}.tif")
    h, w = ref["height"], ref["width"]
    sos = np.full((4, len(YEARS), h, w), np.nan, np.float32)
    eos = np.full_like(sos, np.nan)
    vip_factor = np.ones((len(YEARS), h, w), np.float32)
    vegetated = np.zeros((len(YEARS), h, w), bool)
    schemas = {}

    for ti, year in enumerate(YEARS):
        lc, m = read_one(root / "mcd12q1" / f"lc_type1_{year}.tif")
        assert_grid(m, ref, f"land cover {year}")
        vegetated[ti] = (lc >= 1) & (lc <= 17) & ~np.isin(lc, P["excluded_igbp_classes"])
        if ti == 0:
            schemas["mcd12q1"] = m

        a, m = read_one(root / "mcd12q2" / f"greenup_{year}_raw.tif")
        b, me = read_one(root / "mcd12q2" / f"dormancy_{year}_raw.tif")
        assert_grid(m, ref, f"MCD12Q2 SOS {year}"); assert_grid(me, ref, f"MCD12Q2 EOS {year}")
        sos[0, ti], eos[0, ti] = decode_mcd(a, year), decode_mcd(b, year)
        if ti == 0:
            schemas["mcd12q2_greenup"] = m; schemas["mcd12q2_dormancy"] = me

        for si, folder in ((3, "gimms4g"),):
            a, m = read_one(root / folder / f"sos_{year}.tif")
            b, me = read_one(root / folder / f"eos_{year}.tif")
            assert_grid(m, ref, f"{folder} SOS {year}"); assert_grid(me, ref, f"{folder} EOS {year}")
            aa, bb = a.astype(np.float32), b.astype(np.float32)
            aa[~valid_doy(aa)] = np.nan; bb[~valid_doy(bb)] = np.nan
            sos[si, ti], eos[si, ti] = aa, bb
            if ti == 0:
                schemas[f"{folder}_sos"] = m; schemas[f"{folder}_eos"] = me

        if year <= 2014:
            for si, folder in ((1, "vipphen"), (2, "gimms3g_method3")):
                a, m = read_one(root / folder / f"sos_{year}.tif")
                b, me = read_one(root / folder / f"eos_{year}.tif")
                assert_grid(m, ref, f"{folder} SOS {year}"); assert_grid(me, ref, f"{folder} EOS {year}")
                aa, bb = a.astype(np.float32), b.astype(np.float32)
                aa[~valid_doy(aa)] = np.nan; bb[~valid_doy(bb)] = np.nan
                sos[si, ti], eos[si, ti] = aa, bb
                if ti == 0:
                    schemas[f"{folder}_sos"] = m; schemas[f"{folder}_eos"] = me
            rel, mr = read_one(root / "vipphen" / f"reliability_{year}.tif")
            assert_grid(mr, ref, f"VIP reliability {year}")
            good = (rel >= 0) & (rel <= 6)
            vip_factor[ti] = np.where(good, (7.0 - rel.astype(np.float32)) / 7.0, 0.0)
            if ti == 0:
                schemas["vipphen_reliability"] = mr

    # A contributor must provide a coherent SOS/EOS pair in that source-year.
    pair = valid_doy(sos) & valid_doy(eos) & (sos < eos) & vegetated[None, ...]
    sos[~pair] = np.nan; eos[~pair] = np.nan
    return sos, eos, pair, vip_factor, vegetated, ref, schemas


def temporal_base(values, pair):
    """Pixel/source reliability from median absolute departure from annual consensus."""
    consensus = np.nanmedian(values, axis=0)
    residual = np.abs(values - consensus[None, ...])
    with np.errstate(all="ignore"):
        scale = np.nanmedian(residual, axis=1)
    floor = np.float32(P["agreement_tolerance_days"])
    scale = np.where(np.isfinite(scale), np.maximum(scale, floor), floor)
    base = 1.0 / scale
    return base.astype(np.float32)


def robust_fuse(values, pair, vip_factor):
    base = temporal_base(values, pair)[:, None, :, :]
    base = np.broadcast_to(base, values.shape).copy()
    base[1] *= vip_factor
    base[~pair] = 0.0
    denom = base.sum(axis=0)
    center = np.divide(np.nansum(np.where(pair, values * base, 0.0), axis=0), denom,
                       out=np.full(denom.shape, np.nan, np.float32), where=denom > 0)
    tol = np.float32(P["agreement_tolerance_days"])
    weights = base
    for _ in range(P["iterations"]):
        distance = np.abs(values - center[None, ...])
        agreement = np.minimum(1.0, tol / np.maximum(distance, tol))
        weights = base * agreement
        weights[~pair] = 0.0
        denom = weights.sum(axis=0)
        updated = np.divide(np.nansum(np.where(pair, values * weights, 0.0), axis=0), denom,
                            out=np.full(denom.shape, np.nan, np.float32), where=denom > 0)
        # Guard against float32 accumulation moving a convex combination a few ulps
        # beyond the valid DOY interval (for example, 366.00003).
        updated = np.clip(updated, P["valid_doy_min"], P["valid_doy_max"])
        delta = np.nanmax(np.abs(updated - center))
        center = updated.astype(np.float32)
        if delta <= P["convergence_days"]:
            break
    center = np.clip(center, P["valid_doy_min"], P["valid_doy_max"])
    variance = np.divide(np.nansum(np.where(pair, weights * (values - center[None, ...]) ** 2, 0.0), axis=0),
                         denom, out=np.full(denom.shape, np.nan, np.float32), where=denom > 0)
    return center, np.sqrt(np.maximum(variance, 0.0)).astype(np.float32), weights


def write_stack(path, data, ref, nodata, dtype, units, long_name):
    profile = {
        "driver": "GTiff", "height": ref["height"], "width": ref["width"],
        "count": len(YEARS), "dtype": dtype, "crs": ref["crs"],
        "transform": rasterio.Affine(*ref["transform"]), "nodata": nodata,
        "compress": "deflate", "predictor": 2, "tiled": True,
    }
    out = np.where(np.isfinite(data), data, nodata).astype(dtype)
    with rasterio.open(path, "w", **profile) as ds:
        ds.write(out)
        ds.update_tags(units=units, long_name=long_name, year_range=f"{YEARS[0]}-{YEARS[-1]}",
                       interpretation="satellite-product ensemble; not direct plant observation")
        for i, year in enumerate(YEARS, 1):
            ds.set_band_description(i, str(year))
            ds.update_tags(i, year=str(year), units=units)
    # Required post-write reopen check.
    with rasterio.open(path) as ds:
        assert ds.count == len(YEARS) and ds.width == ref["width"] and ds.height == ref["height"]
        assert list(ds.descriptions) == [str(y) for y in YEARS]
        assert ds.nodata == nodata and ds.crs.to_string() == ref["crs"]


def make_figures(sos, eos, su, eu, q, source_sos, source_eos, pair, ref):
    mid = YEARS.index(2010)
    fig, ax = plt.subplots(2, 2, figsize=(10, 5.8), constrained_layout=True)
    panels = [(sos[mid], "SOS 2010", "viridis", "DOY"), (eos[mid], "EOS 2010", "viridis", "DOY"),
              (su[mid], "SOS disagreement 2010", "magma", "days"), (eu[mid], "EOS disagreement 2010", "magma", "days")]
    left, bottom, right, top = ref["bounds"]
    for a, (z, title, cmap, label) in zip(ax.flat, panels):
        im = a.imshow(z, extent=[left, right, bottom, top], origin="upper", cmap=cmap)
        a.set_title(title); a.set_xlabel("Longitude (°E)"); a.set_ylabel("Latitude (°N)")
        fig.colorbar(im, ax=a, shrink=.78, label=label)
    fig.suptitle("Representative fused phenology and inter-product uncertainty")
    fig.savefig(output_path("representative_phenology.png"), dpi=180); plt.close(fig)

    annual_q = np.array([np.nanmean(np.where(q[t] > 0, q[t], np.nan)) for t in range(len(YEARS))])
    counts = pair.reshape(4, len(YEARS), -1).sum(axis=2)
    mae_s, mae_e = [], []
    for si in range(4):
        ms, me = [], []
        for t in range(len(YEARS)):
            m = pair[si, t] & np.isfinite(sos[t])
            ms.append(np.mean(np.abs(source_sos[si, t][m] - sos[t][m])) if m.any() else np.nan)
            me.append(np.mean(np.abs(source_eos[si, t][m] - eos[t][m])) if m.any() else np.nan)
        mae_s.append(ms); mae_e.append(me)
    fig, ax = plt.subplots(2, 2, figsize=(11, 7), constrained_layout=True)
    colors = ["#0072B2", "#D55E00", "#009E73", "#CC79A7"]
    for si, name in enumerate(SOURCES):
        ax[0, 0].plot(YEARS, mae_s[si], marker="o", ms=2, color=colors[si], label=name)
        ax[0, 1].plot(YEARS, mae_e[si], marker="o", ms=2, color=colors[si], label=name)
        ax[1, 0].plot(YEARS, counts[si], color=colors[si], label=name)
    ax[0, 0].set_title("Fused–source absolute difference: SOS"); ax[0, 1].set_title("Fused–source absolute difference: EOS")
    ax[0, 0].set_ylabel("Mean absolute difference (days)"); ax[0, 1].set_ylabel("Mean absolute difference (days)")
    ax[1, 0].set_title("Contributing pixels by source"); ax[1, 0].set_ylabel("Pixel count")
    ax[1, 1].plot(YEARS, annual_q, color="black", marker="o")
    ax[1, 1].set_title("Mean number of contributing sources"); ax[1, 1].set_ylabel("Source count")
    for a in ax.flat:
        a.axvline(2014.5, color="0.35", ls="--", lw=1); a.set_xlabel("Year"); a.grid(alpha=.2)
    ax[0, 0].legend(ncol=2, fontsize=8)
    fig.suptitle("Fusion diagnostics; dashed line marks the 2014–2015 support transition")
    fig.savefig(output_path("rea_fusion_diagnostics.png"), dpi=180); plt.close(fig)


def main():
    root = input_path("public_a")
    sos_src, eos_src, pair, vip_factor, vegetated, ref, schemas = load_inputs(root)
    sos, su, sw = robust_fuse(sos_src, pair, vip_factor)
    eos, eu, ew = robust_fuse(eos_src, pair, vip_factor)
    q = pair.sum(axis=0).astype(np.uint8)
    coherent = np.isfinite(sos) & np.isfinite(eos) & (sos < eos)
    incoherent_count = ((q > 0) & ~coherent).reshape(len(YEARS), -1).sum(axis=1)
    sos[~coherent] = np.nan; eos[~coherent] = np.nan; su[~coherent] = np.nan; eu[~coherent] = np.nan; q[~coherent] = 0

    write_stack(output_path("rea_sos_2001_2020.tif"), sos, ref, P["phenology_nodata"], "float32", "day_of_year", "fused start of season")
    write_stack(output_path("rea_eos_2001_2020.tif"), eos, ref, P["phenology_nodata"], "float32", "day_of_year", "fused end of season")
    write_stack(output_path("rea_sos_uncertainty_2001_2020.tif"), su, ref, P["phenology_nodata"], "float32", "days", "weighted inter-product SOS disagreement")
    write_stack(output_path("rea_eos_uncertainty_2001_2020.tif"), eu, ref, P["phenology_nodata"], "float32", "days", "weighted inter-product EOS disagreement")
    qout = np.where(q > 0, q, P["qflag_nodata"]).astype(np.uint8)
    write_stack(output_path("rea_qflag_2001_2020.tif"), qout, ref, P["qflag_nodata"], "uint8", "source_count", "number of source products contributing to both SOS and EOS")
    make_figures(sos, eos, su, eu, q, sos_src, eos_src, pair, ref)

    counts = pair.reshape(4, len(YEARS), -1).sum(axis=2)
    valid_counts = coherent.reshape(len(YEARS), -1).sum(axis=1)
    audit = {
        "record_type": "construction_and_source_use_audit", "years": YEARS,
        "target_grid": ref, "inspected_source_schemas": schemas,
        "source_order": SOURCES,
        "contributing_pixel_counts": {SOURCES[i]: counts[i].astype(int).tolist() for i in range(4)},
        "valid_fused_pixel_counts": valid_counts.astype(int).tolist(),
        "source_supported_but_fused_incoherent_counts": incoherent_count.astype(int).tolist(),
        "mean_qflag_valid": [float(np.mean(q[t][q[t] > 0])) if np.any(q[t] > 0) else None for t in range(len(YEARS))],
        "transition_2014_2015": {
            "valid_pixels_2014": int(valid_counts[13]), "valid_pixels_2015": int(valid_counts[14]),
            "relative_change": float((valid_counts[14] - valid_counts[13]) / valid_counts[13]) if valid_counts[13] else None,
            "mean_sources_2014": float(np.mean(q[13][q[13] > 0])),
            "mean_sources_2015": float(np.mean(q[14][q[14] > 0])),
            "vipphen_pixels_2015": int(counts[1, 14]), "gimms3g_pixels_2015": int(counts[2, 14]),
        },
        "method": {
            "pairwise_availability": "a source contributes only when both its SOS and EOS are valid and SOS < EOS",
            "land_cover_exclusions": P["excluded_igbp_classes"],
            "temporal_reliability": "inverse of max(10 days, pixelwise median absolute source departure from annual source median)",
            "annual_agreement": "iterative Huber-like downweighting min(1, 10/absolute departure from fused estimate)",
            "vip_reliability": "ordinal factor (7-code)/7 for valid codes 0..6; lower code treated as stronger support",
            "uncertainty": "square root of weighted mean squared source departure, using exactly the estimate weights and sources",
            "temporal_smoothing": "none; unavailable source-years are never imputed",
        },
    }
    output_path("source_use_audit.json").write_text(json.dumps(audit, indent=2) + "\n")


if __name__ == "__main__":
    main()
