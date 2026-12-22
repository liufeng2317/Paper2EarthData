"""The scripts of each part of the paper (``examples/00_paper/<part>/scripts``). The part folders begin with a digit, so
an ``import`` statement cannot name them; ``scripts(part, module)`` imports a module of a part by name."""
from __future__ import annotations

import importlib
from types import ModuleType


def scripts(part: str, module: str = "") -> ModuleType:
    """``scripts("3_generated_evaluators", "calibrate")`` -> examples.00_paper.3_generated_evaluators.scripts.calibrate"""
    return importlib.import_module(f"examples.00_paper.{part}.scripts" + (f".{module}" if module else ""))
