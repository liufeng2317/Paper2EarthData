"""Session labels: which experiment folder a session belongs to, and where its run, grade and check records are.

A label is ``<case>`` (a reproduction with the delivery specification, run 1), ``<kind>_<case>`` or
``<kind>_<case>_<run>``; the kind names the experiment and the folder of its records (under ``examples/00_paper/``):

    rt2          2_reproduction/data/contract                     reproduction with the product contract, runs 1 to 3
                                                                  (run 1 is stored under the label <case>)
    rfix         2_reproduction/data/contract                     one repair of a product the release gate failed
    rt1          2_reproduction/data/control                      reproduction without it (run 1: t1_<case>)
    r, rr        2_reproduction/data/revision_loop                reproduction from a step-by-step method description
    scope        4_extension/data/served_products                 a product's scope made a set of parameters, before it
                                                                  is served
    a2, c2       4_extension/data/extensions                            an extension through the served product (a) or from
                                                                  scratch (c)
    a3, c3       4_extension/data/extensions                            the same for the cases with a new station or new survey
                                                                  years
    nd           5_new_dataset/data/1_swe_from_product                 snow water equivalent at the Prairie stations, with the NH-SWE product
    sd           5_new_dataset/data/2_drought_index_with_guides        a snow drought index built with the method guides
    ns           5_new_dataset/data/3_drought_index_without_guides     the same without the guides

The pipeline writes ``grades.json`` and ``check.json`` (keyed by label) into these folders, and the working directories
into ``runs/<label>`` (not distributed). Runs kept elsewhere are reached through links; they are read,
never rewritten (``writable_run_dir`` refuses them).
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from .cases import CASES
from .paths import EXPERIMENTS

DATA_OF = {
    "contract": "2_reproduction/data/contract",   # labelled by the case key alone
    "t1": "2_reproduction/data/control",
    "rt1": "2_reproduction/data/control", "rt2": "2_reproduction/data/contract",
    "rfix": "2_reproduction/data/contract",
    "r": "2_reproduction/data/revision_loop", "rr": "2_reproduction/data/revision_loop",
    "scope": "4_extension/data/served_products",
    "a2": "4_extension/data/extensions", "c2": "4_extension/data/extensions",
    "a3": "4_extension/data/extensions", "c3": "4_extension/data/extensions",
    "nd": "5_new_dataset/data/1_swe_from_product",
    "sd": "5_new_dataset/data/2_drought_index_with_guides",
    "ns": "5_new_dataset/data/3_drought_index_without_guides",
}
REPEATS = EXPERIMENTS / DATA_OF["rt1"]                     # records of the repeated runs
PREPARATION = EXPERIMENTS / "4_extension" / "data" / "served_products"  # the products prepared and served for extension
EXTENSION = EXPERIMENTS / "4_extension"
LAUNCH = EXPERIMENTS / "launch"               # generated launch script, STOP file, launch logs (not distributed)


def kind(label: str) -> str:
    """The experiment kind of a label (or of a kind): ``contract`` for a case key."""
    if label in CASES or label == "contract":
        return "contract"
    k = label.split("_", 1)[0]
    if k not in DATA_OF or k == "contract":
        raise SystemExit(f"unknown label {label}")
    return k


def split(label: str) -> tuple[str, str]:
    """(kind, case) of a label; the run number, where there is one, is checked and dropped."""
    k = kind(label)
    if k == "contract":
        return k, label
    case = label.split("_", 1)[1] if "_" in label else ""
    if k not in ("t1", "r", "scope"):            # <kind>_<case>_<run>
        case, run = case.rsplit("_", 1) if "_" in case else (case, "")
        if not run.isdigit():
            raise SystemExit(f"unknown label {label}")
    if case not in CASES:
        raise SystemExit(f"unknown label {label}")
    return k, case


def run_number(label: str) -> int:
    return int(label.rsplit("_", 1)[1])


def data_dir(label_or_kind: str) -> Path:
    """The folder of the records of a label (or of a kind)."""
    return EXPERIMENTS / DATA_OF[kind(label_or_kind)]


def run_dir(label: str) -> Path:
    return data_dir(label) / "runs" / label


def grades_file(label: str) -> Path:
    return data_dir(label) / "grades.json"


def check_file(label: str) -> Path:
    return data_dir(label) / "check.json"


def read_json(p: Path, default=None):
    """The JSON content of a file, or `default` when it is missing or not JSON."""
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return default


def sha256(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _json(p: Path) -> dict:
    return json.loads(p.read_text()) if p.is_file() else {}


def data_dirs() -> list[Path]:
    """The record folders of the labelled experiments (the reproduction with the specification, labelled by the case
    key, has its own grade file)."""
    return sorted({EXPERIMENTS / d for k, d in DATA_OF.items() if k != "contract"})


def load_grades(labels=None) -> dict:
    """The grades of every labelled experiment (or of the given labels), merged; labels are unique across
    experiments."""
    out: dict = {}
    for d in data_dirs():
        for k, v in _json(d / "grades.json").items():
            if labels is None or k in labels:
                out[k] = v
    return out


def merge_json(f: Path, part: dict, **dumps) -> None:
    """Merge `part` into the JSON object in `f` under an exclusive lock (grading steps of several runs may write the
    same file at the same time), and replace the file atomically."""
    import fcntl
    f.parent.mkdir(parents=True, exist_ok=True)
    LAUNCH.mkdir(parents=True, exist_ok=True)
    with open(LAUNCH / "json_update.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        tmp = f.with_name(f".{f.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps({**_json(f), **part}, **{"indent": 1, **dumps}) + "\n")
        os.replace(tmp, f)


def update(file_of, res: dict) -> None:
    """Merge results keyed by label into each label's file (grades_file or check_file)."""
    by_file: dict[Path, dict] = {}
    for label, v in res.items():
        by_file.setdefault(file_of(label), {})[label] = v
    for f, part in by_file.items():
        merge_json(f, part, default=list)


def writable_run_dir(label: str) -> Path:
    """The run directory of a label, for code that creates or rewrites it. A run reached through a link is refused:
    copy it into this repository first (replace the link by the copy)."""
    d = run_dir(label)
    if d.is_symlink():
        raise SystemExit(f"{label}: {d} is a link (read-only here); copy the run into {d.parent} in place of the link "
                         f"before preparing or regrading it")
    return d
