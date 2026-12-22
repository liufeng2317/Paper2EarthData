"""The review stage: after a generation session, a session of another model (Claude Opus, effort high;
the generation runs on codex) reviews the delivered evaluator and delivers a corrected one. It reads the generation session's input and its
delivery (read-only), never the calibration controls, the base product or any score; it writes only its own folder,
`<run>/review/`. The post-hoc measurement then measures both evaluators (release.py).

    python -m examples.00_paper.3_generated_evaluators.scripts.review prompt                  # record the review text (generation/data/task_text_review.json)
    python -m examples.00_paper.3_generated_evaluators.scripts.review prepare <label> ...     # after the generation session has finished"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from ...common.paths import REVIEW_AGENT
from ...common.tools import OFFLINE_CODEX

from .config import DATA
from .session import TASK as GENERATION_TASK
from .session import (_sha, _tree_hashes, landlock_prefix, leaks, linked_inputs, python_of, run_dir, split)

# The review is done by a second model.
ENGINE = "claude"                                      # review_agent in config.yaml
MODEL, EFFORT = REVIEW_AGENT.get("model"), REVIEW_AGENT.get("reasoning_effort")
HOSTS = ("api.anthropic.com",)      # inference only; no OAuth refresh (a refresh in the session would rotate the login)
CREDENTIALS = Path.home() / ".claude" / ".credentials.json"   # the subscription login, used without an API key
OFF_TOOLS = ("WebFetch", "WebSearch", "Workflow", "RemoteTrigger", "CronCreate", "CronDelete", "CronList",
             "ScheduleWakeup", "SendMessage", "ListAgents", "Skill", "EnterWorktree", "ExitWorktree", "ReportFindings")
PROMPT_FILE = DATA / "task_text_review.json"

TASK = """# Review the evaluator of a dataset

Another agent wrote an evaluator that grades reproductions of a published Earth-science dataset. Before it is used, it is reviewed; you are the reviewer, and you deliver the corrected evaluator.

## What you have

Everything is in `input/` and `candidate/`, read-only:

- `input/`: exactly what the author had: the article (`article.md`), the construction request (`request.md`), the reference data (`reference/`, described in `reference/README.md`, with every input the construction agents received in `reference/task_input/`), the scale sheet (`scale.json`) and the Python environment (`ENVIRONMENT.md`).
- `candidate/TASK.md`: the task the author worked from. It defines the scale (S0 to S5), the interface, ceilings, thresholds and independent pairs. Your corrected evaluator must meet it.
- `candidate/output/`: the author's delivery: `evaluate.py` (with any modules it imports) and `REVIEW.md`.

You do not see how the evaluator scored any product other than those you build yourself.

## What to look for, in this order

1. **Exact agreement with one reading of an open point.** The commonest error is a criterion that requires a correct product to agree exactly, or within a tight threshold, with the author's own reading of something the article or the request leaves open: a missing-value mask or a coverage threshold, a set of flags, dates or counts, a recomputed value. For every criterion that requires exact agreement, or that limits what a correct product may contain (missing or undefined values, flags, rejected points), list the readings a careful builder could take: where the article's text and its figures or tables differ, where an estimator, a boundary or a convention is left open, which values the request lets stay missing or forbids filling, and the optional safeguards the request leaves to the builder (build one product without them). Build products by those readings from `input/`, score them with the candidate, and where a correct reading falls below author level, change the criterion so that it requires only what the readings share, with thresholds measured on the products you built. Check every threshold against the value that the authors' product, its rebuild or the candidate's own rebuild of the method reaches: a threshold equal to that value, or within the sampling error of it, leaves no room for another correct reading; set it from the measured spread between readings or from the sampling error instead.
2. **The other rules of `candidate/TASK.md`**: what each level must establish; ceilings (a level above the ceiling has no criterion that decides it); the order of preference for thresholds and their sources; `pairs` and `required`; the interface (it never crashes on a product, it is deterministic, offline, within 2 minutes, and writes nothing outside a temporary folder).
3. **Sensitivity.** After your changes, products that skip, miss or misapply a step of the method, and naive constructions that leave the method out, must still fall below author level. Build such products and check.

