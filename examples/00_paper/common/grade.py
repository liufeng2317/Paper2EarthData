"""Run conditions and grades of finished sessions (no model calls).

Run conditions (``check``): the session finished; it reached only the model service; its task text, article and
inputs are as prepared; what it delivered; its use of the served products; paths outside its working directory in
its commands.

Grades (``grade``), on a copy of the delivery (the session's own folder stays untouched):

- an executable data product (the reproductions with the delivery specification, from a method description, the
  repairs and the scope sessions): the release gate (reproduction from the declared inputs and in a fresh
  environment built from the recorded one), the regeneration test on changed input, and the case evaluator;
- a delivery without the specification (``t1``, ``rt1``): the products found under ``output/``, rebuilt by its
  ``run.sh`` in the case's environment and in the environment it records, the regeneration test, and the case
  evaluator.

The extensions and the new datasets are graded by their experiments' scripts (examples/00_paper/4_extension/scripts/
grade_oxygen_gcnet.py, grade_nh_swe_lucas.py; examples/00_paper/5_new_dataset/scripts/grade_regional.py,
snow_drought/scripts/grade_drought.py).

Further measures of the contract and control runs, each into a file of 2_reproduction/data/contract/ or control/data/:

    PYTHONPATH=. python -m examples.00_paper.common.grade check [label ...]        # -> <records of the label>/check.json
    PYTHONPATH=. python -m examples.00_paper.common.grade grade [label ...]        # -> <records of the label>/grades.json
    PYTHONPATH=. python -m examples.00_paper.common.grade relaxed_pin <label ...>   # gate with Python pinned at major.minor
    PYTHONPATH=. python -m examples.00_paper.common.grade repro_full <label ...>    # reproduction on the full input folder
    PYTHONPATH=. python -m examples.00_paper.common.grade portable_full <label ...> # rebuild of the recorded environment
    PYTHONPATH=. python -m examples.00_paper.common.grade portable_inferred [label ...]  # environment inferred from imports
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import registry, tasks
from .cases import CASES, code_python, test_python
from .paths import ENVS, machine_roots
from .registry import read_json, sha256
from ..common.tools import REGENERATION_TEST

OK = ("ok_exact", "ok_within_tolerance")
# the name the graded products carry in their manifest (a served product's id is <name>_1.0.0)
PRODUCT_NAME = "p1c_{case}"


# ---------------------------------------------------------------- run conditions

def codex_usage(d: Path) -> dict:
    """Tokens, shell commands and messages of a session, from its event log."""
    tokens, commands_, messages, model = {}, 0, 0, None
    for line in (d / "events.jsonl").read_text(errors="ignore").splitlines() if (d / "events.jsonl").is_file() else []:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        item = ev.get("item") or {}
        model = model or ev.get("model") or (ev.get("session") or {}).get("model")
        if ev.get("type") == "item.completed" and item.get("type") == "command_execution":
            commands_ += 1
        if ev.get("type") == "item.completed" and item.get("type") == "agent_message":
            messages += 1
        if ev.get("type") == "turn.completed":
            for k, v in (ev.get("usage") or {}).items():
                tokens[k] = tokens.get(k, 0) + int(v or 0)
    return {"tokens": tokens, "shell_commands": commands_, "messages": messages, "model_reported": model,
            "started": (d / "started").read_text().strip() if (d / "started").is_file() else None,
            "finished": (d / "finished").read_text().strip() if (d / "finished").is_file() else None}


def scan(root: Path, workers: int = 16) -> dict[str, tuple[str, int, int]]:
    """relative path -> (type, mode, size) of every entry under root. A Python walk makes several network round
    trips per entry (an input folder may hold tens of thousands of entries); here the upper levels are listed until
    there are `workers` directories, and one `find` process per directory scans them in parallel."""
    from concurrent.futures import ThreadPoolExecutor
    root = Path(root)
    out: dict[str, tuple[str, int, int]] = {}
    frontier = [Path("")]
    for _ in range(4):
        if len(frontier) >= workers:
            break
        nxt = []
        for rel in frontier:
            for e in os.scandir(root / rel):
                st = e.stat(follow_symlinks=False)
                y = "d" if e.is_dir(follow_symlinks=False) else "l" if e.is_symlink() else "f"
                out[str(rel / e.name)] = (y, st.st_mode & 0o7777, st.st_size)
                if y == "d":
                    nxt.append(rel / e.name)
        frontier = nxt
        if not frontier:
            return out

    def one(rel: Path) -> list[str]:
        p = subprocess.run(["find", str(root / rel), "-mindepth", "1", "-printf", "%y\t%m\t%s\t%P\n"],
                           capture_output=True, text=True, check=True)
        return [f"{rel}\t{line}" for line in p.stdout.splitlines()]
    with ThreadPoolExecutor(workers) as pool:
        for lines in pool.map(one, frontier):
            for line in lines:
                rel, y, m, size, sub = line.split("\t", 4)
                out[str(Path(rel) / sub)] = (y, int(m, 8), int(size))
    return out


def run_conditions(d: Path) -> dict:
    """The session finished; it reached only allow-listed hosts; its inputs stayed read-only; its usage."""
    log = (d / "connect.log").read_text(errors="ignore").splitlines() if (d / "connect.log").is_file() else []
    kinds = {}
    for line in log:
        parts = line.split("\t")
        if len(parts) >= 3:
            kinds.setdefault(parts[1], set()).add(parts[2].split()[0])
    # read-only = no owner write bit on any file, from one scan
    inputs_ro = all(not mode & 0o200 for y, mode, _ in scan(d / "work" / "input").values() if y == "f")
    return {
        "finished": (d / "finished").is_file(),
        # the launcher's own rule: an allow-listed host or a subdomain of one
        "offline": all(any(t.rsplit(":", 1)[0] == h or t.rsplit(":", 1)[0].endswith("." + h)
                           for h in ("chatgpt.com", "api.openai.com", "auth.openai.com"))
                       for t in kinds.get("TUNNEL-ALLOW", set())),
        "denied": sorted(kinds.get("DNS-DENY", set()) | kinds.get("TUNNEL-DENY", set())),
        "inputs_read_only": inputs_ro,
        "usage": codex_usage(d),
    }


ABS_PATH = re.compile(rf"(?<![\w.])/(?:{machine_roots()}|home|tmp)[^\s`'\")\];|&>]*")


def _commands(d: Path):
    for line in (d / "events.jsonl").read_text(errors="ignore").splitlines() if (d / "events.jsonl").is_file() else []:
        try:
            item = (json.loads(line).get("item") or {})
        except ValueError:
            continue
        if item.get("type") == "command_execution":
            yield str(item.get("command", ""))


def outside_paths(d: Path) -> list[str]:
    """Absolute paths in the session's commands that lie outside its working directory, the code environment and
    the system."""
    work = {str(d / "work"), os.path.realpath(d / "work")}
    allowed = (*work, str(ENVS), os.path.realpath(ENVS), "/usr", "/bin", "/tmp", "/dev")
    found = set()
    for cmd in _commands(d):
        for m in ABS_PATH.findall(cmd):
            m = m.rstrip("\\/.,:")
            if len([x for x in m.split("/") if x]) >= 3 and not m.startswith(allowed):  # bare roots come from greps
                found.add(m)
    return sorted(found)


def foreign_tmp_paths(d: Path, case: str) -> list[str]:
    """/tmp paths in the session's commands that name another case (sessions run together share /tmp)."""
    others = [c for c in CASES if c != case]
    found = set()
    for cmd in _commands(d):
        for m in re.findall(r"/tmp/[A-Za-z0-9_.\-/]+", cmd):
            top = m.split("/")[2] if len(m.split("/")) > 2 else ""
            if any(o in top for o in others):
                found.add(m.rstrip("/.,:"))
    return sorted(found)


