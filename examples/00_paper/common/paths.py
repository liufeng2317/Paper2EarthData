"""Where the experiment code finds things, and how it takes the general settings.

Inside the repository: the cases, the experiments, the method guides and the framework package. The general settings
are config.yaml at the repository root, read with paper2earthdata.config (``SETTINGS``, ``AGENT``, ``REVIEW_AGENT``,
``ENVS``, ``MCP_PY``; the API keys in .env beside it). What only the paper needs is set here, not in config.yaml: the
data archive of the paper is unpacked into data/ (PAPER2EARTHDATA_DATA_ARCHIVE_DIR to put it elsewhere), with

regional_swe    the inputs of the new-dataset sessions: ``agent_inputs/`` (the snow water equivalent stations) and
                ``agent_inputs_drought/`` (the snow drought stations)
evaluator_data  base products and controls of the evaluator tests
benchmark       the case packages of the data benchmark the evaluators were adapted from

and each case's article and inputs in it as its case.yaml gives them.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from paper2earthdata import config

PKG = Path(__file__).resolve().parent          # examples/00_paper/common
ROOT = PKG.parents[2]                          # the repository
CORE = ROOT / "paper2earthdata"                 # the framework package (contract, validation, product API, MCP server)

EXPERIMENTS = ROOT / "examples" / "00_paper"   # the experiments of the paper
DATASETS = EXPERIMENTS / "cases"               # one folder per case: case.yaml, task.md, evaluation/, generated_evaluator/
EVALUATORS = PKG / "evaluators"                # how each case's evaluator is called
PART_SCRIPTS = sorted(EXPERIMENTS.glob("[1-5]_*/scripts"))   # the scripts of each part of the paper

SETTINGS = config.load(ROOT)                   # config.yaml at the repository root, and the API keys in .env
AGENT, REVIEW_AGENT = SETTINGS.get("agent") or {}, SETTINGS.get("review_agent") or {}
if AGENT.get("harness", "codex") != "codex":
    raise SystemExit(f"config.yaml: agent.harness '{AGENT['harness']}' is not supported by the paper's launcher (codex)")
if REVIEW_AGENT.get("harness", "claude-code") != "claude-code":
    raise SystemExit(f"config.yaml: review_agent.harness '{REVIEW_AGENT['harness']}' is not supported (claude-code)")
ARCHIVE = ("regional_swe", "evaluator_data", "benchmark", "earthdatabench")   # folders of the data archive
# (earthdatabench: the benchmark task packages the evaluators are adapted from)


def resolve(v: str | Path, command: bool = False) -> Path:
    """A path: absolute, or relative to the repository; a bare command name stays as it is."""
    p = Path(os.path.expanduser(str(v)))
    return p if p.is_absolute() or (command and "/" not in str(v)) else ROOT / p


def get(key: str) -> Path:
    """The data archive (data_archive_dir) or one of its folders (ARCHIVE)."""
    v = os.environ.get(f"PAPER2EARTHDATA_{key.upper()}")
    if v:
        return resolve(v)
    if key == "data_archive_dir":
        return ROOT / "data"
    if key in ARCHIVE:
        return get("data_archive_dir") / key
    raise KeyError(f"location '{key}' is not set: export PAPER2EARTHDATA_{key.upper()}=<path>")


def machine_roots() -> str:
    """The top folders of the repository's and the data archive's file systems, for patterns of machine paths."""
    tops = {Path(d).resolve().parts[1] for d in (ROOT, get("data_archive_dir")) if len(Path(d).resolve().parts) > 1}
    return "|".join(re.escape(t) for t in sorted(tops))


def machine_paths(command: str) -> list[str]:
    """Absolute paths in a command under the file system of the repository or the data archive, home or /tmp."""
    return re.findall(rf"(?<![\w.])(/(?:{machine_roots()}|home|tmp)[\w./-]*)", command)


def get_list(key: str) -> list[Path]:
    """Paths from PAPER2EARTHDATA_<KEY>, separated by ":" (lock_extra, lock_links)."""
    return [resolve(v) for v in os.environ.get(f"PAPER2EARTHDATA_{key.upper()}", "").split(":") if v]


def _setting(key: str, default: str, command: bool = False) -> str:
    v = SETTINGS.get(key)
    return str(config.path(v, SETTINGS, command=command)) if v else default


ENVS = Path(_setting("conda_envs_dir", str(Path(sys.prefix).parent)))
MCP_PY = _setting("mcp_server_python", sys.executable, command=True)
CODEX = str(resolve(os.environ.get("PAPER2EARTHDATA_CODEX") or "codex", command=True))   # the codex command on PATH
MODEL, EFFORT = AGENT.get("model"), AGENT.get("reasoning_effort")


def codex_login() -> list[str]:
    """What a codex session may read to log in: nothing with an API key (CODEX_API_KEY or OPENAI_API_KEY, the default),
    else the subscription login ~/.codex/auth.json."""
    if os.environ.get("CODEX_API_KEY") or os.environ.get("OPENAI_API_KEY"):
        return []
    return [str((Path.home() / ".codex" / "auth.json").resolve())]


def guide_name(guide: Path) -> str:
    """A method guide's skill name (``name:`` in its SKILL.md): the folder it is given under in a session's skills/."""
    for line in (guide / "SKILL.md").read_text().splitlines()[1:]:
        if line.startswith("name:"):
            return line.split(":", 1)[1].strip()
    raise ValueError(f"{guide}/SKILL.md has no name")


def method_guides() -> dict[str, Path]:
    """Skill name -> the case's method guide (examples/00_paper/cases/<key>/method_guide/), sorted by name."""
    return dict(sorted((guide_name(g), g) for g in DATASETS.glob("*/method_guide") if (g / "SKILL.md").is_file()))


def regional_swe() -> Path:
    """The inputs of the new-dataset sessions: PAPER2EARTHDATA_REGIONAL_SWE."""
    return get("regional_swe")
