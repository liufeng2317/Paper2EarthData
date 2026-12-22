"""Product contract kit: what an agent outside Paper2EarthData receives to deliver an executable
data product (contract v1).

The kit is generated from the library, never kept as a copy, so it cannot drift from what the
release gate checks: the contract description (``contract/README.md``), the released runner
and path helper (``templates/run.py``, ``templates/edp_io.py``) and the JSON Schemas of the
contract files the agent writes (``schemas/``; ``manifest.json`` is written by the gate and is
not part of the kit).

    python -m paper2earthdata.contract.kit <dest>
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
KIT_SCHEMAS = ("decisions", "evidence", "io_spec", "params", "pipeline")


def kit_sources() -> dict[str, Path]:
    """Relative path in the kit -> source file in the library."""
    files = {
        "README.md": PACKAGE / "README.md",
        "run.py": PACKAGE / "templates" / "run.py",
        "edp_io.py": PACKAGE / "templates" / "edp_io.py",
    }
    for name in KIT_SCHEMAS:
        files[f"schemas/{name}.schema.json"] = PACKAGE / "schemas" / f"{name}.schema.json"
    return files


def write_contract_kit(dest: Path | str) -> list[Path]:
    """Write the kit into ``dest`` (created; must not already contain files)."""
    dest = Path(dest)
    if dest.exists() and any(dest.iterdir()):
        raise FileExistsError(f"{dest} is not empty")
    written = []
    for rel, src in kit_sources().items():
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, target)
        written.append(target)
    return written


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Write the executable-data-product contract kit.")
    ap.add_argument("dest", help="directory to create (must be empty or absent)")
    a = ap.parse_args(argv)
    for path in write_contract_kit(a.dest):
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