Change only what a finding requires; do not add criteria for their own sake. If nothing needs to change, deliver the candidate unchanged.

## What you deliver

Write everything under `output/`:

1. `output/evaluate.py`, with any modules it imports placed next to it: the corrected evaluator, complete and run exactly as the candidate (a copy of the candidate if nothing needs to change).
2. `output/REVIEW.md`: the candidate's review account, updated wherever you changed a criterion, a threshold or a ceiling, so that it describes the evaluator you deliver.
3. `output/FINDINGS.md`: one entry per finding: the criterion, the problem, the readings or products you built and their scores with the candidate and with your version, and the change (or why none was needed).

## Rules

- Work only in this directory: read `input/` and `candidate/`, write `output/` and temporary files.
- Do not use the network.
- Use the `python3` on your PATH; `input/ENVIRONMENT.md` lists its packages.
"""


def review_dir(label: str) -> Path:
    return run_dir(label) / "review"


def record_prompt() -> dict:
    DATA.mkdir(parents=True, exist_ok=True)
    PROMPT_FILE.write_text(json.dumps({"text": TASK, "engine": ENGINE, "model": MODEL, "effort": EFFORT}, indent=1,
                                      ensure_ascii=False) + "\n")
    return {"sha256": _sha(PROMPT_FILE)[:16]}


def api_key() -> str | None:
    """ANTHROPIC_API_KEY: the default way to run the review; without it the subscription login is used."""
    return os.environ.get("ANTHROPIC_API_KEY")


def token_minutes() -> float:
    import time
    o = json.loads(CREDENTIALS.read_text())["claudeAiOauth"]
    return (o["expiresAt"] - time.time() * 1000) / 60000


def login_lasts(minutes: int = 125) -> bool:
    """With an API key always; with the subscription login, when it outlasts a session (the session cannot refresh it)."""
    return bool(api_key()) or token_minutes() >= minutes


def prepare(label: str) -> Path:
    """The review folder: the generation input and delivery, read-only, and an empty output. Without an API key the
    session cannot refresh the subscription login (the refresh host is not reachable), so it must outlast the 2 h limit."""
    case, _ = split(label)
    if not login_lasts():
        raise SystemExit(f"{label}: the Claude login expires in {token_minutes():.0f} min, less than a session may take")
    g, d = run_dir(label), review_dir(label)
    if not (g / "finished").is_file() or not (g / "work" / "output" / "evaluate.py").is_file():
        raise SystemExit(f"{label}: no delivered evaluator to review")
    if (d / "started").exists():
        raise SystemExit(f"{label}: review already started")
    if d.exists():
        subprocess.run(["chmod", "-R", "u+w", str(d)], capture_output=True)
        shutil.rmtree(d)
    work = d / "work"
    (work / "output").mkdir(parents=True)
    (d / "tmp").mkdir()
    (d / "claude_config").mkdir()
    if not api_key():
        (d / "claude_config" / ".credentials.json").symlink_to(CREDENTIALS)   # read-only through Landlock
    shutil.copytree(g / "work" / "input", work / "input", symlinks=True)
    cand = work / "candidate"
    shutil.copytree(g / "work" / "output", cand / "output", ignore=shutil.ignore_patterns("__pycache__"))
    (cand / "TASK.md").write_text(GENERATION_TASK, encoding="utf-8")   # the recorded task text
    subprocess.run(["chmod", "-R", "a-w", str(work / "input"), str(cand)], check=True)
    recorded = json.loads(PROMPT_FILE.read_text()) if PROMPT_FILE.is_file() else {}
    if (recorded.get("text"), recorded.get("engine"), recorded.get("model"), recorded.get("effort")) != (TASK, ENGINE, MODEL, EFFORT):
        raise SystemExit(f"the review text differs from the recorded one in {PROMPT_FILE} (run `prompt` first)")
    (d / "prompt.txt").write_text(TASK, encoding="utf-8")
    leak = leaks(case, work / "input")
    if leak:
        raise SystemExit(f"{label}: review input holds forbidden files: {leak}")
    (d / "prepared.json").write_text(json.dumps({
        "label": label, "case": case, "stage": "review", "prompt_sha256": _sha(d / "prompt.txt"),
        "input_sha256": _tree_hashes(work / "input"), "candidate_sha256": _tree_hashes(cand),
        "linked_inputs": linked_inputs(g), "python": python_of(case), "engine": ENGINE, "model": MODEL,
        "effort": EFFORT}, indent=1) + "\n")
    return d


def claude_binary() -> str:
    """The Claude Code command on PATH, else the one shipped with an editor extension (the newest)."""
    if shutil.which("claude"):
        return str(Path(shutil.which("claude")).resolve())
    found = sorted(Path.home().glob(".*-server/extensions/anthropic.claude-code-*/resources/native-binary/claude"),
                   key=lambda p: p.stat().st_mtime)
    if not found:
        raise SystemExit("no Claude Code binary found")
    return str(found[-1])


def session_command(label: str) -> list[str]:
    """The review session: offline launcher (only the inference API reachable), a clean environment, Landlock to the
    review folder, the Claude Code CLI without web, scheduling, remote or skill tools."""
    case, _ = split(label)
    d = review_dir(label)
    cl = claude_binary()
    env_bin = Path(python_of(case)).parent
    # a clean environment; with an API key, the key alone is passed on (by name: this command is written into a script)
    clean = ["/bin/sh", "-c", 'exec env -i ANTHROPIC_API_KEY="$ANTHROPIC_API_KEY" "$@"', "sh"] if api_key() else ["env", "-i"]
    inner = [*clean, f"PATH={env_bin}:/usr/local/bin:/usr/bin:/bin", f"HOME={d / 'tmp'}", f"TMPDIR={d / 'tmp'}",
             f"CLAUDE_CONFIG_DIR={d / 'claude_config'}", "IS_SANDBOX=1", "LANG=C.UTF-8",
             "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1", "DISABLE_AUTOUPDATER=1",
             # the generation's linked inputs: this command is written into the launch script before the review folder exists
             *landlock_prefix(case, d, (str(Path(cl).parent), *([] if api_key() else [str(CREDENTIALS.resolve())]),
                                               *linked_inputs(run_dir(label))),
                              d / "work"),
             cl, "-p", "--model", MODEL, "--effort", EFFORT, "--output-format", "stream-json", "--verbose",
             "--dangerously-skip-permissions", "--strict-mcp-config", "--no-session-persistence",
             "--disallowedTools", *OFF_TOOLS]
    return [sys.executable, str(OFFLINE_CODEX), "--log", str(d / "connect.log"), "--allow", ",".join(HOSTS),
            "--", *inner]


def usage(d: Path) -> dict:
    """Tokens, cost and turns from the session's result event."""
    ev = d / "events.jsonl"
    for line in reversed(ev.read_text(errors="ignore").splitlines() if ev.is_file() else []):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "result":
            return {"turns": e.get("num_turns"), "seconds": (e.get("duration_ms") or 0) / 1000,
                    "cost_usd": e.get("total_cost_usd"), "usage": e.get("usage"), "status": e.get("subtype"),
                    "is_error": e.get("is_error"), "result": str(e.get("result"))[:200] if e.get("is_error") else None}
    return {}


def main() -> None:
    what, args = sys.argv[1], sys.argv[2:]
    if what == "prompt":
        res = record_prompt()
    elif what == "prepare":
        res = {lb: str(prepare(lb)) for lb in args}
    else:
        raise SystemExit(__doc__)
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
