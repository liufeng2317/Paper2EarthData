"""The dataset cases, from examples/00_paper/cases/<key>/case.yaml: key -> (long name used in the run records, code environment, test
environment), the article each case reconstructs, and where each case's article and inputs are."""
from __future__ import annotations

import os
from pathlib import Path

import yaml

from . import paths

SETTINGS = {p.parent.name: yaml.safe_load(p.read_text()) for p in sorted(paths.DATASETS.glob("*/case.yaml"))}
_STUDY = [k for k, s in SETTINGS.items() if s.get("in_study", True)]
# the 15 cases of the study, in the order of the paper
ORDER = ("spei12", "visea", "bec", "nh_swe", "sea_ice", "engps", "rea", "oxygen_qc", "gcnet", "lakes", "frednet", "g3p",
         "twstore", "lucas", "geofon")
assert sorted(ORDER) == sorted(_STUDY), "examples/00_paper/cases/*/case.yaml and ORDER differ"
CASES = {k: (SETTINGS[k]["name"], SETTINGS[k]["code_env"], SETTINGS[k]["test_env"]) for k in ORDER}
ARTICLE_DOI = {k: str(SETTINGS[k]["article_doi"]) for k in ORDER}   # G3P is an ESSD Discussions preprint
# the three datasets outside the study (built with a generated evaluator only): key -> article DOI
OUTSIDE = {k: str(s["article_doi"]) for k, s in SETTINGS.items() if not s.get("in_study", True)}

KEY_OF = {v[0]: k for k, v in CASES.items()}   # long name -> key
EXTENSION_CASES = ("gcnet", "oxygen_qc")            # datasets whose extension material is under examples/00_paper/cases/<key>/extension


def dataset_dir(key: str) -> Path:
    """The folder holding everything about one dataset: examples/00_paper/cases/<key> (task.md, evaluation/, generated_evaluator/)."""
    return paths.DATASETS / key


def extension_dir(key: str) -> Path:
    """The dataset's extension material (only for EXTENSION_CASES): examples/00_paper/cases/<key>/extension."""
    return dataset_dir(key) / "extension"


class LongNameDirs:
    """cases/ addressed by the long case names of the run records and tools
    (``LongNameDirs() / "nh_swe_kuhtai_product"`` -> examples/00_paper/cases/nh_swe; a key is accepted too)."""

    def __truediv__(self, name: str) -> Path:
        key = KEY_OF.get(name, name)
        return paths.DATASETS / key

    def __fspath__(self) -> str:
        return str(paths.DATASETS)

    def __str__(self) -> str:
        return str(paths.DATASETS)


def data(key: str, item: str) -> Path:
    """A data location of the case (case.yaml ``data:``), in the data archive."""
    return paths.get("data_archive_dir") / SETTINGS[key]["data"][item]


def article(key: str) -> Path:
    """The article as given to the agent (``input/article.md`` in a session)."""
    return data(key, "article")


def _view(folder: Path) -> dict[str, Path]:
    return {p.name: Path(os.path.realpath(p)) for p in sorted(folder.iterdir()) if p.name != "article.md"}


def input_view(key: str) -> dict[str, Path]:
    """name -> resolved location of each input of the reproduction task (the article not included)."""
    return _view(data(key, "inputs"))


def method_input_view(key: str) -> dict[str, Path]:
    """name -> resolved location of each input of the task with a step-by-step method description (no article)."""
    return _view(data(key, "inputs_method"))


def method_description(key: str) -> Path:
    """The step-by-step method description of a case, where it is kept outside the repository."""
    return data(key, "method_description")


def code_python(key: str) -> str:
    """The interpreter of the case's code environment (the one a session and its product run in)."""
    return str(paths.ENVS / CASES[key][1] / "bin" / "python")


def test_python(key: str) -> str:
    """The interpreter of the case's test environment (the one the regeneration test runs in)."""
    return str(paths.ENVS / CASES[key][2] / "bin" / "python")
