"""Sessions of the revision loop: labels lp_<case>_<k>, their run folders, the recorded task
texts, the launch script and the run-condition check.

    python -m examples.00_paper.2_reproduction.scripts.session prompts <case> ...          # record the task texts (PROMPTS)
    python -m examples.00_paper.2_reproduction.scripts.session prepare <label> ...
    python -m examples.00_paper.2_reproduction.scripts.session launch <label> ...          # writes launch/run_<labels>.sh
    python -m examples.00_paper.2_reproduction.scripts.session check <label> ...

The inputs, article and contract kit are those of the case's reproduction with the delivery specification; the task
text is that reproduction's text followed by LOOP_TEXT.
"""
from __future__ import annotations

import json
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from ...common.cases import CASES, article, dataset_dir
from ...common.cases import input_view as case_input_view
from ...common.grade import codex_usage
from ...common.launch import CONDA_VARS, DISABLED_FEATURES
from ...common.paths import CODEX, ENVS, codex_login, machine_paths
from ...common.registry import read_json, sha256
from ...common.tasks import CONTRACT_DELIVERABLE, reproduction_task

from ...common import parts
from ...common.tools import LANDLOCK, OFFLINE_CODEX

from paper2earthdata.contract.kit import write_contract_kit
from .config import (BEYOND_STUDY, BUDGET, DATA, EFFORT, GENERATED, LAUNCH, LG_PROMPTS, LG_PROMPTS_BEYOND, LP_PROMPTS, MODEL, ROOT, RUNS, envs,
                     generated_reference)
from .evaluation import input_hashes
from .report import RULES

PROMPTS = {"lp": LP_PROMPTS, "lc": DATA / "task_texts.json", "lg": LG_PROMPTS}


def prompt_file(kind_: str, case: str) -> Path:
    """Where the task texts of a kind are recorded (a generated evaluator beyond the study: their own file)."""
    return LG_PROMPTS_BEYOND if kind_ == "lg" and case in BEYOND_STUDY else PROMPTS[kind_]
CLIENT = Path(__file__).with_name("evaluate_client.py")

LOOP_TEXT = """
## Outside evaluation

An outside evaluation of your product is available in your working directory: `./evaluate`. Run `./evaluate --help` before you use it.
"""
# lc_<case>_<k>: the revision loop on contract run k of the case (rt2_<case>_<k>; run 1 is the first contract run): the
# session starts from that run's delivered product, and call 1 is the evaluation of that product as delivered
CONTINUE_TEXT = """
## Revision with an outside evaluation

An earlier session built the product for this task; it is in `output/deliverables`. An outside evaluation has been made of it: its report is `.evaluate/responses/initial.txt` (call 1). Revise the product where the report shows that it falls short. The outside evaluation is available in your working directory: `./evaluate`. Run `./evaluate --help` before you use it.
"""


def run_dir(label: str) -> Path:
    return RUNS / label


def kind(label: str) -> str:
    return label.split("_", 1)[0]


def split(label: str) -> tuple[str, int]:
    m = re.fullmatch(r"(lp|lc|lg)_(.+)_(\d+)", label)
    if not m or m.group(2) not in (*CASES, *BEYOND_STUDY) or (m.group(1) == "lg" and m.group(2) not in GENERATED) \
            or (m.group(2) in BEYOND_STUDY and m.group(1) != "lg"):          # beyond the study: only with its generated evaluator
        raise SystemExit(f"unknown label {label}")
    return m.group(2), int(m.group(3))


def source_run(label: str) -> Path:
    """The contract run an lc session revises."""
    from ...common import registry
    case, k = split(label)
    return registry.run_dir(f"rt2_{case}_{k}")


def input_view(case: str) -> dict[str, Path]:
    """The case's inputs by name: the input view of the contract runs (study datasets), or the dataset's data/input (beyond the study)."""
    if case in BEYOND_STUDY:
        import os
        return {p.name: Path(os.path.realpath(p)) for p in sorted((dataset_dir(case) / "data" / "input").iterdir())}
    return case_input_view(case)


