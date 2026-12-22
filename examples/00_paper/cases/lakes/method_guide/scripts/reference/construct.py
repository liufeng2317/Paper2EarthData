"""Construct the annual lake inventory and its table/figure derivatives."""
from __future__ import annotations

import hashlib
import io
import json
import math
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from shapely import make_valid
from shapely.geometry import MultiPolygon, Polygon
from shapely.ops import unary_union

from edp_io import input_path, output_path, params


P = params({
    "direct_water_methods": ["SAR", "VIS"],
    "expected_crs": "EPSG:3413",
    "change_threshold_km2_per_year": 0.05,
    "figure_dpi": 180,
})

EXPECTED_COLUMNS = [
    "year", "lake_id", "region", "margin", "method", "source",
    "start_date", "end_date", "temp_aver", "geometry",
]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as src:
        for block in iter(lambda: src.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def polygonal(geom):
    """Return only polygon components, recursively, or None."""
    if geom is None or geom.is_empty:
        return None
    if isinstance(geom, Polygon):
        return geom
    if isinstance(geom, MultiPolygon):
        parts = [g for g in geom.geoms if not g.is_empty]
    elif hasattr(geom, "geoms"):
        parts = [p for g in geom.geoms for p in ([polygonal(g)] if polygonal(g) is not None else [])]
    else:
        return None
    if not parts:
        return None
    flat = []
    for part in parts:
        if isinstance(part, Polygon):
            flat.append(part)
        elif isinstance(part, MultiPolygon):
            flat.extend([p for p in part.geoms if not p.is_empty])
    if not flat:
        return None
    return flat[0] if len(flat) == 1 else MultiPolygon(flat)


def read_archive():
    archive = input_path("greenland_lake_method_geometries.zip")
    public_manifest = json.loads(input_path("public_a_manifest.json").read_text())
    public_profile = json.loads(input_path("public_a_profile.json").read_text())
    article_hash = sha256_file(input_path("article.md"))
    frames, member_records = [], []
    with zipfile.ZipFile(archive) as zf:
        names = zf.namelist()
        internal_manifest = json.loads(zf.read("manifest.json"))
        for name in sorted(n for n in names if n.startswith("method_geometries_") and n.endswith(".parquet")):
            raw = zf.read(name)
            gdf = gpd.read_parquet(io.BytesIO(raw))
            gdf["_member"] = name
            gdf["_row"] = np.arange(len(gdf), dtype=np.int64)
            frames.append(gdf)
            member_records.append({
                "path": name, "bytes": len(raw), "sha256": sha256_bytes(raw),
                "rows": len(gdf), "columns": [c for c in gdf.columns if not c.startswith("_")],
                "dtypes": {c: str(gdf[c].dtype) for c in EXPECTED_COLUMNS},
                "crs": gdf.crs.to_string() if gdf.crs is not None else None,
                "epsg": gdf.crs.to_epsg() if gdf.crs is not None else None,
                "geometry_types": {str(k): int(v) for k, v in gdf.geometry.geom_type.value_counts(dropna=False).items()},
            })
    return (
        gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), geometry="geometry", crs=frames[0].crs),
        names, member_records, internal_manifest, public_manifest, public_profile,
        sha256_file(archive), article_hash,
    )


def add_exclusion(rows, row, reason):
    rows.append({
        "member": row["_member"], "row_number": int(row["_row"]),
        "year": row.get("year"), "lake_id": row.get("lake_id"),
        "method": row.get("method"), "reason": reason,
    })


