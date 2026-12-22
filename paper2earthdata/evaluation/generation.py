"""Folders for the agents that write and review an evaluator (``paper2earthdata evaluator init`` and ``review``).

The writing agent gets the article, the task, the input data and the reference data, each reference file described
with its kind in reference.json; the reviewing agent gets the same and the candidate evaluator, but no score. The
evaluator is then checked by domain experts against templates/CHECKLIST.md and tested with ``evaluator test``.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
KINDS = ("authors_product", "independent_observations", "rebuild", "input", "other")


def _copy(src: Path, dst: Path, link: bool) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    for p in sorted(src.iterdir()):
        if link:
            (dst / p.name).symlink_to(p.resolve())
        elif p.is_dir():
            shutil.copytree(p, dst / p.name)
        else:
            shutil.copy2(p, dst / p.name)


def init(root: Path, article: Path, task: Path, data: Path, reference: Path, link: bool = False) -> Path:
    root, reference = Path(root), Path(reference)
    if root.exists() and any(root.iterdir()):
        raise SystemExit(f"{root} is not empty")
    desc = reference / "reference.json"
    if not desc.is_file():
        files = sorted(str(p.relative_to(reference)) for p in reference.rglob("*") if p.is_file())
        desc.write_text(json.dumps({f: {"kind": "?", "description": "?"} for f in files}, indent=1) + "\n")
        raise SystemExit(f"{desc} written: give each reference file its kind ({', '.join(KINDS)}) and a description, "
                         "then run the command again")
    bad = {f: d.get("kind") for f, d in json.loads(desc.read_text()).items() if d.get("kind") not in KINDS}
    if bad:
        raise SystemExit(f"{desc}: unknown kinds {bad} (allowed: {', '.join(KINDS)})")
    (root / "input").mkdir(parents=True)
    shutil.copy2(article, root / "input" / ("article" + "".join(Path(article).suffixes)))
    shutil.copy2(task, root / "input" / "task.md")
    _copy(Path(data), root / "input" / "data", link)
    shutil.copytree(reference, root / "output" / "evaluator" / "reference")
    shutil.copy2(HERE / "templates" / "GENERATE.md", root / "AGENTS.md")
    (root / "CLAUDE.md").write_text("@AGENTS.md\n")
    return root


def review(generated: Path, root: Path) -> Path:
    generated, root = Path(generated).resolve(), Path(root)
    cand = generated / "output" / "evaluator"
    if not (cand / "evaluate.py").is_file():
        raise SystemExit(f"{cand}/evaluate.py missing: the evaluator has not been written yet")
    if root.exists() and any(root.iterdir()):
        raise SystemExit(f"{root} is not empty")
    root.mkdir(parents=True, exist_ok=True)
    (root / "input").symlink_to(generated / "input")
    shutil.copytree(cand, root / "candidate")
    shutil.copytree(cand, root / "output" / "evaluator")
    shutil.copy2(HERE / "templates" / "REVIEW.md", root / "AGENTS.md")
    (root / "CLAUDE.md").write_text("@AGENTS.md\n")
    return root