def prompt(case: str, kind_: str = "lp") -> str:
    if case in BEYOND_STUDY:          # the request with its paths mapped to input/, and the contract paragraph, as in the contract runs
        request = parts.scripts("3_generated_evaluators", "beyond_study").request
        text, left = request(case).rstrip() + "\n" + CONTRACT_DELIVERABLE, []
    else:
        text, left = reproduction_task(case)
    if left:
        raise SystemExit(f"{case}: unmapped absolute paths in the request: {left}")
    return text.rstrip() + "\n" + (CONTINUE_TEXT if kind_ == "lc" else LOOP_TEXT)


def record_prompts(cases: list[str], kind_: str = "lp") -> dict:
    res = {}
    for f in sorted({prompt_file(kind_, c) for c in cases}):
        out = json.loads(f.read_text()) if f.is_file() else {}
        out.update({c: prompt(c, kind_) for c in cases if prompt_file(kind_, c) == f})
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
        res[str(f.relative_to(ROOT))] = {"cases": sorted(out), "sha256": sha256(f)[:16]}
    return res


def prepare(label: str) -> Path:
    case, k = split(label)
    d = run_dir(label)
    if (d / "started").exists():
        raise SystemExit(f"{label}: already started, not prepared again")
    if d.exists():
        subprocess.run(["chmod", "-R", "u+w", str(d)], capture_output=True)
        shutil.rmtree(d)
    work = d / "work"
    (work / "output" / "diagnosis").mkdir(parents=True)
    (work / "input").mkdir()
    for name, loc in input_view(case).items():               # copies, as in the contract runs: the originals stay out of reach
        shutil.copytree(loc, work / "input" / name) if loc.is_dir() else shutil.copy2(loc, work / "input" / name)
    shutil.copy2(article(case), work / "input" / "article.md")
    subprocess.run(["chmod", "-R", "a-w", str(work / "input")], check=True)
    write_contract_kit(work / "contract")
    text = prompt(case, kind(label))
    pf = prompt_file(kind(label), case)
    recorded = json.loads(pf.read_text()).get(case) if pf.is_file() else None
    if text != recorded:
        raise SystemExit(f"{case}: task text differs from the recorded one in {pf} (run `prompts` first)")
    extra = {}
    if kind(label) == "lc":                               # the product of the contract run, as it was delivered
        src = source_run(label) / "work" / "output" / "deliverables"
        if not (src / "workflow").is_dir():
            raise SystemExit(f"{label}: {src} has no product")
        shutil.copytree(src, work / "output" / "deliverables", symlinks=True)
        subprocess.run(["chmod", "-R", "u+w", str(work / "output" / "deliverables")], check=True)
        extra = {"continued_from": f"rt2_{case}_{k}", "source": str(src),
                 "source_files": input_hashes(work / "output" / "deliverables")}
    if kind(label) == "lg":                               # the generated evaluator the service uses
        ev = GENERATED[case]
        extra["evaluator"] = {"dir": str(ev), "reference": str(generated_reference(case)),
                              "evaluate_sha256": sha256(ev / "evaluate.py")}
    (d / "prompt.txt").write_text(text, encoding="utf-8")
    (work / "evaluate").write_text(CLIENT.read_text().replace("__RULES__", RULES))   # the framework's rules
    (work / "evaluate").chmod(0o755)
    (work / ".evaluate" / "requests").mkdir(parents=True)
    (work / ".evaluate" / "responses").mkdir()
    (d / "prepared.json").write_text(json.dumps({
        "label": label, "case": case, "prompt_sha256": sha256(d / "prompt.txt"),
        "article_sha256": sha256(work / "input" / "article.md"), "inputs": sorted(input_view(case)),
        "input_sha256": input_hashes(work / "input"), "code_env": envs(case)[0], "budget": BUDGET,
        "model": MODEL, "effort": EFFORT, **extra}, indent=1) + "\n")
    return d


