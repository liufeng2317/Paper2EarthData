"""Data operations of the product interface, run in the code environment (netCDF4, pandas).

    python data_ops.py <request.json>   ->  JSON result on stdout

Requests:

    {"op": "cut", "src": ..., "dst": ..., "subset": {name: [lo, hi] | [values]}}
        NetCDF: keep coordinate values within [lo, hi] along each named dimension (time
        bounds as "YYYY", "YYYY-MM" or "YYYY-MM-DD"); returns the index range kept per
        dimension; a variable along one dimension (e.g. a site class along ``site``) selects
        the positions where it takes the listed values. Tables: [lo, hi] of two numbers or two dates is an inclusive range (a date
        bound covers its whole year, month or day), any other list keeps the listed values;
        {"min": lo, "max": hi} and {"values": [...]} are explicit.
    {"op": "query", "src": ..., "variable": ..., "subset": {...}, "out": ..., "preview": n}
        Statistics, shape, coordinate ranges and a small preview of one variable (or table
        column, or GeoTIFF band), with the subset written in full to ``out``.
    {"op": "summary", "src": ...}
        Per numeric variable/column: shape, finite count, min, max, mean.
    {"op": "compare", "got": ..., "want": ..., "runner": <workflow/run.py>, "rtol", "atol", "subset"}
        Compare with the product's own runner (subset applied to ``want``).

Python 3.9 compatible (the code environment may be older than the server's).
"""
from __future__ import annotations

import json
import tempfile
import re
import sys
from pathlib import Path

TABLE = (".csv", ".gz", ".parquet")
RASTER = (".tif", ".tiff")


def _is_raster(p: Path) -> bool:
    return p.suffix.lower() in RASTER


def _raster_query(src: Path, variable: str, subset: dict, out: Path, preview: int) -> dict:
    """A GeoTIFF: ``variable`` is a band description (e.g. a year) or ``all``; ``subset`` may
    bound ``longitude``/``x`` and ``latitude``/``y`` in the raster's CRS, or ``row``/``col`` by
    index (inclusive). The subset is written to ``out`` as a GeoTIFF."""
    import numpy as np
    import rasterio
    import rasterio.errors
    from rasterio.windows import Window, from_bounds
    with rasterio.open(src) as d:
        names = [x or str(i + 1) for i, x in enumerate(d.descriptions)]
        if variable == "all":
            bands = list(range(1, d.count + 1))
        elif variable in names:
            bands = [names.index(variable) + 1]
        else:
            raise ValueError("unknown band %r; bands: %s (or 'all')" % (variable, names))
        win = Window(0, 0, d.width, d.height)
        xs = subset.get("longitude") or subset.get("x")
        ys = subset.get("latitude") or subset.get("y")
        if xs or ys:
            b = d.bounds
            xs, ys = xs or [b.left, b.right], ys or [b.bottom, b.top]
            win = from_bounds(min(xs), min(ys), max(xs), max(ys), d.transform).round_offsets().round_lengths()
        if "row" in subset or "col" in subset:
            r0, r1 = subset.get("row", [0, d.height - 1])
            c0, c1 = subset.get("col", [0, d.width - 1])
            win = Window(int(c0), int(r0), int(c1) - int(c0) + 1, int(r1) - int(r0) + 1)
        try:
            win = win.intersection(Window(0, 0, d.width, d.height))
        except rasterio.errors.WindowError:
            b = d.bounds
            raise ValueError("subset outside the raster: x %s to %s, y %s to %s (%s), %d rows x %d cols"
                             % (b.left, b.right, b.bottom, b.top, d.crs, d.height, d.width))
        a = d.read(bands, window=win).astype(float)
        if d.nodata is not None:
            a[a == d.nodata] = np.nan
        prof = dict(d.profile, width=int(win.width), height=int(win.height), count=len(bands),
                    transform=d.window_transform(win))
        out.parent.mkdir(parents=True, exist_ok=True)
        with rasterio.open(out, "w", **prof) as o:
            o.write(d.read(bands, window=win))
            for i, b in enumerate(bands, 1):
                o.set_band_description(i, names[b - 1])
        wb = rasterio.windows.bounds(win, d.transform)
        return {"variable": variable, "bands": [names[b - 1] for b in bands], "crs": str(d.crs),
                "window": {"row": [int(win.row_off), int(win.row_off + win.height - 1)],
                           "col": [int(win.col_off), int(win.col_off + win.width - 1)]},
                "bounds": {"left": wb[0], "bottom": wb[1], "right": wb[2], "top": wb[3]},
                "nodata": d.nodata, "stats": _stats(a), "file": str(out),
                "preview": [None if not np.isfinite(x) else round(float(x), 6) for x in a.ravel()[:preview]]}


