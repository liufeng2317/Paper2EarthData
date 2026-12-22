"""Release gate for executable-data-product deliverables.

Runs after assembly, in a fixed order: validate (static checks, sample check with locality comparison, full sandbox
reproduction, evidence re-run) -> ``product/quality/reproduction.json`` -> checksums of
``product/`` and ``workflow/`` -> ``manifest.json`` written last, carrying the maturity
level the checks assigned. A failure lowers the level; it never blocks the ordinary
release. The level is never written by an agent.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from .validate import validate_product


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def release_gate(deliverables: Path | str, input_dir: Path | str | None, python: str, *,
                 name: str, version: str = "1.0.0", description: str = "", timeout: int = 3600,
                 independent: bool = True) -> dict:
    """``independent=False`` skips the L4 check (fresh environment), capping the level at L3:
    for bulk offline checks, never for a release."""
    root = Path(deliverables)
    manifest = root / "manifest.json"
    if manifest.exists():
        manifest.unlink()  # never validate against a stale manifest
    result = validate_product(root, input_dir, python=python, timeout=timeout, independent=independent)
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    repro = {"assigned_utc": now, "level": result["level"], "blocking": result["blocking"],
             "checks": {k: {"ok": c["ok"], "level": c["level"], "reason": c["reason"],
                            **({"infrastructure": True} if c.get("infrastructure") else {})}
                        for k, c in result["checks"].items()},
             "test_machine": result.get("test_machine")}
    (root / "product" / "quality").mkdir(parents=True, exist_ok=True)
    (root / "product" / "quality" / "reproduction.json").write_text(json.dumps(repro, indent=1) + "\n")
    files = sorted(p for part in ("product", "workflow") for p in (root / part).rglob("*")
                   if p.is_file() and "__pycache__" not in p.parts)
    doc = {"schema_version": "deliverables/v1",
           "product": {"name": name, "version": version, "created_utc": now, "description": description or name},
           "maturity": {"level": result["level"] or "L0", "assigned_by": "release_gate",
                        "checks": {k: c["ok"] for k, c in result["checks"].items()}, "assigned_utc": now},
           "files": {"product": "product", "workflow": "workflow", "audit": "audit",
                     "io_spec": "workflow/io_spec.json", "params": "workflow/params.json",
                     "pipeline": "workflow/pipeline.json", "decisions": "workflow/decisions.json",
                     "environment": "workflow/environment.yml"},
           "checksums": {str(p.relative_to(root)): _sha(p) for p in files}}
    manifest.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    return {"level": result["level"], "blocking": result["blocking"], "manifest": str(manifest),
            "checks": result["checks"]}