def session_command(label: str) -> list[str]:
    """The codex session, as every other agent session: offline launcher, the case's code environment on PATH, web search
    and the hosted tools off."""
    case, _ = split(label)
    d = run_dir(label)
    cmd = [CODEX, "exec", "--skip-git-repo-check", "--sandbox", "danger-full-access", "--json", "--ephemeral",
           "--ignore-user-config", "--ignore-rules", "-C", str(d / "work"),
           "-c", f'model="{MODEL}"', "-c", f'model_reasoning_effort="{EFFORT}"', "-c", 'web_search="disabled"']
    for f in DISABLED_FEATURES:
        cmd += ["--disable", f]
    env_bin = ENVS / envs(case)[0] / "bin"
    confine = []
    if kind(label) == "lg":     # Landlock on the session's processes only, no lock on the shared file system
        landlock_py = str(LANDLOCK)
        ro = ["/usr", "/bin", "/sbin", "/lib", "/lib64", "/etc", "/proc", "/sys", str(env_bin.parent),
              str(Path(CODEX).parent), *codex_login()]
        confine = [f"HOME={d / 'tmp'}", str(env_bin / "python"), landlock_py, "--ro", *ro, "--rw", str(d), "/dev", "--"]
    inner = ["env", *(f"-u{v}" for v in CONDA_VARS), f"PATH={env_bin}:/usr/local/bin:/usr/bin:/bin",
             f"TMPDIR={d / 'tmp'}", *confine, *cmd]
    return [sys.executable, str(OFFLINE_CODEX), "--log", str(d / "connect.log"),
            "--codex-home", str(Path.home() / ".codex"), "--", *inner]


def launch_script(labels: list[str]) -> Path:
    """Lock, then per label: start the evaluation service outside the session, run the session, stop the service;
    unlock when every session has ended; then the final checks."""
    py, src = shlex.quote(sys.executable), shlex.quote(str(ROOT))
    LAUNCH.mkdir(parents=True, exist_ok=True)
    name = "run_" + "_".join(labels)
    log = LAUNCH / f"{name}.log"
    q = shlex.quote
    lines = ["#!/bin/bash", f"# generated by examples.00_paper.2_reproduction.scripts.session launch {' '.join(labels)}", "set -u",
             f"cd {q(str(ROOT))}", f"export PYTHONPATH={src}", f"LOG={q(str(log))}",
             'log() { echo "$(date \'+%F %H:%M:%S\') $*" >> "$LOG"; }',
             "one() {", '  case "$1" in']
    for lb in labels:
        case, _ = split(lb)
        d = run_dir(lb)
        lines += [f"    {lb})",
                  f"      [ -e {q(str(d / 'prepared.json'))} ] || {{ log 'not prepared: {lb}'; return; }}",
                  f"      [ -e {q(str(d / 'started'))} ] && {{ log 'already started: {lb}'; return; }}",
                  f"      mkdir -p {q(str(d / 'tmp'))}; rm -f {q(str(d / 'stop'))}",
                  f"      {py} -m examples.00_paper.2_reproduction.scripts.service {q(str(d))} {case}{' --unprivileged' if kind(lb) == 'lg' else ''}"
                  f" > {q(str(d / 'service.log'))} 2>&1 &",
                  "      SVC=$!",
                  *([f"      {py} -m examples.00_paper.2_reproduction.scripts.service {q(str(d))} {case} --initial >> {q(str(d / 'service.log'))} 2>&1"
                     f" || {{ log 'initial evaluation failed: {lb}'; kill $SVC; return; }}"] if kind(lb) == "lc" else []),
                  f"      date -u +%FT%TZ > {q(str(d / 'started'))}; log 'started: {lb}'",
                  "      timeout 10800 " + " ".join(q(c) for c in session_command(lb))   # 3 h at most
                  + f" < {q(str(d / 'prompt.txt'))} > {q(str(d / 'events.jsonl'))} 2> {q(str(d / 'stderr.log'))}",
                  f"      date -u +%FT%TZ > {q(str(d / 'finished'))}; touch {q(str(d / 'stop'))}; wait $SVC",
                  f"      log 'finished: {lb}' ;;"]
    locked = any(kind(lb) != "lg" for lb in labels)      # lg sessions are confined by Landlock instead
    lines += ["  esac", "}",
              *([f"{py} -m examples.00_paper.2_reproduction.scripts.lock lock {','.join(labels)} >> \"$LOG\" 2>&1 || {{ log 'lock failed'; exit 1; }}",
                 "log locked"] if locked else []), "PIDS=()"]
    lines += [f"one {lb} & PIDS+=($!)" for lb in labels]
    lines += ['for p in "${PIDS[@]}"; do wait $p; done',
              *([f"{py} -m examples.00_paper.2_reproduction.scripts.lock unlock >> \"$LOG\" 2>&1 && log unlocked"] if locked else []),
              f"{py} -m examples.00_paper.2_reproduction.scripts.release {' '.join(labels)} >> \"$LOG\" 2>&1 && log 'final checks done'"]
    f = LAUNCH / f"{name}.sh"
    f.write_text("\n".join(lines) + "\n")
    f.chmod(0o755)
    return f


