"""Prepare and launch the agent sessions, one per label (registry.py lists the kinds).

A session is one ``codex exec`` run (model gpt-5.6-sol, reasoning effort medium) in a fresh working directory
``<experiment>/data/runs/<label>/work`` holding read-only copies of its inputs under ``input/``, the delivery
specification under ``contract/`` where the task asks for an executable data product, and an empty ``output/``;
the task text is ``prompt.txt`` (tasks.py). The session runs through examples/00_paper/common/tools/offline_codex.py, which
leaves it no network but the model service, with the case's conda environment first on its PATH and codex's hosted
tools off. Sessions that extend a served product reach it through the MCP server ``products``.

Repeated runs (``rt1``, ``rt2``) and the further method-description runs of GC-Net (``rr_gcnet``) start from the
exact starting state of the single run they repeat (its prompt.txt, inputs and specification); their run 1 is a copy
of that run, graded again with the same code.

    PYTHONPATH=. python -m examples.00_paper.common.launch prepare <label> ...  # fresh working directories
    PYTHONPATH=. python -m examples.00_paper.common.launch commands            # write examples/00_paper/launch/run_sessions.sh
    examples/00_paper/launch/run_sessions.sh <group | label ...> [--parallel]   # sessions one after another (STOP stops)
    PYTHONPATH=. python -m examples.00_paper.common.launch serve               # copy the served products (4_extension/served_products)
    PYTHONPATH=. python -m examples.00_paper.common.launch copy_originals      # run 1 of each condition into the layout of runs 2 and 3
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from . import registry, tasks
from .cases import CASES, article, code_python, input_view
from .grade import input_root
from .paths import CODEX, DATASETS, EFFORT, ENVS, MCP_PY, MODEL, ROOT, method_guides
from .registry import read_json, sha256
from paper2earthdata.contract.kit import write_contract_kit
from ..common.tools import OFFLINE_CODEX

DISABLED_FEATURES = ("apps", "plugins", "remote_plugin", "skill_search", "browser_use", "browser_use_external",
                     "in_app_browser", "computer_use", "image_generation", "multi_agent", "goals")
# variables a shell with a conda environment active exports; unset for the session
CONDA_VARS = ("PROJ_DATA", "PROJ_LIB", "PROJ_NETWORK", "GDAL_DATA", "GDAL_DRIVER_PATH", "GEOTIFF_CSV",
              "CONDA_PREFIX", "CONDA_DEFAULT_ENV", "CONDA_PROMPT_MODIFIER", "CONDA_SHLVL")

# ---------------------------------------------------------------- the sessions of the paper

RUNS = (1, 2, 3)
METHOD_CASES = ("gcnet", "visea", "engps", "nh_swe")   # reproduction from a step-by-step method description
GROUPS = {
    "contract": list(CASES),
    "control": [f"t1_{c}" for c in CASES],
    "repeats": [f"{g}_{c}_{k}" for g in ("rt1", "rt2") for c in CASES for k in RUNS[1:]],
    "repair": ["rfix_frednet_1", "rfix_frednet_2"],
    "method": ["r_gcnet", "rr_gcnet_2", "rr_gcnet_3"] + [f"rr_{c}_{k}" for c in METHOD_CASES[1:] for k in RUNS],
    "scope": [f"scope_{c}" for c in tasks.SCOPE_FROM],
    "extension2": [f"{g}_{c}_{k}" for c in ("oxygen_qc", "gcnet") for g in ("a2", "c2") for k in RUNS],
    "extension3": [f"{g}_{c}_{k}" for c in ("nh_swe", "lucas") for g in ("a3", "c3") for k in RUNS],
    "regional_swe": [f"nd_nh_swe_{k}" for k in RUNS],
    "drought": [f"sd_nh_swe_{k}" for k in RUNS],
    "drought_without_guides": [f"ns_nh_swe_{k}" for k in RUNS],
}
LABELS = [lb for group in GROUPS.values() for lb in group]
# kinds whose sessions had codex's hosted web search available (no session used it); it is off for every other kind
WEB_SEARCH_ON = ("contract", "t1", "r")
MCP_KINDS = ("a2", "a3", "nd")   # sessions given the products server


def run_dir(label: str) -> Path:
    return registry.run_dir(label)


# ---------------------------------------------------------------- working directories

def _fresh(d: Path) -> Path:
    if d.exists():
        subprocess.run(["chmod", "-R", "u+w", str(d)], capture_output=True)
        shutil.rmtree(d)
    (d / "work" / "output").mkdir(parents=True)
    return d / "work"


def _copy_inputs(view: dict[str, Path], dst: Path) -> None:
    """Copies, not links: the session cannot reach the originals through them."""
    dst.mkdir(parents=True, exist_ok=True)
    for name, loc in view.items():
        shutil.copytree(loc, dst / name) if loc.is_dir() else shutil.copy2(loc, dst / name)


def _read_only(p: Path) -> None:
    subprocess.run(["chmod", "-R", "a-w", str(p)], check=True)


def _write_prompt(d: Path, text: str, **prepared) -> Path:
    (d / "prompt.txt").write_text(text, encoding="utf-8")
    (d / "prepared.json").write_text(json.dumps({"prompt_sha256": sha256(d / "prompt.txt"), **prepared}, indent=1) + "\n")
    return d


def prepare_reproduction(label: str) -> Path:
    """The case's inputs and its article (read-only), the specification (not for the control), the task text."""
    kind, case = registry.split(label)
    d = run_dir(label)
    work = _fresh(d)
    _copy_inputs(input_view(case), work / "input")
    shutil.copy2(article(case), work / "input" / "article.md")
    _read_only(work / "input")
    prep = {"article_sha256": sha256(work / "input" / "article.md"), "inputs": sorted(input_view(case)),
            "code_env": CASES[case][1]}
    if kind == "contract":
        write_contract_kit(work / "contract")
    else:
        prep["contract_kit"] = False
    return _write_prompt(d, tasks.task(label), **prep)


