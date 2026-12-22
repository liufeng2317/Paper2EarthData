"""Path and parameter helper for executable-data-product stage scripts.

Copied unchanged into every product's ``workflow/stages/``. Standard library only, so a
product runs without DataAgent installed. Every file a stage reads or writes, and every
tunable scientific constant, goes through this module; the runner (``workflow/run.py``,
or the DataAgent runtime while the product is being built) sets the variables below.

    DATAAGENT_INPUT_DIR     directory holding the inputs named in io_spec.json
    DATAAGENT_UPSTREAM_DIR  directory holding one sub-directory of outputs per finished stage
    DATAAGENT_OUTPUT_DIR    directory this stage writes into
    DATAAGENT_PARAMS        JSON file of resolved parameter values {name: value}

Usage in a stage script::

    from edp_io import input_path, upstream_path, output_path, params
    P = params({"window": 12, "threshold": 0.5})
    src = input_path("observations.nc")
    out = output_path("product.nc")
"""
from __future__ import annotations

import json
import os
from pathlib import Path

__all__ = ["input_path", "upstream_path", "output_path", "params"]
IO_VERSION = "1"


def _dir(var: str) -> Path:
    value = os.environ.get(var)
    if not value:
        raise RuntimeError(f"{var} is not set; run this stage through workflow/run.py")
    return Path(value)


def _relative(name: str) -> str:
    p = Path(name)
    if p.is_absolute() or ".." in p.parts:
        raise ValueError(f"expected a relative name inside the product contract, got {name!r}")
    return name


def input_path(name: str) -> Path:
    """Path of a declared input (relative name from io_spec.json)."""
    return _dir("DATAAGENT_INPUT_DIR") / _relative(name)


def upstream_path(stage: str, name: str) -> Path:
    """Path of an output written by an earlier stage."""
    return _dir("DATAAGENT_UPSTREAM_DIR") / _relative(stage) / _relative(name)


def output_path(name: str) -> Path:
    """Path for an output of this stage; parent directories are created."""
    p = _dir("DATAAGENT_OUTPUT_DIR") / _relative(name)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def params(defaults: dict) -> dict:
    """Tunable scientific constants. ``defaults`` must be a literal dict in the stage
    script (params.json is generated from it); values in DATAAGENT_PARAMS override the
    defaults for keys that are already declared. Unknown keys are ignored."""
    resolved = dict(defaults)
    path = os.environ.get("DATAAGENT_PARAMS")
    if path and Path(path).is_file():
        given = json.loads(Path(path).read_text())
        resolved.update({k: v for k, v in given.items() if k in defaults})
    return resolved