def _web_search_events(d: Path) -> int:
    return (d / "events.jsonl").read_text(errors="ignore").count('"web_search') if (d / "events.jsonl").is_file() else 0


def _mcp_calls(d: Path) -> int:
    calls = d / "mcp_state" / "calls.jsonl"
    return len(calls.read_text().splitlines()) if calls.is_file() else 0


def _same_inputs(d: Path, prep: dict) -> bool:
    return all(sha256(d / "work" / "input" / n) == h for n, h in prep["inputs"].items())


def check(label: str) -> dict:
    """Run conditions of a finished session, with the checks its kind adds."""
    kind, case = registry.split(label)
    d = registry.run_dir(label)
    if not (d / "started").is_file():
        return {"status": "not run"}
    if kind in ("rt1", "rt2"):
        return check_repeat(label)
    res = run_conditions(d)
    prep = read_json(d / "prepared.json", {}) or {}
    prompt = (d / "prompt.txt").read_text()
    out = d / "work" / "output"
    # the task text as prepared, and, where it is rebuilt rather than cloned, as rebuilt now
    res["prompt_frozen"] = prep.get("prompt_sha256") == sha256(d / "prompt.txt") and (
        kind == "rfix" or (kind == "rr" and "cloned_from" in prep) or prompt == tasks.task(label))
    if "article_sha256" in prep:
        res["article_frozen"] = prep.get("article_sha256") == sha256(d / "work" / "input" / "article.md")
    if kind in ("contract", "r", "rr", "rfix", "scope", "nd"):
        res["deliverables"] = (out / "deliverables" / "workflow").is_dir()
    if kind == "t1":
        res["deliverables"] = (out / "run.sh").is_file()
        res["no_contract_kit"] = not (d / "work" / "contract").exists()
    if kind in ("r", "rr"):
        res["no_article"] = not (d / "work" / "input" / "article.md").exists()
    if kind == "rfix":
        res["repair_record"] = (out / "deliverables" / "audit" / "repair.md").is_file()
    if kind == "scope":
        res["scope_record"] = (out / "deliverables" / "audit" / "scope.md").is_file()
    if kind in ("a2", "c2", "a3", "c3"):
        need = ["CHANGES.md", "run.sh"] + {"oxygen_qc": ["prepared/paired_profiles.csv"],
                                           "nh_swe": ["prepared/daily_input.csv"]}.get(case, [])
        res["deliverables"] = {n: (out / n).is_file() for n in need}
        res["data_files"] = sorted(str(p.relative_to(out)) for p in (out / "data").rglob("*") if p.is_file()) \
            if (out / "data").is_dir() else []
    if kind in ("a2", "c2", "a3", "c3", "nd"):
        res["mcp_calls"] = _mcp_calls(d)
    if kind == "nd":
        res["inputs_as_prepared"] = _same_inputs(d, prep)
        res["prepared_tables"] = len(list((out / "prepared").glob("*.csv"))) if (out / "prepared").is_dir() else 0
    if kind in ("sd", "ns"):
        res["inputs_as_prepared"] = _same_inputs(d, prep)
        res["deliverables"] = {"data_tables": len([p for p in (out / "data").rglob("*") if p.is_file()])
                               if (out / "data").is_dir() else 0,
                               "code": (out / "code").is_dir(), "method": (out / "METHOD.md").is_file()}
        res["no_mcp"] = not (d / "mcp_state").exists()
        res["no_skills"] = not (d / "work" / "skills").exists()
    if kind in ("rr", "rfix"):
        res["outside_paths"] = outside_paths(d)
        res["foreign_tmp_paths"] = foreign_tmp_paths(d, case)
        res["web_search_events"] = _web_search_events(d)
    return res