def prepare_method(label: str) -> Path:
    """The inputs of the method description (no article, read-only), the specification, the task text. GC-Net's
    further runs start from the state of r_gcnet."""
    kind, case = registry.split(label)
    if kind == "rr" and case == "gcnet":
        return clone_run(label, run_dir("r_gcnet"), with_contract=True)
    d = run_dir(label)
    work = _fresh(d)
    view = tasks.method_view(case)
    _copy_inputs(view, work / "input")
    _read_only(work / "input")
    write_contract_kit(work / "contract")
    desc = tasks.method_description(case)
    return _write_prompt(d, tasks.task(label), article=False, inputs=sorted(view), code_env=CASES[case][1],
                         request=str(desc.relative_to(ROOT)) if desc.is_relative_to(ROOT) else desc.name)


def _copy_product(src: Path, d: Path) -> None:
    dst = d / "work" / "output" / "deliverables"
    shutil.copytree(src, dst, symlinks=True)
    subprocess.run(["chmod", "-R", "u+w", str(dst)], check=True)


def prepare_scope(label: str) -> Path:
    """The product to parameterise (from the method-description run or the reproduction run of the case), with the
    inputs, the specification and the scope task."""
    _, case = registry.split(label)
    origin = tasks.SCOPE_FROM[case]
    work = _fresh(run_dir(label))
    d = work.parent
    if origin.startswith("r_"):
        view = tasks.method_view(case)
        _copy_inputs(view, work / "input")
        prep = {"article": False, "inputs": sorted(view)}
    else:
        _copy_inputs(input_view(case), work / "input")
        shutil.copy2(article(case), work / "input" / "article.md")
        prep = {"article_sha256": sha256(work / "input" / "article.md"), "inputs": sorted(input_view(case))}
    _read_only(work / "input")
    write_contract_kit(work / "contract")
    src = run_dir(origin) / "work" / "output" / "deliverables"
    _copy_product(src, d)
    return _write_prompt(d, tasks.task(label), **prep, code_env=CASES[case][1], parameterised_from=origin)


