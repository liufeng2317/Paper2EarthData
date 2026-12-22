"""Compile an executable data product into a case skill: how we did this kind of task, with reference scripts.

    paper2earthdata guide <product_dir> --out <skills_dir> [--name <case-name>]

The skill tells an agent how a dataset of this kind was built (steps, decisions and their reasons, data preparation,
settings, checks, lessons) and gives the construction scripts as references to follow, copy or adapt for a new dataset.
It does not operate the product (rebuilding, regenerating or querying a product is the MCP server's job; the two do
not overlap). Deterministic and standard-library only: every table is read from the product's own files (manifest.json,
product/README.md, product/quality/, workflow/{io_spec,params,pipeline,decisions}.json, workflow/stages/,
workflow/tests/sample_input/). Prose that needs judgement is left as <!-- FILL ... --> markers.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import unicodedata
from pathlib import Path

FILL = "<!-- FILL: {} -->"
SAMPLE_MAX_BYTES = 2_000_000  # the sample input is copied as an example of the input data when it is small


def _json(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _text(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8")
    except OSError:
        return ""


def _cell(x, limit: int = 160) -> str:
    """One table cell: compact JSON for structures, no line breaks or pipes."""
    if x is None or x == "":
        return ""
    s = x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)
    s = re.sub(r"\s+", " ", s).replace("|", "\\|")
    return s if len(s) <= limit else s[:limit - 3] + "..."


def _table(head: list[str], rows: list[list], limit: int = 160) -> str:
    if not rows:
        return "_None recorded._\n"
    out = ["| " + " | ".join(head) + " |", "|" + "|".join(" --- " for _ in head) + "|"]
    out += ["| " + " | ".join(_cell(c, limit) for c in r) + " |" for r in rows]
    return "\n".join(out) + "\n"


def _readme_parts(readme: str) -> tuple[str, str, str]:
    """Title, first paragraph and the 'use / interpretation / limitation' section of a product README."""
    title = next((l[2:].strip() for l in readme.splitlines() if l.startswith("# ")), "")
    body = [b.strip() for b in re.split(r"\n\s*\n", readme) if b.strip() and not b.lstrip().startswith("#")]
    first = body[0] if body else ""
    use = ""
    m = re.search(r"^##+\s*(use|interpretation|limitation)[^\n]*\n(.*?)(?=^##\s|\Z)", readme, re.I | re.M | re.S)
    if m:   # keep the statements on use; drop pointers to files of the product
        paras = [b.strip() for b in re.split(r"\n\s*\n", m.group(2)) if b.strip()]
        use = "\n\n".join(b for b in paras if not re.search(r"\.\./|README|`(?:quality|workflow|product)/", b))
    # the skill describes a dataset, not the product that carries it
    first = re.sub(r"^This (?:executable )?data product ", "This dataset ", first)
    return title, first, use


def _writable(root: Path) -> None:
    for p in [root, *root.rglob("*")]:
        if not p.is_symlink():
            p.chmod(p.stat().st_mode | 0o200)


def _slug(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()   # Kühtai -> kuhtai
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:48] or "dataset"


def _doc(path: Path) -> str:
    """The module docstring of a script, first paragraph, one line."""
    m = re.match(r'\s*(?:#[^\n]*\n\s*)*(?:"""|\'\'\')(.*?)(?:"""|\'\'\')', _text(path), re.S)
    return re.sub(r"\s+", " ", m.group(1).strip().split("\n\n")[0]) if m else ""