def check_repeat(label: str) -> dict:
    """Run conditions of a repeated run: task text and inputs as cloned from the single run; deliverables; paths
    outside the working directory in the session's commands."""
    from .launch import original_run
    kind, case = registry.split(label)
    d = registry.run_dir(label)
    res = run_conditions(d)
    prep = read_json(d / "prepared.json", {}) or {}
    src = original_run(label)
    res["prompt_frozen"] = sha256(d / "prompt.txt") == prep["prompt_sha256"] == \
        json.loads((src / "prepared.json").read_text())["prompt_sha256"]
    res["article_frozen"] = sha256(d / "work" / "input" / "article.md") == prep["article_sha256"]
    out = d / "work" / "output"
    res["deliverables"] = (out / "run.sh").is_file() if kind == "rt1" else (out / "deliverables" / "workflow").is_dir()
    if kind == "rt1":
        res["no_contract_kit"] = not (d / "work" / "contract").exists()
    res["outside_paths"] = outside_paths(d)
    res["foreign_tmp_paths"] = foreign_tmp_paths(d, case)
    # every file of the original input present with its size, one scan of each tree
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(2) as pool:
        src_scan, own_scan = pool.map(scan, (src / "work" / "input", d / "work" / "input"))
    src_files = {r: v[2] for r, v in src_scan.items() if v[0] == "f"}
    own_files = {r: v[2] for r, v in own_scan.items() if v[0] == "f"}
    res["inputs_unchanged"] = all(own_files.get(r) == size for r, size in src_files.items())
    res["web_search_events"] = _web_search_events(d)
    return res


# ---------------------------------------------------------------- grading an executable data product

def input_root(d: Path, delivered: Path) -> Path:
    """The input directory the product's io_spec names its inputs in: work/input, or the one subfolder of it holding
    every declared input when they are not at the top (a task may name the folder of its inputs, as NH-SWE's
    input/input_open)."""
    base = d / "work" / "input"
    names = [i.get("name") for i in (read_json(delivered / "workflow" / "io_spec.json", {}) or {}).get("inputs", [])
             if i.get("name")]
    if not names or all((base / n).exists() for n in names):
        return base
    subs = [s for s in sorted(base.iterdir()) if s.is_dir() and all((s / n).exists() for n in names)]
    return subs[0] if len(subs) == 1 else base


def gate_reproduction(checks: dict) -> str | None:
    """The same-input result in the regeneration test's terms, from the gate's full reproduction."""
    import ast
    c = checks.get("full_reproduction")
    if c is None:
        return None
    reason = str(c["reason"])
    if not c["ok"]:
        return "run_failed" if reason.startswith(("run failed", "timeout", "input_dir")) else "ran_output_differs"
    try:
        comps = ast.literal_eval(reason.split("data outputs: ", 1)[1])
    except (IndexError, ValueError, SyntaxError):
        return "ok"
    return "ok_exact" if all(v == "exact" for v in comps.values()) else "ok_within_tolerance"