def prepare_extension(label: str) -> Path:
    """The article, the new data in their provider form, the existing data files (from scratch only) or the served
    product (through the products server), and the task text."""
    kind, case = registry.split(label)
    work = _fresh(run_dir(label))
    d = work.parent
    rec = tasks.served_record()[case]
    (work / "input").mkdir()
    shutil.copy2(article(case), work / "input" / "article.md")
    nd = work / "input" / "new_data"
    nd.mkdir()
    for src in NEW_DATA[case] or [next(Path(rec["input_dir"]).glob("*.zip"))]:   # the original archive
        shutil.copytree(src, nd / src.name) if src.is_dir() else shutil.copy2(src, nd / src.name)
    if kind in ("c2", "c3"):
        shutil.copytree(SERVED / case / "product" / "data", work / "input" / "product")
    _read_only(work / "input")
    (d / "mcp_state").mkdir()
    return _write_prompt(d, tasks.task(label), kind=kind, product_id=rec.get("product_id"), code_env=CASES[case][1],
                         new_data=sorted(p.name for p in nd.iterdir()))


def prepare_regional_swe(label: str) -> Path:
    """The station inputs, the NH-SWE method guide (writable: the agent may run its sample), the specification, the
    products server's state folder and the task text."""
    _, case = registry.split(label)
    work = _fresh(run_dir(label))
    d = work.parent
    inputs, guide = tasks.regional_swe_inputs(), DATASETS / "nh_swe" / "method_guide"
    shutil.copytree(inputs, work / "input")
    shutil.copytree(guide, work / "skills" / "nh-swe")
    subprocess.run(["chmod", "-R", "u+w", str(work / "skills")], check=True)
    _read_only(work / "input")
    write_contract_kit(work / "contract")
    (d / "mcp_state").mkdir()
    return _write_prompt(
        d, tasks.task(label), kind="nd", product_id=tasks.served_record()[case]["product_id"], code_env=CASES[case][1],
        inputs={str(p.relative_to(inputs)): sha256(p) for p in sorted(inputs.rglob("*")) if p.is_file()},
        skill={str(p.relative_to(guide)): sha256(p)[:16] for p in sorted(guide.rglob("*")) if p.is_file()})


def prepare_drought(label: str) -> Path:
    """The station inputs and, with guides (sd), every case's method guide under skills/; no products server."""
    kind, _ = registry.split(label)
    work = _fresh(run_dir(label))
    d = work.parent
    inputs = tasks.drought_inputs()
    shutil.copytree(inputs, work / "input")
    prep = {"kind": kind, "code_env": CASES["nh_swe"][1], "mcp": False,
            "inputs": {str(p.relative_to(inputs)): sha256(p) for p in sorted(inputs.rglob("*")) if p.is_file()}}
    if kind == "sd":
        guides, files = method_guides(), {}
        for name, g in guides.items():
            shutil.copytree(g, work / "skills" / name, ignore=shutil.ignore_patterns("__pycache__"))
            files.update({f"{name}/{p.relative_to(g)}": sha256(p)[:16]
                          for p in sorted(g.rglob("*")) if p.is_file() and "__pycache__" not in p.parts})
        prep.update(skills=list(guides), skill_files=files)
    _read_only(work / "input")
    return _write_prompt(d, tasks.task(label), **prep)


# ---------------------------------------------------------------- repeated runs and repairs

def original_run(label: str) -> Path:
    """The single run a repeat is cloned from: t1_<case> for the control, the case's run for the specification."""
    kind, case = registry.split(label)
    return run_dir(f"t1_{case}") if kind == "rt1" else run_dir(case)


def _link_or_copy(src: str, dst: str) -> None:
    """Hard link a read-only input file (same file system, no extra space), else copy."""
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def remove_run_dir(d: Path, workers: int = 32) -> None:
    """Remove a cloned run's directory. Only directories are made writable: its input files are hard links to the
    original run's files, and chmod on a link would change the original's mode too. Done in parallel (one network
    round trip per call): directories made writable, files unlinked, then directories removed deepest first."""
    from concurrent.futures import ThreadPoolExecutor
    dirs, files = [], []
    for root, dnames, fnames in os.walk(d):
        dirs.append(Path(root))
        files += [Path(root) / f for f in fnames]
        files += [Path(root) / x for x in dnames if (Path(root) / x).is_symlink()]
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(lambda x: x.chmod(0o755), dirs))
        list(pool.map(lambda f: f.unlink(missing_ok=True), files))
        for depth in sorted({len(x.parts) for x in dirs}, reverse=True):
            list(pool.map(lambda x: x.rmdir() if x.is_dir() and not x.is_symlink() else None,
                          [x for x in dirs if len(x.parts) == depth]))
    if d.exists():   # anything left (an entry created meanwhile): the plain removal
        shutil.rmtree(d)


