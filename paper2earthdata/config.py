"""General settings: config.yaml, with the API keys in .env beside it.

The settings are read from PAPER2EARTHDATA_CONFIG if set, else from the config.yaml in the given folder (default: the
current folder) or the nearest folder above it that has one. The .env beside it is read into the environment, where
the environment does not already set a variable. Command-line options and environment variables take precedence over
the settings.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml


def find(start: Path | str | None = None) -> Path | None:
    if os.environ.get("PAPER2EARTHDATA_CONFIG"):
        return Path(os.environ["PAPER2EARTHDATA_CONFIG"]).expanduser()
    here = Path(start or Path.cwd()).resolve()
    return next((d / "config.yaml" for d in (here, *here.parents) if (d / "config.yaml").is_file()), None)


def load_env(path: Path) -> None:
    """KEY=VALUE lines of a .env file into the environment; variables already set are kept. An unreadable file (as in
    the sandbox of ``paper2earthdata agent``) is skipped."""
    try:
        text = path.read_text() if path.is_file() else ""
    except OSError:
        return
    for line in text.splitlines():
        line = line.strip()
        line = line[len("export "):].strip() if line.startswith("export ") else line
        if "=" in line and not line.startswith("#"):
            k, v = (s.strip() for s in line.split("=", 1))
            if v.strip("'\"") and k not in os.environ:
                os.environ[k] = v.strip("'\"")


@lru_cache(maxsize=None)
def load(start: Path | str | None = None) -> dict:
    """The settings ({} without a config.yaml); loads the .env beside it."""
    path = find(start)
    if not path or not path.is_file():
        return {}
    load_env(path.parent / ".env")
    return {"_path": str(path), **(yaml.safe_load(path.read_text()) or {})}


def path(value: str | Path, settings: dict, command: bool = False) -> Path:
    """A path of the settings: absolute, or relative to the folder of config.yaml; a bare command name stays as it is."""
    p = Path(os.path.expanduser(str(value)))
    if p.is_absolute() or (command and "/" not in str(value)):
        return p
    return Path(settings.get("_path", "config.yaml")).parent / p
