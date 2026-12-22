"""The evaluation service of one session. Started by the launch script outside the session, it
watches the run's request folder and answers each request with an evaluation call, until a ``stop`` file appears.

    python -m examples.00_paper.2_reproduction.scripts.service <run dir> <case> [--unprivileged]

Requests: ``work/.evaluate/requests/<id>.json`` (written by the ``evaluate`` client). Responses:
``work/.evaluate/responses/<id>.txt`` (the short report, written last) and ``<id>.json`` (the full whitelisted
report). Every call, accepted or refused, is appended to ``<run>/calls.jsonl``.

Refused without counting: a request beyond the budget, and a request whose previous call has no complete diagnosis
(``output/diagnosis/<k>.md`` with the sections of config.DIAGNOSIS_SECTIONS; the last one from call 2 on).
"""
from __future__ import annotations

import argparse
import json
import re
import time
import traceback
from pathlib import Path

from .config import BUDGET, DIAGNOSIS_SECTIONS
from .evaluation import evaluate_call


def calls_done(run: Path) -> list[dict]:
    f = run / "calls.jsonl"
    return [json.loads(x) for x in f.read_text().splitlines() if x.strip()] if f.is_file() else []


def diagnosis_missing(run: Path, k: int) -> list[str]:
    """Sections missing from the diagnosis of call k (all of them when the file does not exist)."""
    need = DIAGNOSIS_SECTIONS if k >= 2 else DIAGNOSIS_SECTIONS[:-1]
    f = run / "work" / "output" / "diagnosis" / f"{k}.md"
    if not f.is_file():
        return list(need)
    heads = {h.strip().lower() for h in re.findall(r"^#+\s*(.+?)\s*$", f.read_text(errors="replace"), re.M)}
    return [s for s in need if not any(h.startswith(s.lower()) for h in heads)]


def refusal(run: Path, n: int) -> str | None:
    if n >= BUDGET:
        return f"REFUSED: all {BUDGET} evaluation calls have been used. Your product is final; finish the session."
    if n >= 1:
        miss = diagnosis_missing(run, n)
        if miss:
            return (f"REFUSED (not counted): write output/diagnosis/{n}.md for call {n} first; missing sections: "
                    + ", ".join(miss) + ".")
    return None


def _write(resp: Path, rid: str, text: str, full: dict | None) -> None:
    if full is not None:
        (resp / f"{rid}.json").write_text(json.dumps(full, indent=1, default=str) + "\n")
    tmp = resp / f".{rid}.txt"
    tmp.write_text(text)
    tmp.rename(resp / f"{rid}.txt")          # the client waits for this file: written last, atomically


def serve(run: Path, case: str, privileged: bool = True, poll: float = 2.0) -> None:
    ev = run / "work" / ".evaluate"
    req, resp = ev / "requests", ev / "responses"
    resp.mkdir(parents=True, exist_ok=True)
    log = run / "calls.jsonl"
    while True:
        pending = sorted((p for p in req.glob("*.json") if not (resp / f"{p.stem}.txt").exists()),
                         key=lambda p: p.stat().st_mtime) if req.is_dir() else []
        if not pending:
            if (run / "stop").exists():
                return
            time.sleep(poll)
            continue
        p = pending[0]
        rid = p.stem
        done = [c for c in calls_done(run) if c.get("counted")]
        why = refusal(run, len(done))
        if why:
            with log.open("a") as f:
                f.write(json.dumps({"request": rid, "counted": False, "refused": why, "time": time.time()}) + "\n")
            _write(resp, rid, why + "\n", None)
            continue
        k = len(done) + 1
        try:
            rec = evaluate_call(run, case, k, rid, privileged=privileged)
        except Exception:                                   # a harness failure is not the agent's call
            err = traceback.format_exc()[-2000:]
            with log.open("a") as f:
                f.write(json.dumps({"request": rid, "counted": False, "harness_error": err, "time": time.time()}) + "\n")
            _write(resp, rid, "The evaluation failed for a reason outside your product (not counted). "
                              "Call ./evaluate again.\n", None)
            continue
        record(run, rid, rec)


def record(run: Path, rid: str, rec: dict) -> None:
    resp = run / "work" / ".evaluate" / "responses"
    resp.mkdir(parents=True, exist_ok=True)
    with (run / "calls.jsonl").open("a") as f:
        f.write(json.dumps({**{k: v for k, v in rec.items() if k not in ("text", "evaluator_output")},
                            "counted": True, "time": time.time()}, default=str) + "\n")
    _write(resp, rid, rec["text"], {k: v for k, v in rec.items() if k != "text"})


def initial(run: Path, case: str, privileged: bool = True) -> dict:
    """Call 1 of a revision session (lc): the product of the earlier run, evaluated as delivered, before the session."""
    if calls_done(run):
        raise SystemExit(f"{run}: calls already recorded")
    rec = evaluate_call(run, case, 1, "initial", privileged=privileged)
    record(run, "initial", rec)
    return {"call": 1, "score": (rec["layers"].get("science") or {}).get("score")}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("case")
    ap.add_argument("--unprivileged", action="store_true", help="tests on an unlocked tree: no user namespace")
    ap.add_argument("--initial", action="store_true", help="evaluate the product as delivered (call 1 of a revision)")
    a = ap.parse_args()
    if a.initial:
        print(json.dumps(initial(a.run.resolve(), a.case, privileged=not a.unprivileged)))
    else:
        serve(a.run.resolve(), a.case, privileged=not a.unprivileged)


if __name__ == "__main__":
    main()