def clone_input(src: Path, dst: Path, workers: int = 32) -> None:
    """work/input of a cloned run: hard links to the original run's read-only inputs, in read-only directories.
    Directories and links are created in parallel, level by level so that every parent exists first."""
    from concurrent.futures import ThreadPoolExecutor
    dirs, files = [], []
    for root, dnames, fnames in os.walk(src, followlinks=True):
        rel = Path(root).relative_to(src)
        dirs.append(rel)
        files += [rel / f for f in fnames]
    by_depth: dict[int, list[Path]] = {}
    for d in dirs:
        by_depth.setdefault(len(d.parts), []).append(d)
    with ThreadPoolExecutor(workers) as pool:
        for depth in sorted(by_depth):
            list(pool.map(lambda d: (dst / d).mkdir(parents=depth == 0, exist_ok=True), by_depth[depth]))
        list(pool.map(lambda f: _link_or_copy(str(src / f), str(dst / f)), files))
        for depth in sorted(by_depth, reverse=True):
            list(pool.map(lambda d: (dst / d).chmod(0o555), by_depth[depth]))


def clone_run(label: str, src: Path, with_contract: bool) -> Path:
    """A new run with the exact starting state of `src`: its prompt.txt (checked against the hash recorded when it was
    prepared), its inputs (hard links, read-only) and its specification; an empty output/."""
    d = run_dir(label)
    prep0 = json.loads((src / "prepared.json").read_text())
    if sha256(src / "prompt.txt") != prep0["prompt_sha256"]:
        raise SystemExit(f"{label}: the original prompt.txt differs from its recorded hash")
    if d.exists():
        remove_run_dir(d)
    (d / "work" / "output").mkdir(parents=True)
    clone_input(src / "work" / "input", d / "work" / "input")
    if with_contract:
        shutil.copytree(src / "work" / "contract", d / "work" / "contract")
    shutil.copy2(src / "prompt.txt", d / "prompt.txt")
    kit = ({str(p.relative_to(d / "work" / "contract")): sha256(p)
            for p in sorted((d / "work" / "contract").rglob("*")) if p.is_file()} if with_contract else None)
    (d / "prepared.json").write_text(json.dumps({
        **prep0, "cloned_from": str(src.relative_to(ROOT)) if src.is_relative_to(ROOT) else src.name,
        "contract_kit": with_contract, "contract_kit_sha256": kit}, indent=1) + "\n")
    return d


def prepare_repeat(label: str) -> Path:
    kind, _ = registry.split(label)
    if registry.run_number(label) == 1:
        raise SystemExit(f"{label}: run 1 is the copy of the single run (copy_originals), not a session")
    return clone_run(label, original_run(label), with_contract=kind == "rt2")


def prepare_repair(label: str) -> Path:
    """rfix_<case>_<k> repairs the product of rt2_<case>_<k>: that run's starting state, its delivered product
    (writable) and the repair text built from its own check reports and its own task text."""
    _, case = registry.split(label)
    src = run_dir(f"rt2_{case}_{registry.run_number(label)}")
    d = run_dir(label)
    if d.exists():
        remove_run_dir(d)
    (d / "work" / "output").mkdir(parents=True)
    clone_input(src / "work" / "input", d / "work" / "input")
    shutil.copytree(src / "work" / "contract", d / "work" / "contract")
    _copy_product(src / "work" / "output" / "deliverables", d)
    text = tasks.repair_task(case, src, (src / "prompt.txt").read_text(), full=label in tasks.REPAIR_FULL_REPORT)
    prep0 = json.loads((src / "prepared.json").read_text())
    (d / "prompt.txt").write_text(text, encoding="utf-8")
    (d / "prepared.json").write_text(json.dumps({**prep0, "prompt_sha256": sha256(d / "prompt.txt"),
                                                 "repaired_from": src.name}, indent=1) + "\n")
    return d