def _raster_summary(src: Path) -> dict:
    import numpy as np
    import rasterio
    with rasterio.open(src) as d:
        out = {}
        for i in range(1, d.count + 1):
            a = d.read(i).astype(float)
            if d.nodata is not None:
                a[a == d.nodata] = np.nan
            out[d.descriptions[i - 1] or str(i)] = _stats(a)
        return out


NETCDF = (".nc", ".nc4", ".cdf", ".h5", ".hdf5")


def _is_table(p: Path) -> bool:
    return p.name.endswith((".csv", ".csv.gz", ".parquet", ".gpkg"))


def _read_table(p: Path):
    import pandas as pd
    if p.suffix == ".gpkg":  # first layer; geometry kept as a GeoSeries
        import geopandas as gpd
        return gpd.read_file(p)
    return pd.read_parquet(p) if p.suffix == ".parquet" else pd.read_csv(p)


def _not_data(src: Path) -> str:
    return "%s is not a table, raster or NetCDF file (format %s); read it with the read tool" % (
        src.name, src.suffix.lstrip(".") or "unknown")


def _write_table(d, p: Path) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.suffix == ".parquet":
        d.to_parquet(p, index=False)
    elif p.suffix == ".gpkg":
        d.to_file(p, driver="GPKG")
    else:
        d.to_csv(p, index=False, compression={"method": "gzip", "mtime": 0} if p.name.endswith(".gz") else None)


def _time_values(var):
    import netCDF4
    import numpy as np
    dates = netCDF4.num2date(var[:], units=var.units, calendar=getattr(var, "calendar", "standard"),
                             only_use_cftime_datetimes=False)
    return np.array(["%04d-%02d-%02d" % (d.year, d.month, d.day) for d in np.atleast_1d(dates)])


def _bound(value, is_time: bool, upper: bool):
    if not is_time:
        return float(value)
    s = str(value)
    if len(s) == 4:
        return s + ("-12-31" if upper else "-01-01")
    if len(s) == 7:
        return s + ("-31" if upper else "-01")
    return s


def _ranges(ds, subset: dict) -> tuple[dict, dict]:
    """Per subset dimension, the indices kept: an index range [start, stop) for a value range
    ([lo, hi] or {"min": lo, "max": hi}), or the sorted indices of listed coordinate values (a
    list of other than two values, or {"values": [...]}, e.g. sites that are not contiguous)."""
    import numpy as np
    ranges, picked = {}, {}
    by_variable = {}
    for name, spec in subset.items():
        if name not in ds.dimensions and name in ds.variables and len(ds.variables[name].dimensions) == 1:
            by_variable[name] = spec  # a variable along one dimension (e.g. igbp along site): selects by its values
            continue
        if name not in ds.dimensions:
            along = sorted(n for n, v in ds.variables.items() if len(v.dimensions) == 1 and n not in ds.dimensions)
            raise ValueError("unknown dimension %r; dimensions: %s; variables along one dimension: %s"
                             % (name, list(ds.dimensions), along))
        var = ds.variables.get(name)
        if var is None:
            raise ValueError("dimension %r has no coordinate variable to select by value" % name)
        is_time = "since" in str(getattr(var, "units", ""))
        values = _time_values(var) if is_time else np.asarray(var[:], dtype=float)
        listed = spec.get("values") if isinstance(spec, dict) else (list(spec) if len(spec) != 2 else None)
        if listed is not None:
            want = [str(v)[:10] for v in listed] if is_time else [float(v) for v in listed]
            idx = np.where(np.isin(values, want))[0]
            missing = sorted(set(map(str, want)) - set(map(str, values[idx].tolist())))
            if idx.size == 0 or missing:
                raise ValueError("%s values not found: %s" % (name, missing[:10] or listed[:10]))
            picked[name] = [int(i) for i in idx]
            continue
        lo_v, hi_v = (spec.get("min"), spec.get("max")) if isinstance(spec, dict) else (spec[0], spec[1])
        lo = _bound(lo_v, is_time, False) if lo_v is not None else values.min()
        hi = _bound(hi_v, is_time, True) if hi_v is not None else values.max()
        if not is_time and lo > hi:
            lo, hi = hi, lo
        idx = np.where((values >= lo) & (values <= hi))[0]
        if idx.size == 0:
            raise ValueError("no %s values within %s" % (name, spec))
        if not np.array_equal(idx, np.arange(idx[0], idx[-1] + 1)):
            raise ValueError("selection along %r is not contiguous" % name)
        ranges[name] = [int(idx[0]), int(idx[-1]) + 1]
    for name, spec in by_variable.items():
        var = ds.variables[name]
        dim = var.dimensions[0]
        raw = var[:]
        values = np.asarray([str(x) for x in raw]) if var.dtype == str or getattr(var.dtype, "kind", "") in "SUO" \
            else np.asarray(np.ma.filled(raw.astype(float), np.nan))
        listed = spec.get("values") if isinstance(spec, dict) else (list(spec) if len(spec) != 2 or values.dtype.kind in "SUO" else None)
        if listed is not None:
            want = [str(v) for v in listed] if values.dtype.kind in "SUO" else [float(v) for v in listed]
            idx = np.where(np.isin(values, want))[0]
        else:
            lo, hi = (spec.get("min"), spec.get("max")) if isinstance(spec, dict) else (spec[0], spec[1])
            lo = values[np.isfinite(values)].min() if lo is None else float(lo)
            hi = values[np.isfinite(values)].max() if hi is None else float(hi)
            idx = np.where((values >= min(lo, hi)) & (values <= max(lo, hi)))[0]
        if idx.size == 0:
            raise ValueError("no %s values match %s" % (name, spec))
        keep = set(int(i) for i in idx)
        if dim in ranges:                                   # combined with a range on the same dimension
            keep &= set(range(*ranges.pop(dim)))
        if dim in picked:
            keep &= set(picked[dim])
        if not keep:
            raise ValueError("the selections along %r leave nothing" % dim)
        picked[dim] = sorted(keep)
    return ranges, picked


