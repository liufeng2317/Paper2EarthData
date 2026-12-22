"""The description of an evaluator (``evaluator.json`` beside ``evaluate.py``) and reading and writing the product's
data file, for the tests of an evaluator and the regeneration test.

    {"data_file": "nh_swe_kuhtai.csv.gz",      the product data file the evaluator scores (in product/data/)
     "keys": ["date"],                          columns that identify a record (time, station, cell, ...)
     "values": ["swe_mm"],                      the columns whose values are judged
     "rewrites": ["column_order", "float_format", "row_order"],   rewrites that keep the data (test C4);
                                                list column_order and row_order only where the task leaves
                                                the order of the columns or rows open
     "independent_pairs": {"path": "stages.S3.metrics.pairs", "minimum": 30}}   optional (test C5)

Tables are read and written with pandas (CSV, gzip-compressed CSV, Parquet).
"""
from __future__ import annotations

import json
from pathlib import Path


def load(evaluator: Path) -> dict:
    f = Path(evaluator) / "evaluator.json"
    if not f.is_file():
        raise SystemExit(f"{f} missing: the evaluator must describe its product data file (see paper2earthdata/evaluation/spec.py)")
    s = json.loads(f.read_text())
    for k in ("data_file", "keys", "values"):
        if k not in s:
            raise SystemExit(f"{f}: '{k}' missing")
    s.setdefault("rewrites", ["float_format"])
    return s


def read(path: Path):
    import pandas as pd
    p = str(path)
    if p.endswith((".parquet", ".pq")):
        return pd.read_parquet(path)
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def write(df, path: Path, float_format: str | None = None) -> None:
    p = str(path)
    if p.endswith((".parquet", ".pq")):
        df.to_parquet(path, index=False)
    else:
        df.to_csv(path, index=False, float_format=float_format, compression="gzip" if p.endswith(".gz") else None)


def numeric(df, columns: list[str]):
    import pandas as pd
    return df[columns].apply(pd.to_numeric, errors="coerce")


def get(report: dict, path: str):
    """A value of an evaluator report by a dotted path; ``stages.S3`` selects the stage named S3."""
    node = report
    for part in path.split("."):
        if isinstance(node, list):
            node = next((x for x in node if isinstance(x, dict) and x.get("stage") == part), None)
        elif isinstance(node, dict):
            node = node.get(part)
        if node is None:
            return None
    return node