def copy_originals(cases=None) -> dict:
    """Run 1 of each condition, stored under its own label, copied (session outputs unchanged, grading records left out)
    into the folder layout of runs 2 and 3, so that the three runs are graded by the same code. A copy replaces an
    existing run 1 and its grading."""
    out = {}
    for case in cases or CASES:
        for g in ("rt1", "rt2"):
            label = f"{g}_{case}_1"
            src, d = original_run(label), run_dir(label)
            if d.exists():
                remove_run_dir(d)
            base_ignore = shutil.ignore_patterns("graded", "codex_home_*", "regeneration*.json")
            work_dir = os.path.realpath(src / "work")

            def ignore(path, names, _b=base_ignore, _w=work_dir):
                skip = set(_b(path, names))
                if os.path.realpath(path) == _w and "input" in names:   # only work/input (hard-linked below)
                    skip.add("input")
                return skip
            shutil.copytree(src, d, symlinks=True, ignore=ignore)
            if (src / "work" / "input").is_dir():
                clone_input(src / "work" / "input", d / "work" / "input")
            prep = json.loads((d / "prepared.json").read_text())
            prep["copy_of_original"] = src.name
            (d / "prepared.json").write_text(json.dumps(prep, indent=1) + "\n")
            out[label] = str(d)
    return out


def prepare(label: str) -> Path:
    kind, _ = registry.split(label)
    registry.writable_run_dir(label)   # never rebuilds a run reached through a link
    if kind in ("contract", "t1"):
        return prepare_reproduction(label)
    if kind in ("r", "rr"):
        return prepare_method(label)
    if kind in ("rt1", "rt2"):
        return prepare_repeat(label)
    if kind == "rfix":
        return prepare_repair(label)
    if kind == "scope":
        return prepare_scope(label)
    if kind in ("a2", "c2", "a3", "c3"):
        return prepare_extension(label)
    if kind == "nd":
        return prepare_regional_swe(label)
    return prepare_drought(label)


# ---------------------------------------------------------------- products served over MCP

SERVED = registry.PREPARATION / "served"         # read-only copies of the served products (not distributed)
SERVED_JSON = registry.PREPARATION / "served.json"  # product ids, sources and original inputs
# case -> the run whose graded product is served: the reproduction, or the scope session that parameterised it
SERVED_FROM = {"oxygen_qc": "oxygen_qc", "gcnet": "scope_gcnet", "nh_swe": "scope_nh_swe", "lucas": "scope_lucas"}
EXTENSION_DATA = DATASETS                                  # <case>/extension: each dataset's extension material
# written by examples/00_paper/4_extension/scripts/new_data_nh_swe_lucas.py
NEW_DATA = registry.EXTENSION / "data" / "extensions" / "new_data"
OXYGEN_NEW = EXTENSION_DATA / "oxygen_qc/extension/data/future_snapshots/argo_multibasin_spatial_snapshot_v2"
# case -> the new data of its extension in their provider form (None: the archive of the served product's input)
NEW_DATA = {
    "oxygen_qc": [OXYGEN_NEW / "source_profiles", OXYGEN_NEW / "source_index", OXYGEN_NEW / "public_support"],
    "gcnet": None,
    "nh_swe": [NEW_DATA / "nh_swe" / "raw_ghcnd", NEW_DATA / "nh_swe" / "canswe_calibration_swe.csv",
               NEW_DATA / "nh_swe" / "README.md"],
    "lucas": None,
}
# the new data of the first extensions, from which the references of the GC-Net and oxygen extensions were built
# (examples/00_paper/4_extension/scripts/grade_common.py)
REFERENCE_NEW_DATA = {"oxygen_qc": OXYGEN_NEW, "gcnet": None}


def _servable(label: str) -> tuple[Path | None, dict, str]:
    """(graded product, grade, status): served when the full reproduction passes (gate level L3 or L4), the changed
    input regenerates (exactly or within tolerance) and the evaluator's score reaches author level (0.6)."""
    grade = (read_json(registry.grades_file(label), {}) or {}).get(label, {})
    if not grade:
        return None, {}, "not graded yet"
    ok = (grade.get("level") in ("L3", "L4")
          and (grade.get("regeneration_test") or {}).get("changed_support") in ("ok_exact", "ok_within_tolerance")
          and ((grade.get("score") or {}).get("score") or 0) >= 0.6)
    return (run_dir(label) / "graded" / "deliverables" if ok else None), grade, ("admitted" if ok else "not admitted")