def check(label: str) -> dict:
    """Run conditions (as examples.00_paper.common.grade.check) and the loop's own: calls, diagnoses, no read outside the
    run folder."""
    case, _ = split(label)
    d = run_dir(label)
    if not (d / "started").is_file():
        return {"status": "not run"}
    from .service import calls_done, diagnosis_missing
    prep = read_json(d / "prepared.json", {}) or {}
    log = (d / "connect.log").read_text(errors="ignore").splitlines() if (d / "connect.log").is_file() else []
    tunnels = {ln.split("\t")[2].split()[0] for ln in log if len(ln.split("\t")) >= 3 and ln.split("\t")[1] == "TUNNEL-ALLOW"}
    calls = [c for c in calls_done(d) if c.get("counted")]
    outside = set()
    ev = d / "events.jsonl"
    for line in (ev.read_text().splitlines() if ev.is_file() else []):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        it = e.get("item") or {}
        if e.get("type") == "item.completed" and it.get("type") == "command_execution":
            for m in machine_paths(it.get("command", "")):
                if not m.startswith(str(d)):
                    outside.add(m)
    return {
        "finished": (d / "finished").is_file(),
        "offline": all(any(t.rsplit(":", 1)[0] == h or t.rsplit(":", 1)[0].endswith("." + h)
                           for h in ("chatgpt.com", "api.openai.com", "auth.openai.com")) for t in tunnels),
        "prompt_frozen": prep.get("prompt_sha256") == sha256(d / "prompt.txt")
                         and (d / "prompt.txt").read_text() == json.loads(prompt_file(kind(label), case).read_text())[case],
        "article_frozen": prep.get("article_sha256") == sha256(d / "work" / "input" / "article.md"),
        "inputs_as_prepared": prep.get("input_sha256") == input_hashes(d / "work" / "input"),
        "no_mcp": not (d / "mcp_state").exists(),
        "calls": len(calls),
        # a diagnosis is required before each further call, so not after the last one
        "diagnoses_complete": {c["call"]: not diagnosis_missing(d, c["call"]) for c in calls[:-1]},
        "paths_outside_run": sorted(outside),
        "usage": codex_usage(d),
    }


def main() -> None:
    what, args = sys.argv[1], sys.argv[2:]
    if what == "prompts":                     # prompts [--lc | --lg] <case> ...
        k = "lc" if "--lc" in args else "lg" if "--lg" in args else "lp"
        res = record_prompts([a for a in args if a not in ("--lc", "--lg")], k)
    elif what == "prepare":
        res = {lb: str(prepare(lb)) for lb in args}
    elif what == "launch":
        res = {"script": str(launch_script(args))}
    elif what == "check":
        res = {lb: check(lb) for lb in args}
    else:
        raise SystemExit(__doc__)
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