DATE_LIKE = re.compile(r"^\d{4}(-\d{2}){0,2}([T ][0-9:.]+(Z|[+-]\d{2}:?\d{2})?)?$")


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _table_mask(col, spec):
    """Rows to keep. ``[lo, hi]`` of two numbers (numeric column) or two dates is an inclusive
    range, as for NetCDF coordinates; a date bound covers its whole year, month or day; any
    other list keeps the listed values. ``{"min": lo, "max": hi}`` (either optional) and
    ``{"values": [...]}`` say which is meant."""
    if isinstance(spec, dict):
        if "values" in spec:
            return col.astype(str).isin([str(v) for v in spec["values"]])
        return _table_range(col, spec.get("min"), spec.get("max"))
    spec = list(spec)
    if len(spec) == 2 and ((all(_number(v) for v in spec) and col.dtype.kind in "fiu")
                           or all(isinstance(v, str) and DATE_LIKE.match(v) for v in spec)):
        return _table_range(col, *spec)
    return col.astype(str).isin([str(v) for v in spec])


def _table_range(col, lo, hi):
    import pandas as pd
    keep = pd.Series(True, index=col.index)
    if col.dtype.kind in "fiu":
        if lo is not None:
            keep &= col >= float(lo)
        if hi is not None:
            keep &= col <= float(hi)
        return keep
    t = pd.to_datetime(col, utc=True, errors="coerce")
    if t.isna().all():
        raise ValueError("column %r holds neither numbers nor dates: give {'values': [...]}" % col.name)
    if lo is not None:
        keep &= t >= _timestamp(lo, upper=False)
    if hi is not None:
        keep &= t <= _timestamp(hi, upper=True)
    return keep


def _timestamp(v, upper: bool):
    import pandas as pd
    s = str(v)
    ts = pd.Timestamp(s + ("-01-01" if len(s) == 4 else "-01" if len(s) == 7 else ""))
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    if upper and len(s) in (4, 7, 10):  # a year, month or day as upper bound includes all of it
        step = {4: pd.DateOffset(years=1), 7: pd.DateOffset(months=1), 10: pd.DateOffset(days=1)}[len(s)]
        ts = ts + step - pd.Timedelta(1, "ns")
    return ts