def serve() -> dict:
    """Copy every servable product into 4_extension/data/served_products/served/<case>/ (read-only) and record ids, sources and
    inputs."""
    if SERVED.is_symlink():
        raise SystemExit(f"{SERVED} is a link; remove it before serving anew")
    if SERVED.exists():
        subprocess.run(["chmod", "-R", "u+w", str(SERVED)], capture_output=True)
        shutil.rmtree(SERVED)
    SERVED.mkdir(parents=True)
    record = {}
    for case, origin in SERVED_FROM.items():
        src, grade, why = _servable(origin)
        entry = {"origin": origin, "status": why, "level": grade.get("level"),
                 "regeneration": (grade.get("regeneration_test") or {}).get("changed_support"),
                 "score": (grade.get("score") or {}).get("score")}
        if src is not None:
            shutil.copytree(src, SERVED / case, symlinks=False)
            m = json.loads((SERVED / case / "manifest.json").read_text())
            run = run_dir(origin)
            entry.update(product_id=f"{m['product']['name']}_{m['product']['version']}",
                         input_dir=str(input_root(run, run / "work" / "output" / "deliverables")),
                         code_python=code_python(case))
        record[case] = entry
    _read_only(SERVED)
    SERVED_JSON.write_text(json.dumps(record, indent=1) + "\n")
    return record


def server_args(state: Path, allow_input: list[Path] | None = None) -> list[str]:
    """Arguments of the MCP product server over the served folder: each product's original input and interpreter,
    and the folders a session may pass as new input."""
    args = ["-m", "paper2earthdata.server.mcp_server", "--root", str(SERVED), "--state", str(state),
            "--python", str(ENVS / "seismoagent" / "bin" / "python"), "--timeout", "7200", "--memory-gb", "0"]
    for e in tasks.served_record().values():
        if e.get("product_id"):
            args += ["--input", f"{e['product_id']}={e['input_dir']}", "--product-python", f"{e['product_id']}={e['code_python']}"]
    for a in allow_input or []:
        args += ["--allow-input", str(a)]
    return args


def mcp_config(label: str) -> list[str]:
    """codex -c settings for the products server; the session's working directory may be passed as new input."""
    if registry.kind(label) not in MCP_KINDS:
        return []
    d = run_dir(label)
    args = server_args(d / "mcp_state", [d / "work"])
    return ["-c", f'mcp_servers.products.command="{MCP_PY}"',
            "-c", 'mcp_servers.products.default_tools_approval_mode="approve"',
            "-c", "mcp_servers.products.args=[" + ",".join(json.dumps(a) for a in args) + "]",
            "-c", f'mcp_servers.products.env={{PYTHONPATH="{ROOT}"}}',
            "-c", "mcp_servers.products.startup_timeout_sec=120", "-c", "mcp_servers.products.tool_timeout_sec=900"]


# ---------------------------------------------------------------- the launch script

def session_command(label: str) -> list[str]:
    """The offline launcher around one ``codex exec`` session (stdin: prompt.txt, stdout: the event log)."""
    _, case = registry.split(label)
    d = run_dir(label)
    cmd = [CODEX, "exec", "--skip-git-repo-check", "--sandbox", "danger-full-access", "--json", "--ephemeral",
           "--ignore-user-config", "--ignore-rules", "-C", str(d / "work"),
           "-c", f'model="{MODEL}"', "-c", f'model_reasoning_effort="{EFFORT}"']
    if registry.kind(label) not in WEB_SEARCH_ON:   # the hosted web search runs outside the offline namespace
        cmd += ["-c", 'web_search="disabled"']
    for f in DISABLED_FEATURES:
        cmd += ["--disable", f]
    cmd += mcp_config(label)
    env_bin = ENVS / CASES[case][1] / "bin"
    inner = ["env", *(f"-u{v}" for v in CONDA_VARS), f"PATH={env_bin}:/usr/local/bin:/usr/bin:/bin",
             f"TMPDIR={d / 'tmp'}", *cmd]   # a session-private temporary directory
    return [sys.executable, str(OFFLINE_CODEX), "--log", str(d / "connect.log"),
            "--codex-home", str(Path.home() / ".codex"), "--", *inner]


