"""Two helpers for running product code.

``code_run_env`` gives the environment for running code with a given interpreter: entries pointing into another
conda environment are removed and the interpreter's own ``bin`` goes first on PATH (a shell with one environment
active exports its data paths, e.g. PROJ_DATA, which broke rasterio in another environment).

``wrap`` runs a command without network when ``PAPER2EARTHDATA_OFFLINE`` is set: a new network namespace with only
loopback (``unshare -rn``), whose capabilities are dropped again (``setpriv``). Off by default.
"""
from __future__ import annotations

import functools
import os
import shutil
import subprocess
import sys
from pathlib import Path


def code_run_env(python, env=None) -> dict:
    env = dict(os.environ if env is None else env)
    exe = Path(str(python))
    if not exe.is_absolute():
        return env
    own = exe.parent.parent.resolve()

    def foreign(item: str) -> bool:
        parts = Path(item).parts
        if not item.startswith("/") or "envs" not in parts[:-1]:
            return False
        i = len(parts) - 1 - parts[::-1].index("envs")
        prefix = Path(*parts[: i + 2])
        return (prefix / "conda-meta").is_dir() and prefix.resolve() != own

    out: dict = {}
    for key, value in env.items():
        items = value.split(os.pathsep)
        kept = [x for x in items if not foreign(x)]
        if len(kept) == len(items):
            out[key] = value
        elif any(kept):
            out[key] = os.pathsep.join(kept)
    if (own / "bin").is_dir():
        out["PATH"] = os.pathsep.join([str(own / "bin")] + [x for x in out.get("PATH", "").split(os.pathsep)
                                                           if x and x != str(own / "bin")])
    return out


DROP = ["setpriv", "--bounding-set=-all", "--inh-caps=-all", "--ambient-caps=-all", "--"]
LOOPBACK = Path(__file__).with_name("loopback_up.py")
PREFIX = ["unshare", "-rn", "sh", "-c", f'"$0" "$1" && shift && exec {" ".join(DROP)} "$@"',
          sys.executable, str(LOOPBACK)]


def _truthy(v: str | None) -> bool:
    return str(v).strip().lower() in ("1", "true", "yes", "on")


def offline_enabled() -> bool:
    return _truthy(os.environ.get("PAPER2EARTHDATA_OFFLINE"))


@functools.lru_cache(maxsize=1)
def _available() -> str:
    if not (shutil.which("unshare") and shutil.which("setpriv")):
        return "unshare or setpriv not found"
    try:
        p = subprocess.run([*PREFIX, "true"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        return f"{type(exc).__name__}: {exc}"
    return "" if p.returncode == 0 else (p.stderr.strip() or f"exit {p.returncode}")


def wrap(argv: list) -> list:
    if not offline_enabled():
        return list(argv)
    reason = _available()
    if reason:
        raise RuntimeError(f"offline code runs requested but network isolation is unavailable: {reason}")
    return [*PREFIX, *argv]