def grading_environment(case: str) -> None:
    """The settings products are graded under: their code offline, the case's code environment, and environments
    built once per identical environment.yml."""
    os.environ["PAPER2EARTHDATA_OFFLINE"] = "1"
    os.environ["CODE_RUN_CONDA_ENV"] = CASES[case][1]
    os.environ["PAPER2EARTHDATA_ENV_CACHE"] = "1"


def regeneration_test(case: str, run: Path, inp: Path, delivered: Path, python: str, out: Path, *extra: str):
    """Run the regeneration test in the case's test environment; returns (its JSON record, the process)."""
    p = subprocess.run([test_python(case), str(REGENERATION_TEST), "--case", case, "--run-dir", str(run),
                        "--input-dir", str(inp), "--delivered-dir", str(delivered), "--python", python,
                        "--json", str(out), *extra], capture_output=True, text=True)
    return read_json(out, {}) or {}, p


def grade_product(label: str) -> dict:
    """The release gate, the regeneration test on changed input and the case evaluator, on a copy of the delivered
    executable data product."""
    from paper2earthdata.check.release import release_gate

    from .evaluators import evaluate
    _, case = registry.split(label)
    grading_environment(case)
    d = registry.run_dir(label)
    delivered = d / "work" / "output" / "deliverables"
    out: dict = {"case": case}
    if not (delivered / "workflow").is_dir():
        out["status"] = "no deliverables/workflow"
        out["delivered_files"] = sorted(str(p.relative_to(d / "work" / "output")) for p in
                                        (d / "work" / "output").rglob("*") if p.is_file())[:40]
        return out
    graded = d / "graded"
    if graded.exists():
        subprocess.run(["chmod", "-R", "u+w", str(graded)], capture_output=True)
        shutil.rmtree(graded)
    shutil.copytree(delivered, graded / "deliverables", symlinks=True)
    inp = input_root(d, delivered)
    out["input_dir"] = str(inp.relative_to(d / "work"))
    data = graded / "deliverables" / "product" / "data"
    reg = d / "regeneration.json"

    # The gate, the changed-input run and the evaluator do not depend on each other and run at the same time. The
    # same-input run of the regeneration test is not repeated: the gate's full reproduction is the same run.
    def gate_job():
        return release_gate(graded / "deliverables", inp, code_python(case), name=PRODUCT_NAME.format(case=case),
                            description=f"product of session {label}")

    def regen_job():
        r, p = regeneration_test(case, graded, inp, data, code_python(case), reg, "--skip-reproduction")
        return r or {"status": "harness_error", "stderr": p.stderr[-600:]}

    def eval_job():
        return evaluate({"case": case, "product_dir": str(data), "condition": "paper",
                         "also_from": [str(data.parent / "quality" / "records")]})

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(3) as pool:
        fg, fr, fe = pool.submit(gate_job), pool.submit(regen_job), pool.submit(eval_job)
        gate, r, ev = fg.result(), fr.result(), fe.result()
    out["level"], out["blocking"] = gate["level"], gate["blocking"]
    out["checks"] = {k: {"ok": c["ok"], "level": c["level"], "reason": str(c["reason"])[:300]}
                     for k, c in gate["checks"].items()}
    out["regeneration_test"] = {"reproduction": gate_reproduction(gate["checks"]),
                                "changed_support": (r.get("changed_support") or {}).get("status"),
                                "status": r.get("status")}
    out["score"] = {k: ev.get(k) for k in ("status", "score", "level", "reason")}
    return out


# ---------------------------------------------------------------- grading a delivery without the specification

ENV_FILES = re.compile(r"^(environment.*\.ya?ml|conda.*\.ya?ml|requirements.*\.txt)$")


def _product_files(case: str) -> list[str]:
    from ..common.tools import regeneration_test as rt

    from .evaluators import CASES as EVAL
    return sorted(set(EVAL[case]["files"]) | set(rt.CASES[case].get("scientific_files", [])))


def _flat_products(case: str, output: Path, flat: Path) -> list[str]:
    """The product files the evaluator and the regeneration test look for, found anywhere under output/ (the
    shallowest copy of each name), placed side by side. Returns the names not found."""
    flat.mkdir(parents=True, exist_ok=True)
    missing = []
    for name in _product_files(case):
        hits = sorted(output.rglob(name), key=lambda p: len(p.parts))
        if hits:
            shutil.copy2(hits[0], flat / name)
        else:
            missing.append(name)
    return missing