def commands() -> Path:
    """examples/00_paper/launch/run_sessions.sh <group | label ...> [--parallel]: prepared sessions one after another in
    the background (examples/00_paper/launch/STOP stops before the next), or all at once."""
    launch = registry.LAUNCH
    stop, slog = launch / "STOP", shlex.quote(str(launch / "sessions.log"))
    q = lambda p: shlex.quote(str(p))   # noqa: E731
    lines = ["#!/bin/bash",
             "# one codex session per prepared label. Generated by python -m examples.00_paper.common.launch commands.",
             "#   ./run_sessions.sh <group | label> ...  [--parallel]   (groups: " + " ".join(GROUPS) + ")",
             "#   by default sessions run one after another in the background (touch " + str(stop) + " to stop before the next);",
             "#   --parallel starts them all at once",
             "set -u", 'SELF="$(readlink -f "$0")"', f"cd {q(ROOT)}",
             f"echo \"$({q(CODEX)} --version)\" > {q(launch / 'codex_version.txt')}",
             "run_one() {", '  case "$1" in']
    for label in LABELS:
        d = run_dir(label)
        lines += [f"    {label})",
                  f"      if [ -e {q(d / 'started')} ]; then echo 'exists, not started: {label}'; return; fi",
                  f"      [ -e {q(d / 'prepared.json')} ] || {{ echo 'not prepared: {label}'; return; }}",
                  f"      mkdir -p {q(d / 'tmp')}; date -u +%FT%TZ > {q(d / 'started')}; echo \"started: {label} $(date +%H:%M)\"; "
                  f"echo \"$(date '+%F %H:%M') started: {label}\" >> {slog}",
                  "      " + " ".join(shlex.quote(c) for c in session_command(label))
                  + f" < {q(d / 'prompt.txt')} > {q(d / 'events.jsonl')} 2> {q(d / 'stderr.log')}",
                  f"      date -u +%FT%TZ > {q(d / 'finished')}; echo \"finished: {label} $(date +%H:%M)\"; "
                  f"echo \"$(date '+%F %H:%M') finished: {label} (events: $(wc -l < {q(d / 'events.jsonl')}))\" >> {slog} ;;"]
    lines += ["    *) echo \"unknown label $1\" ;;", "  esac", "}",
              "chain() {", "  for c in \"$@\"; do",
              f"    if [ -e {q(stop)} ]; then echo \"STOP file present: $c and later not started\"; break; fi",
              "    run_one \"$c\"", "  done", "}",
              # the script calls itself: the function bodies are too long to pass through bash -c
              'if [ "${1:-}" = --one ]; then run_one "$2"; exit; fi',
              'if [ "${1:-}" = --chain ]; then shift; chain "$@"; exit; fi',
              "PARALLEL=0; ARGS=()",
              'for a in "$@"; do [ "$a" = --parallel ] && PARALLEL=1 || ARGS+=("$a"); done',
              '[ ${#ARGS[@]} -eq 0 ] && { sed -n 2,5p "$0"; exit 1; }',
              "LIST=()", 'for a in "${ARGS[@]}"; do', '  case "$a" in',
              *(f"    {g}) LIST+=({' '.join(labels)}) ;;" for g, labels in GROUPS.items()),
              '    *) LIST+=("$a") ;;', "  esac", "done",
              f"mkdir -p {q(launch / 'logs')}",
              f'LOG={q(launch / "logs")}/launch_$(date +%m%d_%H%M%S).log',
              'if [ $PARALLEL = 1 ]; then for c in "${LIST[@]}"; do nohup "$SELF" --one "$c" >> "$LOG" 2>&1 & done',
              'else nohup "$SELF" --chain "${LIST[@]}" >> "$LOG" 2>&1 & fi',
              'echo "launched ${LIST[*]} ($([ $PARALLEL = 1 ] && echo parallel || echo one after another)); log: $LOG"']
    launch.mkdir(parents=True, exist_ok=True)
    f = launch / "run_sessions.sh"
    f.write_text("\n".join(lines) + "\n")
    f.chmod(0o755)
    return f


def main() -> None:
    what, args = (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
    if what == "prepare":
        res = {lb: str(prepare(lb)) for lb in args}
    elif what == "commands":
        res = {"script": str(commands())}
    elif what == "serve":
        res = serve()
    elif what == "copy_originals":
        res = copy_originals(args or None)
    else:
        raise SystemExit(__doc__)
    print(json.dumps(res, indent=1, default=list)[:4000])


if __name__ == "__main__":
    main()