def make_figure(inventory, trends, path):
    fig, axes = plt.subplots(2, 2, figsize=(12.5, 10), constrained_layout=True)
    for ax, year in zip(axes[0], (2016, 2023)):
        part = inventory[inventory.year == year]
        if len(part):
            part.plot(ax=ax, color="#2677a6", edgecolor="none", linewidth=0)
        ax.set_title(f"{year} direct-water inventory (n={len(part):,})")
        ax.set_aspect("equal", adjustable="box")
        ax.set_xlabel("Easting (m, EPSG:3413)")
        ax.set_ylabel("Northing (m, EPSG:3413)")
        ax.ticklabel_format(style="sci", axis="both", scilimits=(0, 0))

    annual = inventory.groupby("year", sort=True).agg(
        lake_count=("lake_id", "size"), total_area_km2=("area_km2", "sum")
    )
    ax = axes[1, 0]
    line1 = ax.plot(annual.index, annual.lake_count, marker="o", color="#274c77", label="Lake count")
    ax.set_xlabel("Year")
    ax.set_ylabel("Observed lake count", color="#274c77")
    ax.tick_params(axis="y", labelcolor="#274c77")
    ax.set_xticks(annual.index)
    ax2 = ax.twinx()
    line2 = ax2.plot(annual.index, annual.total_area_km2, marker="s", color="#d97706", label="Total area")
    ax2.set_ylabel("Total observed area (km²)", color="#d97706")
    ax2.tick_params(axis="y", labelcolor="#d97706")
    ax.legend(line1 + line2, [x.get_label() for x in line1 + line2], loc="best")
    ax.set_title("Greenland-wide annual support")
    ax.grid(alpha=0.25)

    ax = axes[1, 1]
    colors = {"smaller": "#d97706", "stable": "#777777", "larger": "#2677a6"}
    for cls in ("smaller", "stable", "larger"):
        values = trends.loc[trends.change_class == cls, "slope_km2_per_year"]
        if len(values):
            ax.hist(values, bins=35, alpha=0.62, color=colors[cls], label=f"{cls} (n={len(values):,})")
    threshold = float(P["change_threshold_km2_per_year"])
    ax.axvline(-threshold, color="black", linestyle="--", linewidth=0.8)
    ax.axvline(threshold, color="black", linestyle="--", linewidth=0.8)
    ax.set_xlabel("OLS area-change rate (km²/year)")
    ax.set_ylabel("Lake count")
    ax.set_title("Area-change rates by class")
    ax.legend()
    ax.grid(alpha=0.2)
    fig.suptitle("Greenland ice-marginal lake inventory, 2016–2023", fontsize=15)
    fig.savefig(path, dpi=int(P["figure_dpi"]), bbox_inches="tight")
    plt.close(fig)


