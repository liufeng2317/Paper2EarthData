"""Shared by the numbers of the parts (examples/00_paper/<part>/scripts/numbers.py): reading the records, intervals and
formatting."""
from __future__ import annotations

import csv
import json
from pathlib import Path

from .paths import EXPERIMENTS, ROOT  # noqa: F401  (used by the parts)

CASES = ["spei12", "visea", "bec", "nh_swe", "sea_ice", "engps", "rea", "oxygen_qc", "gcnet", "lakes", "frednet", "g3p",
         "twstore", "lucas", "geofon"]
OK = ("ok_exact", "ok_within_tolerance")   # rebuilt data equal to the delivered data, exactly or within tolerance
AUTHOR_LEVEL = 0.6


def j(p: Path) -> dict:
    return json.loads(p.read_text())


def wilson(k: int, n: int) -> list[float]:
    """95% Wilson interval of k of n."""
    z, p = 1.959964, k / n
    d = 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return [max(0.0, round(c - h, 4)), min(1.0, round(c + h, 4))]


def read_rows(path: Path, **kw) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh, **kw))


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def ci(c: list) -> str:
    return f"{100 * c[0]:.1f}–{100 * c[1]:.1f}%"
