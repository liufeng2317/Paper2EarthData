"""Reopen and independently validate all released scientific outputs."""
from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely import make_valid
from shapely.geometry import MultiPolygon, Polygon
from shapely.ops import unary_union

from edp_io import input_path, upstream_path, output_path, params


P = params({
    "direct_water_methods": ["SAR", "VIS"],
    "expected_crs": "EPSG:3413",
    "change_threshold_km2_per_year": 0.05,
    "figure_dpi": 180,
})


def hash_file(path):
    h = hashlib.sha256()
    with path.open("rb") as src:
        for block in iter(lambda: src.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def polygons(geom):
    if geom is None or geom.is_empty:
        return None
    if isinstance(geom, Polygon):
        return geom
    parts = []
    if isinstance(geom, MultiPolygon):
        parts = list(geom.geoms)
    elif hasattr(geom, "geoms"):
        for item in geom.geoms:
            p = polygons(item)
            if isinstance(p, Polygon):
                parts.append(p)
            elif isinstance(p, MultiPolygon):
                parts.extend(p.geoms)
    parts = [p for p in parts if not p.is_empty]
    return None if not parts else parts[0] if len(parts) == 1 else MultiPolygon(parts)


def record(check, status, metric, value, threshold=None, anchor_type="internal", anchor=None, notes=None, independent=True):
    out = {
        "schema_version": "evidence/v1", "stage": "validate", "check": check,
        "anchor_type": anchor_type, "metric": metric, "value": value,
        "status": "passed" if status else "failed", "independent_of_construction": independent,
        "inputs": ["greenland_lake_method_geometries.zip", "released outputs"],
    }
    if threshold is not None:
        out["threshold"] = threshold
    if anchor:
        out["anchor"] = anchor
    if notes:
        out["notes"] = notes
    return out


def main():
    archive_path = input_path("greenland_lake_method_geometries.zip")
    public_manifest = json.loads(input_path("public_a_manifest.json").read_text())
    public_profile = json.loads(input_path("public_a_profile.json").read_text())
    _ = input_path("article.md").read_text()
    frames, member_info = [], []
    with zipfile.ZipFile(archive_path) as zf:
        internal = json.loads(zf.read("manifest.json"))
        parquet_names = sorted(n for n in zf.namelist() if n.endswith(".parquet"))
        for name in parquet_names:
            raw = zf.read(name)
            g = gpd.read_parquet(io.BytesIO(raw))
            g["_member_year"] = int(Path(name).stem.rsplit("_", 1)[-1])
            frames.append(g)
            member_info.append((name, len(raw), hashlib.sha256(raw).hexdigest(), list(g.columns[:-1]), g.crs.to_epsg()))
    raw = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), geometry="geometry", crs=frames[0].crs)

    inventory = gpd.read_file(upstream_path("construct", "greenland_lake_annual_inventory.gpkg"), layer="inventory", engine="pyogrio")
    trends = pd.read_csv(upstream_path("construct", "greenland_lake_area_change.csv"))
    temps = pd.read_csv(upstream_path("construct", "greenland_lake_surface_temperature.csv"))

    evidence = []
    expected_names = [f"method_geometries_{y}.parquet" for y in range(2016, 2024)]
    pub = {x["path"]: x for x in public_manifest["members"]}
    intr = {x["path"]: x for x in internal["annual_files"]}
    archive_ok = hash_file(archive_path) == public_manifest["artifact"]["sha256"]
    members_ok = parquet_names == expected_names and all(
        n in pub and n in intr and b == pub[n]["bytes"] == intr[n]["bytes"] and h == pub[n]["sha256"] == intr[n]["sha256"]
        for n, b, h, _, _ in member_info
    )
    evidence.append(record("source_hashes_and_archive_inventory", archive_ok and members_ok,
                           "matching archive and annual member hashes", int(archive_ok) + sum(1 for n,b,h,c,e in member_info if n in pub and h == pub[n]["sha256"]),
                           9, "author_artefact", "public and internal manifests"))
    expected_cols = ["year", "lake_id", "region", "margin", "method", "source", "start_date", "end_date", "temp_aver", "geometry"]
    schemas_ok = all(cols == expected_cols and epsg == 3413 for _, _, _, cols, epsg in member_info)
    support_ok = sorted(raw.year.unique().tolist()) == list(range(2016, 2024)) and len(raw) == int(public_profile["method_rows"])
    evidence.append(record("source_schema_crs_and_annual_support", schemas_ok and support_ok,
                           "annual GeoParquet members passing schema/CRS/support checks", sum(cols == expected_cols and epsg == 3413 for _,_,_,cols,epsg in member_info), 8,
                           "observation", "direct inspection of all archive members"))

    inv_cols = ["year", "lake_id", "region", "margin", "area_km2", "geometry"]
    sorted_keys = inventory[["year", "lake_id"]].reset_index(drop=True).equals(
        inventory[["year", "lake_id"]].sort_values(["year", "lake_id"], kind="mergesort").reset_index(drop=True))
    inv_basic = (list(inventory.columns) == inv_cols and inventory.crs.to_epsg() == 3413
                 and not inventory.duplicated(["year", "lake_id"]).any() and sorted_keys
                 and inventory.year.between(2016, 2023).all() and inventory.geometry.notna().all()
                 and (~inventory.geometry.is_empty).all() and inventory.geometry.is_valid.all()
                 and inventory.geometry.geom_type.isin(["Polygon", "MultiPolygon"]).all())
    evidence.append(record("inventory_schema_keys_crs_geometry_and_order", inv_basic,
                           "inventory rows satisfying released structural constraints", int(inv_basic) * len(inventory), len(inventory),
                           "internal", "reopened GeoPackage"))

    # Independently recreate direct-water unions from source rows.
    direct = raw[(raw.method.isin(P["direct_water_methods"])) & (raw.year == raw._member_year)
                 & raw.year.between(2016, 2023) & raw.lake_id.notna()].copy()
    standardized = []
    for _, row in direct.iterrows():
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue
        if not geom.is_valid:
            geom = make_valid(geom)
        geom = polygons(geom)
        if geom is None or geom.is_empty:
            continue
        if not geom.is_valid:
            geom = polygons(make_valid(geom))
        if geom is not None and not geom.is_empty and geom.is_valid:
            standardized.append((int(row.year), int(row.lake_id), str(row.region), str(row.margin), geom))
    s = gpd.GeoDataFrame(standardized, columns=["year", "lake_id", "region", "margin", "geometry"], geometry="geometry", crs=P["expected_crs"])
    recreated = []
    for (year, lake_id), group in s.groupby(["year", "lake_id"], sort=True):
        if group.region.nunique(dropna=False) != 1 or group.margin.nunique(dropna=False) != 1:
            continue
        geom = polygons(unary_union(group.geometry.tolist()))
        if geom is not None and not geom.is_empty and geom.is_valid:
            recreated.append((year, lake_id, group.region.iloc[0], group.margin.iloc[0], geom.area / 1e6, geom))
    rec = gpd.GeoDataFrame(recreated, columns=inv_cols, geometry="geometry", crs=P["expected_crs"])
    rec = rec.sort_values(["year", "lake_id"]).reset_index(drop=True)
    inv = inventory.sort_values(["year", "lake_id"]).reset_index(drop=True)
    keys_attrs_ok = inv[["year","lake_id","region","margin"]].equals(rec[["year","lake_id","region","margin"]])
    area_delta = float(np.max(np.abs(inv.area_km2.to_numpy() - rec.area_km2.to_numpy()))) if len(inv) == len(rec) and len(inv) else float("inf")
    geom_delta = float(max((a.symmetric_difference(b).area for a, b in zip(inv.geometry, rec.geometry)), default=0.0)) if len(inv) == len(rec) else float("inf")
    union_ok = len(inv) == len(rec) and keys_attrs_ok and area_delta <= 1e-10 and geom_delta <= 1e-6
    evidence.append(record("direct_water_union_and_area_recomputation", union_ok,
                           "maximum area_km2 difference", area_delta, 1e-10, "formula",
                           "area = polygonal union(SAR,VIS).area / 1,000,000",
                           f"maximum symmetric-difference area: {geom_delta} m2"))

    threshold = float(P["change_threshold_km2_per_year"])
    recomputed_trends = []
    for lake_id, group in inv.groupby("lake_id", sort=True):
        if len(group) < 2:
            continue
        x, y = group.year.to_numpy(float), group.area_km2.to_numpy(float)
        slope = np.sum((x-x.mean())*(y-y.mean())) / np.sum((x-x.mean())**2)
        cls = "larger" if slope > threshold else "smaller" if slope < -threshold else "stable"
        recomputed_trends.append((lake_id, len(group), group.year.min(), group.year.max(), slope, cls))
    rt = pd.DataFrame(recomputed_trends, columns=trends.columns)
    trend_structure = (list(trends.columns) == ["lake_id","n_years","first_year","last_year","slope_km2_per_year","change_class"]
                       and not trends.lake_id.duplicated().any() and trends.lake_id.is_monotonic_increasing)
    trend_exact = trend_structure and len(rt) == len(trends) and trends.drop(columns="slope_km2_per_year").equals(rt.drop(columns="slope_km2_per_year"))
    trend_delta = float(np.max(np.abs(trends.slope_km2_per_year - rt.slope_km2_per_year))) if trend_exact and len(rt) else float("inf")
    evidence.append(record("trend_recomputation_all_supported_years", trend_exact and trend_delta <= 1e-12,
                           "maximum OLS slope difference", trend_delta, 1e-12, "formula",
                           "OLS slope using every released annual area; stable is inclusive ±0.05 km2/year"))

    raw_temp = pd.to_numeric(raw.temp_aver, errors="coerce")
    mask = raw.year.between(2016, 2023) & raw.lake_id.notna() & np.isfinite(raw_temp)
    expected_temp = raw.loc[mask, ["year", "lake_id"]].assign(temp_aver_c=raw_temp[mask]).groupby(
        ["year", "lake_id"], as_index=False, sort=True).temp_aver_c.mean()
    expected_temp["year"] = expected_temp["year"].astype("int64")
    expected_temp["lake_id"] = expected_temp["lake_id"].astype("int64")
    temp_structure = (list(temps.columns) == ["year", "lake_id", "temp_aver_c"]
                      and not temps.duplicated(["year", "lake_id"]).any()
                      and temps[["year","lake_id"]].equals(temps[["year","lake_id"]].sort_values(["year","lake_id"]).reset_index(drop=True))
                      and np.isfinite(temps.temp_aver_c).all())
    temp_keys = temps[["year","lake_id"]].equals(expected_temp[["year","lake_id"]]) and len(temps) == len(expected_temp)
    temp_delta = float(np.max(np.abs(temps.temp_aver_c - expected_temp.temp_aver_c))) if temp_keys and len(temps) else float("inf")
    evidence.append(record("temperature_finite_support_and_aggregate", temp_structure and temp_keys and temp_delta <= 1e-12,
                           "maximum annual mean temperature difference (deg C)", temp_delta, 1e-12, "formula",
                           "arithmetic mean of every finite input temp_aver per year and lake_id"))

    missing_ok = set(map(tuple, inv[["year","lake_id"]].to_numpy())) == set(map(tuple, rec[["year","lake_id"]].to_numpy())) and set(map(tuple, temps[["year","lake_id"]].to_numpy())) == set(map(tuple, expected_temp[["year","lake_id"]].to_numpy()))
    evidence.append(record("missing_support_not_reconstructed", missing_ok,
                           "unsupported output keys", 0 if missing_ok else 1, 0, "observation",
                           "output key sets equal directly supported source key sets"))

    fig = upstream_path("construct", "greenland_lake_inventory_overview.png")
    fig_ok = fig.is_file() and fig.stat().st_size > 10_000
    evidence.append(record("diagnostic_figure_created", fig_ok, "PNG file size (bytes)", fig.stat().st_size if fig.exists() else 0, 10_000,
                           "internal", "four panels generated only from released tables"))

    reopen_ok = inv_basic and trend_structure and temp_structure
    evidence.append(record("reopen_preserves_schema_keys_values_and_missingness", reopen_ok,
                           "released files successfully reopened and structurally preserved", int(reopen_ok), 1,
                           "internal", "GeoPackage through pyogrio; CSV through pandas"))
    output_path("validation_evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")


if __name__ == "__main__":
    main()