def main():
    (raw, archive_names, members, internal_manifest, public_manifest, public_profile,
     archive_hash, article_hash) = read_archive()

    expected_epsg = int(str(P["expected_crs"]).split(":")[-1])
    direct_methods = set(P["direct_water_methods"])
    exclusions, repairs = [], []
    input_invalid = int((~raw.geometry.is_valid & raw.geometry.notna()).sum())
    input_empty = int(raw.geometry.is_empty.sum())
    input_null_geometry = int(raw.geometry.isna().sum())
    exact_duplicates = int(raw.drop(columns="geometry").assign(geometry=raw.geometry.to_wkb()).duplicated().sum())

    # Temperature support is intentionally independent of method and geometry filters.
    temp_source = raw.copy()
    temp_source["temp_aver"] = pd.to_numeric(temp_source["temp_aver"], errors="coerce")
    valid_temp_key = (
        temp_source["year"].between(2016, 2023) & temp_source["lake_id"].notna()
        & np.isfinite(temp_source["temp_aver"])
    )
    temperatures = (temp_source.loc[valid_temp_key]
        .groupby(["year", "lake_id"], as_index=False, sort=True)["temp_aver"].mean()
        .rename(columns={"temp_aver": "temp_aver_c"}))
    temperatures["year"] = temperatures["year"].astype("int64")
    temperatures["lake_id"] = temperatures["lake_id"].astype("int64")
    temperatures = temperatures.sort_values(["year", "lake_id"], kind="mergesort").reset_index(drop=True)

    candidates = []
    for _, row in raw.iterrows():
        filename_year = int(Path(row["_member"]).stem.rsplit("_", 1)[-1])
        if pd.isna(row["year"]) or int(row["year"]) != filename_year:
            add_exclusion(exclusions, row, "year_disagrees_with_member")
            continue
        if int(row["year"]) < 2016 or int(row["year"]) > 2023:
            add_exclusion(exclusions, row, "year_outside_2016_2023")
            continue
        if pd.isna(row["lake_id"]):
            add_exclusion(exclusions, row, "missing_lake_id")
            continue
        if row["method"] not in direct_methods:
            add_exclusion(exclusions, row, "not_direct_water_method")
            continue
        geom = row.geometry
        if geom is None or geom.is_empty:
            add_exclusion(exclusions, row, "null_or_empty_geometry")
            continue
        was_invalid = not geom.is_valid
        if was_invalid:
            geom = make_valid(geom)
        geom = polygonal(geom)
        if geom is None or geom.is_empty:
            add_exclusion(exclusions, row, "no_polygon_after_standardization")
            continue
        if not geom.is_valid:
            geom = polygonal(make_valid(geom))
        if geom is None or geom.is_empty or not geom.is_valid:
            add_exclusion(exclusions, row, "unrepairable_geometry")
            continue
        if was_invalid:
            repairs.append({
                "member": row["_member"], "row_number": int(row["_row"]),
                "year": int(row["year"]), "lake_id": int(row["lake_id"]),
                "method": row["method"], "repair": "shapely.make_valid_and_polygon_extract",
            })
        rec = row.copy()
        rec["geometry"] = geom
        candidates.append(rec)

    direct = gpd.GeoDataFrame(candidates, geometry="geometry", crs=raw.crs)
    output_rows = []
    if len(direct):
        for (year, lake_id), group in direct.groupby(["year", "lake_id"], sort=True):
            conflict = []
            attrs = {}
            for attr in ("region", "margin"):
                values = sorted({str(x) for x in group[attr].dropna().unique()})
                if len(values) != 1:
                    conflict.append(attr)
                else:
                    attrs[attr] = values[0]
            if conflict:
                for _, row in group.iterrows():
                    add_exclusion(exclusions, row, "conflicting_" + "_and_".join(conflict))
                continue
            geom = polygonal(unary_union(list(group.geometry)))
            if geom is not None and not geom.is_valid:
                geom = polygonal(make_valid(geom))
            if geom is None or geom.is_empty or not geom.is_valid:
                for _, row in group.iterrows():
                    add_exclusion(exclusions, row, "invalid_group_union")
                continue
            output_rows.append({
                "year": int(year), "lake_id": int(lake_id),
                "region": attrs["region"], "margin": attrs["margin"],
                "area_km2": float(geom.area / 1_000_000.0), "geometry": geom,
            })

    inventory = gpd.GeoDataFrame(output_rows, geometry="geometry", crs=P["expected_crs"])
    inventory = inventory[["year", "lake_id", "region", "margin", "area_km2", "geometry"]]
    inventory = inventory.sort_values(["year", "lake_id"], kind="mergesort").reset_index(drop=True)

    trend_rows = []
    threshold = float(P["change_threshold_km2_per_year"])
    for lake_id, group in inventory.groupby("lake_id", sort=True):
        group = group.sort_values("year")
        if len(group) < 2:
            continue
        x = group.year.to_numpy(dtype=float)
        y = group.area_km2.to_numpy(dtype=float)
        slope = float(np.sum((x - x.mean()) * (y - y.mean())) / np.sum((x - x.mean()) ** 2))
        change_class = "larger" if slope > threshold else "smaller" if slope < -threshold else "stable"
        trend_rows.append({
            "lake_id": int(lake_id), "n_years": int(len(group)),
            "first_year": int(group.year.iloc[0]), "last_year": int(group.year.iloc[-1]),
            "slope_km2_per_year": slope, "change_class": change_class,
        })
    trends = pd.DataFrame(trend_rows, columns=[
        "lake_id", "n_years", "first_year", "last_year", "slope_km2_per_year", "change_class"
    ]).sort_values("lake_id", kind="mergesort").reset_index(drop=True)

    inventory.to_file(output_path("greenland_lake_annual_inventory.gpkg"), layer="inventory",
                      driver="GPKG", index=False, engine="pyogrio")
    trends.to_csv(output_path("greenland_lake_area_change.csv"), index=False, float_format="%.15g")
    temperatures.to_csv(output_path("greenland_lake_surface_temperature.csv"), index=False, float_format="%.15g")
    make_figure(inventory, trends, output_path("greenland_lake_inventory_overview.png"))

    exclusion_df = pd.DataFrame(exclusions, columns=["member", "row_number", "year", "lake_id", "method", "reason"])
    exclusion_df.to_csv(output_path("construction_exclusions.csv"), index=False)
    pd.DataFrame(repairs, columns=["member", "row_number", "year", "lake_id", "method", "repair"]).to_csv(
        output_path("geometry_repairs.csv"), index=False)

    annual_input = []
    for year, group in raw.groupby("year", sort=True):
        inv = inventory[inventory.year == int(year)]
        finite_keys = temperatures[temperatures.year == int(year)]
        annual_input.append({
            "year": int(year), "input_rows": int(len(group)), "input_unique_lakes": int(group.lake_id.nunique()),
            "direct_water_rows": int(group.method.isin(direct_methods).sum()),
            "output_lakes": int(len(inv)), "output_area_km2": float(inv.area_km2.sum()),
            "finite_temperature_rows": int(np.isfinite(pd.to_numeric(group.temp_aver, errors="coerce")).sum()),
            "temperature_output_keys": int(len(finite_keys)),
            "inventory_lakes_without_temperature": int(len(set(inv.lake_id) - set(finite_keys.lake_id))),
        })
    pub_members = {x["path"]: x for x in public_manifest.get("members", [])}
    int_members = {x["path"]: x for x in internal_manifest.get("annual_files", [])}
    expected_annual_names = [f"method_geometries_{y}.parquet" for y in range(2016, 2024)]
    diagnostics = {
        "schema_version": "construction-diagnostics/v1",
        "method": {
            "direct_water_methods": sorted(direct_methods),
            "geometry_combination": "polygonal union per year and lake_id",
            "temperature_aggregation": "arithmetic mean of all finite input row values per year and lake_id, independent of geometry/method filtering",
            "trend_estimator": "ordinary least-squares slope from all supported annual inventory rows",
            "change_threshold_km2_per_year": threshold,
            "stable_interval": [-threshold, threshold],
        },
        "input_provenance": {
            "archive_sha256": archive_hash,
            "archive_sha256_matches_public_manifest": archive_hash == public_manifest["artifact"]["sha256"],
            "article_sha256": article_hash,
            "archive_names": archive_names,
            "annual_member_names_match_expected": sorted(m["path"] for m in members) == expected_annual_names,
            "members": members,
            "member_hashes_match_public_manifest": all(m["path"] in pub_members and m["sha256"] == pub_members[m["path"]]["sha256"] for m in members),
            "member_hashes_match_internal_manifest": all(m["path"] in int_members and m["sha256"] == int_members[m["path"]]["sha256"] for m in members),
            "public_profile": public_profile,
        },
        "inspection": {
            "input_rows": int(len(raw)), "unique_lakes": int(raw.lake_id.nunique()),
            "columns_match_declared_schema": all(m["columns"] == EXPECTED_COLUMNS for m in members),
            "all_member_crs_epsg": sorted({m["epsg"] for m in members}),
            "geometry_types": {str(k): int(v) for k, v in raw.geometry.geom_type.value_counts(dropna=False).items()},
            "invalid_geometries": input_invalid, "empty_geometries": input_empty,
            "null_geometries": input_null_geometry, "exact_duplicate_records": exact_duplicates,
            "categories": {c: sorted(str(x) for x in raw[c].dropna().unique()) for c in ("region", "margin", "method", "source")},
            "missing_by_column": {c: int(raw[c].isna().sum()) for c in EXPECTED_COLUMNS},
            "year_values": sorted(int(x) for x in raw.year.unique()),
        },
        "construction": {
            "direct_water_candidate_rows": int(raw.method.isin(direct_methods).sum()),
            "geometry_repairs": int(len(repairs)), "excluded_rows": int(len(exclusions)),
            "exclusion_counts": dict(sorted(Counter(x["reason"] for x in exclusions).items())),
            "annual": annual_input, "inventory_rows": int(len(inventory)),
            "inventory_unique_lakes": int(inventory.lake_id.nunique()),
            "temperature_finite_input_rows": int(valid_temp_key.sum()),
            "temperature_output_rows": int(len(temperatures)),
            "trend_rows": int(len(trends)),
            "trend_class_counts": {str(k): int(v) for k, v in trends.change_class.value_counts().sort_index().items()},
        },
    }
    output_path("construction_diagnostics.json").write_text(json.dumps(diagnostics, indent=2) + "\n")


if __name__ == "__main__":
    main()