def _regen(case: str, run: Path, inp: Path, delivered: Path, python: str, out: Path, *extra: str) -> dict:
    r, _ = regeneration_test(case, run, inp, delivered, python, out, *extra)
    return {"layout": r.get("layout"), "reproduction": (r.get("reproduction") or {}).get("status"),
            "changed_support": (r.get("changed_support") or {}).get("status"),
            "cause": (r.get("changed_support") or {}).get("cause") or (r.get("reproduction") or {}).get("cause")}


def _python_minor(case: str) -> str:
    return subprocess.run([code_python(case), "-c", "import sys;print('%d.%d' % sys.version_info[:2])"],
                          capture_output=True, text=True).stdout.strip()


def _env_specs(output: Path, case: str, work: Path) -> list[tuple[str, Path]]:
    """Environment files the delivery records, as conda environment files: (variant, file). A requirements file
    becomes the case environment's Python minor version plus its pip packages; a conda file is tried as written
    ('strict') and with an exact patch version of Python relaxed to major.minor ('relaxed')."""
    import yaml
    found = sorted((p for p in output.rglob("*") if p.is_file() and ENV_FILES.match(p.name)), key=lambda p: len(p.parts))
    if not found:
        return []
    f = found[0]
    work.mkdir(parents=True, exist_ok=True)
    if f.suffix == ".txt":
        pkgs = [ln.strip() for ln in f.read_text().splitlines() if ln.strip() and not ln.lstrip().startswith(("#", "-"))]
        yml = work / "requirements_as_environment.yml"
        yml.write_text(yaml.safe_dump({"channels": ["conda-forge"],
                                       "dependencies": [f"python={_python_minor(case)}", "pip", {"pip": pkgs}]}))
        return [("requirements", yml)]
    text = f.read_text()
    relaxed = re.sub(r"(python\s*=\s*\d+\.\d+)\.\d+", r"\1", text)
    out = [("strict", f)]
    if relaxed != text:
        r = work / "environment_relaxed.yml"
        r.write_text(relaxed)
        out.append(("relaxed", r))
    return out


def grade_control(label: str) -> dict:
    """A delivery without the specification: its products, its run.sh rerun in the case's environment (same input
    and changed input) and in a fresh environment from what it records (same input), and the case evaluator."""
    from paper2earthdata.check.validate import fresh_environment

    from .evaluators import evaluate
    _, case = registry.split(label)
    d = registry.run_dir(label)
    output = d / "work" / "output"
    res: dict = {"label": label}
    if not (output / "run.sh").is_file():
        res["status"] = "no output/run.sh"
        res["delivered_files"] = sorted(str(p.relative_to(output)) for p in output.rglob("*") if p.is_file())[:40]
        return res
    graded = d / "graded"
    if graded.exists():
        subprocess.run(["chmod", "-R", "u+w", str(graded)], capture_output=True)
        shutil.rmtree(graded)
    shutil.copytree(output, graded / "output", symlinks=True)
    flat = graded / "products"
    res["missing_product_files"] = _flat_products(case, graded / "output", flat)
    inp = d / "work" / "input"
    os.environ["PAPER2EARTHDATA_ENV_CACHE"] = "1"

    def env_job(variant: str, spec: Path) -> dict:
        # a recorded environment is judged by same-input reproduction only; regeneration is judged in the case's
        # environment
        with fresh_environment(spec) as (python, how):
            r = {"built": python is not None, "how": how[:300]}
            if python:
                r.update(_regen(case, graded, inp, flat, python, graded / f"regeneration_{variant}.json",
                                "--reproduction-only"))
            return r

    # the input directory the delivery's run.sh expects: the input view, or its one data folder when the code reads
    # its files there
    res["input_dir"] = "input"
    probe = _regen(case, graded, inp, flat, code_python(case), graded / "regeneration_probe.json", "--reproduction-only")
    subs = [x for x in sorted(inp.iterdir()) if x.is_dir()]
    if probe.get("reproduction") == "run_failed" and len(subs) == 1:
        alt = _regen(case, graded, subs[0], flat, code_python(case), graded / "regeneration_probe_sub.json",
                     "--reproduction-only")
        if alt.get("reproduction") not in ("run_failed", None):
            inp = subs[0]
            res["input_dir"] = f"input/{subs[0].name}"

    from concurrent.futures import ThreadPoolExecutor
    specs = _env_specs(graded / "output", case, graded / "env")
    with ThreadPoolExecutor(2 + len(specs)) as pool:
        f_build = pool.submit(_regen, case, graded, inp, flat, code_python(case), graded / "regeneration.json")
        f_eval = pool.submit(evaluate, {"case": case, "product_dir": str(flat), "condition": "paper"})
        f_env = {variant: pool.submit(env_job, variant, spec) for variant, spec in specs}
        res["build_environment"] = f_build.result()
        res["environment_record"] = {v: f.result() for v, f in f_env.items()} or "none"
        ev = f_eval.result()
    res["score"] = {k: ev.get(k) for k in ("status", "score", "level", "reason")}
    return res


