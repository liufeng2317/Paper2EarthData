"""Isolation of the generation sessions: everything ``isolation`` locks for a session without the products
server (``paper2earthdata/``, ``examples/00_paper/common/`` and the parts' ``scripts/`` but the way to the offline launcher, ``cases/`` with every hand-written evaluator and reference,
``examples/`` (the example product and the experiments) but the run folders and the launch folder, EarthDataBench), plus the control files on
the data disk.

    python -m examples.00_paper.3_generated_evaluators.scripts.lock list|lock <label>[,<label>...]
    python -m examples.00_paper.3_generated_evaluators.scripts.lock unlock

``isolation`` is used read-only: its ``keep`` and ``_no_mcp`` are replaced in memory for this process only. The
original modes go to launch/lock_state.json as each change is made, so an interrupted lock can always be undone."""
from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path

from ...common import isolation as ld

from .config import CONTROL_FILES, DEV, RUNS
from .session import LAUNCH, run_dir

STATE = LAUNCH / "lock_state.json"


def _keep(labels: list[str]) -> set[Path]:
    need = [LAUNCH, ld.OFFLINE_CODEX] + [run_dir(lb) for lb in labels]
    return set().union(*(ld._forms(p) for p in need))


def targets(label: str) -> list[Path]:
    labels = label.split(",")
    for lb in labels:
        run_dir(lb)
    ld.keep = lambda _labels: _keep(labels)          # this process only
    ld._no_mcp = lambda _labels: True                # no products server: the code is locked but the way to the launcher
    out = list(ld.targets(label))
    out.append(CONTROL_FILES)                        # calibration and held-out controls (data disk)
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
        tg = targets(label)                          # listed before any link is removed or folder hidden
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
        for d in {run_dir(lb).parent for lb in label.split(",")}:   # run folders of a batch cannot be listed
            st["hidden"].append([str(d), stat.S_IMODE(d.stat().st_mode)])
            save()
            os.chmod(d, 0o111)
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
