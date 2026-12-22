"""Controls built from a dataset's base product by its configuration (configs from control_configs).

    PYTHONPATH=. python -m examples.00_paper.3_generated_evaluators.scripts.controls <case> [--held-out]
        -> <CONTROL_FILES>/<case>/<set>/<control id>/                                   (files, on the data disk)
           examples/00_paper/3_generated_evaluators/data/validation_tests/controls/<case>/<set>.json   (manifest with hashes)

Every control is a product folder with the task's file names. Each manifest entry gives the family, the strength, the
expectation the calibration gate checks (``below``: under author level; ``ordered``: one of a family's strengths, whose
scores must not rise with strength; ``same``: the base product's score) and the files' hashes. The same seed gives the
same files. GeoTIFF controls (REA) are written with the inversionagent environment (rasterio); the
module imports every format library only when it is needed."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

import numpy as np

from .config import CONTROL_FILES, ROOT, TESTS
from ...common.paths import ENVS

STRENGTHS = {"bias": (0.1, 0.5, 2.0), "noise": (0.1, 0.5, 2.0), "scale": (1.02, 1.1, 1.5), "time_shift": (1, 3, 12),
             "space_shift": (1, 3, 10), "drop_units": (0.1, 0.3, 0.7), "reassign": (0.1, 0.3, 0.7), "flip": (0.1, 0.3, 0.7)}
HELD_OUT = {"bias": (0.3, 1.0), "noise": (0.3, 1.0), "scale": (1.05, 1.25), "time_shift": (2, 6), "space_shift": (2, 6),
            "drop_units": (0.2, 0.5), "reassign": (0.2, 0.5), "flip": (0.2, 0.5)}
NAMES = ("weak", "medium", "strong")
BASELINES = ("constant", "climatology", "smooth", "input_copy")
# the task request fixes the row order: shuffling rows is not an invariant change there
ROW_ORDER_FIXED = {"barium", "bec", "engps", "frednet", "gcnet", "geofon", "lakes", "lucas", "nh_swe", "oxygen_qc", "visea"}
MONTHLY_SHIFT, MONTHLY_SHIFT_HELD_OUT = (1, 3, 6), (2, 5)       # a shift of 12 months would return the same season
MONTHLY = {"g3p", "spei12", "twstore"}
NO_PRECISION = {"lakes", "lucas"}           # lakes: areas derive from the geometry; LUCAS: shares are exact fractions of codes


# ----------------------------------------------------------------------------------------------- reading and writing

def _read(path: Path):
    name = path.name
    if name.endswith((".csv", ".csv.gz")):
        import pandas as pd
        df = pd.read_csv(path, keep_default_na=True)
        df.attrs["decimals"] = _fixed_decimals(path, df)
        return df
    if name.endswith(".parquet"):
        import pandas as pd
        return pd.read_parquet(path)
    if name.endswith(".nc"):
        import xarray as xr
        return xr.load_dataset(path, decode_times=False)   # times kept as stored: units and dtype unchanged
    if name.endswith(".tif"):
        import rasterio
        with rasterio.open(path) as r:
            return {"data": r.read(), "profile": r.profile, "descriptions": r.descriptions, "tags": r.tags()}
    if name.endswith(".gpkg"):
        import geopandas as gpd
        return gpd.read_file(path)
    if name.endswith(".json"):
        return json.loads(path.read_text())
    raise ValueError(f"no reader for {name}")


def _fixed_decimals(path: Path, df) -> dict:
    """Float columns written with one fixed number of decimals in the file (e.g. engps 6, geofon 8): a rewrite keeps
    it, so that a control does not change how many decimals are stored (a request may fix them)."""
    import pandas as pd
    raw = pd.read_csv(path, dtype=str, keep_default_na=False)
    out = {}
    for c in df.columns:
        if df[c].dtype.kind != "f":
            continue
        s = raw[c][raw[c].str.fullmatch(r"-?\d+\.\d+")]
        if len(s) and len(s) == (raw[c] != "").sum():
            k = s.str.split(".").str[1].str.len()
            if k.nunique() == 1:
                out[c] = int(k.iloc[0])
    return out


def _write(obj, path: Path, *, extra_meta: bool = False) -> None:
    name = path.name
    if name.endswith((".csv", ".csv.gz")):
        dec = obj.attrs.get("decimals") or {}
        if dec:
            obj = obj.copy()
            for c, k in dec.items():
                if c in obj.columns and obj[c].dtype.kind == "f":
                    obj[c] = obj[c].map(lambda x, k=k: "" if x != x else f"{x:.{k}f}")
        obj.to_csv(path, index=False, compression="gzip" if name.endswith(".gz") else None)
    elif name.endswith(".parquet"):
        obj.to_parquet(path, index=False)
    elif name.endswith(".nc"):
        if extra_meta:
            obj = obj.copy(); obj.attrs["redata_control_note"] = "metadata added; values unchanged"
        obj.to_netcdf(path)
    elif name.endswith(".tif"):
        import rasterio
        with rasterio.open(path, "w", **obj["profile"]) as w:
            w.write(obj["data"])
            for i, d in enumerate(obj["descriptions"], 1):
                if d:
                    w.set_band_description(i, d)
            w.update_tags(**obj["tags"], **({"redata_control_note": "metadata added"} if extra_meta else {}))
    elif name.endswith(".gpkg"):
        if extra_meta:
            obj = obj.copy(); obj.attrs["redata_control_note"] = "metadata added"
        obj.to_file(path, driver="GPKG")
    elif name.endswith(".json"):
        path.write_text(json.dumps(obj, indent=1))
    else:
        raise ValueError(f"no writer for {name}")


def _copy(obj):
    if isinstance(obj, dict) and "data" in obj:
        return {**obj, "data": obj["data"].copy()}
    if isinstance(obj, dict):
        return json.loads(json.dumps(obj))
    return obj.copy(deep=True) if hasattr(obj, "copy") else obj


# ------------------------------------------------------------------------------------------------ value operations

def _sd(v: np.ndarray) -> float:
    f = v[np.isfinite(v)]
    return float(np.std(f)) if f.size else 0.0


def _clip(v: np.ndarray, cfg: dict) -> np.ndarray:
    if "clip_min" in cfg:
        v = np.where(np.isfinite(v), np.maximum(v, cfg["clip_min"]), v)
    if "clip" in cfg:
        v = np.where(np.isfinite(v), np.clip(v, *cfg["clip"]), v)
    return v


def _pointwise(v: np.ndarray, family: str, k: float, rng, circular: bool = False) -> np.ndarray:
    v = v.astype(float).copy()
    ok = np.isfinite(v)
    sd = _sd(v)
    if family == "bias":
        v[ok] += k * sd
    elif family == "noise":
        v[ok] += rng.normal(0.0, k * sd, ok.sum())
    elif family == "scale":
        v[ok] *= k
    elif family == "constant":
        v[ok] = float(np.mean(v[ok])) if ok.any() else np.nan
    if circular:
        v[ok] = np.mod(v[ok], 360.0)
    return v


def _windows(df, unit: str | None, time: str | None):
    """Row positions per unit in time order."""
    import pandas as pd
    order = df.index.to_numpy()
    if time is not None:
        order = df.sort_values([c for c in (unit, time) if c], kind="stable").index.to_numpy()
    if unit is None or unit not in df.columns:
        return [np.asarray([df.index.get_loc(i) for i in order])]
    pos = pd.Series(np.arange(len(df)), index=df.index)
    groups = []
    keys = df.loc[order, unit].to_numpy()
    rows = pos.loc[order].to_numpy()
    for u in pd.unique(keys):
        groups.append(rows[keys == u])
    return groups


def _steps_per_day(df, time: str, groups) -> float:
    import pandas as pd
    t = pd.to_datetime(df[time].iloc[groups[0]], utc=True, errors="coerce")
    d = t.diff().dropna().median()
    return max(1.0, pd.Timedelta(days=1) / d) if pd.notna(d) and d > pd.Timedelta(0) else 1.0


# ------------------------------------------------------------------------------------------------ table products

def _table_family(df, cfg: dict, family: str, k, rng):
    """Apply a family to the primary variables of a table (points, series, catalogue)."""
    variables = list(cfg["primary"].get("variables", {}))
    unit = cfg.get("unit") if cfg.get("unit") in df.columns else None
    time = cfg.get("time") if cfg.get("time") in df.columns else None
    # per-unit windows only where a family works along time (barium: 3.3 M units, one row each)
    groups = _windows(df, unit, time) if family in ("climatology", "smooth", "time_shift") else None
    circ = set(cfg.get("circular", []))
    if family == "drop_units":
        if unit is None:     # one unit (NH-SWE): a share of the time steps set to missing
            idx = rng.choice(len(df), int(round(k * len(df))), replace=False)
            for c in variables:
                df.loc[df.index[idx], c] = np.nan
            return df
        units = df[unit].drop_duplicates().to_numpy()
        gone = set(rng.choice(units, max(1, int(round(k * len(units)))), replace=False))
        return df[~df[unit].isin(gone)].copy()
    for c in variables:
        v = df[c].to_numpy(float)
        if family in ("bias", "noise", "scale", "constant"):
            v = _pointwise(v, family, k, rng, c in circ)
        elif family == "climatology":
            if str(cfg.get("climatology", "")).startswith("day-of-year mean"):
                import pandas as pd
                doy = pd.to_datetime(df[time]).dt.dayofyear.to_numpy()
                keys = [doy] if unit is None else [df[unit].to_numpy(), doy]     # per unit where there are several
                m = pd.Series(v).groupby(keys).transform("mean").to_numpy()
                v = np.where(np.isfinite(v), m, v)
            else:
                for g in groups:
                    ok = np.isfinite(v[g])
                    if ok.any():
                        v[g[ok]] = np.mean(v[g][ok])
        elif family == "smooth":
            import pandas as pd
            per_day = _steps_per_day(df, time, groups) if time else 1.0
            days = 31 if "31" in str(cfg.get("smooth", "")) else 1
            w = max(3, int(round(per_day * days)))
            for g in groups:
                s = pd.Series(v[g]).rolling(w, center=True, min_periods=1).mean().to_numpy()
                v[g] = np.where(np.isfinite(v[g]), s, v[g])
        elif family == "time_shift":
            for g in groups:
                v[g] = np.roll(v[g], int(k))
        v = _clip(v, cfg)
        if c in circ:
            ok = np.isfinite(v); v[ok] = np.mod(v[ok], 360.0)
        df[c] = v.astype(df[c].dtype) if df[c].dtype.kind == "f" else v
    return df


# ------------------------------------------------------------------------------------------------ grid products

def _grid_arrays(obj, cfg):
    """(name, array with time first or a single time, nodata mask) for every primary variable."""
    if isinstance(obj, dict) and "data" in obj:          # GeoTIFF: bands are years
        a = obj["data"].astype(float)
        nod = obj["profile"].get("nodata")
        if nod is not None:
            a[a == nod] = np.nan
        return a
    raise TypeError


def _grid_family(a: np.ndarray, cfg: dict, family: str, k, rng, time_axis: int | None, space_axes: tuple) -> np.ndarray:
    a = a.astype(float).copy()
    ok = np.isfinite(a)
    if family in ("bias", "noise", "scale", "constant"):
        a = _pointwise(a.ravel(), family, k, rng).reshape(a.shape)
    elif family == "climatology" and time_axis is not None:
        with np.errstate(invalid="ignore"):
            m = np.nanmean(a, axis=time_axis, keepdims=True)
        a = np.where(ok, np.broadcast_to(m, a.shape), a)
    elif family == "smooth":
        from scipy.ndimage import uniform_filter
        size = int(str(cfg.get("smooth", "5")).split()[0])
        sz = [1] * a.ndim
        for ax in space_axes:
            sz[ax] = size
        filled = np.where(ok, a, 0.0)
        num = uniform_filter(filled, size=sz, mode="nearest")
        den = uniform_filter(ok.astype(float), size=sz, mode="nearest")
        with np.errstate(invalid="ignore", divide="ignore"):
            a = np.where(ok, num / den, a)
    elif family == "time_shift" and time_axis is not None:
        a = np.roll(a, int(k), axis=time_axis)
    elif family == "space_shift":
        a = np.roll(a, int(k), axis=space_axes)
    elif family == "drop_units":
        cells = np.ones([a.shape[ax] for ax in space_axes], bool)
        flat = np.flatnonzero(np.isfinite(np.nanmax(a, axis=time_axis) if time_axis is not None else a).ravel())
        gone = rng.choice(flat, int(round(k * flat.size)), replace=False)
        mask = np.zeros(cells.size, bool); mask[gone] = True
        mask = mask.reshape(cells.shape)
        a = np.where(np.broadcast_to(mask, a.shape) if time_axis is None else mask[None, ...], np.nan, a)
    return _clip(a, cfg)


# ------------------------------------------------------------------------------------------------ the product

class Product:
    """The base product's files in memory, with the operations of one dataset's configuration."""

    def __init__(self, case: str, files: dict[str, Path], cfg: dict, input_dir: Path | None):
        self.case, self.cfg, self.input_dir = case, cfg, input_dir
        self.paths = files
        self.obj = {n: _read(p) for n, p in files.items()}

    def copy(self) -> dict:
        return {n: _copy(o) for n, o in self.obj.items()}

    def primary_files(self) -> list[str]:
        p = self.cfg["primary"]
        return p.get("files") or [p["file"]]

    # one control: a dict of objects to write
    def apply(self, family: str, k, rng) -> dict:
        out = self.copy()
        cfg, form = self.cfg, self.cfg["form"]
        if self.case == "beach_topo":
            return self._beach(out, family, k, rng)
        for name in self.primary_files():
            o = out[name]
            if form == "grid" and name.endswith(".nc"):
                total = None
                if self.case == "sea_ice":
                    total = (self.obj[name]["conc_1yi"].values + self.obj[name]["conc_2yi"].values)
                for var in cfg["primary"]["variables"]:
                    da = o[var]
                    t_ax = da.dims.index(cfg["time"]) if cfg.get("time") in da.dims else None
                    s_ax = tuple(da.dims.index(d) for d in cfg["space"])
                    o[var] = (da.dims, _grid_family(da.values, cfg, family, k, rng, t_ax, s_ax).astype(da.dtype))
                    o[var].attrs, o[var].encoding = da.attrs, da.encoding
                if total is not None:
                    c2 = np.clip(o["conc_2yi"].values, 0.0, np.where(np.isfinite(total), total, np.nan))
                    c1 = o["conc_1yi"]
                    o["conc_2yi"] = (o["conc_2yi"].dims, c2.astype(o["conc_2yi"].dtype))
                    o["conc_2yi"].attrs, o["conc_2yi"].encoding = self.obj[name]["conc_2yi"].attrs, self.obj[name]["conc_2yi"].encoding
                    o["conc_1yi"] = (c1.dims, (total - c2).astype(c1.dtype))
                    o["conc_1yi"].attrs, o["conc_1yi"].encoding = c1.attrs, c1.encoding
            elif form == "grid" and name.endswith(".tif"):
                a = _grid_arrays(o, cfg)
                b = _grid_family(a, cfg, family, k, rng, 0, (1, 2))
                nod = o["profile"].get("nodata")
                o["data"] = np.where(np.isfinite(b), b, nod).astype(o["data"].dtype)
            elif form == "polygons":
                out[name] = self._polygons(o, family, k, rng)
            elif form == "profiles":
                out[name] = self._flags(o, family, k, rng)
            elif "record" in cfg["primary"]:
                out[name] = self._records(o, family, k, rng)
            elif form == "points" and name.endswith(".nc"):
                for var in cfg["primary"]["variables"]:
                    da = o[var]
                    if family == "drop_units":
                        v = da.values.astype(float).copy()
                        gone = rng.choice(v.shape[-1], max(1, int(round(k * v.shape[-1]))), replace=False)
                        v[..., gone] = np.nan
                    else:
                        v = _clip(_pointwise(da.values.ravel(), family, k, rng).reshape(da.shape), cfg)
                    o[var] = (da.dims, v.astype(da.dtype)); o[var].attrs, o[var].encoding = da.attrs, da.encoding
            else:
                out[name] = _table_family(o, cfg, family, k, rng)
        self._secondary(out, family)
        return out

    # beach_topo: only the reconstruction changes; the DeltaDTM cells are the task input, kept as the request requires
    def _void_cells(self) -> dict:
        import pandas as pd
        out = {}
        for name in self.primary_files():
            c = pd.read_parquet(self.input_dir / "features_cells" / f"features_{name[:-4]}.parquet",
                                columns=["row", "col", "is_deltadtm_gap"])
            c = c[c["is_deltadtm_gap"]]
            out[name] = (c["row"].to_numpy(), c["col"].to_numpy())
        return out

    def _beach_set(self, out: dict, values: dict) -> dict:
        for name, v in values.items():
            o = out[name]
            nod = o["profile"].get("nodata")
            r, c = self._void[name]
            o["data"][0, r, c] = np.where(np.isfinite(v), v, nod).astype(o["data"].dtype)
        return out

    def _beach(self, out: dict, family: str, k, rng) -> dict:
        if not hasattr(self, "_void"):
            self._void = self._void_cells()
        names = self.primary_files()
        vals = {}
        for name in names:
            a = _grid_arrays(out[name], self.cfg)
            if family == "smooth":
                a = _grid_family(a, self.cfg, "smooth", k, rng, 0, (1, 2))
            vals[name] = a[0][self._void[name]]
        if family in ("constant", "bias", "noise", "scale", "drop_units"):
            flat = np.concatenate([vals[n] for n in names])            # over every tile: sd and mean of the product
            if family == "drop_units":
                ok = np.flatnonzero(np.isfinite(flat))
                flat = flat.copy()
                flat[rng.choice(ok, int(round(k * ok.size)), replace=False)] = np.nan
            else:
                flat = _pointwise(flat, family, k, rng)
            cut = np.cumsum([vals[n].size for n in names])[:-1]
            vals = dict(zip(names, np.split(flat, cut)))
        return self._beach_set(out, vals)

    def _beach_input_copy(self, out: dict) -> dict:
        import pandas as pd
        from scipy.spatial import cKDTree
        self._void = getattr(self, "_void", None) or self._void_cells()
        cells = {n: pd.read_parquet(self.input_dir / "features_cells" / f"features_{n[:-4]}.parquet",
                                    columns=["row", "col", "DeltaDTM", "is_deltadtm_gap"]) for n in self.primary_files()}
        valid = {n: c[~c["is_deltadtm_gap"] & np.isfinite(c["DeltaDTM"])] for n, c in cells.items()}
        fallback = float(np.median(np.concatenate([v["DeltaDTM"].to_numpy() for v in valid.values()])))
        vals = {}
        for n, (r, c) in self._void.items():
            v = valid[n]
            if len(v):
                _, i = cKDTree(np.c_[v["row"], v["col"]]).query(np.c_[r, c])
                vals[n] = v["DeltaDTM"].to_numpy(np.float64)[i]
            else:
                vals[n] = np.full(r.size, fallback)
        return self._beach_set(out, vals)

    def _beach_held_out(self, out: dict) -> dict:
        import pandas as pd
        self._void = getattr(self, "_void", None) or self._void_cells()
        lab = pd.read_parquet(self.input_dir / "atl03_labels_public.parquet", columns=["tile_id", "elevation_egm2008"])
        med, everywhere = lab.groupby("tile_id")["elevation_egm2008"].median(), float(lab["elevation_egm2008"].median())
        vals = {n: np.full(r.size, float(med.get(n[:-4], everywhere))) for n, (r, _) in self._void.items()}
        return self._beach_set(out, vals)

    def _records(self, df, family, k, rng):
        rec = self.cfg["primary"]["record"]
        unit = self.cfg["unit"]
        if family == "drop_units":
            gone = rng.choice(len(df), max(1, int(round(k * len(df)))), replace=False)
            return df.drop(df.index[gone]).copy()
        if family == "constant":
            mode = df[rec].astype(str).agg("|".join, axis=1).mode().iloc[0]
            row = df[rec][df[rec].astype(str).agg("|".join, axis=1) == mode].iloc[0]
            for c in rec:
                df[c] = row[c]
            return df
        if family == "reassign":
            idx = rng.choice(len(df), int(round(k * len(df))), replace=False)
            src = rng.permutation(idx)
            df.loc[df.index[idx], rec] = df.loc[df.index[src], rec].to_numpy()
            return df
        raise ValueError(f"{family} does not apply to records ({unit})")

    def _flags(self, df, family, k, rng):
        flags = self.cfg["primary"]["flags"]
        qc = [f for f in flags if f != "iap_bad"]
        if family == "drop_units":
            gone = rng.choice(len(df), max(1, int(round(k * len(df)))), replace=False)
            return df.drop(df.index[gone]).copy()
        if family in ("constant", "constant_bad"):
            df[flags] = 1 if family == "constant_bad" else 0
            return df
        if family == "flip":
            for c in qc:
                hit = rng.random(len(df)) < k
                df.loc[hit, c] = 1 - df.loc[hit, c]
        df["iap_bad"] = (df[["qc_2", "qc_3", "qc_4", "qc_7", "qc_8", "qc_9"]].max(axis=1) > 0).astype(int)
        return df

    def _polygons(self, g, family, k, rng):
        """Lakes: the polygons scaled about their centroid; area_km2 recomputed from the geometry."""
        from shapely import affinity
        unit = self.cfg["unit"]
        if family == "drop_units":
            ids = g[unit].drop_duplicates().to_numpy()
            gone = set(rng.choice(ids, max(1, int(round(k * len(ids)))), replace=False))
            return g[~g[unit].isin(gone)].copy()
        if family == "scale":
            factor = {lake: k for lake in g[unit].unique()}
        elif family == "noise":
            lakes = g[unit].unique()
            factor = dict(zip(lakes, np.exp(rng.normal(0.0, k / 2.0, len(lakes)))))
        else:
            raise ValueError(f"{family} does not apply to polygons")
        s = g[unit].map(factor).to_numpy() ** 0.5
        g = g.copy()
        g["geometry"] = [affinity.scale(geom, f, f, origin="centroid") for geom, f in zip(g.geometry, s)]
        g["area_km2"] = g.geometry.area / 1_000_000.0
        return g

    def _secondary(self, out: dict, family: str) -> None:
        case = self.case
        if case == "geofon":
            old = self.obj["energy-magnitude.csv"].set_index("id")["Me"]
            new = out["energy-magnitude.csv"].set_index("id")["Me"]
            st = out["station-energy-magnitude.csv"]
            st = st[st["event_id"].isin(new.index)].copy()
            st["station_energy_magnitude"] += st["event_id"].map(new - old.reindex(new.index)).fillna(0.0).to_numpy()
            out["station-energy-magnitude.csv"] = st
        elif case == "oxygen_qc":
            f = out["qc_flags.csv"]
            s = f.groupby("profile_id", sort=False).agg(n_levels=("iap_bad", "size"), n_iap_bad=("iap_bad", "sum")).reset_index()
            s["iap_bad_fraction"] = s["n_iap_bad"] / s["n_levels"]
            out["qc_summary.csv"] = s
        elif case == "lakes":
            out["greenland_lake_area_change.csv"] = self._area_change(out["greenland_lake_annual_inventory.gpkg"])
        elif case == "barium":            # Ba* and the barite saturation follow the barium of the control
            old = self.obj["product.parquet"].set_index("sample_id").reindex(out["product.parquet"]["sample_id"])
            new = out["product.parquet"]
            ba_old, ba_new = old["barium_nmol_kg"].to_numpy(), new["barium_nmol_kg"].to_numpy()
            new["ba_star_nmol_kg"] = old["ba_star_nmol_kg"].to_numpy() + (ba_new - ba_old)
            with np.errstate(divide="ignore", invalid="ignore"):
                new["barite_saturation"] = np.where(ba_old > 0, old["barite_saturation"].to_numpy() * ba_new / ba_old,
                                                    old["barite_saturation"].to_numpy())
        elif case == "rea" and family == "drop_units":
            q = out["rea_qflag_2001_2020.tif"]
            dropped = out["rea_sos_2001_2020.tif"]["data"] == out["rea_sos_2001_2020.tif"]["profile"].get("nodata")
            q["data"] = np.where(dropped, 255, q["data"]).astype(q["data"].dtype)

    def _area_change(self, g):
        import pandas as pd
        base = self.obj["greenland_lake_area_change.csv"]
        rows = []
        for lake, d in g.groupby("lake_id"):
            d = d.dropna(subset=["area_km2"])
            n = d["year"].nunique()
            if n < 2:                       # the task: lakes observed in at least two annual inventories
                continue
            slope = float(np.polyfit(d["year"], d["area_km2"], 1)[0])
            # the base product's documented threshold: |rate| >= 0.05 km2/yr changes, below is stable
            cls = "larger" if slope >= 0.05 else ("smaller" if slope <= -0.05 else "stable")
            rows.append({"lake_id": lake, "n_years": n, "first_year": int(d["year"].min()),
                         "last_year": int(d["year"].max()), "slope_km2_per_year": slope, "change_class": cls})
        out = pd.DataFrame(rows, columns=list(base.columns))
        return out.astype({c: base[c].dtype for c in base.columns if c in out and base[c].dtype.kind in "if"}, errors="ignore")

    # baselines that are not a family of values
    def input_copy(self) -> dict:
        if self.case == "beach_topo":
            return self._beach_input_copy(self.copy())
        out = self.copy()
        case = self.case
        if case == "bec":
            import pandas as pd
            sup = pd.read_parquet(next(_find(self.input_dir, "prediction_support.parquet")))
            df = out["bec_southern_ocean_sss_corrected.parquet"]
            df["corrected_sss_psu"] = df["query_id"].map(sup.set_index("query_id")["author_sss"]).to_numpy()
        elif case == "geofon":
            df = out["energy-magnitude.csv"]
            df["Me"] = df["magnitude"].astype(float)
        elif case == "g3p":
            import xarray as xr
            tws = xr.open_dataset(next(_find(self.input_dir, "tws_g3p_*.nc")))
            var = [v for v in tws.data_vars if tws[v].ndim == 3][0]
            ds = out[self.cfg["primary"]["file"]]
            times = xr.decode_cf(ds[["time"]])["time"]
            t = tws[var].sel(time=times.values, method="nearest")
            enc, att = ds["gwsa"].encoding, ds["gwsa"].attrs
            ds["gwsa"] = (ds["gwsa"].dims, np.where(np.isfinite(ds["gwsa"].values), t.values, np.nan).astype(ds["gwsa"].dtype))
            ds["gwsa"].encoding, ds["gwsa"].attrs = enc, att
        elif case == "barium":
            df = out["product.parquet"]
            si = _woa_at_keys(self.input_dir, df["sample_id"], "woa18_all_i00_01.nc", "i_an").astype(np.float64)
            df["barium_nmol_kg"] = 0.54 * si + 39.3
        elif case == "fluxnet_et":
            import pandas as pd
            t = pd.read_csv(next(_find(self.input_dir, "daily_predictors_and_training.csv.gz")))
            t = t[(t["row_role"] == "training") & t["le_training_w_m2"].notna()]
            t["doy"] = pd.to_datetime(t["date"]).dt.dayofyear
            clim = t.groupby(["site_id", "doy"])["le_training_w_m2"].mean()
            df = out["daily_le_prolonged.csv.gz"]
            keys = pd.MultiIndex.from_arrays([df["site_id"], pd.to_datetime(df["date"]).dt.dayofyear])
            v = clim.reindex(keys).to_numpy()
            site_mean = df["site_id"].map(t.groupby("site_id")["le_training_w_m2"].mean()).to_numpy()
            df["le_w_m2"] = np.where(np.isfinite(v), v, site_mean)
        else:
            raise ValueError(f"{case}: no input copy")
        self._secondary(out, "input_copy")
        return out

    def held_out_method(self, rng) -> dict:
        """The simple method of the held-out set (control_configs.HELD_OUT_METHOD, by form)."""
        out = self.copy()
        if self.case == "beach_topo":
            return self._beach_held_out(out)
        form, cfg = self.cfg["form"], self.cfg
        name = self.primary_files()[0]
        o = out[name]
        if form == "grid":
            def coarse(a, ax):
                b = a.copy()
                for i in range(0, a.shape[ax[0]], 4):
                    for j in range(0, a.shape[ax[1]], 4):
                        sl = [slice(None)] * a.ndim; sl[ax[0]] = slice(i, i + 4); sl[ax[1]] = slice(j, j + 4)
                        blk = a[tuple(sl)]
                        with np.errstate(invalid="ignore"):
                            m = np.nanmean(blk, axis=ax, keepdims=True)
                        b[tuple(sl)] = np.where(np.isfinite(blk), np.broadcast_to(m, blk.shape), blk)
                return b
            for nm in self.primary_files():
                o = out[nm]
                if nm.endswith(".nc"):
                    for var in cfg["primary"]["variables"]:
                        da = o[var]; ax = tuple(da.dims.index(d) for d in cfg["space"])
                        o[var] = (da.dims, coarse(da.values.astype(float), ax).astype(da.dtype)); o[var].attrs, o[var].encoding = da.attrs, da.encoding
                else:
                    a = _grid_arrays(o, cfg); b = coarse(a, (1, 2))
                    o["data"] = np.where(np.isfinite(b), b, o["profile"].get("nodata")).astype(o["data"].dtype)
        elif form == "station_series" and cfg.get("unit") in getattr(o, "columns", []):
            unit, time = cfg["unit"], cfg["time"]
            units = list(dict.fromkeys(o[unit]))
            nxt = {u: units[(i + 1) % len(units)] for i, u in enumerate(units)}
            for var in cfg["primary"]["variables"]:
                lookup = o.set_index([unit, time])[var]
                keys = list(zip(o[unit].map(nxt), o[time]))
                o[var] = lookup.reindex(keys).to_numpy()
        elif form == "station_series":                     # one station (NH-SWE): fixed-density SWE from snow depth
            import pandas as pd
            hs = pd.read_csv(next(_find(self.input_dir, "kuhtai_daily_input.csv.gz")))
            col = [c for c in hs.columns if c.lower().startswith(("hs", "snow_depth"))][0]
            depth = o["date"].map(hs.set_index(hs.columns[0])[col])
            depth_m = depth / 100.0 if depth.max() > 20 else depth
            o["swe_mm"] = (depth_m * 300.0).to_numpy()
        elif self.case == "barium":                        # the mean of each depth level
            import pandas as pd
            keys = pd.read_parquet(next(_find(self.input_dir, "prediction_keys.parquet")), columns=["sample_id", "depth_m"])
            depth = o["sample_id"].map(keys.set_index("sample_id")["depth_m"])
            o["barium_nmol_kg"] = o["barium_nmol_kg"].groupby(depth.to_numpy()).transform("mean").to_numpy()
        elif form == "points" and name.endswith(".nc"):
            for var in cfg["primary"]["variables"]:
                lat, lon = o["latitude"].values, o["longitude"].values
                d = (lat[:, None] - lat[None, :]) ** 2 + (lon[:, None] - lon[None, :]) ** 2
                np.fill_diagonal(d, np.inf)
                o[var] = (o[var].dims, o[var].values[..., d.argmin(axis=1)])
        elif form == "points":
            if "record" in cfg["primary"]:
                rec = cfg["primary"]["record"]
                lat, lon = o["latitude"].to_numpy(), o["longitude"].to_numpy()
                from scipy.spatial import cKDTree
                _, nn = cKDTree(np.c_[lat, lon]).query(np.c_[lat, lon], k=2)
                o[rec] = o[rec].to_numpy()[nn[:, 1]]
            else:
                for var in cfg["primary"]["variables"]:
                    o[var] = np.roll(o[var].to_numpy(), 1)
        elif form == "catalogue":
            for var in cfg["primary"]["variables"]:
                o[var] = float(np.median(o[var]))
        elif form == "profiles":
            ids = list(dict.fromkeys(o["profile_id"]))
            first = o[o["profile_id"] == ids[0]].set_index("level_index")
            for c in cfg["primary"]["flags"]:
                o[c] = o["level_index"].map(first[c]).fillna(0).astype(int).to_numpy()
        elif form == "polygons":
            prev = o.copy(); prev["year"] = prev["year"] + 1
            out[name] = prev[prev["year"] <= o["year"].max()].copy()
        self._secondary(out, "held_out_method")
        return out


def _woa_at_keys(input_dir: Path, sample_ids, file: str, var: str) -> np.ndarray:
    """A WOA18 field at the product keys, by the exact coordinate join (longitude modulo 360, latitude, depth)."""
    import netCDF4
    import pandas as pd
    keys = pd.read_parquet(next(_find(input_dir, "prediction_keys.parquet"))).set_index("sample_id").loc[sample_ids]
    with netCDF4.Dataset(next(_find(input_dir, file))) as d:
        field = np.ma.filled(d[var][0], np.nan)
        lon = {round(float(x) % 360, 3): i for i, x in enumerate(d["lon"][:])}
        lat = {round(float(x), 3): i for i, x in enumerate(d["lat"][:])}
        dep = {round(float(x), 3): i for i, x in enumerate(d["depth"][:])}
    ix = lambda col, table, f=lambda x: x: np.array([table[round(f(float(v)), 3)] for v in keys[col].to_numpy()])
    return field[ix("depth_m", dep), ix("latitude_deg_n", lat), ix("longitude_deg_e", lon, lambda x: x % 360)]


# ------------------------------------------------------------------------------------------------ the control sets

def _find(root: Path, pattern: str):
    """Files under root matching pattern, following links (task inputs are often links into shared data)."""
    import fnmatch
    import os
    for d, _, files in os.walk(root, followlinks=True):
        for f in sorted(files):
            if fnmatch.fnmatch(f, pattern):
                yield Path(d) / f


def _sha_tree(d: Path) -> dict:
    out = {}
    for p in sorted(d.rglob("*")):
        if p.is_file():
            out[str(p.relative_to(d))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def plan(cfg: dict, held_out: bool) -> list[dict]:
    """The controls of a set: id, family, strength, expectation."""
    fams = cfg["families"]
    table = STRENGTHS if not held_out else HELD_OUT
    items = []
    if not held_out:
        items.append({"id": "rewrite", "family": "rewrite", "strength": None, "expect": "same"})
        if cfg["case"] not in NO_PRECISION:
            items.append({"id": "precision", "family": "precision", "strength": None, "expect": "same"})
        if cfg["form"] in ("grid", "polygons"):
            items.append({"id": "metadata", "family": "metadata", "strength": None, "expect": "same"})
        if cfg["case"] not in ROW_ORDER_FIXED and cfg["form"] in ("points",) and "file" in cfg["primary"] \
                and not cfg["primary"]["file"].endswith(".nc"):
            items.append({"id": "row_order", "family": "row_order", "strength": None, "expect": "same"})
        for f in fams:
            if f in BASELINES:
                items.append({"id": f, "family": f, "strength": None, "expect": "below"})
                if f == "constant" and cfg["form"] == "profiles":
                    items.append({"id": "constant_bad", "family": "constant_bad", "strength": None, "expect": "below"})
    for f in fams:
        if f in table:
            ks = table[f]
            if f == "time_shift" and cfg["case"] in MONTHLY:
                ks = MONTHLY_SHIFT_HELD_OUT if held_out else MONTHLY_SHIFT
            for i, k in enumerate(ks):
                level = (NAMES[i] if not held_out else ("weak_medium", "medium_strong")[i])
                expect = "below" if (not held_out and i == 2) else "ordered"
                items.append({"id": f"{f}_{level}", "family": f, "strength": k, "expect": expect})
    if held_out:
        items.append({"id": "simple_method", "family": "held_out_method", "strength": None, "expect": "below"})
    return items


def build(case: str, held_out: bool = False, out_root: Path | None = None) -> dict:
    cfg = json.loads((TESTS / "controls" / f"{case}.json").read_text())
    base = json.loads((TESTS / "base_products.json").read_text())[case]
    files = {n: (Path(f["path"]) if Path(f["path"]).is_absolute() else ROOT / f["path"]) for n, f in base["files"].items()}
    if "input_dir" in base:                  # a base product that is not a run's (beyond the study: the authors' product)
        input_dir = ROOT / base["input_dir"]
    else:
        from ...common import registry
        input_dir = registry.run_dir(base["base"]) / "work" / "input"
    prod = Product(case, files, {**cfg, "case": case}, input_dir)
    seed = 2 if held_out else 1
    set_name = "held_out" if held_out else "calibration"
    root = (out_root or CONTROL_FILES / case) / set_name
    if root.exists():
        shutil.rmtree(root)
    entries = []
    for item in plan({**cfg, "case": case}, held_out):
        rng = np.random.default_rng(_seed(seed, item["id"]))
        fam = item["family"]
        if fam in ("rewrite", "precision", "metadata", "row_order"):
            objs = prod.copy()
            if fam == "precision":
                objs = _precision(objs, cfg)
            if fam == "row_order":
                n = cfg["primary"]["file"]
                objs[n] = objs[n].sample(frac=1.0, random_state=int(rng.integers(1 << 30))).reset_index(drop=True)
        elif fam == "input_copy":
            objs = prod.input_copy()
        elif fam == "held_out_method":
            objs = prod.held_out_method(rng)
        else:
            objs = prod.apply(fam, item["strength"], rng)
        d = root / item["id"]
        d.mkdir(parents=True)
        for n, o in objs.items():
            _write(o, d / n, extra_meta=(fam == "metadata"))
        entries.append({**item, "files": _sha_tree(d)})
    manifest = {"case": case, "set": set_name, "seed": seed, "base": base["base"], "controls": entries}
    mdir = TESTS / "controls" / case if out_root is None else root.parent
    mdir.mkdir(parents=True, exist_ok=True)
    (mdir / f"{set_name}.json").write_text(json.dumps(manifest, indent=1) + "\n")
    return manifest


def _seed(seed: int, name: str) -> list[int]:
    return [seed, int(hashlib.sha256(name.encode()).hexdigest()[:8], 16)]


def _precision(objs: dict, cfg: dict) -> dict:
    """The primary variables stored at single precision (values change by about 1e-7 relative), below the precision at
    which the product writes them; metadata columns that the task requires as supplied (coordinates, identifiers, event
    parameters) are left alone."""
    prim = cfg["primary"]
    names = set(prim.get("variables", {})) | set(prim.get("flags", [])) | set(prim.get("record", []))
    for n in prim.get("files") or [prim["file"]]:
        o = objs[n]
        if isinstance(o, dict) and "data" in o and o["data"].dtype.kind == "f":
            o["data"] = o["data"].astype(np.float32).astype(o["data"].dtype)
        elif hasattr(o, "data_vars"):
            for v in names & set(o.data_vars):
                if o[v].dtype.kind == "f":
                    enc, att = o[v].encoding, o[v].attrs
                    o[v] = o[v].astype(np.float32).astype(o[v].dtype)
                    o[v].encoding, o[v].attrs = enc, att
        elif hasattr(o, "columns"):
            fixed = o.attrs.get("decimals") or {}
            for c in names & set(o.columns):
                # a column written with a fixed number of decimals stores less than single precision would change:
                # the control leaves it as written (geofon's identities hold at the written decimals)
                if o[c].dtype.kind == "f" and c not in fixed:
                    o[c] = o[c].astype(np.float32).astype(float)
    return objs


INVERSION_PY = str(ENVS / "inversionagent" / "bin" / "python")


def main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="+")
    ap.add_argument("--held-out", action="store_true")
    a = ap.parse_args(argv)
    for case in a.cases:
        m = build(case, a.held_out)
        print(case, m["set"], len(m["controls"]), "controls", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