def cut(src: Path, dst: Path, subset: dict) -> dict:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if _is_table(src):
        d = _read_table(src)
        for col, spec in subset.items():
            if col not in d.columns:
                raise ValueError("unknown column %r; columns: %s" % (col, list(d.columns)))
            d = d[_table_mask(d[col], spec)]
        _write_table(d, dst)
        return {"rows": int(len(d))}
    if src.suffix.lower() not in NETCDF:
        raise ValueError(_not_data(src))
    import netCDF4
    import numpy as np
    with netCDF4.Dataset(src) as s:
        ranges, picked = _ranges(s, subset)
        sel = {k: slice(*r) for k, r in ranges.items()}
        size = {**{k: r[1] - r[0] for k, r in ranges.items()}, **{k: len(v) for k, v in picked.items()}}
        with netCDF4.Dataset(dst, "w", format="NETCDF4") as d:
            d.setncatts({k: s.getncattr(k) for k in s.ncattrs()})
            for name, dim in s.dimensions.items():
                d.createDimension(name, size.get(name, len(dim)))
            for v in s.variables.values():
                kw = {"fill_value": v.getncattr("_FillValue")} if "_FillValue" in v.ncattrs() else {}
                o = d.createVariable(v.name, v.dtype, v.dimensions, zlib=True, **kw)
                o.setncatts({k: v.getncattr(k) for k in v.ncattrs() if k != "_FillValue"})
                if v.dimensions:
                    # listed indices are taken in memory: netCDF4 refuses strided reads of strings
                    a = v[tuple(sel.get(x, slice(None)) for x in v.dimensions)]
                    for axis, x in enumerate(v.dimensions):
                        if x in picked:
                            a = np.take(a, picked[x], axis=axis)
                    o[:] = a
                else:
                    o.assignValue(v.getValue())
    return {"index_ranges": ranges, "index_values": picked}


def _stats(a) -> dict:
    import numpy as np
    a = np.asarray(a, dtype=float)
    f = np.isfinite(a)
    out = {"shape": list(a.shape), "count": int(a.size), "finite": int(f.sum())}
    if f.any():
        out.update(min=float(a[f].min()), max=float(a[f].max()), mean=float(a[f].mean()), std=float(a[f].std()))
    return out


def query(src: Path, variable: str, subset: dict, out: Path, preview: int) -> dict:
    import numpy as np
    out.parent.mkdir(parents=True, exist_ok=True)
    if _is_raster(src):
        return _raster_query(src, variable, subset or {}, out, preview)
    if _is_table(src):
        cut(src, out, subset or {})
        d = _read_table(out)
        if variable not in d.columns:
            raise ValueError("unknown column %r; columns: %s" % (variable, list(d.columns)))
        res = {"variable": variable, "rows": int(len(d)), "columns": list(d.columns), "file": str(out)}
        if d[variable].dtype.kind in "fiu":
            res["stats"] = _stats(d[variable].to_numpy())
        head = d.head(preview)
        if "geometry" in head.columns:  # GeoPackage: a plain table with the geometry previewed as WKT
            import pandas as pd
            wkt = head.geometry.to_wkt().str.slice(0, 200)
            head = pd.DataFrame(head.drop(columns="geometry")).assign(geometry=wkt)
        res["preview"] = json.loads(head.to_json(orient="records"))
        return res
    if src.suffix.lower() not in NETCDF:
        raise ValueError(_not_data(src))
    import netCDF4
    info = cut(src, out, subset or {}) if subset else None
    if not subset:
        out.write_bytes(src.read_bytes())
    with netCDF4.Dataset(out) as d:
        if variable not in d.variables:
            raise ValueError("unknown variable %r; variables: %s" % (variable, list(d.variables)))
        v = d.variables[variable]
        a = np.ma.filled(v[:].astype(float), np.nan)
        coords = {}
        for dim in v.dimensions:
            if dim in d.variables:
                c = d.variables[dim]
                vals = _time_values(c) if "since" in str(getattr(c, "units", "")) else np.asarray(c[:])
                coords[dim] = {"size": int(len(vals)), "first": str(vals[0]), "last": str(vals[-1])}
        flat = a.ravel()
        return {"variable": variable, "dims": list(v.dimensions), "units": str(getattr(v, "units", "")),
                "coords": coords, "stats": _stats(a), "file": str(out),
                "index_ranges": (info or {}).get("index_ranges"), "index_values": (info or {}).get("index_values"),
                "preview": [None if not np.isfinite(x) else round(float(x), 6) for x in flat[:preview]]}


def summary(src: Path) -> dict:
    import numpy as np
    if _is_raster(src):
        return _raster_summary(src)
    if _is_table(src):
        d = _read_table(src)
        return {c: _stats(d[c].to_numpy()) for c in d.columns if d[c].dtype.kind in "fiu"}
    if src.suffix.lower() not in NETCDF:  # e.g. a JSON method record: listed, not summarised
        return {"format": src.suffix.lstrip(".") or "unknown", "bytes": src.stat().st_size, "summarised": False}
    import netCDF4
    with netCDF4.Dataset(src) as d:
        return {n: _stats(np.ma.filled(v[:].astype(float), np.nan)) for n, v in d.variables.items()
                if getattr(v.dtype, "kind", "O") in "fiu" and n not in d.dimensions}


TEXT_SUFFIXES = (".csv", ".tsv", ".txt", ".dat", ".json", ".md", ".pos", ".yaml", ".yml", ".xml", ".toa5", ".nead")


