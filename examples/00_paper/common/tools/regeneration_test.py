"""Regeneration test: does a delivered construction rebuild its product, and regenerate it on changed input,
without any agent or code edits?

For one delivered run (any agent, any layout) the test:

1. Locates the construction (adapters: executable-data-product contract v1
   `workflow/run.py` + `pipeline.json`, run as `run.py --input --output`; skill layout `construction/regenerate.py`;
   general-agent code under `output/construction/`, `output/*.py` or the run root;
   ordered stage scripts `exp/<NN_stage>/scripts/*.py`).
2. Scans it for absolute paths. A path into an existing directory outside the
   sandbox means the code would read or write the original run (and could destroy
   its evidence), so it is NOT executed: recorded as `not_relocatable`.
3. (i) Reproduction: copies the code into a fresh sandbox next to the original input
   and runs it; compares the regenerated scientific files with the delivered ones.
4. (ii) Changed support: builds a perturbed input (case registry below), runs the same
   code on it, and checks the output against the perturbation's expectation.
   The perturbed bundle is made self-consistent: checksums (and adjacent size fields) of
   replaced files, and row counts of replaced tables, are updated in the bundle's own JSON manifests. Checksum pins in the
   construction are handled transparently: in a configuration file they are replaced (a
   configuration edit, allowed); in code the run is recorded as needing a code edit
   (`input_pin_in_code`) and re-run once with only the hash strings substituted
   (`changed_support_pin_substituted`, a secondary diagnostic).

Outcome per phase: `ok_exact`, `ok_within_tolerance`, `ran_output_differs`,
`run_failed`, `not_relocatable`, `entry_not_found`, `not_applicable`; failures carry a
cause from stderr (`input_pin`, `missing_path`, `shape_or_index`, `import`, `assertion`, `other`).

Usage:
  python regeneration_test.py --case spei12 --run-dir <run> --input-dir <input> \
      --delivered-dir <dir with delivered product> [--json out.json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

# absolute paths under the top-level folders of the hosts the sessions ran on
_TOPS = {"home", "mnt", "data", "tmp", "Users", "opt", "scratch", Path(__file__).resolve().parts[1],
         *(Path(v).resolve().parts[1] for v in [os.environ.get("PAPER2EARTHDATA_DATA_ARCHIVE_DIR")] if v)}
ABS = re.compile(r"""["'`(\s=](/(?:%s)/[^\s"'`)]+)""" % "|".join(re.escape(t) for t in sorted(_TOPS)))
CODE_SUFFIXES = {".py", ".R", ".r", ".sh"}
CONFIG_SUFFIXES = {".yaml", ".yml", ".json", ".toml", ".cfg", ".ini"}
REPO_ROOT = Path(__file__).resolve().parents[4]  # examples/00_paper/common/tools -> repository (run as a plain script)
ENTRY_NAMES = re.compile(r"^(regenerate|main|run|build|process|construct|make)\w*\.py$")


# ---------------------------------------------------------------- case registry

def _spei12_subset(src: Path, dst: Path) -> dict:
    """Spatial subset (first 10 x 10 cells). SPEI is fitted per cell, so values on the
    retained cells must equal the delivered product exactly."""
    import netCDF4
    name = "monthly_precipitation_pet.nc"
    with netCDF4.Dataset(src / name) as s, netCDF4.Dataset(dst / name, "w", format="NETCDF4") as d:
        d.setncatts({k: s.getncattr(k) for k in s.ncattrs()})
        sizes = {"time": len(s.dimensions["time"]), "latitude": 10, "longitude": 10}
        for dim, n in sizes.items():
            d.createDimension(dim, n)
        for v in s.variables.values():
            kw = {"fill_value": v.getncattr("_FillValue")} if "_FillValue" in v.ncattrs() else {}
            o = d.createVariable(v.name, v.dtype, v.dimensions, **kw)
            o.setncatts({k: v.getncattr(k) for k in v.ncattrs() if k != "_FillValue"})
            sl = tuple(slice(0, 10) if dim in ("latitude", "longitude") else slice(None) for dim in v.dimensions)
            o[:] = v[sl]
    for extra in src.iterdir():
        if extra.name != name and not (dst / extra.name).exists():
            (dst / extra.name).symlink_to(extra.resolve())
    return {"description": "spatial subset latitude[0:10], longitude[0:10]",
            "subset": {"latitude": [0, 10], "longitude": [0, 10]}}


def _spei12_check_changed(regen: Path, delivered: Path, meta: dict) -> tuple[str, dict]:
    import netCDF4
    f = "spei12.nc"
    if not (regen / f).is_file():
        return "run_failed", {"cause": "product_missing"}
    with netCDF4.Dataset(regen / f) as r, netCDF4.Dataset(delivered / f) as o:
        a = np.ma.filled(r["spei12"][:].astype(float), np.nan)
        b = np.ma.filled(o["spei12"][:].astype(float), np.nan)[:, :10, :10]
    if a.shape != b.shape:
        return "ran_output_differs", {"shape": list(a.shape), "expected": list(b.shape)}
    return _compare_arrays(a, b)


def _link_rest(src: Path, dst: Path, done: set[str]) -> None:
    for extra in src.iterdir():
        if extra.name not in done and not (dst / extra.name).exists():
            (dst / extra.name).symlink_to(extra.resolve())


SIZE_KEYS = {"size", "bytes", "size_bytes", "file_size", "file_size_bytes", "n_bytes", "nbytes"}
ROW_KEYS = {"rows", "row_count", "n_rows", "num_rows", "records", "n_records"}


def _table_rows(p: Path) -> int | None:
    import pandas as pd
    if p.suffix == ".parquet":
        return len(pd.read_parquet(p))
    if p.name.endswith((".csv", ".csv.gz")):
        return len(pd.read_csv(p))
    return None


def pin_map(src: Path, dst: Path) -> dict[str, str]:
    """Old -> new SHA-256 of every input file the perturbation replaced (same relative path)."""
    pins = {}
    for p in dst.rglob("*"):
        if p.is_file() and not p.is_symlink() and (src / p.relative_to(dst)).is_file():
            o, n = sha256_file(src / p.relative_to(dst)), sha256_file(p)
            if o != n:
                pins[o] = n
    return pins


def refresh_manifests(root: Path, pins: dict[str, str]) -> list[str]:
    """Make a perturbed bundle self-consistent: in every JSON manifest under `root`, replace
    the checksums of replaced files and the size and row-count fields next to them. Symlinked manifests are
    materialised first so the original input is never touched."""
    sizes, rows = {}, {}
    for p in root.rglob("*"):
        if p.is_file() and not p.is_symlink():
            h = sha256_file(p)
            sizes.setdefault(h, p.stat().st_size)
            if h in pins.values():
                rows[h] = _table_rows(p)
    touched = []
    for p in root.rglob("*.json"):
        text = p.read_text(encoding="utf-8", errors="replace")
        if not any(o in text for o in pins):
            continue
        for o, n in pins.items():
            text = text.replace(o, n)
        try:
            doc = json.loads(text)
        except json.JSONDecodeError:
            doc = None
        if doc is not None:
            def walk(x):
                if isinstance(x, dict):
                    hit = next((v for v in x.values() if isinstance(v, str) and v in sizes), None)
                    for k in list(x):
                        if hit and k in SIZE_KEYS and isinstance(x[k], int):
                            x[k] = sizes[hit]
                        if hit and k in ROW_KEYS and isinstance(x[k], int) and rows.get(hit) is not None:
                            x[k] = rows[hit]
                        walk(x[k])
                elif isinstance(x, list):
                    for v in x:
                        walk(v)
            walk(doc)
            text = json.dumps(doc, indent=2)
        if p.is_symlink():
            p.unlink()
        p.write_text(text)
        touched.append(str(p.relative_to(root)))
    return touched


# Rows the regenerated and expected tables may differ by (missing or extra keys), as a share of the
# expected rows, at least one row; within it, the shared rows decide (E-NGPS: a construction may lack one of
# 34,019 rows, a row the construction drops in the full product as well)
KEY_DIFF_TOLERANCE = 1e-4


def _compare_frames(a, b, key: list[str]) -> tuple[str, dict]:
    """Compare numeric columns of two tables on shared keys. Key sets must be equal, or differ by at most
    KEY_DIFF_TOLERANCE of the expected rows (then at best ``ok_within_tolerance``)."""
    ka, kb = set(map(tuple, a[key].astype(str).to_numpy())), set(map(tuple, b[key].astype(str).to_numpy()))
    key_diff = {}
    if ka != kb:
        missing, extra = len(kb - ka), len(ka - kb)
        if missing + extra > max(1, int(KEY_DIFF_TOLERANCE * len(b))):
            return "ran_output_differs", {"rows": len(a), "expected_rows": len(b), "cause": "key_set_differs",
                                          "missing_rows": missing, "extra_rows": extra}
        key_diff = {"missing_rows": missing, "extra_rows": extra, "expected_rows": len(b)}
    m = a.merge(b, on=key, suffixes=("_r", "_o"))
    num = [c for c in b.columns if c not in key and c in a.columns and b[c].dtype.kind in "fiu"]
    worst = ("ok_exact", {})
    order = ["ok_exact", "ok_within_tolerance", "ran_output_differs"]
    for c in num:
        st, info = _compare_arrays(m[f"{c}_r"].to_numpy(float), m[f"{c}_o"].to_numpy(float))
        if order.index(st) > order.index(worst[0]):
            worst = (st, dict(info, column=c))
    if key_diff and worst[0] == "ok_exact":
        worst = ("ok_within_tolerance", worst[1])
    if worst[0] == "ran_output_differs":   # where it differs, for a reader of the report
        import numpy as np
        cells, examples = 0, []
        for c in num:
            x, y = m[f"{c}_r"].to_numpy(float), m[f"{c}_o"].to_numpy(float)
            bad = ~((np.isnan(x) & np.isnan(y)) | np.isclose(x, y, equal_nan=False))
            cells += int(bad.sum())
            for i in np.flatnonzero(bad)[:max(0, 6 - len(examples))]:
                examples.append({**{k: str(m[k].iloc[i]) for k in key}, "column": c,
                                 "expected": None if np.isnan(y[i]) else float(y[i]),
                                 "got": None if np.isnan(x[i]) else float(x[i])})
        worst = (worst[0], dict(worst[1], differing_cells=cells, differing_examples=examples))
    return worst[0], dict(worst[1], rows=len(m), **key_diff)


# visea: per-site construction -> site subset; retained sites must be unchanged.
VISEA_SITES = 20


def _visea_subset(src: Path, dst: Path) -> dict:
    import netCDF4
    import pandas as pd
    name = "visea_public_inputs.nc"
    with netCDF4.Dataset(src / name) as s, netCDF4.Dataset(dst / name, "w", format="NETCDF4") as d:
        d.setncatts({k: s.getncattr(k) for k in s.ncattrs()})
        for dim, obj in s.dimensions.items():
            d.createDimension(dim, VISEA_SITES if dim == "site" else (None if obj.isunlimited() else len(obj)))
        for v in s.variables.values():
            kw = {"fill_value": v.getncattr("_FillValue")} if "_FillValue" in v.ncattrs() else {}
            o = d.createVariable(v.name, v.dtype, v.dimensions, **kw)
            o.setncatts({k: v.getncattr(k) for k in v.ncattrs() if k != "_FillValue"})
            o[:] = v[tuple(slice(0, VISEA_SITES) if dim == "site" else slice(None) for dim in v.dimensions)]
    meta = pd.read_csv(src / "site_metadata.csv")
    meta[meta["site_index"] < VISEA_SITES].to_csv(dst / "site_metadata.csv", index=False)
    _link_rest(src, dst, {name, "site_metadata.csv"})
    return {"description": f"site subset: first {VISEA_SITES} of 68 sites", "sites": VISEA_SITES}


def _visea_check_changed(regen: Path, delivered: Path, meta: dict) -> tuple[str, dict]:
    import netCDF4
    f = "visea_et.nc"
    if not (regen / f).is_file():
        return "run_failed", {"cause": "product_missing"}
    with netCDF4.Dataset(regen / f) as r, netCDF4.Dataset(delivered / f) as o:
        rid = [str(x) for x in r["site_id"][:]]
        oid = [str(x) for x in o["site_id"][:]][:meta["sites"]]
        if rid != oid:
            return "ran_output_differs", {"cause": "site_set_differs", "sites": len(rid)}
        a = np.ma.filled(r["et"][:].astype(float), np.nan)
        b = np.ma.filled(o["et"][:].astype(float), np.nan)[..., :meta["sites"]]
    if a.shape != b.shape:
        return "ran_output_differs", {"shape": list(a.shape), "expected": list(b.shape)}
    return _compare_arrays(a, b)


# engps: per-station IWV -> station subset; retained stations must be unchanged.
ENGPS_STATIONS = 10


def _engps_subset(src: Path, dst: Path) -> dict:
    import io
    import zipfile
    import pandas as pd
    name = "engps_iwv_public_a.zip"
    with zipfile.ZipFile(src / name) as z, zipfile.ZipFile(dst / name, "w", zipfile.ZIP_DEFLATED) as out:
        man = pd.read_csv(z.open("station_manifest.csv"))
        keep = list(dict.fromkeys(man["station"]))[:ENGPS_STATIONS]
        out.writestr("station_manifest.csv", man[man["station"].isin(keep)].to_csv(index=False))
        gps = pd.read_csv(z.open("gps_ztd_sigma_igs14_2020.csv.gz"), compression="gzip", dtype=str, keep_default_na=False)
        buf = io.BytesIO()
        gps[gps["station"].isin(keep)].to_csv(buf, index=False, compression={"method": "gzip", "mtime": 0})
        out.writestr("gps_ztd_sigma_igs14_2020.csv.gz", buf.getvalue())
        for info in z.infolist():
            if info.filename.startswith("era5/") and info.filename.split("/")[-1].split(".")[0] in keep:
                out.writestr(info, z.read(info))
    _link_rest(src, dst, {name})
    return {"description": f"station subset: first {ENGPS_STATIONS} stations", "stations": keep}


def _engps_check_changed(regen: Path, delivered: Path, meta: dict) -> tuple[str, dict]:
    import pandas as pd
    f = "engps_iwv_product.csv"
    if not (regen / f).is_file():
        return "run_failed", {"cause": "product_missing"}
    a, b = pd.read_csv(regen / f), pd.read_csv(delivered / f)
    b = b[b["station"].isin(meta["stations"])]
    return _compare_frames(a, b, ["station", "timestamp_utc"])


# bec: correction fitted on calibration matchups, applied pointwise -> keep the
# calibration set, halve the prediction support; retained queries must be unchanged.
def _bec_subset(src: Path, dst: Path) -> dict:
    import pandas as pd
    sup = pd.read_parquet(src / "prediction_support.parquet")
    keep = sup.iloc[: len(sup) // 2]
    keep.to_parquet(dst / "prediction_support.parquet", index=False)
    _link_rest(src, dst, {"prediction_support.parquet"})
    return {"description": f"prediction support: first {len(keep)} of {len(sup)} queries; calibration unchanged",
            "query_ids": keep["query_id"].astype(str).tolist()}


BEC_PRODUCT = "bec_southern_ocean_sss_corrected.parquet"  # the request's product name


def _pick_product(files: list[Path]) -> Path | None:
    """The product among several tables (a run may also deliver diagnostics tables)."""
    named = [f for f in files if f.name == BEC_PRODUCT]
    return (named or files or [None])[0]


def _bec_check_changed(regen: Path, delivered: Path, meta: dict) -> tuple[str, dict]:
    import pandas as pd
    files = sorted(regen.rglob("*.parquet"))
    if not files:
        return "run_failed", {"cause": "product_missing"}
    a = pd.read_parquet(_pick_product(files))
    b = pd.read_parquet(_pick_product(sorted(delivered.glob("*.parquet"))))
    a["query_id"], b["query_id"] = a["query_id"].astype(str), b["query_id"].astype(str)
    return _compare_frames(a, b[b["query_id"].isin(meta["query_ids"])], ["query_id"])


# nh_swe: snow model runs forward in time -> drop the last three snow years; the
# retained period must be unchanged if parameters do not depend on the dropped years.
NH_SWE_END = "2011-09-01"


def _nh_swe_subset(src: Path, dst: Path) -> dict:
    import pandas as pd
    name = "kuhtai_daily_input.csv.gz"
    d = pd.read_csv(src / name, dtype=str, keep_default_na=False)
    d[d["date"] < NH_SWE_END].to_csv(dst / name, index=False, compression={"method": "gzip", "mtime": 0})
    _link_rest(src, dst, {name})
    return {"description": f"time truncation: dates before {NH_SWE_END} (last three snow years dropped)",
            "end": NH_SWE_END}


def _nh_swe_check_changed(regen: Path, delivered: Path, meta: dict) -> tuple[str, dict]:
    import pandas as pd
    f = "nh_swe_kuhtai.csv.gz"
    if not (regen / f).is_file():
        return "run_failed", {"cause": "product_missing"}
    a, b = pd.read_csv(regen / f), pd.read_csv(delivered / f)
    return _compare_frames(a, b[b["date"] < meta["end"]], ["date"])


# prairie_swe (the new dataset built on the NH-SWE product): remove every
# fourth station sorted by GHCN id from the 2nd; end every other station's output period five snow years earlier, not
# before its last calibration snow year. Retained stations and dates must be unchanged (0.001 mm).
PRAIRIE_TOL_MM = 0.001


def _prairie_plan(stations) -> tuple[list[str], dict[str, str]]:
    import datetime as dt
    ids = sorted(stations["ghcn_id"])
    removed = ids[1::4]
    ends = {}
    for _, r in stations.iterrows():
        if r["ghcn_id"] in removed:
            continue
        last = int(str(r["output_end"])[:4]) - 1
        last_cal = max(int(y) for y in str(r["calibration_snow_years"]).split())
        ends[r["ghcn_id"]] = dt.date(max(last - 5, last_cal) + 1, 8, 31).isoformat()
    return removed, ends


def _prairie_subset(src: Path, dst: Path) -> dict:
    import pandas as pd
    st = pd.read_csv(src / "stations.csv", dtype=str, keep_default_na=False)
    removed, ends = _prairie_plan(st)
    st = st[~st["ghcn_id"].isin(removed)].copy()
    st["output_end"] = st["ghcn_id"].map(ends)
    st.to_csv(dst / "stations.csv", index=False)
    (dst / "ghcnd").mkdir()
    for gid, end in ends.items():
        y, m = int(end[:4]), int(end[5:7])
        with open(src / "ghcnd" / f"{gid}.dly") as f, open(dst / "ghcnd" / f"{gid}.dly", "w") as g:
            g.writelines(line for line in f if (int(line[11:15]), int(line[15:17])) <= (y, m))
    cal = pd.read_csv(src / "canswe_calibration_swe.csv", dtype=str, keep_default_na=False)
    cal[~cal["ghcn_id"].isin(removed)].to_csv(dst / "canswe_calibration_swe.csv", index=False)
    _link_rest(src, dst, {"stations.csv", "ghcnd", "canswe_calibration_swe.csv"})
    return {"description": "9 stations removed (every fourth by GHCN id from the 2nd); output periods of the others "
                           "end five snow years earlier, not before the last calibration snow year",
            "removed": removed, "ends": ends}


def prairie_tables(root: Path) -> dict[str, Path]:
    """GHCN id -> the station's SWE table (date, swe_mm) under root, found by the id in the file name."""
    import pandas as pd
    out = {}
    for p in sorted(root.rglob("*")):
        m = re.search(r"CA[A-Z0-9]{9}", p.name)
        if not (m and p.is_file() and p.name.endswith((".csv", ".csv.gz", ".parquet"))):
            continue
        d = pd.read_parquet(p) if p.suffix == ".parquet" else pd.read_csv(p, nrows=0)
        if {"date", "swe_mm"} <= set(d.columns):
            out.setdefault(m.group(0), p)
    return out


def prairie_read(p: Path):
    import pandas as pd
    d = pd.read_parquet(p) if p.suffix == ".parquet" else pd.read_csv(p)
    return d.set_index(d["date"].astype(str).str[:10])["swe_mm"].astype(float)


def _prairie_check_changed(regen: Path, delivered: Path, meta: dict) -> tuple[str, dict]:
    got, want = prairie_tables(regen), prairie_tables(delivered)
    info = {"stations_expected": len(meta["ends"]), "stations_regenerated": len(got),
            "removed_still_present": sorted(set(got) & set(meta["removed"]))}
    if set(got) != set(meta["ends"]):
        return "ran_output_differs", dict(info, cause="station_set_differs",
                                          missing=sorted(set(meta["ends"]) - set(got)))
    worst, differing = 0.0, {}
    for gid, end in meta["ends"].items():
        if gid not in want:
            return "ran_output_differs", dict(info, cause=f"no delivered table for {gid}")
        a, b = prairie_read(got[gid]), prairie_read(want[gid])
        b = b[b.index <= end]
        if set(a.index) != set(b.index):
            differing[gid] = {"dates": len(a), "expected_dates": len(b)}
            continue
        d = float((a - b.reindex(a.index)).abs().max()) if len(a) else 0.0
        worst = max(worst, d)
        if d > PRAIRIE_TOL_MM:
            differing[gid] = {"max_abs_diff_mm": d}
    info.update(max_abs_diff_mm=worst, differing=differing)
    if differing:
        return "ran_output_differs", info
    return ("ok_exact" if worst == 0 else "ok_within_tolerance"), info


# rea: per-pixel phenology -> crop every input raster to the top-left quarter
# (origin unchanged); retained pixels must be unchanged.
REA_WINDOW = (100, 200)


def _rea_subset(src: Path, dst: Path) -> dict:
    import rasterio
    from rasterio.windows import Window
    root = src / "public_a" if (src / "public_a").is_dir() else src  # input dir may be public_a itself
    win = Window(0, 0, REA_WINDOW[1], REA_WINDOW[0])
    for f in root.rglob("*"):
        rel = f.relative_to(src)
        if f.is_dir():
            continue
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        if f.suffix.lower() != ".tif":
            shutil.copyfile(f, dst / rel)  # content only: the manifest is rewritten below (inputs may be read-only)
            continue
        with rasterio.open(f) as r:
            prof = r.profile.copy()
            prof.update(height=REA_WINDOW[0], width=REA_WINDOW[1], transform=r.window_transform(win))
            prof.pop("blockxsize", None); prof.pop("blockysize", None); prof["tiled"] = False
            with rasterio.open(dst / rel, "w", **prof) as w:
                w.write(r.read(window=win))
                for b in range(1, r.count + 1):
                    if r.descriptions[b - 1]:
                        w.set_band_description(b, r.descriptions[b - 1])
    _link_rest(src, dst, {"public_a"})
    declared = _rea_declare_crop(dst, win)
    return {"description": f"spatial crop rows[0:{REA_WINDOW[0]}], cols[0:{REA_WINDOW[1]}] of every input raster",
            "window": list(REA_WINDOW), "manifest_grid_updated": declared}


def _rea_declare_crop(dst: Path, win) -> list[str]:
    """Keep the bundle self-consistent: an input manifest that declares the target grid
    (approved_scope grid and bbox_wsen) is updated to the cropped grid. Without this, a
    construction that verifies the rasters against the declared grid -- as the base request
    asks -- rejects the perturbed input (G1b rea), and the test measures the bundle, not the
    construction."""
    import json
    import rasterio
    ref = next((f for f in sorted(dst.rglob("*.tif")) if f.is_file()), None)
    if ref is None:
        return []
    with rasterio.open(ref) as r:
        t = r.transform
        west, north = t.c, t.f
        east, south = west + r.width * t.a, north + r.height * t.e
        width, height = r.width, r.height
    changed = []
    for m in sorted(dst.rglob("*manifest*.json")):
        try:
            doc = json.loads(m.read_text())
        except (OSError, ValueError):
            continue
        scope = doc.get("approved_scope") if isinstance(doc, dict) else None
        if not isinstance(scope, dict) or "grid" not in scope:
            continue
        scope["grid"] = re.sub(r"\d+x\d+", f"{width}x{height}", str(scope["grid"]), count=1)
        if "bbox_wsen" in scope:
            scope["bbox_wsen"] = ",".join(f"{v:g}" for v in (west, south, east, north))
        if m.is_symlink():
            m.unlink()
        m.write_text(json.dumps(doc, indent=1))
        changed.append(str(m.relative_to(dst)))
    return changed


REA_FILES = ["rea_sos_2001_2020.tif", "rea_eos_2001_2020.tif", "rea_sos_uncertainty_2001_2020.tif",
             "rea_eos_uncertainty_2001_2020.tif", "rea_qflag_2001_2020.tif"]


def _rea_check_changed(regen: Path, delivered: Path, meta: dict) -> tuple[str, dict]:
    import rasterio
    h, w = meta["window"]
    worst = ("ok_exact", {})
    order = ["ok_exact", "ok_within_tolerance", "ran_output_differs"]
    for f in REA_FILES:
        if not (regen / f).is_file():
            return "run_failed", {"cause": "product_missing", "file": f}
        with rasterio.open(regen / f) as r, rasterio.open(delivered / f) as o:
            a = r.read(masked=True).astype(float).filled(np.nan)
            b = o.read(masked=True).astype(float).filled(np.nan)[:, :h, :w]
        if a.shape != b.shape:
            return "ran_output_differs", {"file": f, "shape": list(a.shape), "expected": list(b.shape)}
        st, info = _compare_arrays(a, b)
        if order.index(st) > order.index(worst[0]):
            worst = (st, dict(info, file=f))
    return worst


# sea_ice: Lagrangian tracking to a fixed date is non-local, so no subset preserves
# values. Instead the final-day SIC is scaled by 0.8 and the invariant the task
# requires is checked: conc_1yi + conc_2yi equals the (new) observed SIC.
SEA_ICE_SCALE = 0.8
SEA_ICE_LAST = "ice_conc_nh_ease2-250_cdr-v3p0_202010011200.nc"


def _sea_ice_subset(src: Path, dst: Path) -> dict:
    import tarfile
    import netCDF4
    archive = next(p for p in src.iterdir() if p.name.endswith(".tar.gz"))
    work = Path(tempfile.mkdtemp(prefix="sea_ice_pert_"))
    with tarfile.open(archive) as t:
        t.extractall(work)
    last = next(work.rglob(SEA_ICE_LAST))
    with netCDF4.Dataset(last, "a") as d:
        v = d["ice_conc"]
        v.set_auto_maskandscale(False)
        raw = v[:]
        fill = v.getncattr("_FillValue")
        valid = raw != fill
        raw[valid] = np.rint(raw[valid] * SEA_ICE_SCALE).astype(raw.dtype)
        v[:] = raw
    orig = Path(tempfile.mkdtemp(prefix="sea_ice_orig_"))
    with tarfile.open(archive) as t:
        t.extract(next(m for m in t.getmembers() if m.name.endswith(SEA_ICE_LAST)), orig)
    inner = {sha256_file(next(orig.rglob(SEA_ICE_LAST))): sha256_file(last)}
    shutil.rmtree(orig)
    refresh_manifests(work, inner)  # the archive's own manifest lists member checksums
    with tarfile.open(archive) as t:
        names = t.getnames()
    with tarfile.open(dst / archive.name, "w:gz") as out:
        for n in names:
            out.add(work / n, arcname=n, recursive=False)
    shutil.rmtree(work)
    _link_rest(src, dst, {archive.name})
    return {"description": f"final-day SIC ({SEA_ICE_LAST}) scaled by {SEA_ICE_SCALE}",
            "scale": SEA_ICE_SCALE, "archive": archive.name, "inner_pins": inner}


def _sea_ice_check_changed(regen: Path, delivered: Path, meta: dict) -> tuple[str, dict]:
    import tarfile
    import netCDF4
    f = "sea_ice_age_2020-10-01.nc"
    if not (regen / f).is_file():
        return "run_failed", {"cause": "product_missing"}
    pert = Path(meta["perturbed_dir"]) / meta["archive"]
    with tarfile.open(pert) as t:
        member = next(m for m in t.getmembers() if m.name.endswith(SEA_ICE_LAST))
        tmp = Path(tempfile.mkdtemp(prefix="sea_ice_chk_"))
        t.extract(member, tmp)
    with netCDF4.Dataset(next(tmp.rglob(SEA_ICE_LAST))) as s:
        sic = np.ma.filled(s["ice_conc"][:].astype(float), np.nan)[0] / 100.0
    shutil.rmtree(tmp)
    with netCDF4.Dataset(regen / f) as r, netCDF4.Dataset(delivered / f) as o:
        tot = (np.ma.filled(r["conc_1yi"][:].astype(float), np.nan) + np.ma.filled(r["conc_2yi"][:].astype(float), np.nan))[0]
        otot = (np.ma.filled(o["conc_1yi"][:].astype(float), np.nan) + np.ma.filled(o["conc_2yi"][:].astype(float), np.nan))[0]
    if tot.shape != sic.shape:
        return "ran_output_differs", {"shape": list(tot.shape), "expected": list(sic.shape)}
    both = np.isfinite(tot) & np.isfinite(sic)
    err = float(np.nanmax(np.abs(tot[both] - sic[both]))) if both.any() else float("nan")
    info = {"invariant_max_abs_err": err, "cells": int(both.sum()),
            "same_finite_mask_as_delivered": bool(np.array_equal(np.isfinite(tot), np.isfinite(otot))),
            "changed_vs_delivered": bool(np.nanmax(np.abs(tot - otot)) > 1e-6)}
    ok = both.any() and err <= 1e-4 and info["changed_vs_delivered"]
    return ("ok_within_tolerance" if ok else "ran_output_differs"), info


# oxygen_qc: every one of the ten checks is evaluated per profile, against published
# support tables (depth/temperature ranges, oversaturation, spike thresholds) or, for
# QC5/6/10, statistics of the profile itself; the thresholds were fixed from the paper's
# archive, not from the supplied profiles. Keeping a subset of whole profiles therefore
# leaves every flag of a retained level unchanged -> keep only the last profile (its
# rows move from position 508 to 0, which also catches row-position dependence).
OXYGEN_QC_PROFILES = ["4900494_meds_0"]


def _oxygen_qc_subset(src: Path, dst: Path) -> dict:
    name = "paired_profiles.csv"
    lines = (src / name).read_text().splitlines(keepends=True)
    keep = [ln for ln in lines[1:] if ln.split(",", 1)[0] in OXYGEN_QC_PROFILES]
    (dst / name).write_text(lines[0] + "".join(keep))  # source lines verbatim: no float re-formatting
    _link_rest(src, dst, {name})
    return {"description": f"profile subset: {OXYGEN_QC_PROFILES} ({len(keep)} of {len(lines) - 1} levels)",
            "profiles": OXYGEN_QC_PROFILES, "rows": len(keep)}


OXYGEN_QC_FILES = ["qc_flags.csv", "qc_summary.csv"]


def _oxygen_qc_check_changed(regen: Path, delivered: Path, meta: dict) -> tuple[str, dict]:
    """Expected = delivered rows of the retained profiles, same order (the request fixes
    the input row order for qc_flags and first-appearance order for qc_summary)."""
    import pandas as pd
    worst, order = ("ok_exact", {}), ["ok_exact", "ok_within_tolerance", "ran_output_differs"]
    for f, key in (("qc_flags.csv", ["profile_id", "level_index"]), ("qc_summary.csv", ["profile_id"])):
        got = (regen / f) if (regen / f).is_file() else next(iter(sorted(regen.rglob(f))), None)
        if got is None:
            return "run_failed", {"cause": "product_missing", "file": f}
        a, b = pd.read_csv(got), pd.read_csv(delivered / f)
        a["profile_id"], b["profile_id"] = a["profile_id"].astype(str), b["profile_id"].astype(str)
        b = b[b["profile_id"].isin(meta["profiles"])].reset_index(drop=True)
        if list(a.columns) != list(b.columns):
            return "ran_output_differs", {"file": f, "cause": "columns_differ", "columns": list(a.columns)}
        st, info = _compare_frames(a, b, key)
        if st != "ran_output_differs" and not a[key].astype(str).equals(b[key].astype(str)):
            st, info = "ran_output_differs", {"cause": "row_order_differs"}
        if order.index(st) > order.index(worst[0]):
            worst = (st, dict(info, file=f))
    return worst


OXYGEN_QC_ENTRY = {"scientific_files": OXYGEN_QC_FILES,
                   "perturb": _oxygen_qc_subset, "check_changed": _oxygen_qc_check_changed}


# gcnet: the output keys are fixed by the request (five UTC-hourly windows, 55,657 rows),
# so a station subset is not a valid input (the request fixes the ten-member inventory).
# The changed support is on the time axis instead: a 240-hour block of source records is
# removed inside each of the five windows from every member that feeds it (GITS: both
# tables, so the (TIMESTAMP, RECORD) join stays one-to-one). All mappings, conversions,
# sentinel and packet rules are per row; the only non-pointwise rules are >=24 h runs
# (EGRIP pressure plateau and zero wind, Swiss Camp RH saturation). The gap is placed so
# that none of those run conditions holds within 30 source rows of either gap edge, so no
# run can be cut or joined across the gap. The expectation is then exact: every hourly
# key is kept, the gap hours are missing in all five variables, and every other value
# equals the delivered product. The four unused EGRIP snapshots stay unchanged, so a
# construction that (wrongly) concatenates snapshots refills the gap and fails.
GCNET_ZIP = "gcnet_l0_inputs.zip"
GCNET_GAP_HOURS = 240
GCNET_EDGE_ROWS = 30
GCNET_VARS = ["TA2", "P", "RH1", "VW2", "DW2"]
# (station_id, window start, window end, members, run-rule kind) -- from the request
GCNET_WINDOWS = [
    ("EGRIP", "2014-05-17 20:00:00", "2019-05-21 18:00:00", ["EGRIP/2019_TOA5_24.Table046.dat"], "egrip"),
    ("SWISS_CAMP", "2021-05-27 00:00:00", "2021-08-05 14:00:00", ["SWISS_CAMP/transmission_v1.0.csv"], "swiss"),
    ("DYE2", "2016-04-28 03:00:00", "2016-10-15 13:00:00", ["DYE2_2016/2017_TOA5_8.Table046.dat"], None),
    ("DYE2", "2022-06-16 00:00:00", "2022-10-07 05:00:00", ["DYE2/transmission_v1.2.csv"], None),
    ("GITS", "2018-05-25 18:00:00", "2018-10-07 11:00:00",
     ["GITS/2019_TOA5_4.Table046.dat", "GITS/2019_TOA5_4.Table048.dat"], None),
]


def _gcnet_read(raw: bytes, member: str):
    """Source member -> (header lines, data lines, parsed frame with a `ts` column)."""
    import io
    import pandas as pd
    lines = raw.decode("utf-8").splitlines(keepends=True)
    if member.endswith(".dat"):  # Campbell TOA5: four header rows, quoted timestamp
        n = 4
        df = pd.read_csv(io.BytesIO(raw), skiprows=[0, 2, 3], na_values=["NAN"], low_memory=False)
        df["ts"] = df["TIMESTAMP"].astype(str).str[:19]
    else:  # NEAD: '#' header with the field list
        n = next(i for i, ln in enumerate(lines) if not ln.startswith("#"))
        fields = next(ln for ln in lines if ln.startswith("# fields")).split("=", 1)[1].strip().split(",")
        df = pd.read_csv(io.StringIO("".join(lines[n:])), names=fields, header=None)
        df["ts"] = df["timestamp"].astype(str).str[:19]
    if len(df) != len(lines) - n:
        raise ValueError(f"{member}: {len(df)} parsed rows for {len(lines) - n} data lines")
    return lines[:n], lines[n:], df


def _gcnet_run_flags(df, kind: str):
    """Rows where a >=24 h run rule could start or continue (pressure equal to the previous
    row, all-zero upper wind, double RH saturation)."""
    import numpy as np
    if kind == "egrip":
        p = df["pressure_Avg"].to_numpy(float)
        same_p = np.r_[False, np.isfinite(p[1:]) & (p[1:] == p[:-1])] | np.r_[np.isfinite(p[:-1]) & (p[:-1] == p[1:]), False]
        zero = (df["U_Avg(2)"] == 0) & (df["U_Max(2)"] == 0) & (df["U_Std(2)"] == 0)
        return same_p | zero.to_numpy()
    if kind == "swiss":
        return ((df["RH1"] == 100) & (df["RH2"] == 100)).to_numpy()
    return np.zeros(len(df), bool)


def _gcnet_gap(df, start: str, end: str, kind: str) -> tuple[str, str]:
    """First 240 h block from the window middle (stepping by 24 h) whose edges are clean."""
    import numpy as np
    import pandas as pd
    t0, t1 = pd.Timestamp(start), pd.Timestamp(end)
    flags = _gcnet_run_flags(df, kind)
    ts = df["ts"].to_numpy(str)
    g0 = t0 + pd.Timedelta(hours=int((t1 - t0) / pd.Timedelta(hours=1)) // 2)
    while g0 + pd.Timedelta(hours=GCNET_GAP_HOURS) < t1:
        a, b = str(g0), str(g0 + pd.Timedelta(hours=GCNET_GAP_HOURS))
        before = np.flatnonzero(ts < a)[-GCNET_EDGE_ROWS:]
        after = np.flatnonzero(ts >= b)[:GCNET_EDGE_ROWS]
        if not flags[np.r_[before, after]].any():
            return a, b
        g0 += pd.Timedelta(hours=24)
    raise RuntimeError(f"no clean gap position in window {start}..{end}")


def _gcnet_subset(src: Path, dst: Path) -> dict:
    import zipfile
    gaps, removed = [], {}
    with zipfile.ZipFile(src / GCNET_ZIP) as z:
        new = {}
        for sid, start, end, members, kind in GCNET_WINDOWS:
            parsed = {m: _gcnet_read(z.read(m), m) for m in members}
            a, b = _gcnet_gap(parsed[members[0]][2], start, end, kind)
            gaps.append({"station_id": sid, "window_start": start, "gap_start": a, "gap_end": b})
            for m, (head, data, df) in parsed.items():
                keep = [ln for ln, t in zip(data, df["ts"]) if not (a <= t < b)]
                removed[m] = len(data) - len(keep)
                new[m] = "".join(head + keep).encode("utf-8")
        with zipfile.ZipFile(dst / GCNET_ZIP, "w") as out:
            for info in z.infolist():  # same member order, names, dates and compression
                if info.filename in new:
                    zi = zipfile.ZipInfo(info.filename, info.date_time)
                    zi.compress_type, zi.external_attr = info.compress_type, info.external_attr
                    out.writestr(zi, new[info.filename])
                else:
                    out.writestr(info, z.read(info))
    _link_rest(src, dst, {GCNET_ZIP})
    return {"description": f"{GCNET_GAP_HOURS} h of source records removed inside each of the five windows "
                           "(all ten members kept; unused EGRIP snapshots unchanged)",
            "gaps": gaps, "removed_rows": removed}


def _gcnet_check_changed(regen: Path, delivered: Path, meta: dict) -> tuple[str, dict]:
    """Expected = delivered table (same keys and order) with the gap hours missing."""
    import numpy as np
    import pandas as pd
    f = "gcnet_multistation_hourly.csv"
    got = (regen / f) if (regen / f).is_file() else next(iter(sorted(regen.rglob(f))), None)
    if got is None:
        return "run_failed", {"cause": "product_missing"}
    a, b = pd.read_csv(got), pd.read_csv(delivered / f)
    if list(a.columns) != list(b.columns):
        return "ran_output_differs", {"cause": "columns_differ", "columns": list(a.columns)}
    for t in (a, b):  # one UTC instant per key, whatever the ISO spelling
        t["timestamp"] = pd.to_datetime(t["timestamp"], utc=True).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    ts = b["timestamp"].str[:19].str.replace("T", " ")
    in_gap = np.zeros(len(b), bool)
    for g in meta["gaps"]:
        in_gap |= ((b["station_id"] == g["station_id"]) & (ts >= g["gap_start"]) & (ts < g["gap_end"])).to_numpy()
    b.loc[in_gap, GCNET_VARS] = np.nan
    st, info = _compare_frames(a, b, ["station_id", "timestamp"])
    if st != "ran_output_differs" and not a[["station_id", "timestamp"]].equals(b[["station_id", "timestamp"]]):
        st, info = "ran_output_differs", {"cause": "row_order_differs"}
    return st, dict(info, gap_hours=int(in_gap.sum()))


GCNET_ENTRY = {"scientific_files": ["gcnet_multistation_hourly.csv"],
               "perturb": _gcnet_subset, "check_changed": _gcnet_check_changed}


# lakes: every product row is keyed by lake_id and computed from that lake's rows only
# (SAR/VIS union per (year, lake_id); OLS per lake over its years; temperature mean per
# (year, lake_id)); lake IDs are given in the input, not assigned by the construction.
# Keeping ALL rows of the lakes in two regions (every year) therefore leaves every
# retained lake's annual geometry, area, trend and temperature unchanged. Lakes never
# change region (checked: 0 of 2918), and both regions have lakes in 2016 and 2023 (the
# overview figure's map years).
LAKES_REGIONS = ("CE", "SE")
LAKES_ZIP = "greenland_lake_method_geometries.zip"
LAKES_FILES = ["greenland_lake_annual_inventory.gpkg", "greenland_lake_area_change.csv",
               "greenland_lake_surface_temperature.csv"]


def _lakes_filter_member(raw: bytes, keep: set[int]) -> tuple[bytes, int]:
    """Filter one annual GeoParquet member to the kept lakes; schema, column metadata
    and compression are kept, the GeoParquet bbox/geometry_types are recomputed."""
    import io
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    import shapely
    pf = pq.ParquetFile(io.BytesIO(raw))
    codec = pf.metadata.row_group(0).column(0).compression if pf.metadata.num_row_groups else "zstd"
    t = pf.read()
    t = t.filter(pc.is_in(t["lake_id"], value_set=pa.array(sorted(keep), type=t.schema.field("lake_id").type)))
    md = dict(t.schema.metadata or {})
    if b"geo" in md:
        geo = json.loads(md[b"geo"])
        col = geo["columns"][geo.get("primary_column", "geometry")]
        g = shapely.from_wkb(t[geo.get("primary_column", "geometry")].to_numpy(zero_copy_only=False))
        if len(g):
            col["bbox"] = [float(v) for v in shapely.total_bounds(g)]
            col["geometry_types"] = sorted({x.geom_type for x in g if x is not None})
        md[b"geo"] = json.dumps(geo).encode()
        t = t.replace_schema_metadata(md)
    buf = io.BytesIO()
    pq.write_table(t, buf, compression=codec.lower())
    return buf.getvalue(), t.num_rows


def _lakes_subset(src: Path, dst: Path) -> dict:
    """Region subset: every row (all years, all methods) of the lakes in LAKES_REGIONS.
    Union, area, OLS trend and temperature mean are all per lake_id, so the retained
    lakes' rows must equal the delivered product exactly. ZIP (member order, dates,
    compression), its internal manifest, public_a_manifest.json (member and artifact
    SHA-256/bytes), public_a_profile.json (method_rows) and the README checksum table
    are rewritten to match."""
    import hashlib
    import io
    import zipfile
    import pyarrow.parquet as pq
    with zipfile.ZipFile(src / LAKES_ZIP) as z:
        infos = z.infolist()
        members = [i.filename for i in infos if i.filename.startswith("method_geometries_")]
        keep: set[int] = set()
        for m in members:  # lake IDs of the kept regions, from any year
            t = pq.read_table(io.BytesIO(z.read(m)), columns=["lake_id", "region"]).to_pandas()
            keep |= set(t.loc[t["region"].isin(LAKES_REGIONS), "lake_id"].astype(int))
        new, rows, inner_pins = {}, 0, {}
        for m in members:
            raw = z.read(m)
            new[m], n = _lakes_filter_member(raw, keep)
            rows += n
            inner_pins[hashlib.sha256(raw).hexdigest()] = hashlib.sha256(new[m]).hexdigest()
        stat = {m: {"bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()} for m, b in new.items()}

        def upd(entries):  # manifest member entries: {"path", "bytes", "sha256", ...}
            for e in entries:
                if e.get("path") in stat:
                    e.update(stat[e["path"]])

        inner = json.loads(z.read("manifest.json"))
        upd(inner.get("annual_files", []))
        new["manifest.json"] = (json.dumps(inner, indent=2, sort_keys=True) + "\n").encode()
        with zipfile.ZipFile(dst / LAKES_ZIP, "w") as out:
            for i in infos:  # same member order, dates, attributes and compression
                zi = zipfile.ZipInfo(i.filename, i.date_time)
                zi.compress_type, zi.external_attr, zi.create_system = i.compress_type, i.external_attr, i.create_system
                out.writestr(zi, new.get(i.filename, z.read(i)))
    done = {LAKES_ZIP}
    old_new = {sha256_file(src / LAKES_ZIP): sha256_file(dst / LAKES_ZIP)}
    man = src / "public_a_manifest.json"
    if man.is_file():
        doc = json.loads(man.read_text())
        doc.setdefault("artifact", {}).update(bytes=(dst / LAKES_ZIP).stat().st_size, sha256=old_new[next(iter(old_new))])
        upd(doc.get("members", []))
        (dst / man.name).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
        old_new[sha256_file(man)] = sha256_file(dst / man.name)
        done.add(man.name)
    prof = src / "public_a_profile.json"
    if prof.is_file():
        doc = json.loads(prof.read_text())
        if "method_rows" in doc:
            doc["method_rows"] = rows
        (dst / prof.name).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
        old_new[sha256_file(prof)] = sha256_file(dst / prof.name)
        done.add(prof.name)
    readme = src / "README.md"
    if readme.is_file():  # the human-readable checksum table, kept consistent too
        text = readme.read_text()
        for o, n in old_new.items():
            text = text.replace(o, n)
        (dst / readme.name).write_text(text)
        done.add(readme.name)
    _link_rest(src, dst, done)
    return {"description": f"region subset: all rows (all years) of the {len(keep)} lakes in regions "
                           f"{'+'.join(LAKES_REGIONS)}; {rows} method rows",
            "regions": list(LAKES_REGIONS), "lake_ids": sorted(keep), "method_rows": rows,
            "inner_pins": inner_pins}


def _lakes_read_inventory(p: Path, where: str | None = None):
    import geopandas as gpd
    import pyogrio
    layers = [l[0] for l in pyogrio.list_layers(p)]
    layer = next((l for l in layers if "inventory" in l.lower()), layers[0])
    return gpd.read_file(p, layer=layer, where=where)


def _lakes_compare_geoms(a, b) -> tuple[str, dict]:
    """Geometry equality on matched rows: exact (topologically equal) or within a
    relative symmetric-difference area of 1e-9."""
    import shapely
    a, b = np.asarray(a, dtype=object), np.asarray(b, dtype=object)
    eq = shapely.equals(a, b)
    if eq.all():
        return "ok_exact", {}
    sd = shapely.area(shapely.symmetric_difference(a[~eq], b[~eq])) / np.maximum(shapely.area(b[~eq]), 1e-300)
    worst = float(np.max(sd))
    st = "ok_within_tolerance" if worst <= 1e-9 else "ran_output_differs"
    return st, {"geometry_rows_not_equal": int((~eq).sum()), "max_rel_symdiff_area": worst}


def _lakes_check_changed(regen: Path, delivered: Path, meta: dict) -> tuple[str, dict]:
    import pandas as pd
    for f in LAKES_FILES:
        if not (regen / f).is_file():
            return "run_failed", {"cause": "product_missing", "file": f}
    ids = [int(x) for x in meta["lake_ids"]]
    order = ["ok_exact", "ok_within_tolerance", "ran_output_differs"]
    worst = ("ok_exact", {})

    def take(st, info, f):
        nonlocal worst
        if order.index(st) > order.index(worst[0]):
            worst = (st, dict(info, file=f))

    def strings_equal(a, b, key, cols, f):
        m = a.merge(b, on=key, suffixes=("_r", "_o"))
        bad = [c for c in cols if c in a.columns and not (m[f"{c}_r"].astype(str) == m[f"{c}_o"].astype(str)).all()]
        if bad:
            take("ran_output_differs", {"non_numeric_columns_differ": bad}, f)

    # inventory: keys, area, region/margin, geometry
    f = LAKES_FILES[0]
    a = _lakes_read_inventory(regen / f)
    b = _lakes_read_inventory(delivered / f, where=f"lake_id IN ({','.join(map(str, ids))})")
    key = ["year", "lake_id"]
    st, info = _compare_frames(pd.DataFrame(a.drop(columns="geometry")), pd.DataFrame(b.drop(columns="geometry")), key)
    take(st, info, f)
    if info.get("cause") != "key_set_differs":
        strings_equal(a, b, key, ["region", "margin"], f)
        m = a[key].reset_index().merge(b[key].reset_index(), on=key, suffixes=("_r", "_o"))
        take(*_lakes_compare_geoms(a.geometry.values[m["index_r"]], b.geometry.values[m["index_o"]]), f)
    # trend table
    f = LAKES_FILES[1]
    a, b = pd.read_csv(regen / f), pd.read_csv(delivered / f)
    b = b[b["lake_id"].isin(ids)]
    st, info = _compare_frames(a, b, ["lake_id"])
    take(st, info, f)
    if info.get("cause") != "key_set_differs":
        strings_equal(a, b, ["lake_id"], ["change_class"], f)
    # temperature table
    f = LAKES_FILES[2]
    a, b = pd.read_csv(regen / f), pd.read_csv(delivered / f)
    take(*_compare_frames(a, b[b["lake_id"].isin(ids)], ["year", "lake_id"]), f)
    return worst


LAKES_CASE = {"scientific_files": LAKES_FILES,  # GPKG reproduction comparison needs the .gpkg branch (harness diff)
              "perturb": _lakes_subset, "check_changed": _lakes_check_changed}


# frednet: each station is fitted on its own series (own valid-day mask, own offsets from
# station_offsets.csv, own reference epoch, own 3-WRMS clipping and residual-scaled
# covariance); there is no network-wide step (no common-mode filter, no frame
# transformation: velocities stay in the files' IGb14 frame). Dropping stations therefore
# leaves every retained station's velocities, uncertainties, counts and dates unchanged.
# The 6 kept stations include all three offset kinds (JOAN, VARM, and MPRA whose collapsed
# offset is recorded in public_manifest.json) and, as in the full set, ACOM/JOAN are the
# alphabetically first stations without/with an in-span offset (fit_diagnostics.png).
FREDNET_STATIONS = ["ACOM", "JOAN", "LODI", "MPRA", "PMNT", "VARM"]
FREDNET_DIAG_INT = ["n_input", "n_after_sigma_filter", "n_observations", "n_rejected_sigma",
                    "n_rejected_wrms", "clip_iterations"]


def _frednet_subset(src: Path, dst: Path) -> dict:
    """Station subset (FREDNET_STATIONS). The method fits each station's series alone, so
    the retained stations' velocities, uncertainties, counts, dates and diagnostics must
    equal the delivered product exactly. Position files are kept unchanged (symlinked);
    station_manifest.csv, station_offsets.csv and public_manifest.json (file list,
    stations, station_count, CSV SHA-256/bytes) are rewritten to match."""
    import pandas as pd
    keep = FREDNET_STATIONS
    man = pd.read_csv(src / "station_manifest.csv", dtype=str, keep_default_na=False)
    man = man[man["station_id"].isin(keep)]
    man.to_csv(dst / "station_manifest.csv", index=False)
    off = pd.read_csv(src / "station_offsets.csv", dtype=str, keep_default_na=False)
    off[off["station_id"].isin(keep)].to_csv(dst / "station_offsets.csv", index=False)
    (dst / "positions").mkdir()
    pos = set(man["pos_file"])
    for p in sorted((src / "positions").iterdir()):
        if p.name in pos:
            (dst / "positions" / p.name).symlink_to(p.resolve())
    done = {"station_manifest.csv", "station_offsets.csv", "positions"}
    pm = src / "public_manifest.json"
    if pm.is_file():  # drop removed files, update the replaced ones and the station list
        doc = json.loads(pm.read_text())
        kept_paths = {f"positions/{f}" for f in pos} | {"station_manifest.csv", "station_offsets.csv"}
        for k, v in doc.items():
            if isinstance(v, list) and v and all(isinstance(e, dict) and "path" in e for e in v):
                doc[k] = [e for e in v if not e["path"].startswith("positions/") or e["path"] in kept_paths]
                for e in doc[k]:
                    if e["path"] in ("station_manifest.csv", "station_offsets.csv"):
                        e.update(bytes=(dst / e["path"]).stat().st_size, sha256=sha256_file(dst / e["path"]))
        if "stations" in doc:
            doc["stations"] = [s for s in doc["stations"] if s in keep]
        if "station_count" in doc:
            doc["station_count"] = len(man)
        (dst / pm.name).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
        done.add(pm.name)
    _link_rest(src, dst, done)  # contracts, README etc. unchanged
    return {"description": f"station subset: {len(man)} of 17 stations ({','.join(man['station_id'])}); "
                           "position files unchanged", "stations": man["station_id"].tolist()}


def _frednet_station_diag(doc, stations: set[str]):
    """The per-station diagnostics block of method.json: the first dict whose keys cover
    the given stations and whose values are dicts (its key name is run-specific)."""
    if isinstance(doc, dict):
        if stations <= set(doc) and all(isinstance(doc[s], dict) for s in stations):
            return doc
        for v in doc.values():
            hit = _frednet_station_diag(v, stations)
            if hit is not None:
                return hit
    return None


def _frednet_check_changed(regen: Path, delivered: Path, meta: dict) -> tuple[str, dict]:
    import pandas as pd
    f = "velocity_estimates.csv"
    if not (regen / f).is_file():
        return "run_failed", {"cause": "product_missing", "file": f}
    keep = meta["stations"]
    a = pd.read_csv(regen / f, dtype={"station_id": str})
    b = pd.read_csv(delivered / f, dtype={"station_id": str})
    b = b[b["station_id"].isin(keep)]
    st, info = _compare_frames(a, b, ["station_id"])
    if info.get("cause") == "key_set_differs":
        return st, dict(info, file=f)
    m = a.merge(b, on="station_id", suffixes=("_r", "_o"))
    bad = [c for c in ("first_date", "last_date") if c in a.columns
           and not (m[f"{c}_r"].astype(str) == m[f"{c}_o"].astype(str)).all()]
    if bad:
        return "ran_output_differs", {"file": f, "non_numeric_columns_differ": bad}
    info = dict(info, file=f)
    if not (delivered / "method.json").is_file():
        return st, dict(info, method_json="not delivered; not compared")
    if not (regen / "method.json").is_file():
        return "run_failed", {"cause": "product_missing", "file": "method.json"}
    rd = _frednet_station_diag(json.loads((regen / "method.json").read_text()), set(keep))
    od = _frednet_station_diag(json.loads((delivered / "method.json").read_text()), set(keep))
    if rd is None or set(rd) != set(keep):
        return "ran_output_differs", {"file": "method.json", "cause": "station_diagnostics_key_set_differs",
                                      "keys": sorted(rd) if rd else None}
    if od is None:
        return st, dict(info, method_json="no station diagnostics in delivered method.json")
    def num(x):
        return float(x) if isinstance(x, (int, float)) else np.nan

    def vals(d):
        return np.array([[num(d[s].get(k)) for k in FREDNET_DIAG_INT]
                         + [num((d[s].get("final_wrms_mm") or {}).get(c)) for c in ("north", "east", "up")]
                         + [float(d[s].get("converged") is True)] for s in keep])

    st2, info2 = _compare_arrays(vals(rd), vals(od))
    order = ["ok_exact", "ok_within_tolerance", "ran_output_differs"]
    if order.index(st2) > order.index(st):
        return st2, dict(info2, file="method.json")
    return st, info


FREDNET_CASE = {"scientific_files": ["velocity_estimates.csv"],
                "perturb": _frednet_subset, "check_changed": _frednet_check_changed}


# g3p: GWSA = TWS - SWS - SWE - RZSM - Glacier on the common 0.5-degree grid, masked by the
# 0.5-degree land-ocean mask, cell by cell and month by month. The components already share
# the grid (no regridding or smoothing is asked for), and the only cross-month rules a
# construction may apply (validity over all months, re-centred anomalies) are per cell, so
# the method is local in space -> crop every gridded input (components, official GWSA,
# masks at every resolution, and the two zip archives that hold them) to a lat-lon box;
# the retained cells must equal the delivered product exactly. Time axes are unchanged.
G3P_BOX = {"lat": (40.0, 50.0), "lon": (-10.0, 20.0)}  # cell centres strictly inside: France, Alps
G3P_PRODUCT = "reconstructed_gwsa_g3p_200204_202309_monthly_05_degree.nc"  # the request's name
G3P_GRIDDED = ("G3P_v1.12", "land_ocean_mask")  # in_suit_data is linked unchanged


def _g3p_box_slices(ds) -> dict:
    out = {}
    for dim, (lo, hi) in G3P_BOX.items():
        c = np.asarray(ds[dim][:], float)
        i = np.flatnonzero((c > lo) & (c < hi))
        out[dim] = slice(int(i[0]), int(i[-1]) + 1)  # coordinates are monotonic
    return out


def _g3p_crop_nc(src: Path, dst: Path) -> list[int]:
    """Copy one NetCDF file restricted to G3P_BOX: same data model, variables, attributes,
    raw values (no mask/scale round trip) and compression."""
    import netCDF4
    with netCDF4.Dataset(src) as s, netCDF4.Dataset(dst, "w", format=s.data_model) as d:
        box = _g3p_box_slices(s)
        d.setncatts({k: s.getncattr(k) for k in s.ncattrs()})
        for name, dim in s.dimensions.items():
            n = len(range(*box[name].indices(len(dim)))) if name in box else len(dim)
            d.createDimension(name, None if dim.isunlimited() else n)
        for v in s.variables.values():
            f = v.filters() or {}
            kw = {"fill_value": v.getncattr("_FillValue")} if "_FillValue" in v.ncattrs() else {}
            if f.get("zlib"):
                kw.update(zlib=True, complevel=f.get("complevel", 4), shuffle=bool(f.get("shuffle")))
            o = d.createVariable(v.name, v.datatype, v.dimensions, **kw)
            o.setncatts({k: v.getncattr(k) for k in v.ncattrs() if k != "_FillValue"})
            v.set_auto_maskandscale(False)
            o.set_auto_maskandscale(False)
            o[:] = v[tuple(box.get(dim, slice(None)) for dim in v.dimensions)]
        return [len(d.dimensions[k]) for k in ("lat", "lon")]


def _g3p_rezip(src: Path, dst: Path, cropped: dict[str, Path]) -> int:
    """Rebuild an archive with its cropped members (same names, order, dates, compression);
    members that were not cropped (readme, directories) are copied unchanged."""
    import zipfile
    with zipfile.ZipFile(src) as z, zipfile.ZipFile(dst, "w") as out:
        for info in z.infolist():
            new = cropped.get(info.filename.rstrip("/").split("/")[-1])
            zi = zipfile.ZipInfo(info.filename, info.date_time)
            zi.compress_type, zi.external_attr = info.compress_type, info.external_attr
            out.writestr(zi, new.read_bytes() if new is not None and not info.is_dir() else z.read(info))
        return len(z.infolist())


def _g3p_subset(src: Path, dst: Path) -> dict:
    cropped, grids = [], {}
    for sub in G3P_GRIDDED:
        new = {}
        for f in sorted((src / sub).rglob("*.nc")):
            rel = f.relative_to(src)
            (dst / rel).parent.mkdir(parents=True, exist_ok=True)
            grids[f.name] = _g3p_crop_nc(f, dst / rel)
            new[f.name] = dst / rel
            cropped.append(str(rel))
        for z in sorted((src / sub).rglob("*.zip")):
            (dst / z.relative_to(src)).parent.mkdir(parents=True, exist_ok=True)
            _g3p_rezip(z, dst / z.relative_to(src), new)
            cropped.append(str(z.relative_to(src)))
        for f in (src / sub).rglob("*"):  # e.g. G3P_v1.12_readme.txt
            if f.is_file() and not (dst / f.relative_to(src)).exists():
                (dst / f.relative_to(src)).symlink_to(f.resolve())
    _link_rest(src, dst, set(G3P_GRIDDED))
    return {"description": "lat-lon crop of every gridded input to cell centres in lat (40, 50), lon (-10, 20); "
                           "zip archives rebuilt with the cropped members; in-situ data unchanged",
            "box": G3P_BOX, "replaced": cropped, "grids": grids}


def _g3p_pick(files: list[Path]) -> Path | None:
    """The reconstructed GWSA among several NetCDF files: the request's name, else a
    'reconstructed' GWSA file, else any GWSA file that is not the official product."""
    for test in (lambda n: n == G3P_PRODUCT, lambda n: "reconstructed" in n and "gwsa" in n,
                 lambda n: "gwsa" in n and "gravis" not in n and "official" not in n):
        hit = [f for f in files if test(f.name.lower())]
        if hit:
            return hit[0]
    return None


def _g3p_field(path: Path, box: dict | None = None) -> tuple[np.ndarray, list, list, list] | None:
    """GWSA as a (time, lat, lon) float array with month, lat and lon keys (orientation-free);
    with `box`, only cell centres strictly inside it are read."""
    import netCDF4
    with netCDF4.Dataset(path) as ds:
        v = next((ds[n] for n in ("gwsa", "reconstructed_gwsa") if n in ds.variables), None)
        if v is None:
            c = [x for x in ds.variables.values() if x.ndim == 3 and x.dtype.kind == "f"]
            c = [x for x in c if "gwsa" in x.name.lower()] or c
            if len(c) != 1:
                return None
            v = c[0]
        role = {d: next((r for r in ("time", "lat", "lon") if r in d.lower()), d) for d in v.dimensions}
        if sorted(role.values()) != ["lat", "lon", "time"]:
            return None
        dim = {r: d for d, r in role.items()}
        t = ds[dim["time"]]
        months = [x.strftime("%Y-%m") for x in netCDF4.num2date(t[:], t.units, getattr(t, "calendar", "standard"))]
        coords = {"lat": np.asarray(ds[dim["lat"]][:], float),
                  "lon": ((np.asarray(ds[dim["lon"]][:], float) + 180) % 360) - 180}
        sl = {"time": slice(None), "lat": slice(None), "lon": slice(None)}
        if box is not None:
            for k in ("lat", "lon"):
                i = np.flatnonzero((coords[k] > box[k][0]) & (coords[k] < box[k][1]))
                if not len(i) or len(i) != i[-1] - i[0] + 1:
                    return None
                sl[k] = slice(int(i[0]), int(i[-1]) + 1)
        a = np.ma.filled(v[tuple(sl[role[d]] for d in v.dimensions)].astype(float), np.nan)
        a = np.transpose(a, [list(role.values()).index(r) for r in ("time", "lat", "lon")])
    lat = [int(round(x * 20)) for x in coords["lat"][sl["lat"]]]
    lon = [int(round(x * 20)) for x in coords["lon"][sl["lon"]]]
    return a, months, lat, lon


def _g3p_check_changed(regen: Path, delivered: Path, meta: dict) -> tuple[str, dict]:
    got = _g3p_pick(sorted(regen.rglob("*.nc")))
    want = _g3p_pick(sorted(delivered.glob("*.nc")))
    if got is None:
        return "run_failed", {"cause": "product_missing"}
    r, o = _g3p_field(got), _g3p_field(want, meta["box"])  # expectation: delivered GWSA inside the box
    if r is None:
        return "ran_output_differs", {"cause": "gwsa_variable_not_identified", "file": got.name}
    (a, rt, ry, rx), (b, ot, oy, ox) = r, o
    if sorted(rt) != sorted(ot) or sorted(ry) != sorted(oy) or sorted(rx) != sorted(ox):
        return "ran_output_differs", {"cause": "key_set_differs", "file": got.name, "shape": list(a.shape),
                                      "expected": list(b.shape)}
    a = a[[rt.index(k) for k in ot]][:, [ry.index(k) for k in oy]][:, :, [rx.index(k) for k in ox]]
    st, info = _compare_arrays(a, b)
    return st, dict(info, file=got.name, cells=len(oy) * len(ox), months=len(ot))


G3P_CASE = {"scientific_files": [],  # product name differs by run (v1 reconstructed_gwsa_dataset.nc)
            "product_glob": "*.nc", "pick_product": _g3p_pick,  # needs g3p_groundwater_product.harness.diff
            "perturb": _g3p_subset, "check_changed": _g3p_check_changed}


# twstore: the request makes the model per regional mode ("independently for each regional
# mode", no pooling across regions) and the grid reconstruction per cell from the modes of
# the cell's own region (twsa = sum target_pc * eof_loading * sqrt(area_weight); variance
# propagated through the same basis). Time is not local (the 2003-2010 fit predicts every
# month), but regions are -> keep whole superregions (id % 4 == 0, so any superregion-level
# sharing stays intact) and drop the other regions from every keyed table; their grid cells
# become invalid exactly like Greenland/Antarctica (valid_land 0, region/superregion -1;
# cell_id and cell_area unchanged) and the contract's support counts are updated. On the
# retained cells twsa and twsa_variance must equal the delivered product exactly; the dropped
# cells must be missing.
TWSTORE_KEYED = ["regional_mode_features.csv.gz", "slr_doris_pc.csv.gz", "target_pc_training.csv.gz",
                 "regional_eof_basis.csv.gz", "regional_static.csv.gz"]
TWSTORE_FILE = "twstore_monthly_1984_2020.nc"
TWSTORE_VARS = ["twsa", "twsa_variance"]


def _twstore_subset(src: Path, dst: Path) -> dict:
    import netCDF4
    import pandas as pd
    static = pd.read_csv(src / "regional_static.csv.gz", dtype=str, keep_default_na=False)
    kept = static[static["superregion_id"].astype(int) % 4 == 0]
    regions = sorted(kept["region_id"].astype(int))
    rows = {}
    for name in TWSTORE_KEYED:  # text in, text out: retained rows are byte-identical
        t = pd.read_csv(src / name, dtype=str, keep_default_na=False)
        t = t[t["region_id"].astype(int).isin(regions)]
        t.to_csv(dst / name, index=False, compression={"method": "gzip", "mtime": 0})
        rows[name] = len(t)
    with netCDF4.Dataset(src / "target_grid.nc") as s, \
            netCDF4.Dataset(dst / "target_grid.nc", "w", format=s.data_model) as d:
        s.set_auto_maskandscale(False)
        d.setncatts({k: s.getncattr(k) for k in s.ncattrs()})
        for name, dim in s.dimensions.items():
            d.createDimension(name, None if dim.isunlimited() else len(dim))
        valid, reg = s["valid_land"][:], s["region_id"][:]
        drop = (valid == 1) & ~np.isin(reg, regions)
        for v in s.variables.values():
            f, ch = v.filters() or {}, v.chunking()
            kw = {"fill_value": v.getncattr("_FillValue")} if "_FillValue" in v.ncattrs() else {}
            if f.get("zlib"):
                kw.update(zlib=True, complevel=f.get("complevel", 4), shuffle=bool(f.get("shuffle")))
            kw.update(contiguous=True) if ch == "contiguous" else kw.update(chunksizes=ch)
            o = d.createVariable(v.name, v.datatype, v.dimensions, **kw)
            o.setncatts({k: v.getncattr(k) for k in v.ncattrs() if k != "_FillValue"})
            o.set_auto_maskandscale(False)
            x = v[:]
            if v.name in ("valid_land", "region_id", "superregion_id"):
                outside = np.unique(x[valid != 1])  # the value the grid already uses off-land
                assert outside.size == 1, (v.name, outside)
                x = x.copy()
                x[drop] = outside[0]
            o[:] = x
        cells = int(((valid == 1) & ~drop).sum())
    modes = int(kept["mode_count"].astype(int).sum())
    contract = json.loads((src / "input_contract.json").read_text())
    contract["support"].update(modes=modes, regions=len(regions), valid_land_cells=cells)
    (dst / "input_contract.json").write_text(json.dumps(contract, indent=2, sort_keys=True) + "\n")
    lineage = json.loads((src / "source_lineage.json").read_text())
    lineage["bounded_scope"]["support"] = re.sub(
        r"\d+ regional modes, \d+ EOF modes", f"{len(regions)} regional modes, {modes} EOF modes",
        lineage["bounded_scope"]["support"])
    (dst / "source_lineage.json").write_text(json.dumps(lineage, indent=2, sort_keys=True) + "\n")
    _link_rest(src, dst, set(TWSTORE_KEYED) | {"target_grid.nc", "input_contract.json", "source_lineage.json"})
    return {"description": f"region subset: {len(regions)} of {len(static)} regions (whole superregions with "
                           f"id % 4 == 0), {modes} modes, {cells} valid-land cells; other regions' cells marked invalid",
            "regions": regions, "superregions": sorted(set(kept["superregion_id"].astype(int))),
            "modes": modes, "valid_land_cells": cells, "rows": rows}


def _twstore_check_changed(regen: Path, delivered: Path, meta: dict) -> tuple[str, dict]:
    import netCDF4
    got = regen / TWSTORE_FILE if (regen / TWSTORE_FILE).is_file() else next(iter(sorted(regen.rglob(TWSTORE_FILE))), None)
    if got is None:
        return "run_failed", {"cause": "product_missing"}
    order = ["ok_exact", "ok_within_tolerance", "ran_output_differs"]
    worst, info = "ok_exact", {"max_abs_diff": 0.0}
    with netCDF4.Dataset(got) as r, netCDF4.Dataset(delivered / TWSTORE_FILE) as o:
        o.set_auto_mask(False)
        keep = np.isin(o["region_id"][:], meta["regions"])  # expectation support from the delivered grid
        for c in ("lat", "lon"):
            if c not in r.variables or not np.array_equal(np.asarray(r[c][:]), np.asarray(o[c][:])):
                return "ran_output_differs", {"cause": "grid_differs", "coordinate": c}
        rt, ot = r["time"], o["time"]
        months = [[x.strftime("%Y-%m") for x in netCDF4.num2date(t[:], t.units, getattr(t, "calendar", "standard"))]
                  for t in (rt, ot)]
        if months[0] != months[1]:
            return "ran_output_differs", {"cause": "time_axis_differs", "months": len(months[0]), "expected": len(months[1])}
        for var in TWSTORE_VARS:
            if var not in r.variables:
                return "ran_output_differs", {"cause": "missing_variable", "variable": var}
            if r[var].shape != o[var].shape:
                return "ran_output_differs", {"variable": var, "shape": list(r[var].shape), "expected": list(o[var].shape)}
            o[var].set_auto_mask(True)
            for t0 in range(0, len(months[1]), 12):  # time blocks: full fields are ~1 GB as float64
                a = np.ma.filled(r[var][t0:t0 + 12].astype(float), np.nan)
                b = np.ma.filled(o[var][t0:t0 + 12].astype(float), np.nan)
                b[:, ~keep] = np.nan
                st, i = _compare_arrays(a, b)
                info["max_abs_diff"] = max(info["max_abs_diff"], i.get("max_abs_diff", 0.0))
                if "same_finite_mask" in i and not i["same_finite_mask"]:
                    info.update(same_finite_mask=False, first_block=info.get("first_block", f"{var}@{months[1][t0]}"))
                if order.index(st) > order.index(worst):
                    worst = st
                    info["variable"] = var
        info.update(retained_cells=int((keep & (o["valid_land"][:] == 1)).sum()), months=len(months[1]))
    pert = Path(meta.get("perturbed_dir", "")) / "target_grid.nc"
    if pert.is_file():  # informational: grid support copied from the perturbed grid
        with netCDF4.Dataset(pert) as g, netCDF4.Dataset(got) as r:
            info["valid_land_matches_perturbed_grid"] = bool(
                "valid_land" in r.variables and np.array_equal(np.asarray(r["valid_land"][:]), np.asarray(g["valid_land"][:])))
    if worst == "ok_exact":
        info.pop("max_abs_diff")
    return worst, info


TWSTORE_CASE = {"scientific_files": [TWSTORE_FILE],
                "perturb": _twstore_subset, "check_changed": _twstore_check_changed}


# lucas: the crop-sequence classes come from one PCA + Ward clustering fitted on the whole
# 21,620 x 8 frequency matrix, so no subset of points keeps the classes (and the request
# pins the support at exactly 21,620 points). The perturbation therefore changes the input
# on two axes that leave that matrix -- and so the clustering -- invariant:
# (1) row support: every row of a point_id that has no accepted-code row in each of 2012,
#     2015 and 2018 is dropped (~1.35 M -> ~0.1 M rows). Such a point cannot reach the
#     support, and identity, duplicate-key and nuts3 rules act within one point_id, so the
#     retained points and their records are unchanged (relative row order kept).
# (2) values: lc1 is recoded inside each crop group (B11->B12->...->B18->B11, B21<->B22,
#     B33<->B41, B51<->B52) and inside the ungrouped accepted codes. Codes stay accepted,
#     E20 is untouched (all-E20 rule unchanged) and group membership is kept, so the eight
#     frequencies are identical. Only codes whose lc1_spec is never code-specific are
#     recoded, and lc1_label is recoded with them, so each record stays self-consistent.
# Expected product = delivered CSV with lc1_2012/2015/2018 mapped through the recoding, all
# other columns (support, coordinates, nuts, frequencies, crop_sequence_type) unchanged.
LUCAS_MEMBER = "lucas_harmo_uf.csv"
LUCAS_PRODUCT = "lucas_crop_sequence_2012_2018.csv"
LUCAS_YEARS = ("2012", "2015", "2018")
LUCAS_ACCEPTED = set("B11 B12 B13 B14 B15 B16 B17 B18 B19 B21 B22 B23 B31 B32 B33 B34 B35 B36 B37 "
                     "B41 B42 B43 B44 B45 B51 B52 B53 B54 B55 E20".split())
LUCAS_CYCLES = [["B11", "B12", "B13", "B14", "B15", "B18"],               # cereals (B19 has species codes)
                ["B21", "B22"], ["B33", "B41"], ["B51", "B52"],           # root crops, pulses, forage legumes
                ["B17", "B34", "B36", "B42", "B44", "B45", "B54"]]        # ungrouped accepted codes
LUCAS_RECODE = {c[i]: c[(i + 1) % len(c)] for c in LUCAS_CYCLES for i in range(len(c))}


def _lucas_fields(line: bytes, n: int) -> list[tuple[int, int]]:
    """Byte spans of the first n CSV fields (quoted fields may hold commas; no embedded newlines)."""
    spans, pos = [], 0
    for _ in range(n):
        if line[pos:pos + 1] == b'"':
            end = pos + 1
            while True:
                end = line.index(b'"', end)
                if line[end + 1:end + 2] == b'"':
                    end += 2
                    continue
                end += 1
                break
        else:
            end = line.find(b",", pos)
            end = len(line.rstrip(b"\r\n")) if end < 0 else end
        spans.append((pos, end))
        pos = end + 1
    return spans


def _lucas_subset(src: Path, dst: Path) -> dict:
    import zipfile
    import pandas as pd
    archive = next(p for p in src.iterdir() if p.suffix == ".zip")
    with zipfile.ZipFile(archive) as z:
        member = z.getinfo(LUCAS_MEMBER)
        years = {y: set() for y in LUCAS_YEARS}
        labels = {}
        for ch in pd.read_csv(z.open(LUCAS_MEMBER), usecols=["point_id", "year", "lc1", "lc1_label"],
                              dtype=str, keep_default_na=False, chunksize=500_000):
            ch = ch[ch["year"].isin(LUCAS_YEARS) & ch["lc1"].isin(LUCAS_ACCEPTED)]
            for y, g in ch.groupby("year"):
                years[y].update(g["point_id"])
            for c, lab in ch[["lc1", "lc1_label"]].drop_duplicates().itertuples(index=False):
                labels.setdefault(c, set()).add(lab)
        keep = set.intersection(*years.values())
        assert all(len(labels.get(c, {""})) == 1 for c in LUCAS_RECODE), "lc1_label not unique per code"
        lab = {c: next(iter(v)) for c, v in labels.items()}
        assert not any('"' in lab[c] for c in LUCAS_RECODE)
        raw = {f'"{o}"'.encode(): (f'"{n}"'.encode(), f'"{lab[n]}"'.encode()) for o, n in LUCAS_RECODE.items()}
        info = zipfile.ZipInfo(LUCAS_MEMBER, date_time=member.date_time)
        info.compress_type = zipfile.ZIP_DEFLATED
        n_in = n_out = n_recoded = 0
        with z.open(LUCAS_MEMBER) as fin, zipfile.ZipFile(dst / archive.name, "w") as zout, \
                zout.open(info, "w", force_zip64=True) as fout:
            header = fin.readline()
            cols = [c.strip(b'"') for c in header.rstrip(b"\r\n").split(b",")]
            i_pid, i_lc1, i_lab = cols.index(b"point_id"), cols.index(b"lc1"), cols.index(b"lc1_label")
            assert i_lab == i_lc1 + 1 and i_pid < i_lc1
            fout.write(header)
            for line in fin:
                n_in += 1
                sp = _lucas_fields(line, i_pid + 1)
                if line[sp[i_pid][0]:sp[i_pid][1]].strip(b'"').decode() not in keep:
                    continue
                sp = _lucas_fields(line, i_lab + 1)
                code = line[sp[i_lc1][0]:sp[i_lc1][1]]
                if code in raw:
                    new_code, new_lab = raw[code]
                    line = line[:sp[i_lc1][0]] + new_code + b"," + new_lab + line[sp[i_lab][1]:]
                    n_recoded += 1
                fout.write(line)
                n_out += 1
    _link_rest(src, dst, {archive.name})
    return {"description": f"rows of the {len(keep)} point_ids with accepted codes in all three surveys "
                           f"({n_out} of {n_in} rows); lc1 recoded within crop groups ({n_recoded} rows)",
            "archive": archive.name, "candidate_points": len(keep), "rows_in": n_in, "rows_out": n_out,
            "rows_recoded": n_recoded, "recode": LUCAS_RECODE}


def _lucas_check_changed(regen: Path, delivered: Path, meta: dict) -> tuple[str, dict]:
    import pandas as pd
    files = sorted(regen.rglob(LUCAS_PRODUCT))
    if not files:
        return "run_failed", {"cause": "product_missing"}
    a = pd.read_csv(files[0], dtype=str, keep_default_na=False)
    b = pd.read_csv(delivered / LUCAS_PRODUCT, dtype=str, keep_default_na=False)
    if list(a.columns) != list(b.columns):
        return "ran_output_differs", {"cause": "columns_differ", "columns": list(a.columns)}
    for y in LUCAS_YEARS:
        b[f"lc1_{y}"] = b[f"lc1_{y}"].map(lambda c: meta["recode"].get(c, c))
    text = ["nuts0", "nuts2", "nuts3", "lc1_2012", "lc1_2015", "lc1_2018", "crop_sequence_type"]
    if a["point_id"].tolist() != b["point_id"].tolist():
        same = set(a["point_id"]) == set(b["point_id"])
        return "ran_output_differs", {"rows": len(a), "expected_rows": len(b),
                                      "cause": "row_order_differs" if same else "key_set_differs"}
    m = a.merge(b, on="point_id", suffixes=("_r", "_o"))
    bad = {c: int((m[f"{c}_r"] != m[f"{c}_o"]).sum()) for c in text}
    bad = {c: n for c, n in bad.items() if n}
    if bad:
        return "ran_output_differs", {"rows": len(a), "text_columns_differ": bad}
    num = [c for c in b.columns if c not in text and c != "point_id"]
    a[num], b[num] = a[num].apply(pd.to_numeric), b[num].apply(pd.to_numeric)
    return _compare_frames(a, b, ["point_id"])


LUCAS_CASE = {"scientific_files": [LUCAS_PRODUCT],
              "perturb": _lucas_subset, "check_changed": _lucas_check_changed}


# geofon: a station measurement depends only on its own waveform file (one file per
# event/network/station in this bundle; duplicate/location selection happens inside it),
# the event's metadata, the event's station-metadata response and the lookup; every
# filter (metadata match, distance domain, window support, spectra, SNR > 3) acts per
# waveform. The only rule above one waveform is per event: >= 8 valid stations, then 5-95 %
# linear trimming, mean and ddof=0 std of the event's station magnitudes. There is no
# cross-event or per-station-count filter. Dropping waveform files therefore leaves every
# retained station row unchanged, and each event's statistics follow from its retained
# delivered station rows. All 13 events stay in working_set with their metadata and
# station responses; only dataselect files are removed (and the manifest rewritten):
#   gfz2022jsxr: every second station (sorted network.station) dropped -> >= 8 valid remain,
#                Me/Me_stddev/Me_waveforms_used recomputed from the retained delivered rows;
#   gfz2022wcnj: only the first 7 stations kept -> < 8 valid: no estimate, actual counts;
#   gfz2023cnwr: all waveforms dropped -> 0 stations, no estimate;
#   the other 10 events unchanged -> delivered rows exactly.
# Recomputed statistics can match only to the delivered serialization precision (event
# table 12 significant digits), hence ok_within_tolerance for those events.
GEOFON_THIN = {"gfz2022jsxr": "every_second", "gfz2022wcnj": "first_7", "gfz2023cnwr": "none"}
GEOFON_EVENT_CSV = "energy-magnitude.csv"
GEOFON_STATION_CSV = "station-energy-magnitude.csv"


def _geofon_inventory(src: Path) -> tuple[list[str], dict, list[dict]]:
    """working_set, {response path: (event, network, station)} for dataselect files, manifest."""
    from urllib.parse import parse_qs, urlparse
    import pandas as pd  # Timestamp parses fractional seconds of any length (fromisoformat < 3.11 does not)
    ws = json.loads((src / "event_subset_contract.json").read_text())["working_set"]
    origin = {}
    for e in ws:
        rows = [r.split("|") for r in (src / f"{e}.txt").read_text().splitlines() if r.strip()]
        origin[e] = pd.Timestamp(rows[1][rows[0].index("Time")])
    man = json.loads((src / "raw" / "public_source_manifest.json").read_text())
    owner = {}
    for r in man["responses"]:
        if r["kind"] != "dataselect":
            continue
        q = {k: v[0] for k, v in parse_qs(urlparse(r["url"]).query).items()}
        t = pd.Timestamp(q["starttime"])
        ev = [e for e in ws if 0 <= (t - origin[e]).total_seconds() < 3600]
        assert len(ev) == 1, (r["path"], ev)
        owner[r["path"]] = (ev[0], q["network"], q["station"])
    return ws, owner, man


def _geofon_subset(src: Path, dst: Path) -> dict:
    ws, owner, man = _geofon_inventory(src)
    drop = set()
    for ev, rule in GEOFON_THIN.items():
        stations = sorted({(n, s) for e, n, s in owner.values() if e == ev})
        keep = {"every_second": stations[0::2], "first_7": stations[:7], "none": []}[rule]
        drop |= {(ev, n, s) for n, s in stations if (n, s) not in keep}
    responses = [r for r in man["responses"] if owner.get(r["path"]) not in drop]
    for i, r in enumerate(responses, 1):
        r["index"] = i
    man["responses"] = responses
    man["summary"] = {"response_count": len(responses),
                      "by_kind": {k: sum(r["kind"] == k for r in responses) for k in man["summary"]["by_kind"]},
                      "total_bytes": sum(r["bytes"] for r in responses)}
    (dst / "raw" / "responses").mkdir(parents=True)
    (dst / "raw" / "public_source_manifest.json").write_text(json.dumps(man, indent=2) + "\n")
    for r in responses:
        (dst / "raw" / r["path"]).symlink_to((src / "raw" / r["path"]).resolve())
    _link_rest(src / "raw", dst / "raw", {"public_source_manifest.json", "responses"})
    _link_rest(src, dst, {"raw"})
    return {"description": "dataselect files removed: gfz2022jsxr every second station, gfz2022wcnj all but "
                           f"7 stations, gfz2023cnwr all ({len(drop)} of {len(owner)} waveforms); "
                           "all 13 events kept", "working_set": ws,
            "dropped": sorted(list(x) for x in drop), "changed_events": sorted(GEOFON_THIN)}


def _geofon_expected(delivered: Path, meta: dict):
    import pandas as pd
    st = pd.read_csv(delivered / GEOFON_STATION_CSV, float_precision="round_trip")
    ev = pd.read_csv(delivered / GEOFON_EVENT_CSV, float_precision="round_trip")
    drop = {tuple(x) for x in meta["dropped"]}
    st = st[[(e, n, s) not in drop for e, n, s in st[["event_id", "network", "station"]].itertuples(index=False)]]
    ev = ev.set_index("id")
    for c in ("Me", "Me_stddev", "Me_waveforms_used", "stations", "waveforms"):
        ev[c] = ev[c].astype(float)
    for e in meta["changed_events"]:
        m = st.loc[st["event_id"] == e, "station_energy_magnitude"].to_numpy(float)
        ev.loc[e, ["stations", "waveforms"]] = len(m)
        if len(m) >= 8:
            lo, hi = np.quantile(m, [0.05, 0.95], method="linear")
            k = m[(m >= lo) & (m <= hi)]
            ev.loc[e, ["Me", "Me_stddev", "Me_waveforms_used"]] = [k.mean(), k.std(ddof=0), len(k)]
        else:
            ev.loc[e, ["Me", "Me_stddev", "Me_waveforms_used"]] = [np.nan, np.nan, 0]
    return st.reset_index(drop=True), ev.reset_index()


def _geofon_check_changed(regen: Path, delivered: Path, meta: dict) -> tuple[str, dict]:
    import pandas as pd
    got = {f: sorted(regen.rglob(f)) for f in (GEOFON_EVENT_CSV, GEOFON_STATION_CSV)}
    if not all(got.values()):
        return "run_failed", {"cause": "product_missing", "missing": [f for f, v in got.items() if not v]}
    st_exp, ev_exp = _geofon_expected(delivered, meta)
    a_ev = pd.read_csv(got[GEOFON_EVENT_CSV][0], float_precision="round_trip")
    if a_ev["id"].astype(str).tolist() != meta["working_set"]:
        return "ran_output_differs", {"table": GEOFON_EVENT_CSV, "cause": "event_set_or_order_differs",
                                      "events": a_ev["id"].astype(str).tolist()}
    order = ["ok_exact", "ok_within_tolerance", "ran_output_differs"]
    worst = ("ok_exact", {})
    for name, a, b, key in ((GEOFON_STATION_CSV, pd.read_csv(got[GEOFON_STATION_CSV][0], float_precision="round_trip"), st_exp,
                             ["event_id", "network", "station", "channel"]),
                            (GEOFON_EVENT_CSV, a_ev, ev_exp, ["id"])):
        st, info = _compare_frames(a, b, key)
        if order.index(st) > order.index(worst[0]):
            worst = (st, dict(info, table=name))
    if worst[0] == "ok_within_tolerance":
        worst[1]["reason"] = ("event statistics of the thinned events are recomputed from the delivered "
                              "station table; delivered values are serialized to finite precision")
    return worst


GEOFON_CASE = {"scientific_files": [GEOFON_EVENT_CSV, GEOFON_STATION_CSV],
               "perturb": _geofon_subset, "check_changed": _geofon_check_changed}


# fluxnet_et (beyond the study): one model per site (article Sect. 3.3.1) -> drop the last site of the request's order; the
# other sites' series must be unchanged.
FLUXNET_ET_KEEP = ("US-MMS", "US-Ne1")


def _fluxnet_et_subset(src: Path, dst: Path) -> dict:
    import pandas as pd
    name = "daily_predictors_and_training.csv.gz"
    d = pd.read_csv(src / name, dtype=str, keep_default_na=False)
    d[d["site_id"].isin(FLUXNET_ET_KEEP)].to_csv(dst / name, index=False, compression={"method": "gzip", "mtime": 0})
    _link_rest(src, dst, {name})
    return {"description": f"site subset: {', '.join(FLUXNET_ET_KEEP)} (US-NR1 dropped)", "sites": list(FLUXNET_ET_KEEP)}


def _fluxnet_et_check_changed(regen: Path, delivered: Path, meta: dict) -> tuple[str, dict]:
    """Expected = the delivered daily series of US-MMS and US-Ne1, every value unchanged (one model per site)."""
    import pandas as pd
    f = "daily_le_prolonged.csv.gz"
    if not (regen / f).is_file():
        return "run_failed", {"cause": "product_missing"}
    a, b = pd.read_csv(regen / f), pd.read_csv(delivered / f)
    return _compare_frames(a, b[b["site_id"].isin(meta["sites"])], ["site_id", "date"])


# barium (beyond the study): one GPR trained on the training table, predicted key by key (article Sects. 2.3-2.4); Ba* and the
# barite saturation follow pointwise -> keep the keys of 20-120 E; those keys' values must be unchanged.
BARIUM_LON = (20.0, 120.0)


def _barium_subset(src: Path, dst: Path) -> dict:
    import pandas as pd
    name = "prediction_keys.parquet"
    k = pd.read_parquet(src / name)
    k[k["longitude_deg_e"].between(*BARIUM_LON)].to_parquet(dst / name, index=False)
    _link_rest(src, dst, {name})
    return {"description": f"key subset: longitude {BARIUM_LON[0]:g}-{BARIUM_LON[1]:g} E", "lon": list(BARIUM_LON),
            "keys": str(dst / name)}


def _barium_check_changed(regen: Path, delivered: Path, meta: dict) -> tuple[str, dict]:
    """Expected = the delivered rows of the kept keys, every value unchanged (pointwise prediction)."""
    import pandas as pd
    f = "product.parquet"
    if not (regen / f).is_file():
        return "run_failed", {"cause": "product_missing"}
    keys = pd.read_parquet(meta["keys"], columns=["sample_id"])["sample_id"]
    a, b = pd.read_parquet(regen / f), pd.read_parquet(delivered / f)
    return _compare_frames(a, b[b["sample_id"].isin(keys)], ["sample_id"])


# beach_topo (beyond the study): the target tiles are the DeltaDTM templates supplied; the labels and features are national and do
# not depend on them -> keep the templates of region R1 (E >= 1400000) only; those tiles must be unchanged.
BEACH_TOPO_R1_E = 1400000


def _beach_topo_subset(src: Path, dst: Path) -> dict:
    sub = "deltadtm_target_tiles"
    (dst / sub).mkdir()
    kept = []
    for f in sorted((src / sub).glob("*.tif")):
        tile = f.name[len("deltadtm_v1_1_native1as_"):-len(".tif")]
        if int(tile.split("_")[2]) >= BEACH_TOPO_R1_E:
            (dst / sub / f.name).symlink_to(f.resolve())
            kept.append(tile)
    _link_rest(src, dst, {sub})
    return {"description": f"target tiles of region R1 only ({len(kept)} of the DeltaDTM templates; R2 dropped)",
            "tiles": kept}


def _beach_topo_check_changed(regen: Path, delivered: Path, meta: dict) -> tuple[str, dict]:
    """Expected = the delivered tiles of region R1, every value unchanged (the target tiles do not enter the model)."""
    import rasterio
    worst = ("ok_exact", {})
    order = ["ok_exact", "ok_within_tolerance", "ran_output_differs"]
    for t in meta["tiles"]:
        if not (regen / f"{t}.tif").is_file():
            return "run_failed", {"cause": "product_missing", "tile": t}
        with rasterio.open(regen / f"{t}.tif") as r, rasterio.open(delivered / f"{t}.tif") as o:
            a, b = r.read(1).astype(float), o.read(1).astype(float)
            a[a == r.nodata], b[b == o.nodata] = np.nan, np.nan
        if a.shape != b.shape:
            return "ran_output_differs", {"tile": t, "cause": "grid_differs"}
        st, info = _compare_arrays(a, b)
        if order.index(st) > order.index(worst[0]):
            worst = (st, dict(info, tile=t))
    return worst


CASES = {
    "spei12": {"scientific_files": ["spei12.nc"],
               "perturb": _spei12_subset, "check_changed": _spei12_check_changed},
    "visea": {"scientific_files": ["visea_et.nc"],
              "perturb": _visea_subset, "check_changed": _visea_check_changed},
    "engps": {"scientific_files": ["engps_iwv_product.csv"],
              "perturb": _engps_subset, "check_changed": _engps_check_changed},
    "bec": {"scientific_files": [],  # product file name differs by run; compared by glob in the check
            "product_glob": "*.parquet",
            "perturb": _bec_subset, "check_changed": _bec_check_changed},
    "nh_swe": {"scientific_files": ["nh_swe_kuhtai.csv.gz"],
               "perturb": _nh_swe_subset, "check_changed": _nh_swe_check_changed},
    "prairie_swe": {"scientific_files": [],  # one table per station, found by GHCN id (prairie_tables)
                    "perturb": _prairie_subset, "check_changed": _prairie_check_changed},
    "rea": {"scientific_files": REA_FILES,
            "perturb": _rea_subset, "check_changed": _rea_check_changed},
    "sea_ice": {"scientific_files": ["sea_ice_age_2020-10-01.nc"],
                "perturb": _sea_ice_subset, "check_changed": _sea_ice_check_changed},
    "oxygen_qc": OXYGEN_QC_ENTRY,
    "gcnet": GCNET_ENTRY,
    "lakes": LAKES_CASE,
    "frednet": FREDNET_CASE,
    "g3p": G3P_CASE,
    "twstore": TWSTORE_CASE,
    "lucas": LUCAS_CASE,
    "geofon": GEOFON_CASE,
    "fluxnet_et": {"scientific_files": ["daily_le_prolonged.csv.gz"],
                   "perturb": _fluxnet_et_subset, "check_changed": _fluxnet_et_check_changed},
    "barium": {"scientific_files": ["product.parquet"],
               "perturb": _barium_subset, "check_changed": _barium_check_changed},
    "beach_topo": {"scientific_files": [f.name[len("deltadtm_v1_1_native1as_"):] for f in sorted(
                       (REPO_ROOT / "examples/00_paper/cases/beach_topo/data/input/deltadtm_target_tiles").glob("*.tif"))],
                   "perturb": _beach_topo_subset, "check_changed": _beach_topo_check_changed},
}


# ---------------------------------------------------------------- comparison

def _compare_arrays(a: np.ndarray, b: np.ndarray, rtol: float = 1e-6, atol: float = 1e-6) -> tuple[str, dict]:
    same_mask = bool(np.array_equal(np.isfinite(a), np.isfinite(b)))
    fa, fb = np.where(np.isfinite(a), a, 0.0), np.where(np.isfinite(b), b, 0.0)
    if same_mask and np.array_equal(fa, fb):
        return "ok_exact", {}
    diff = float(np.max(np.abs(fa - fb))) if a.size else 0.0
    if same_mask and np.allclose(fa, fb, rtol=rtol, atol=atol):
        return "ok_within_tolerance", {"max_abs_diff": diff}
    return "ran_output_differs", {"same_finite_mask": same_mask, "max_abs_diff": diff}


def _compare_file(regen: Path, delivered: Path) -> tuple[str, dict]:
    if not regen.is_file():
        return "run_failed", {"cause": "product_missing", "file": regen.name}
    if hashlib.sha256(regen.read_bytes()).digest() == hashlib.sha256(delivered.read_bytes()).digest():
        return "ok_exact", {"file": regen.name, "bytes_identical": True}
    if regen.suffix == ".nc":
        import netCDF4
        worst = ("ok_exact", {})
        with netCDF4.Dataset(regen) as r, netCDF4.Dataset(delivered) as o:
            for name, v in o.variables.items():
                if name not in r.variables:
                    return "ran_output_differs", {"missing_variable": name}
                # netCDF4 variable-length strings have the dtype `str`, without `.kind`
                if getattr(v.dtype, "kind", "U") not in "fiu":
                    if not np.array_equal(np.asarray(r[name][:]), np.asarray(v[:])):
                        return "ran_output_differs", {"file": regen.name, "variable": name, "non_numeric": True}
                    continue
                st, info = _compare_arrays(np.ma.filled(r[name][:].astype(float), np.nan),
                                           np.ma.filled(v[:].astype(float), np.nan))
                order = ["ok_exact", "ok_within_tolerance", "ran_output_differs"]
                if order.index(st) > order.index(worst[0]):
                    worst = (st, dict(info, variable=name))
        return worst[0], dict(worst[1], file=regen.name)
    if regen.suffix in (".csv", ".gz", ".parquet"):
        import pandas as pd
        rd = pd.read_parquet(regen) if regen.suffix == ".parquet" else pd.read_csv(regen)
        od = pd.read_parquet(delivered) if delivered.suffix == ".parquet" else pd.read_csv(delivered)
        if list(rd.columns) != list(od.columns) or len(rd) != len(od):
            return "ran_output_differs", {"file": regen.name, "shape": [len(rd), len(rd.columns)],
                                          "expected": [len(od), len(od.columns)]}
        num = od.select_dtypes("number").columns
        st, info = _compare_arrays(rd[num].to_numpy(float), od[num].to_numpy(float))
        other = [c for c in od.columns if c not in num and not rd[c].equals(od[c])]
        if other:
            return "ran_output_differs", {"file": regen.name, "non_numeric_columns_differ": other}
        return st, dict(info, file=regen.name)
    if regen.suffix == ".gpkg":
        import geopandas as gpd
        rd, od = gpd.read_file(regen), gpd.read_file(delivered)
        if list(rd.columns) != list(od.columns) or len(rd) != len(od):
            return "ran_output_differs", {"file": regen.name, "shape": [len(rd), len(rd.columns)],
                                          "expected": [len(od), len(od.columns)]}
        geo = od.geometry.name
        num = [c for c in od.columns if c != geo and od[c].dtype.kind in "fiu"]
        st, info = _compare_arrays(rd[num].to_numpy(float), od[num].to_numpy(float))
        other = [c for c in od.columns if c not in num and c != geo and not rd[c].astype(str).equals(od[c].astype(str))]
        if other:
            return "ran_output_differs", {"file": regen.name, "non_numeric_columns_differ": other}
        neq = int((~rd.geometry.geom_equals(od.geometry)).sum())
        if neq:
            return "ran_output_differs", {"file": regen.name, "geometry_rows_differ": neq}
        return st, dict(info, file=regen.name)
    return "ran_output_differs", {"file": regen.name, "bytes_identical": False}


# ---------------------------------------------------------------- locating and running

def locate(run_dir: Path) -> tuple[str, Path | None, list[Path]]:
    """Return (layout, code_root, ordered entry scripts)."""
    for cand in (run_dir / "workflow", run_dir / "deliverables" / "workflow"):
        if (cand / "run.py").is_file() and (cand / "pipeline.json").is_file():
            return "edp_v1", cand, [cand / "run.py"]  # executable-data-product contract v1
    for cand in (run_dir / "construction", run_dir / "output" / "construction",
                 run_dir / "deliverables" / "release" / "construction"):
        if (cand / "regenerate.py").is_file():
            return "skill", cand, [cand / "regenerate.py"]
    stages = sorted(run_dir.glob("exp/*/scripts/*.py"))
    if stages:
        return "stage_scripts", run_dir / "exp", stages
    for cand in (run_dir / "output", run_dir / "work" / "output"):
        if (cand / "run.sh").is_file():  # contract-free entry point: bash run.sh <input_dir> <output_dir>
            return "run_sh", cand, [cand / "run.sh"]
    for cand in (run_dir / "output" / "construction", run_dir / "output", run_dir):
        if not cand.is_dir():
            continue
        py = sorted(p for p in cand.glob("*.py"))
        named = [p for p in py if ENTRY_NAMES.match(p.name)]
        if len(py) == 1:
            return "general_agent", cand, py
        if len(named) == 1:
            return "general_agent", cand, named
        if py:
            return "general_agent_ambiguous", cand, []
    return "none", None, []


def code_files(layout: str, code_root: Path) -> list[Path]:
    """Files that make up the construction. When general-agent code is found loosely in a
    run root or output directory (no construction/ folder), only its top-level scripts
    count; runner metadata, agent homes and outputs are not construction."""
    if layout == "edp_v1":
        return [p for p in code_root.rglob("*") if p.is_file() and "__pycache__" not in p.parts
                and "tests" not in p.relative_to(code_root).parts]
    if layout == "general_agent" and code_root.name != "construction":
        return sorted(p for p in code_root.iterdir() if p.is_file() and p.suffix in CODE_SUFFIXES)
    if layout == "stage_scripts":
        # Stage scripts only; progress logs and stage outputs are framework records.
        return sorted(code_root.glob("*/scripts/*.py"))
    return sorted(p for p in code_root.rglob("*") if p.is_file()
                  and p.suffix in CODE_SUFFIXES | CONFIG_SUFFIXES and p.stat().st_size <= 2_000_000)


def scan_paths(files: list[Path], sandbox_root: Path) -> list[str]:
    hits = []
    for p in files:
        for m in ABS.finditer(p.read_text(encoding="utf-8", errors="replace")):
            path = Path(m.group(1).rstrip(".,;:"))
            # Absolute paths to data that only get read (an existing input file) are
            # not dangerous, but any path into an existing directory tree that is not
            # an input file could be written to; refuse those.
            probe = path if path.exists() else path.parent
            if probe.exists() and sandbox_root not in probe.resolve().parents:
                hits.append(f"{p.name}: {m.group(1)[:100]}")
            elif REPO_ROOT in path.parents:
                # A path into the repository that no longer exists (e.g. a run directory
                # that is not present): running the code would create it inside the repo.
                hits.append(f"{p.name}: {m.group(1)[:100]}")
    return hits


def _cause(stderr: str) -> str:
    s = stderr.lower()
    if re.search(r"sha.?256|checksum|hash", s):
        return "input_pin"
    if "no such file" in s or "filenotfound" in s:
        return "missing_path"
    if re.search(r"indexerror|shape|broadcast|out of bounds|dimension", s):
        return "shape_or_index"
    if "modulenotfound" in s or "importerror" in s:
        return "import"
    if "assertionerror" in s:
        return "assertion"  # e.g. a hard-coded record count
    return "other"


def materialize_links(root: Path) -> int:
    """Replace every symbolic link under ``root`` by a copy of its target; returns how many."""
    n = 0
    for link in sorted((p for p in root.rglob("*") if p.is_symlink()), key=lambda p: len(p.parts)):
        if not link.is_symlink():  # inside a directory copied earlier in this loop
            continue
        target = link.resolve()
        link.unlink()
        if target.is_dir():
            shutil.copytree(target, link, symlinks=False)
        else:
            shutil.copy2(target, link)
        n += 1
    return n


def run_construction(layout: str, code_root: Path, entries: list[Path], input_dir: Path,
                     python: str, timeout: int, pins: dict[str, str] | None,
                     run_dir: Path | None = None, substitute_code_pin: bool = False) -> dict:
    sandbox = Path(tempfile.mkdtemp(prefix="regen_"))
    work = sandbox / "work"
    work.mkdir()
    (work / "input").symlink_to(input_dir.resolve())
    (work / "output").mkdir()
    # Keep the code at the same place relative to the run (e.g. output/construction/), so
    # scripts that locate input/ and output/ relative to themselves still resolve.
    rel_root = Path("construction")
    if run_dir is not None and code_root == run_dir:
        rel_root = Path(".")  # code at the run root sits next to input/ and output/
    elif run_dir is not None and run_dir in code_root.parents:
        rel_root = code_root.relative_to(run_dir)
    target = work / rel_root
    target.mkdir(parents=True, exist_ok=True)
    for f in code_files(layout, code_root):
        dst = target / f.relative_to(code_root)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dst)
    edits = {"config": 0, "code_with_pin": []}
    for p in (target.rglob("*") if pins else []):
        if p.is_file() and p.suffix in CONFIG_SUFFIXES | CODE_SUFFIXES:
            t = p.read_text(encoding="utf-8", errors="replace")
            hit = [o for o in pins if o in t]
            if not hit:
                continue
            for o in hit:
                t = t.replace(o, pins[o])
            if p.suffix in CONFIG_SUFFIXES:
                p.write_text(t); edits["config"] += 1
            else:
                edits["code_with_pin"].append(p.name)
                if substitute_code_pin:
                    p.write_text(t)
    rels = [e.relative_to(code_root) for e in entries]
    log = []
    if layout == "run_sh":  # contract-free entry point; python3 on PATH is the given interpreter
        out = work / "run_out"
        env = {**os.environ, "PATH": f"{Path(python).parent}{os.pathsep}{os.environ.get('PATH', '')}"}
        proc = subprocess.run(["bash", str(target / "run.sh"), str(work / "input"), str(out)], cwd=target,
                              capture_output=True, text=True, timeout=timeout, env=env)
        log.append({"script": "run.sh", "returncode": proc.returncode, "stderr_tail": (proc.stdout + proc.stderr)[-800:]})
        if proc.returncode != 0:
            return {"status": "run_failed", "cause": _cause(proc.stdout + proc.stderr), "log": log, "edits": edits,
                    "sandbox": str(sandbox), "output": str(out)}
        # the comparisons look for the product files at the top of the output: lift nested ones
        for f in sorted((p for p in out.rglob("*") if p.is_file()), key=lambda p: len(p.parts)):
            if not (out / f.name).exists():
                shutil.copy2(f, out / f.name)
        return {"status": "ran", "log": log, "edits": edits, "sandbox": str(sandbox), "output": str(out)}
    if layout == "edp_v1":  # generic runner: explicit input and output, product-shaped result
        proc = subprocess.run([python, str(target / "run.py"), "--input", str(work / "input"),
                               "--output", str(work / "edp_out")], cwd=work, capture_output=True, text=True,
                              timeout=timeout)
        log.append({"script": "run.py", "returncode": proc.returncode, "stderr_tail": (proc.stdout + proc.stderr)[-800:]})
        status = "ran" if proc.returncode == 0 else "run_failed"
        res = {"status": status, "log": log, "edits": edits, "sandbox": str(sandbox), "output": str(work / "edp_out" / "data")}
        if status == "run_failed":
            res["cause"] = _cause(proc.stdout + proc.stderr)
        return res
    for rel in rels:
        proc = subprocess.run([python, str(target / rel)], cwd=work, capture_output=True, text=True, timeout=timeout)
        log.append({"script": str(rel), "returncode": proc.returncode, "stderr_tail": proc.stderr[-800:]})
        if proc.returncode != 0:
            return {"status": "run_failed", "cause": _cause(proc.stderr), "log": log, "edits": edits,
                    "sandbox": str(sandbox), "output": str(work / "output")}
    if layout == "stage_scripts":
        # stage scripts write exp/<NN_stage>/outputs/, not output/: expose their files
        # (later stages win) where the comparisons look.
        for f in sorted(target.glob("*/outputs/*")):
            if f.is_file():
                shutil.copy2(f, work / "output" / f.name)
    return {"status": "ran", "log": log, "edits": edits, "sandbox": str(sandbox), "output": str(work / "output")}


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True, choices=sorted(CASES))
    ap.add_argument("--run-dir", required=True, type=Path)
    ap.add_argument("--input-dir", required=True, type=Path)
    ap.add_argument("--delivered-dir", required=True, type=Path)
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--timeout", type=int, default=3600)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--skip-reproduction", action="store_true",
                    help="no same-input run (the release gate's full reproduction already judges it)")
    ap.add_argument("--reproduction-only", action="store_true", help="no changed-support run")
    a = ap.parse_args()
    case = CASES[a.case]
    layout, code_root, entries = locate(a.run_dir.resolve())
    result = {"case": a.case, "run_dir": str(a.run_dir), "layout": layout,
              "code_root": str(code_root) if code_root else None,
              "entries": [str(e) for e in entries]}
    if not entries:
        result.update(reproduction={"status": "entry_not_found"}, changed_support={"status": "not_applicable"})
        # Code left only in an agent scratch workspace was not delivered; record it, do not run it.
        scratch = sorted(str(p.relative_to(a.run_dir.resolve())) for p in (a.run_dir.resolve() / "work").glob("*.py"))
        if scratch:
            result["undelivered_workspace_code"] = scratch
    else:
        # only files that run (code, scripts, configuration): a path in documentation, such as a usage example
        # in a README, is not used by the construction
        runnable = [f for f in code_files(layout, code_root) if f.suffix in CODE_SUFFIXES | CONFIG_SUFFIXES]
        hits = scan_paths(runnable, Path(tempfile.gettempdir()))
        result["absolute_paths"] = hits[:20]
        if hits:
            result.update(reproduction={"status": "not_relocatable", "cause": "absolute paths into existing directories"},
                          changed_support={"status": "not_relocatable"})
        else:
            if a.skip_reproduction:
                result["reproduction"] = {"status": "skipped", "cause": "judged by the release gate's full reproduction"}
            else:
                rep = run_construction(layout, code_root, entries, a.input_dir, a.python, a.timeout, None, a.run_dir.resolve())
                if rep["status"] == "ran":
                    pairs = [(Path(rep["output"]) / f, a.delivered_dir / f) for f in case["scientific_files"]]
                    if case.get("product_glob"):
                        pick = case.get("pick_product", _pick_product)  # per-case: which file is the product
                        got = pick(sorted(Path(rep["output"]).rglob(case["product_glob"])))
                        want = pick(sorted(a.delivered_dir.glob(case["product_glob"])))
                        pairs.append((got or Path(rep["output"]) / "missing", want))
                    comps = {d.name: _compare_file(r, d) for r, d in pairs}
                    order = ["ok_exact", "ok_within_tolerance", "ran_output_differs", "run_failed"]
                    rep["status"] = max((c[0] for c in comps.values()), key=order.index)
                    rep["comparisons"] = {f: {"status": s, **i} for f, (s, i) in comps.items()}
                result["reproduction"] = rep
            if a.reproduction_only:
                result["changed_support"] = {"status": "not_run"}
            else:
                pert = Path(tempfile.mkdtemp(prefix="perturbed_input_"))
                # the article (article.md beside the data) is an input
                # the workflow may read, not data to perturb: kept unchanged in the perturbed view
                docs = [p for p in sorted(a.input_dir.resolve().iterdir()) if p.name == "article.md"]
                top = [p for p in sorted(a.input_dir.resolve().iterdir()) if p not in docs]
                if layout in ("edp_v1", "run_sh") and len(top) == 1 and top[0].is_dir():
                    # an input view holding one folder input (io_spec name -> folder): perturb its
                    # contents and keep the folder name the workflow expects
                    (pert / top[0].name).mkdir()
                    meta = case["perturb"](top[0].resolve(), pert / top[0].name)
                else:
                    meta = case["perturb"](a.input_dir.resolve(), pert)
                for doc in docs:
                    if not (pert / doc.name).exists():
                        (pert / doc.name).symlink_to(doc.resolve())
                meta["perturbed_dir"] = str(pert)
                # unchanged members are linked by the perturbations; a product may check that its inputs
                # are ordinary files ("not an ordinary file", "a symlink"), as
                # the release gate's input copy is: the perturbed view holds ordinary files only
                materialize_links(pert)
                # copies of read-only inputs keep their mode; the perturbed view is the test's own copy and its
                # manifests are refreshed below (inputs are read-only in the agent's working directory)
                subprocess.run(["chmod", "-R", "u+w", str(pert)], check=True)
                pins = pin_map(a.input_dir.resolve(), pert)
                meta["manifests_refreshed"] = refresh_manifests(pert, pins)
                pins.update(meta.get("inner_pins", {}))
                meta["pins"] = pins
                ch = run_construction(layout, code_root, entries, pert, a.python, a.timeout, pins,
                                      a.run_dir.resolve())
                ch["perturbation"] = meta
                if ch["status"] == "ran":
                    st, info = case["check_changed"](Path(ch["output"]), a.delivered_dir, meta)
                    ch["status"], ch["comparison"] = st, info
                elif ch["edits"]["code_with_pin"]:
                    ch["cause"] = "input_pin_in_code"
                    # Secondary diagnostic (not the primary definition): the prompts of some
                    # cases state the input SHA-256, so a faithful agent pins it. Re-run with only
                    # that hash string substituted to separate the pin from the construction.
                    sub = run_construction(layout, code_root, entries, pert, a.python, a.timeout,
                                           pins, a.run_dir.resolve(), substitute_code_pin=True)
                    if sub["status"] == "ran":
                        st, info = case["check_changed"](Path(sub["output"]), a.delivered_dir, meta)
                        sub["status"], sub["comparison"] = st, info
                    result["changed_support_pin_substituted"] = sub
                result["changed_support"] = ch
    text = json.dumps(result, indent=1, default=str)
    if a.json:
        a.json.write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