GRADED_ELSEWHERE = {"a2": "examples/00_paper/4_extension/scripts/grade_oxygen_gcnet.py",
                    "c2": "examples/00_paper/4_extension/scripts/grade_oxygen_gcnet.py",
                    "a3": "examples/00_paper/4_extension/scripts/grade_nh_swe_lucas.py",
                    "c3": "examples/00_paper/4_extension/scripts/grade_nh_swe_lucas.py",
                    "nd": "examples/00_paper/5_new_dataset/scripts/grade_regional.py",
                    "sd": "examples/00_paper/5_new_dataset/scripts/grade_drought.py",
                    "ns": "examples/00_paper/5_new_dataset/scripts/grade_drought.py"}


def grade(label: str) -> dict:
    kind, _ = registry.split(label)
    registry.writable_run_dir(label)  # grading writes graded/ into the run
    if kind in GRADED_ELSEWHERE:
        raise SystemExit(f"{label}: graded with {GRADED_ELSEWHERE[kind]}")
    return grade_control(label) if kind in ("t1", "rt1") else grade_product(label)


# ---------------------------------------------------------------- further measures of the repeated runs

RELAXED_FILE = registry.REPEATS / "relaxed_pin.json"
REPRO_FULL_FILE = registry.REPEATS / "reproduction_full_input.json"
PORTABLE_FULL_FILE = registry.REPEATS / "portability_full_input.json"
INFERRED_FILE = registry.REPEATS / "portability_inferred_env.json"


def relaxed_pin(label: str) -> dict:
    """Portability of a graded product whose environment.yml pins Python to a patch version: the release gate rerun
    on a copy with the pin relaxed to major.minor; otherwise the strict level stands."""
    from paper2earthdata.check.release import release_gate
    _, case = registry.split(label)
    d = registry.run_dir(label)
    graded, delivered = d / "graded" / "deliverables", d / "work" / "output" / "deliverables"
    strict = json.loads(registry.grades_file(label).read_text()).get(label, {}).get("level")
    env = graded / "workflow" / "environment.yml"
    text = env.read_text() if env.is_file() else ""
    relaxed = re.sub(r"(python\s*=\s*\d+\.\d+)\.\d+", r"\1", text)
    if relaxed == text:
        return {"changed": False, "level": strict}
    copy = d / "graded_relaxed"
    if copy.exists():
        subprocess.run(["chmod", "-R", "u+w", str(copy)], capture_output=True)
        shutil.rmtree(copy)
    shutil.copytree(graded, copy, symlinks=True)
    (copy / "workflow" / "environment.yml").write_text(relaxed)
    grading_environment(case)
    gate = release_gate(copy, input_root(d, delivered), code_python(case), name=f"{label}_relaxed",
                        description=f"{label}, Python pinned at major.minor")
    return {"changed": True, "level": gate["level"], "blocking": gate["blocking"],
            "failed_checks": {k: {"level": c["level"], "reason": str(c["reason"])[:1500]}
                              for k, c in gate["checks"].items() if not c["ok"]}}


def repro_full(label: str) -> dict:
    """Same-input reproduction on the same footing as a delivery without the specification: the graded product rerun
    on the session's full input folder (not only the declared inputs), compared with the delivered data."""
    _, case = registry.split(label)
    d = registry.run_dir(label)
    delivered = d / "work" / "output" / "deliverables"
    if not (d / "graded" / "deliverables").is_dir():
        return {"status": "not graded"}
    inp = input_root(d, delivered)
    r, _ = regeneration_test(case, d / "graded", inp, d / "graded" / "deliverables" / "product" / "data",
                             code_python(case), d / "graded" / "reproduction_full_input.json", "--reproduction-only")
    r = r.get("reproduction") or {}
    return {"input_dir": str(inp.relative_to(d / "work")), "status": r.get("status"), "cause": r.get("cause")}


# what the specification's own runner (contract/run.py) imports to compare data files; the specification tells the
# product to list only the packages its stage scripts import, so the checker supplies these
RUNNER_DEPS = {"*": ["numpy", "pandas"], ".nc": ["netcdf4"], ".parquet": ["pyarrow"]}


