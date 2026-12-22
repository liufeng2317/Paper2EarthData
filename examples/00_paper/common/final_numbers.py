"""The numbers reported in the paper, recomputed from the records of the experiments.

    python -m examples.00_paper.common.final_numbers           # write results.json and results.md into each part
    python -m examples.00_paper.common.final_numbers --check   # recompute and compare with the written files; exit 1 on a difference

Each part computes its own numbers from its data in ``<part>/scripts/numbers.py`` (``numbers()``, ``tables()``):
``results.json`` holds them, ``results.md`` shows them as tables.
"""
from __future__ import annotations

import json
import sys

from .parts import scripts
from .paths import EXPERIMENTS

PARTS = ("1_paper_survey", "2_reproduction", "4_extension", "5_new_dataset")


def part_files() -> dict:
    """part -> (results.json text, results.md text)."""
    out = {}
    for part in PARTS:
        m = scripts(part, "numbers")
        nums = m.numbers()
        out[part] = (json.dumps(nums, indent=1) + "\n",
                     "\n".join([f"# Results: {part} (written by `python -m examples.00_paper.common.final_numbers`; "
                                "do not edit)", "", *m.tables(nums), ""]))
    return out


def write() -> None:
    for part, (js, md) in part_files().items():
        (EXPERIMENTS / part / "results.json").write_text(js)
        (EXPERIMENTS / part / "results.md").write_text(md)


def check() -> list[str]:
    """Differences between the written results and a fresh computation (empty when they agree)."""
    diffs = []
    for part, (js, md) in part_files().items():
        d = EXPERIMENTS / part
        for name, text in (("results.json", js), ("results.md", md)):
            f = d / name
            if not f.is_file():
                diffs.append(f"missing: examples/00_paper/{part}/{name}")
            elif (json.loads(f.read_text()) != json.loads(text)) if name.endswith(".json") else (f.read_text() != text):
                diffs.append(f"differs: examples/00_paper/{part}/{name}")
    return diffs


if __name__ == "__main__":
    if "--check" in sys.argv:
        d = check()
        print("stable" if not d else "\n".join(d))
        sys.exit(1 if d else 0)
    write()
    print("written:", ", ".join(f"examples/00_paper/{p}/results.json" for p in PARTS))
