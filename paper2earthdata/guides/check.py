"""Check a generated case skill (see SKILL.md, step 3).

    python -m paper2earthdata.guides.check <case_skill_dir>

Reports problems and exits 1 if there are any: frontmatter, the fixed sections in order, remaining FILL markers,
missing reference files and scripts, files the skill names that do not exist, and wording that belongs to operating
a product (MCP), not to a skill.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SECTIONS = ["What this task is", "When to use this skill", "How we did it", "Key decisions", "Data preparation",
            "Settings we used", "How we checked the result", "Lessons and limits", "Reference scripts", "Provenance"]
# operating a product is the MCP server's job, not the skill's
PRODUCT_OPS = re.compile(r"\b(regenerat\w*|rebuild\w*|run_product|MCP|release gate|reproduction tolerance)\b", re.I)


def check(skill: Path) -> list[str]:
    problems = []
    md_path = skill / "SKILL.md"
    if not md_path.is_file():
        return ["SKILL.md missing"]
    md = md_path.read_text(encoding="utf-8")
    m = re.match(r"---\nname: (.+)\ndescription: (.+)\n---\n", md)
    if not m:
        problems.append("frontmatter must start the file with name and description")
    elif m.group(1).strip() != skill.name and skill.name != "method_guide":   # a case's guide is given under its name
        problems.append(f"frontmatter name '{m.group(1).strip()}' differs from the folder name '{skill.name}'")
    heads = re.findall(r"^## (.+)$", md, re.M)
    if heads != SECTIONS:
        problems.append(f"sections differ from the template: {heads}")
    if "<!-- FILL" in md:
        problems.append(f"{md.count('<!-- FILL')} FILL marker(s) remain")
    for ref in ("references/data.md", "references/settings.md", "references/decisions.md", "references/checks.md"):
        if not (skill / ref).is_file():
            problems.append(f"missing {ref}")
    if not list((skill / "scripts" / "reference").glob("*.py")):
        problems.append("no reference scripts in scripts/reference/")
    ops = sorted({m.group(0) for m in PRODUCT_OPS.finditer(md)})
    if ops:
        problems.append(f"product-operation wording (belongs to MCP): {ops}")
    # paths named in backticks that look relative to the skill must exist
    for p in set(re.findall(r"`((?:examples|references|scripts)/[^`\s]+)`", md)):
        if not (skill / p).exists():
            problems.append(f"named path does not exist: {p}")
    return problems


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("skill", type=Path)
    a = ap.parse_args()
    probs = check(a.skill)
    print("\n".join(probs) if probs else "ok")
    sys.exit(1 if probs else 0)