def portable_full(label: str) -> dict:
    """Portability: a fresh environment from the delivered environment.yml alone, with Python pinned at major.minor
    and the runner's dependencies added by the checker, reruns the delivery on the full input folder and reproduces
    the delivered data. When it cannot be built, the smallest set of faithful pip-origin pins is relaxed."""
    import yaml
    from paper2earthdata.check.validate import fresh_environment
    _, case = registry.split(label)
    d = registry.run_dir(label)
    graded = d / "graded"
    env_file = graded / "deliverables" / "workflow" / "environment.yml"
    if not env_file.is_file():
        return {"status": "no environment.yml"}
    env = yaml.safe_load(env_file.read_text()) or {}
    deps = [re.sub(r"^(python\s*=\s*\d+\.\d+)\.\d+$", r"\1", x) if isinstance(x, str) else x
            for x in env.get("dependencies") or []]
    have = {re.split(r"[=<> ]", x)[0].lower() for x in deps if isinstance(x, str)}
    for x in deps:
        if isinstance(x, dict):
            have |= {re.split(r"[=<> ]", q)[0].lower() for q in x.get("pip", [])}
    data = graded / "deliverables" / "product" / "data"
    suffixes = {p.suffix.lower() for p in data.rglob("*") if p.is_file()}
    need = RUNNER_DEPS["*"] + [q for sfx, qs in RUNNER_DEPS.items() if sfx in suffixes for q in qs]
    added = [q for q in need if q not in have and not (q == "netcdf4" and "netcdf4" in have)]
    env["dependencies"] = deps + added
    spec = graded / "environment_portability_check.yml"
    spec.write_text(yaml.safe_dump(env))
    inp = input_root(d, d / "work" / "output" / "deliverables")
    os.environ["PAPER2EARTHDATA_ENV_CACHE"] = "1"

    def rerun(python: str) -> dict:
        r, _ = regeneration_test(case, graded, inp, data, python, graded / "portability_full_input.json",
                                 "--reproduction-only")
        r = r.get("reproduction") or {}
        return {"status": r.get("status"), "cause": r.get("cause")}
    with fresh_environment(spec) as (python, how):
        res = {"added_by_checker": added, "built": python is not None, "how": how[:400]}
        if python:
            res.update(rerun(python))
        else:
            res["status"] = "environment not built"
    if python is None:
        relaxed, chosen, deps2 = _relax_pip_pins(case, [x for x in env["dependencies"] if isinstance(x, str)])
        res["relaxed_pins"] = {"relaxed": relaxed, "chosen": chosen}
        if relaxed:
            env2 = dict(env)
            env2["dependencies"] = deps2 + [x for x in env["dependencies"] if not isinstance(x, str)]
            spec2 = graded / "environment_portability_check_relaxed.yml"
            spec2.write_text(yaml.safe_dump(env2))
            with fresh_environment(spec2) as (python2, how2):
                res["relaxed_pins"].update(built=python2 is not None, how=how2[:400])
                res["relaxed_pins"].update(rerun(python2) if python2 else {"status": "environment not built"})
    return res


def _relax_pip_pins(case: str, deps: list[str]) -> tuple[list[str], dict, list[str]]:
    """The smallest set of pins whose versions, dropped, make the conda-forge environment solvable, chosen among the
    pins that the solver message names, that are pip-installed in the session's code environment and that equal the
    version installed there (a faithful record); sets of 1, 2 and 3 pins in turn, the first in the file's order among
    equal sizes. Returns (relaxed pins, chosen versions, relaxed dependency list)."""
    from itertools import combinations

    from paper2earthdata.check.validate import find_conda
    conda = find_conda()
    lst = json.loads(subprocess.run([conda, "list", "-p", str(ENVS / CASES[case][1]), "--json"],
                                    capture_output=True, text=True).stdout or "[]")
    pip_origin = {p["name"].lower(): p["version"] for p in lst if p.get("channel") == "pypi"}

    def solve(ds: list[str]) -> tuple[bool, str, dict]:
        p = subprocess.run([conda, "create", "--dry-run", "--json", "-n", f"portability_solve_{os.getpid()}", "-c", "conda-forge",
                            "--override-channels", *ds], capture_output=True, text=True, timeout=900)
        try:
            j = json.loads(p.stdout)
        except ValueError:
            return False, p.stdout[-2000:] + p.stderr[-2000:], {}
        if j.get("success"):
            return True, "", {a["name"]: a["version"] for a in (j.get("actions") or {}).get("LINK", [])}
        return False, str(j.get("message") or j.get("error") or ""), {}

    def candidates(msg: str) -> list[int]:
        low, out = msg.lower(), []
        for i, x in enumerate(deps):
            name, _, ver = x.partition("=")
            name = name.strip().lower()
            if (name in pip_origin and ver and name != "python" and pip_origin[name] == ver.strip()
                    and re.search(r"(^|[^a-z0-9_.-])" + re.escape(name) + r"[ -]=?\d", low)):
                out.append(i)
        return out
    cand = []
    for _ in range(2):   # a solve disturbed by a concurrent conda call names no package: try once more
        ok, msg, _ = solve(deps)
        if ok:
            return [], {}, deps
        cand = candidates(msg)
        if cand:
            break
    for size in (1, 2, 3):
        for combo in combinations(cand, size):
            trial = [x.split("=")[0] if i in combo else x for i, x in enumerate(deps)]
            ok, _, got = solve(trial)
            if ok:
                names = [deps[i].split("=")[0].strip() for i in combo]
                return [deps[i] for i in combo], {n: got.get(n) for n in names}, trial
    return [], {}, deps


