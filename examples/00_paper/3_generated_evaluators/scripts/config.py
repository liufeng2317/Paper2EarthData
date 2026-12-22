"""Locations and fixed settings of the evaluator-generation experiment."""
from __future__ import annotations

from pathlib import Path
from ...common.paths import get

ROOT = Path(__file__).resolve().parents[4]                 # the repository
EXP = ROOT / "examples" / "00_paper" / "3_generated_evaluators"
DATA = EXP / "data" / "generation"                          # task texts, scale sheet, reference reads and manifest
TESTS = EXP / "data" / "validation_tests"                   # products, base products, controls, gate results (C1-C5)
RUNS = EXP / "runs"                                         # one folder per formal session label eg_<case>_<k>
DEV = EXP / "dev"                                           # run folders of the egd_ labels (datasets beyond the study)
# control files (regenerable from the base products and the seed; tens of GB for the gridded datasets) live on the
# large data disk; their manifests and hashes are in TESTS / "controls" / <case>
CONTROL_FILES = get("evaluator_data") / "controls"

AUTHOR_LEVEL = 0.6