def _text_head(raw: bytes, lines: int) -> list[str]:
    return raw.decode("utf-8", errors="replace").splitlines()[:lines]


def _table_schema(d, rows: int) -> dict:
    head = d.head(rows)
    if "geometry" in head.columns:
        import pandas as pd
        geom = head["geometry"]
        shown = (geom.to_wkt().str.slice(0, 120) if hasattr(geom, "to_wkt")
                 else geom.map(lambda g: f"<{len(g)} bytes of WKB>" if isinstance(g, (bytes, bytearray)) else str(g)[:120]))
        head = pd.DataFrame(head.drop(columns="geometry")).assign(geometry=shown)
    return {"rows": int(len(d)), "columns": {c: str(d[c].dtype) for c in d.columns},
            "head": json.loads(head.to_json(orient="records", default_handler=str))}


def schema(src: Path, rows: int = 5, lines: int = 20) -> dict:
    """The structure of one input file, to show what a workflow expects: a table's columns, types and first
    rows; a NetCDF file's dimensions, variables and attributes; a ZIP archive's members (with the structure of
    the first ones); otherwise the first lines of text."""
    import io
    import zipfile
    name = src.name.lower()
    out: dict = {"file": src.name, "bytes": src.stat().st_size}
    if zipfile.is_zipfile(src):
        with zipfile.ZipFile(src) as z:
            infos = [i for i in z.infolist() if not i.is_dir()]
            out["members"] = [{"name": i.filename, "bytes": i.file_size} for i in infos]
            detail = {}
            for i in infos[:6]:
                raw = z.read(i.filename)
                tmp = Path(tempfile.mkdtemp(prefix="schema_")) / Path(i.filename).name
                tmp.write_bytes(raw)
                try:
                    detail[i.filename] = schema(tmp, rows, lines)
                except Exception as exc:  # noqa: BLE001
                    detail[i.filename] = {"error": "%s: %s" % (type(exc).__name__, exc)}
            out["first_members"] = detail
        return out
    if name.endswith((".parquet",)):
        try:  # GeoParquet: geometry decoded
            import geopandas as gpd
            table = gpd.read_parquet(src)
        except Exception:  # noqa: BLE001  plain Parquet, or no geopandas
            import pandas as pd
            table = pd.read_parquet(src)
        out.update(_table_schema(table, rows))
        return out
    if _is_table(src):
        out.update(_table_schema(_read_table(src), rows))
        return out
    if name.endswith((".nc", ".nc4", ".cdf")):
        import netCDF4
        with netCDF4.Dataset(src) as d:
            out["dimensions"] = {k: len(v) for k, v in d.dimensions.items()}
            out["variables"] = {k: {"dimensions": list(v.dimensions), "dtype": str(v.dtype),
                                    "attributes": {a: str(v.getncattr(a))[:120] for a in v.ncattrs()}}
                                for k, v in d.variables.items()}
            out["attributes"] = {a: str(d.getncattr(a))[:200] for a in d.ncattrs()}
        return out
    raw = src.read_bytes()
    if name.endswith(TEXT_SUFFIXES) or b"\x00" not in raw[:4096]:
        out["first_lines"] = _text_head(raw, lines)
        return out
    out["binary"] = True
    return out


def compare(got: Path, want: Path, runner: Path, rtol: float, atol: float, subset) -> dict:
    """Compare with the product's own runner (the same comparison the release gate used)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_edp_runner", runner)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    status, info = mod.compare_files(got, want, rtol, atol, subset=subset)
    return dict(info, status=status)


def main() -> None:
    req = json.loads(Path(sys.argv[1]).read_text())
    try:
        if req["op"] == "cut":
            res = cut(Path(req["src"]), Path(req["dst"]), req["subset"])
        elif req["op"] == "query":
            res = query(Path(req["src"]), req["variable"], req.get("subset") or {}, Path(req["out"]),
                        int(req.get("preview", 20)))
        elif req["op"] == "compare":
            res = compare(Path(req["got"]), Path(req["want"]), Path(req["runner"]), float(req["rtol"]),
                          float(req["atol"]), req.get("subset"))
        elif req["op"] == "summary":
            res = summary(Path(req["src"]))
        elif req["op"] == "schema":
            res = schema(Path(req["src"]), int(req.get("rows", 5)), int(req.get("lines", 20)))
        else:
            raise ValueError("unknown op %r" % req["op"])
        print(json.dumps({"ok": True, "result": res}))
    except Exception as exc:  # reported to the caller, never a traceback dump
        print(json.dumps({"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}))


if __name__ == "__main__":
    main()
