"""Cut the sample input of an executable data product (run in the code environment).

    python sample_subset.py <spec.json>

spec: {"inputs": [{"src": ..., "dst": ..., "kind": "netcdf"|"table", "dims": {name: [0, n]}
                   | "rows": {"column": c, "values": [...]} }]}

NetCDF: every variable is sliced along the named dimensions; attributes and fill values
are kept. Tables (CSV, CSV.GZ, Parquet): rows whose key column takes one of the values.
``{"refresh": {"sample_dir": ..., "cut": [[src, dst], ...]}}`` updates checksums, sizes and
row counts of the cut files in JSON manifests copied into the sample.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def netcdf(src: Path, dst: Path, dims: dict) -> None:
    import netCDF4
    dst.parent.mkdir(parents=True, exist_ok=True)
    with netCDF4.Dataset(src) as s, netCDF4.Dataset(dst, "w", format="NETCDF4") as d:
        d.setncatts({k: s.getncattr(k) for k in s.ncattrs()})
        for name, dim in s.dimensions.items():
            size = (dims[name][1] - dims[name][0]) if name in dims else len(dim)
            d.createDimension(name, None if dim.isunlimited() and name not in dims else size)
        for v in s.variables.values():
            kw = {"fill_value": v.getncattr("_FillValue")} if "_FillValue" in v.ncattrs() else {}
            o = d.createVariable(v.name, v.dtype, v.dimensions, zlib=True, **kw)
            o.setncatts({k: v.getncattr(k) for k in v.ncattrs() if k != "_FillValue"})
            o[:] = v[tuple(slice(*dims[x]) if x in dims else slice(None) for x in v.dimensions)]


def table(src: Path, dst: Path, rows: dict) -> None:
    import pandas as pd
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.suffix == ".parquet":
        d = pd.read_parquet(src)
        d[d[rows["column"]].astype(str).isin([str(v) for v in rows["values"]])].to_parquet(dst, index=False)
        return
    d = pd.read_csv(src, dtype=str, keep_default_na=False)
    d = d[d[rows["column"]].isin([str(v) for v in rows["values"]])]
    d.to_csv(dst, index=False, compression={"method": "gzip", "mtime": 0} if src.name.endswith(".gz") else None)


def first_values(src: Path, column: str, k: int) -> list:
    import pandas as pd
    d = pd.read_parquet(src, columns=[column]) if src.suffix == ".parquet" else pd.read_csv(src, usecols=[column], dtype=str)
    return list(dict.fromkeys(d[column].astype(str)))[:k]


def dims_of(src: Path) -> dict:
    import netCDF4
    with netCDF4.Dataset(src) as s:
        return {k: len(v) for k, v in s.dimensions.items()}


SIZE_KEYS = {"size", "bytes", "size_bytes", "file_size", "file_size_bytes", "n_bytes", "nbytes"}
ROW_KEYS = {"rows", "row_count", "n_rows", "num_rows", "records", "n_records"}


def _sha(p: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _rows(p: Path):
    import pandas as pd
    if p.suffix == ".parquet":
        return len(pd.read_parquet(p))
    if p.name.endswith((".csv", ".csv.gz")):
        return len(pd.read_csv(p))
    return None


def refresh_manifests(sample_dir: Path, cut: list[tuple[Path, Path]]) -> list[str]:
    """Keep the sample bundle self-consistent: in JSON manifests copied into the sample,
    replace the checksums of cut files and the size / row-count fields next to them."""
    pins = {_sha(src): dst for src, dst in cut}
    new = {old: (_sha(dst), dst.stat().st_size, _rows(dst)) for old, dst in pins.items()}
    touched = []
    for p in sample_dir.rglob("*.json"):
        text = p.read_text(encoding="utf-8", errors="replace")
        if not any(o in text for o in new):
            continue
        for o, (h, _, _) in new.items():
            text = text.replace(o, h)
        doc = json.loads(text)
        info = {h: (size, rows) for h, size, rows in new.values()}

        def walk(x):
            if isinstance(x, dict):
                hit = next((v for v in x.values() if isinstance(v, str) and v in info), None)
                for k in list(x):
                    if hit and k in SIZE_KEYS and isinstance(x[k], int):
                        x[k] = info[hit][0]
                    if hit and k in ROW_KEYS and isinstance(x[k], int) and info[hit][1] is not None:
                        x[k] = info[hit][1]
                    walk(x[k])
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        walk(doc)
        p.write_text(json.dumps(doc, indent=2), encoding="utf-8")
        touched.append(p.name)
    return touched


def main() -> None:
    spec = json.loads(Path(sys.argv[1]).read_text())
    if spec.get("refresh"):
        cut = [(Path(a), Path(b)) for a, b in spec["refresh"]["cut"]]
        print(json.dumps({"refreshed": refresh_manifests(Path(spec["refresh"]["sample_dir"]), cut)}))
        return
    if spec.get("probe"):  # report dimension sizes / first key values, cut nothing
        out = {}
        for item in spec["probe"]:
            src = Path(item["src"])
            try:  # one input that cannot be probed (e.g. no such column) must not hide the others
                out[item["src"]] = dims_of(src) if item["kind"] == "netcdf" else first_values(src, item["column"], item["k"])
            except Exception:
                out[item["src"]] = None
        print(json.dumps(out))
        return
    for item in spec["inputs"]:
        if item["kind"] == "netcdf":
            netcdf(Path(item["src"]), Path(item["dst"]), item["dims"])
        else:
            table(Path(item["src"]), Path(item["dst"]), item["rows"])
    print(json.dumps({"written": [i["dst"] for i in spec["inputs"]]}))


if __name__ == "__main__":
    main()
