"""Isolation of the revision-loop sessions: everything ``isolation`` locks for a session with access to
``paper2earthdata/``, ``examples/00_paper/common/`` and the parts' ``scripts/`` (the evaluation service imports them), plus ``examples/`` (the example product and the experiments) but the sessions' run folders and the
launch folder.

    python -m examples.00_paper.2_reproduction.scripts.lock list|lock <label>[,<label>...]
    python -m examples.00_paper.2_reproduction.scripts.lock unlock

``isolation`` is used read-only: its ``keep`` and ``_no_mcp`` are replaced in memory for this process only, so that its
``targets`` lists what to lock around these run folders. The original modes go to launch/lock_state.json, written as
each change is made, so an interrupted lock can always be undone.
"""
from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path

from ...common import isolation as ld

from .config import LAUNCH, ROOT, RUNS
from .session import run_dir

STATE = LAUNCH / "lock_state.json"


def _keep(labels: list[str]) -> set[Path]:
    need = [LAUNCH, ld.OFFLINE_CODEX, ld.REGENERATION_TEST, ld.CORE, ld.PKG, *ld.PART_SCRIPTS] + [run_dir(lb) for lb in labels]
    return set().union(*(ld._forms(p) for p in need))


def targets(label: str) -> list[Path]:
    labels = label.split(",")
    for lb in labels:
        run_dir(lb)
    ld.keep = lambda _labels: _keep(labels)          # this process only
    ld._no_mcp = lambda _labels: False
    out = list(ld.targets(label))
    keep = _keep(labels)

    def on_way(p: Path) -> bool:
        return any(f in k.parents for f in ld._forms(p) for k in keep)

    def all_but_way(d: Path) -> None:
        for p in sorted(d.iterdir()):
            if ld._forms(p) & keep or p.is_symlink():
                continue
            if p.is_dir() and on_way(p):
                all_but_way(p)
            else:
                out.append(p)
    all_but_way(ROOT / "examples")
    seen, res = set(), []
    for p in out:
        if p.exists() and not p.is_symlink() and p not in seen:
            seen.add(p)
            res.append(p)
    return res


def lock(label: str) -> dict:
    if STATE.exists() or ld.STATE.exists():
        raise SystemExit("a lock is already in place: unlock first")
    st = {"label": label, "changed": [], "failed": [], "links": [], "hidden": []}

    def save() -> None:
        STATE.write_text(json.dumps(st, indent=0) + "\n")
    LAUNCH.mkdir(parents=True, exist_ok=True)
    save()
    try:
        tg = targets(label)                            # listed before any link is removed or folder hidden
        for ln in ld.SHARED_LINKS:
            if ln.is_symlink():
                st["links"].append([str(ln), os.readlink(ln)])
                save()
                ln.unlink()
        for p in tg:
            mode = stat.S_IMODE(p.lstat().st_mode)
            if mode == 0:
                continue
            st["changed"].append([str(p), mode])
            save()
            try:
                os.chmod(p, 0)
            except OSError as exc:
                st["changed"].pop()
                st["failed"].append([str(p), str(exc)])
                save()
        st["hidden"].append([str(RUNS), stat.S_IMODE(RUNS.stat().st_mode)])   # run folders cannot be listed
        save()
        os.chmod(RUNS, 0o111)
    except BaseException:
        unlock()
        raise
    return {"label": label, "changed": len(st["changed"]), "failed": st["failed"]}


def unlock() -> dict:
    if not STATE.exists():
        return {"unlocked": 0}
    st = json.loads(STATE.read_text())
    for d, mode in reversed(st.get("hidden", [])):
        os.chmod(d, mode)
    for p, mode in reversed(st["changed"]):
        os.chmod(p, mode)
    for ln, target in st.get("links", []):
        if not os.path.lexists(ln):
            os.symlink(target, ln)
    STATE.unlink()
    return {"unlocked": len(st["changed"]), "label": st["label"]}


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "list":
        print("\n".join(str(p) for p in targets(sys.argv[2])))
    elif cmd in ("lock", "unlock"):
        print(json.dumps(lock(sys.argv[2]) if cmd == "lock" else unlock(), indent=1))
    else:
        print(__doc__)
