"""Make the sensitive parts of the project unreadable to a session for the duration of its run.

The offline launcher isolates the network only, so isolation is done with permissions: a session runs as the same
user but with every capability dropped, so a mode-000 path is unreadable to it. An explicit list is locked:

- in this repository: the example product, the other sessions' run directories and every experiment's records (grades, checks, task texts,
  references, new data, graders), the cases (task texts, evaluators, references), the method guides, the git
  directory, the regeneration test and the evaluator calls (examples/00_paper/common/evaluators/);
- outside it: the folders listed in PAPER2EARTHDATA_LOCK_EXTRA (separated by ":"), for example where run folders or
  reference data are kept behind links; links listed in PAPER2EARTHDATA_LOCK_LINKS that point into a shared tree that
  cannot be locked are removed for the duration and recreated by unlock;
- the folders holding the sessions' run directories: traverse-only (mode 111) for the duration, so that sessions run
  together cannot list each other's run directories.

What a session needs stays readable: its own run directory, the served products and their original inputs (the
session's MCP server reads them), paper2earthdata/, examples/00_paper/common/ and the parts' scripts/ (the server's code and the
experiment code). Sessions without the products server (NO_MCP kinds: the snow drought index without method guides) keep
only their run directory and the launcher. The method guides are locked for every session (a session given guides has its own
copy). A directory on the way to one of these is not locked itself; its other entries are.

    PYTHONPATH=. python -m examples.00_paper.common.isolation list <label>               # what would be locked
    PYTHONPATH=. python -m examples.00_paper.common.isolation lock <label>[,<label>...]  # every original mode -> examples/00_paper/launch/lock_state.json
    PYTHONPATH=. python -m examples.00_paper.common.isolation unlock                     # restores them (in reverse order)
"""
from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path

from . import registry
from .paths import CORE, DATASETS, EVALUATORS, EXPERIMENTS, PART_SCRIPTS, PKG, ROOT, get_list
from ..common.tools import OFFLINE_CODEX, REGENERATION_TEST

STATE = registry.LAUNCH / "lock_state.json"
SERVED = registry.PREPARATION / "served"
SERVED_JSON = registry.PREPARATION / "served.json"
EXTRA = get_list("lock_extra")                  # folders outside the repository, locked but on the way
SHARED_LINKS = tuple(get_list("lock_links"))     # links into shared trees: removed for the duration
OWN_ROOTS = tuple(Path(os.path.realpath(r)) for r in (ROOT, *EXTRA))


def _own(p: Path) -> bool:
    r = Path(os.path.realpath(p))
    return any(r == o or o in r.parents for o in OWN_ROOTS)


def _real(p: Path) -> Path:
    return Path(os.path.realpath(p))


def _forms(p: Path) -> set[Path]:
    """A path as written (absolute, links not resolved) and resolved: a session reaches a run kept elsewhere through
    its link here, so the folders on both ways must stay open."""
    return {Path(os.path.abspath(p)), _real(p)}


NO_MCP = ("ns",)  # session kinds that get neither the products server nor the code


def _no_mcp(labels: list[str]) -> bool:
    return all(registry.kind(lb) in NO_MCP for lb in labels)


def keep(labels: list[str]) -> set[Path]:
    """The paths the session needs, in both forms."""
    need = [registry.LAUNCH, OFFLINE_CODEX]
    if not _no_mcp(labels):
        served = json.loads(SERVED_JSON.read_text())
        served_inputs = [Path(e["input_dir"]) for e in served.values() if e.get("input_dir")]
        # files the served inputs link to (an input archive may be a link into another tree)
        need += served_inputs + [t for d in served_inputs for t in _input_link_targets(d)]
        need += [SERVED, CORE, PKG, *PART_SCRIPTS]
    need += [registry.run_dir(lb) for lb in labels]
    need += [t for lb in labels for t in _input_link_targets(registry.run_dir(lb) / "work" / "input")]
    return set().union(*(_forms(p) for p in need))


def _input_link_targets(inp: Path, depth: int = 2) -> list[Path]:
    """Real targets of the links in a session's input folder (top two levels): an input file linked into another
    tree must stay readable."""
    out = []
    if depth < 0 or not inp.is_dir():
        return out
    for p in inp.iterdir():
        if p.is_symlink():
            out.append(_real(p))
        elif p.is_dir():
            out += _input_link_targets(p, depth - 1)
    return out


def targets(label: str) -> list[Path]:
    """label: one session label, or several joined by commas (a batch run in parallel keeps all its run dirs).
    Paths to set to 000."""
    needed, out = keep(label.split(",")), []

    def on_way(p: Path) -> bool:
        return any(f in k.parents for f in _forms(p) for k in needed)

    def lock_all_but_way(d: Path) -> None:
        if d.is_symlink():
            if not _own(d):
                return                         # a link into a shared tree: never changed
            d = _real(d)
        if not d.is_dir():
            return
        for p in sorted(d.iterdir()):
            if _forms(p) & needed:
                continue
            if p.is_symlink():
                if not _own(p) or not p.exists():
                    continue
                if p.is_dir() and on_way(p):
                    lock_all_but_way(p)        # into the real folder; its other entries are locked there
                else:
                    out.append(_real(p))       # lock the real target
            elif p.is_dir() and on_way(p):
                lock_all_but_way(p)
            else:
                out.append(p)

    lock_all_but_way(EXPERIMENTS.parent)   # the example product, all experiments and records (launch/ and the session's run are kept)
    lock_all_but_way(DATASETS)             # with the method guides: a session given them has its own copy
    out.append(ROOT / ".git")              # the repository's git metadata
    if not _forms(REGENERATION_TEST) & needed:
        out.append(REGENERATION_TEST)      # the grading tool; offline_codex.py beside it is kept
    if _no_mcp(label.split(",")):
        lock_all_but_way(CORE)     # the server's code, but the way to offline_codex.py
        lock_all_but_way(PKG)      # this package
    out.append(EVALUATORS)
    for p in EXTRA:
        lock_all_but_way(p) if on_way(p) else out.append(p)
    seen, res = set(), []
    for p in out:
        if p.exists() and not p.is_symlink() and p not in seen:
            seen.add(p)
            res.append(p)
    return res


def lock(label: str) -> dict:
    """Every change is written to the state file as it is made, so an interrupted lock can always be undone."""
    if STATE.exists():
        raise SystemExit(f"{STATE} exists: unlock first")
    STATE.parent.mkdir(parents=True, exist_ok=True)
    st = {"label": label, "changed": [], "failed": [], "links": [], "hidden": []}

    def save() -> None:
        STATE.write_text(json.dumps(st, indent=0) + "\n")
    save()
    try:
        for ln in SHARED_LINKS:
            if ln.is_symlink():
                st["links"].append([str(ln), os.readlink(ln)])
                save()
                ln.unlink()
        for p in targets(label):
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
        # after the targets are listed (listing walks these folders)
        for d in sorted({registry.run_dir(lb).parent for lb in label.split(",")}):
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
    for p, mode in reversed(st["changed"]):
        os.chmod(p, mode)
    for d, mode in reversed(st.get("hidden", [])):
        os.chmod(d, mode)
    for ln, target in st.get("links", []):
        if not os.path.lexists(ln):
            os.symlink(target, ln)
    STATE.unlink()
    return {"unlocked": len(st["changed"]), "label": st["label"]}


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "list":
        print("\n".join(str(p) for p in targets(sys.argv[2])))
    else:
        print(json.dumps(lock(sys.argv[2]) if cmd == "lock" else unlock() if cmd == "unlock" else __doc__, indent=1))