def build(product: Path, out_root: Path, name: str | None) -> Path:
    manifest = _json(product / "manifest.json")
    readme = _text(product / "product" / "README.md")
    wf = product / "workflow"
    io, params, pipe, dec = (_json(wf / f) for f in ("io_spec.json", "params.json", "pipeline.json", "decisions.json"))
    title, first, use = _readme_parts(readme)
    pname = (manifest.get("product") or {}).get("name", product.name)
    version = (manifest.get("product") or {}).get("version", "")
    name = name or _slug(title or pname)
    skill = out_root / name
    if skill.exists():
        _writable(skill)
        shutil.rmtree(skill)
    (skill / "references").mkdir(parents=True)
    ref = skill / "scripts" / "reference"
    ref.mkdir(parents=True)

    inputs, outputs = io.get("inputs", []), io.get("outputs", [])
    stages = pipe.get("stages", [])
    pdict = params.get("parameters", {}) if isinstance(params.get("parameters"), dict) else {}
    decisions = dec.get("decisions", [])
    qreport = _text(product / "product" / "quality" / "data_quality_report.md")
    evidence = sorted(p.stem for p in (product / "product" / "quality" / "evidence").glob("*.json")) \
        if (product / "product" / "quality" / "evidence").is_dir() else []

    # reference scripts: every stage script and the helpers they import, unchanged; the workflow notes
    scripts = sorted(p for p in (wf / "stages").glob("*.py")) if (wf / "stages").is_dir() else []
    for p in scripts:
        shutil.copy2(p, ref / p.name)
    if (wf / "README.md").is_file():
        shutil.copy2(wf / "README.md", ref / "WORKFLOW_NOTES.md")
    sample = wf / "tests" / "sample_input"
    has_example = sample.is_dir() and sum(p.stat().st_size for p in sample.rglob("*") if p.is_file()) <= SAMPLE_MAX_BYTES
    if has_example:
        shutil.copytree(sample, skill / "examples" / "sample_input")
    _writable(skill)
    stage_script = {Path(str(s.get("script", ""))).name: s for s in stages}
    helpers = [p.name for p in scripts if p.name not in stage_script]

    # references (full detail)
    def var_list(e):
        return "; ".join(f"{v.get('name')}" + (f" ({v['units']})" if v.get("units") else "") for v in e.get("variables", []))
    (skill / "references" / "data.md").write_text(
        "# The data we used and produced\n\n## Inputs\n\n"
        + _table(["Name", "Format", "Variables", "Description"],
                 [[e.get("name"), e.get("format"), var_list(e), e.get("description")] for e in inputs], 400)
        + "".join(f"\n### {e.get('name')}\n\n" + _table(["Variable", "Units", "Description"],
                  [[v.get("name"), v.get("units"), v.get("description")] for v in e.get("variables", [])], 400)
                  for e in inputs)
        + "\n## Outputs\n\n" + _table(["Name", "Role", "Format", "Variables", "Description"],
                                      [[o.get("name"), o.get("role", "data"), o.get("format"), var_list(o),
                                        o.get("description")] for o in outputs], 400), encoding="utf-8")
    (skill / "references" / "settings.md").write_text(
        "# Settings we used\n\nValues of the original dataset. For a new dataset, keep them where the reasons still "
        "hold and change them where the new data call for it.\n\n"
        + _table(["Setting", "Value", "Step", "Origin", "Meaning"],
                 [[k, v.get("value"), v.get("stage"), v.get("source"), v.get("description")] for k, v in pdict.items()],
                 400), encoding="utf-8")
    (skill / "references" / "decisions.md").write_text(
        "# Decisions and their reasons\n\nWhere the method left a choice: what we chose, what else was possible, why, "
        "and how much the result depends on it.\n\n"
        + "".join(f"## {d.get('id')} (step {d.get('stage', '')}; {d.get('sensitivity', '')} sensitivity)\n\n"
                  f"- Choice: {d.get('choice', '')}\n- Alternatives: {'; '.join(map(str, d.get('alternatives', [])))}\n"
                  f"- Why: {d.get('justification', '')}\n\n" for d in decisions), encoding="utf-8")
    (skill / "references" / "checks.md").write_text(
        "# How we checked the result\n\nChecks recorded with the original dataset: "
        + (", ".join(f"`{e}`" for e in evidence) or "none") + ".\n\n"
        + (qreport or "_No data quality report._\n"), encoding="utf-8")

    # SKILL.md
    high = [d for d in decisions if str(d.get("sensitivity", "")).lower() == "high"]
    desc = re.sub(r"\s+", " ", f"How the dataset '{title or pname}' was built: steps, decisions and their reasons, data "
                               f"preparation, settings, checks and reference scripts. Use when building a dataset of "
                               f"this kind (same quantity from similar inputs, e.g. new sites, regions or periods) or "
                               f"one that needs a similar step.")
    def step_text(s):  # the stage's description, else the docstring of its script
        return s.get("description") or _doc(wf / str(s.get("script", ""))) if s.get("script") else s.get("description", "")
    steps = "\n".join(
        f"{i}. **{s.get('name')}** ({s.get('role', '')}): {step_text(s)}"
        + (f" Reference script: `scripts/reference/{Path(str(s.get('script'))).name}`." if s.get("script") else "")
        for i, s in enumerate(stages, 1))
    script_rows = [[f"scripts/reference/{p.name}",
                    (stage_script[p.name].get("description") if p.name in stage_script else "") or _doc(p)
                    or ("helper imported by the step scripts" if p.name in helpers else "")] for p in scripts]
    md = f"""---
name: {name}
description: {desc}
---

# {title or pname}: how it was built

## What this task is

{first or FILL.format('one paragraph: what dataset was built, from which data, for what use; from product/README.md')}

## When to use this skill

- Building a dataset of the same kind from similar inputs: new sites, a new region or another period.
- Building a different dataset that needs one of the steps below.

The skill describes how we did it and gives our scripts as references. Follow it where the reasons below still hold,
copy what fits, and change what the new data require; record what you changed and why.

## How we did it

{FILL.format('3-6 sentences: the method, its main equations or rules and how its parameters were set; only from product/README.md, scripts/reference/WORKFLOW_NOTES.md and references/decisions.md')}

Steps:

{steps or '_No steps recorded._'}

## Key decisions

{_table(['Decision', 'Choice', 'Why', 'Sensitivity'], [[d.get('id'), d.get('choice'), d.get('justification'), d.get('sensitivity')] for d in decisions], 220)}
Alternatives that were considered: `references/decisions.md`.

## Data preparation

What the construction expected as input:

{_table(['Input', 'Format', 'Variables'], [[e.get('name'), e.get('format'), var_list(e)] for e in inputs])}
Variable definitions and the outputs: `references/data.md`.{' An example of the input: `examples/sample_input/`.' if has_example else ''}

## Settings we used

{_table(['Setting', 'Value'], [[k, v.get('value')] for k, v in pdict.items()])}
Meaning and origin of each setting: `references/settings.md`.

## How we checked the result

{FILL.format('2-4 sentences: which checks were applied to the result and what they test; from references/checks.md')}

Full record: `references/checks.md`.

## Lessons and limits

{use or FILL.format('the limits of use stated with the original dataset (README, quality report)')}
{('Results depend most on: ' + ', '.join(str(d.get('id')) for d in high) + ' (references/decisions.md).') if high else ''}

## Reference scripts

{_table(['Script', 'Role'], script_rows, 220)}
The scripts were written for the original dataset's folder layout{(' and read their paths and settings through the helper ' + ', '.join(f'`{h}`' for h in helpers)) if helpers else ''}; when copying, replace those calls by the paths and settings of the new dataset.

## Provenance

Original dataset: `{pname}` version {version}. Generated by product-to-skill from the dataset's own files (README,
decisions, settings, steps, checks and scripts).
"""
    (skill / "SKILL.md").write_text(md, encoding="utf-8")
    return skill


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--product", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--name")
    a = ap.parse_args()
    print(build(a.product, a.out, a.name))