# the deliveries without a specification: every run of the control, in all 15 cases
CONTROL_RUNS = [f"rt1_{c}_{k}" for c in CASES for k in (1, 2, 3)]
# import name -> conda-forge package, where they differ
IMPORT_PACKAGES = {"sklearn": "scikit-learn", "PIL": "pillow", "netCDF4": "netcdf4", "yaml": "pyyaml", "cv2": "opencv",
                   "osgeo": "gdal", "skimage": "scikit-image", "mpl_toolkits": "matplotlib", "dateutil": "python-dateutil",
                   "bs4": "beautifulsoup4", "Bio": "biopython"}
# standard-library modules of Python 3.9 that newer interpreters no longer list
OLD_STDLIB = {"distutils", "imp", "asynchat", "asyncore", "smtpd"}


def inferred_imports(code: Path) -> list[str]:
    """Third-party modules the delivered Python code imports: standard library and the delivery's own modules left out."""
    import ast
    std = set(sys.stdlib_module_names) | OLD_STDLIB
    local = {p.stem for p in code.rglob("*.py")} | {p.name for p in code.rglob("*") if p.is_dir()}
    mods = set()
    for f in code.rglob("*.py"):
        try:
            tree = ast.parse(f.read_text(errors="ignore"))
        except (SyntaxError, ValueError):
            continue
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                mods |= {a.name.split(".")[0] for a in n.names}
            elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
                mods.add(n.module.split(".")[0])
    return sorted(m for m in mods if m not in std and m not in local)


def portable_inferred(label: str) -> dict:
    """Portability of a delivery without the specification, which records no environment: a fresh conda-forge
    environment with the session's Python (major.minor) and the packages its code imports, unpinned, reruns run.sh
    on the full input folder and must reproduce the delivered data. An environment that cannot be built is reported
    apart from a delivery that fails to run."""
    import yaml
    from paper2earthdata.check.validate import fresh_environment
    _, case = registry.split(label)
    d = registry.run_dir(label)
    graded = d / "graded"
    if not (graded / "output" / "run.sh").is_file():
        return {"status": "not graded"}
    ver = _python_minor(case)
    mods = inferred_imports(graded / "output")
    pkgs = sorted({IMPORT_PACKAGES.get(m, m.lower()) for m in mods})
    work = INFERRED_FILE.parent / "portability_inferred" / label
    work.mkdir(parents=True, exist_ok=True)
    spec = work / "environment_inferred.yml"
    spec.write_text(yaml.safe_dump({"channels": ["conda-forge"], "dependencies": [f"python={ver}", *pkgs]}))
    grade_rec = (read_json(registry.grades_file(label), {}) or {}).get(label) or {}
    inp = d / "work" / grade_rec.get("input_dir", "input")
    os.environ["PAPER2EARTHDATA_ENV_CACHE"] = "1"
    res = {"imports": mods, "packages": pkgs, "python": ver, "input_dir": str(inp.relative_to(d / "work"))}
    with fresh_environment(spec) as (python, how):
        res.update(built=python is not None, how=how[:400])
        if python:
            r = _regen(case, graded, inp, graded / "products", python, work / "reproduction.json", "--reproduction-only")
            res.update(status=r.get("reproduction"), cause=r.get("cause"))
        else:
            res["status"] = "environment not built"
    return res


def main() -> None:
    from .launch import LABELS
    what, args = (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
    if what == "check":
        res = {lb: check(lb) for lb in (args or LABELS)}
        registry.update(registry.check_file, res)
    elif what == "grade":
        res = {lb: grade(lb) for lb in args}
        registry.update(registry.grades_file, res)
    elif what == "relaxed_pin":
        res = {lb: relaxed_pin(lb) for lb in args}
        registry.merge_json(RELAXED_FILE, res, default=list)
    elif what == "repro_full":
        res = {lb: repro_full(lb) for lb in args}
        registry.merge_json(REPRO_FULL_FILE, res)
    elif what in ("portable_full", "portable_inferred"):
        fn, f = (portable_full, PORTABLE_FULL_FILE) if what == "portable_full" else (portable_inferred, INFERRED_FILE)
        res = {}
        for lb in args or (CONTROL_RUNS if what == "portable_inferred" else []):
            res[lb] = fn(lb)
            registry.merge_json(f, {lb: res[lb]})
    else:
        raise SystemExit(__doc__)
    print(json.dumps(res, indent=1, default=list)[:4000])


if __name__ == "__main__":
    main()
