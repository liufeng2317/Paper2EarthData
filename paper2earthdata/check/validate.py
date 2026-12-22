"""Validate a deliverables folder against executable-data-product contract v1 and assign
its maturity level.

Levels (each includes the previous):

    L0  data only: ``product/data/`` holds at least one file
    L1  ``product/`` complete: README, quality report, valid evidence records
    L2  ``workflow/`` passes the static checks: contract files valid, runner and ``edp_io``
        identical to a released library template version (``templates/released.json``), stage scripts present and using ``edp_io``,
        sample present, no absolute machine paths outside ``audit/``
    L3  reproducible: a full sandbox run on the declared inputs, in the environment the product
        was built in, matches ``product/data/`` within the declared tolerance
    L4  independently reproducible, from the deliverable alone: in a fresh environment built
        only from ``workflow/environment.yml`` (no user site packages, no PYTHONPATH), the full
        run matches ``product/data/`` and reproduces every evidence record with the same status
        (none failed), the inputs match their ``io_spec`` checksums, and the sample self-check
        passes (when a sample is shipped)

Regeneration under new data conditions (changed support) is not a level: using the product
to build other data is a task of its own. Where the sample is locality-preserving its
comparison with the delivered product is recorded for information.

Runs happen on a copy in a temporary directory; the folder being validated is never
written. Full reproduction needs the original input directory (``input_dir``); without
it the level is capped at L2 and the reason is recorded. The fresh environment is solved from
``environment.yml`` alone and removed after the check (``EDP_HOME``); a failure of the machine
(network, timeouts) is retried and reported as infrastructure. The test machine is recorded
with the result.
"""
from __future__ import annotations

import ast
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import yaml

from .. import config

HERE = Path(__file__).resolve().parent
SCHEMAS = HERE.parent / "contract" / "schemas"
TEMPLATES = HERE.parent / "contract" / "templates"
DATA_OPS = HERE.parent / "products" / "data_ops.py"
LEVELS = ["L0", "L1", "L2", "L3", "L4"]
CONTRACT_FILES = ["io_spec", "params", "pipeline", "decisions"]
TEXT_SUFFIXES = {".py", ".json", ".md", ".yml", ".yaml", ".txt", ".csv", ".cff", ".toml", ".cfg", ".R", ".sh"}
ABS_PATH = re.compile(r"""["'`](/(?:[A-Za-z0-9_.@+-]+/)+[A-Za-z0-9_.@+-]*)""")
ABS_PATH_ALLOWED = ("/dev/null",)


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _runner_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("_product_runner", TEMPLATES / "run.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def schema_errors(doc, name: str) -> list[str]:
    import jsonschema
    schema = json.loads((SCHEMAS / f"{name}.schema.json").read_text())
    errs = sorted(jsonschema.Draft202012Validator(schema).iter_errors(doc), key=lambda e: list(e.path))
    return [f"{'/'.join(map(str, e.path)) or '<root>'}: {e.message[:160]}" for e in errs]


def _machine_path(text: str) -> bool:
    """A quoted string is taken as a machine path when its first component is a top-level
    directory of this machine (/home, /tmp, /data, ...) or it has three or more components;
    a short key such as "/sic/" (a member name pattern inside an archive) is not."""
    parts = [x for x in text.split("/") if x]
    return bool(parts) and (Path("/", parts[0]).is_dir() or len(parts) >= 3)


def absolute_paths(root: Path, skip: tuple[str, ...] = ("audit",)) -> list[str]:
    hits = []
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if not p.is_file() or (rel.parts and rel.parts[0] in skip) or p.suffix not in TEXT_SUFFIXES:
            continue
        if rel.parts[:2] == ("workflow", "tests"):  # sample inputs and expected outputs are data, not code
            continue
        if p.stat().st_size > 5_000_000:
            continue
        for m in ABS_PATH.finditer(p.read_text(encoding="utf-8", errors="replace")):
            if not m.group(1).startswith(ABS_PATH_ALLOWED) and _machine_path(m.group(1)):
                hits.append(f"{rel}: {m.group(1)}")
    return hits


def _uses_io(script: Path) -> bool:
    try:
        tree = ast.parse(script.read_text())
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "edp_io":
            return True
        if isinstance(node, ast.Import) and any(a.name == "edp_io" for a in node.names):
            return True
    return False


def _check(ok: bool, reason: str, level: str) -> dict:
    return {"ok": bool(ok), "reason": reason, "level": level}


# ------------------------------------------------------------------ static checks

def static_checks(root: Path) -> tuple[dict, dict]:
    """Checks for L0-L2. Returns (checks, loaded contract files)."""
    checks, docs = {}, {}
    product, workflow = root / "product", root / "workflow"
    data = [p for p in (product / "data").rglob("*") if p.is_file()] if (product / "data").is_dir() else []
    checks["data"] = _check(data, f"{len(data)} data files" if data else "product/data/ empty or missing", "L0")

    readme = product / "README.md"
    checks["product_readme"] = _check(readme.is_file() and readme.read_text().strip(),
                                      "ok" if readme.is_file() else "product/README.md missing", "L1")
    qrep = product / "quality" / "data_quality_report.md"
    checks["quality_report"] = _check(qrep.is_file(), "ok" if qrep.is_file() else "product/quality/data_quality_report.md missing", "L1")
    ev_files = sorted((product / "quality" / "evidence").glob("*.json")) if (product / "quality" / "evidence").is_dir() else []
    ev_errs = []
    for f in ev_files:
        try:
            ev_errs += [f"{f.name}: {e}" for e in schema_errors(json.loads(f.read_text()), "evidence")]
        except ValueError as exc:
            ev_errs.append(f"{f.name}: invalid JSON ({exc})")
    checks["evidence_records"] = _check(ev_files and not ev_errs,
                                        f"{len(ev_files)} valid records" if ev_files and not ev_errs
                                        else (ev_errs[0] if ev_errs else "no evidence records"), "L1")

    for name in CONTRACT_FILES:
        p = workflow / f"{name}.json"
        if not p.is_file():
            checks[f"{name}_schema"] = _check(False, f"workflow/{name}.json missing", "L2")
            continue
        try:
            docs[name] = json.loads(p.read_text())
        except ValueError as exc:
            checks[f"{name}_schema"] = _check(False, f"invalid JSON: {exc}", "L2")
            continue
        errs = schema_errors(docs[name], name)
        checks[f"{name}_schema"] = _check(not errs, "ok" if not errs else f"{len(errs)} errors; first: {errs[0]}", "L2")

    released = json.loads((TEMPLATES / "released.json").read_text())
    for tpl, rel in (("run.py", "run.py"), ("edp_io.py", "stages/edp_io.py")):
        p = workflow / rel
        version = next((v for v, h in released[tpl].items() if p.is_file() and _sha(p) == h), None)
        checks[f"template_{tpl}"] = _check(version is not None,
                                           f"identical to released library template v{version}" if version
                                           else f"workflow/{rel} missing or modified", "L2")

    if "pipeline" in docs and "io_spec" in docs:
        bad = []
        out_names = {o["name"] for o in docs["io_spec"].get("outputs", [])}
        for st in docs["pipeline"].get("stages", []):
            s = workflow / st.get("script", "")
            if not s.is_file():
                bad.append(f"{st.get('name')}: script missing")
            elif not _uses_io(s):
                bad.append(f"{st.get('name')}: does not import edp_io")
            bad += [f"{st.get('name')}: output {o} not declared in io_spec" for o in st.get("outputs", []) if o not in out_names]
        try:
            _runner_module().stage_order(docs["pipeline"])
        except ValueError as exc:
            bad.append(str(exc))
        checks["stages"] = _check(not bad, "ok" if not bad else "; ".join(bad[:4]), "L2")
        try:
            _runner_module().resolve_params(docs.get("params", {"parameters": {}}), None)
            checks["params_defaults"] = _check(True, "defaults satisfy their constraints", "L2")
        except (ValueError, KeyError) as exc:
            checks["params_defaults"] = _check(False, str(exc), "L2")
        sample = docs["pipeline"].get("sample", {})
        shipped = sample.get("shipped", True)
        # The sample input is part of the workflow (L2). Missing expected outputs mean the
        # workflow did not run on it, which the sample check (L3) reports.
        has = (workflow / "tests" / "sample_input").is_dir()
        checks["sample_present"] = _check(has or not shipped,
                                          "ok" if has else ("not shipped (licence); checked on the original input"
                                                            if not shipped else "workflow/tests/sample_input missing"), "L2")
    # Only the three parts are judged; other release folders (release/, quality/) may sit
    # beside them in the same deliverables folder.
    hits = absolute_paths(root, skip=("audit", "product", "release", "quality"))
    checks["no_absolute_paths"] = _check(not hits, "ok" if not hits else f"{len(hits)} hits; first: {hits[0]}", "L2")
    # Machine paths recorded inside product outputs leak the build machine's layout but do not
    # affect regeneration: reported, not levelled.
    leaks = absolute_paths(root / "product", skip=()) if (root / "product").is_dir() else []
    checks["product_paths"] = {"ok": not leaks, "level": "info",
                               "reason": "none" if not leaks else f"{len(leaks)} machine paths in product/; first: product/{leaks[0]}"}

    manifest = root / "manifest.json"
    if manifest.is_file():
        try:
            m = json.loads(manifest.read_text())
            errs = schema_errors(m, "manifest")
            stale = [k for k, v in m.get("checksums", {}).items() if not (root / k).is_file() or _sha(root / k) != v]
            checks["manifest"] = _check(not errs and not stale,
                                        "ok" if not errs and not stale else (errs[0] if errs else f"stale checksums: {stale[:3]}"), "L2")
        except ValueError as exc:
            checks["manifest"] = _check(False, f"invalid JSON: {exc}", "L2")
    return checks, docs


# ------------------------------------------------------------------ dynamic checks

def _sandbox_copy(root: Path) -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="validate_product_"))
    for part in ("workflow", "product"):
        if (root / part).is_dir():
            shutil.copytree(root / part, tmp / part, symlinks=True)
    return tmp


def _place(src: Path, dst: Path) -> None:
    try:
        os.link(src, dst)  # same file system: no copy, and no link back to the original location
    except OSError:
        shutil.copy2(src, dst)


def input_mirror(input_dir: Path, names: list[str], dst: Path) -> Path:
    """The declared inputs only, as real files (hard links or copies, never symlinks).

    The run's input view is a folder of symlinks; a construction that resolves them reaches
    the original directory and reads files it never declared, and would still
    "reproduce" there. On the mirror such a construction fails, as it would for a user."""
    dst.mkdir(parents=True, exist_ok=True)
    for name in names:
        src = (Path(input_dir) / name).resolve()
        if src.is_dir():
            for f in src.rglob("*"):
                target = dst / name / f.relative_to(src)
                if f.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                elif f.is_file():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    _place(f.resolve(), target)
        elif src.is_file():
            (dst / name).parent.mkdir(parents=True, exist_ok=True)
            _place(src, dst / name)
    return dst


# Fresh environments for the L4 check. Under EDP_HOME (``PAPER2EARTHDATA_FRESH_ENV_DIR``, else fresh_env_dir in config.yaml,
# default ~/.cache/paper2earthdata/edp): ``pkgs/`` and ``pip/`` download caches (package indexes reused for a
# day), ``work/`` the per-product environments, built from environment.yml alone and removed
# after the check. Nothing is registered with conda or written to the base installation's
# package cache. ``clean_environment_home()`` removes it all.
_SETTINGS = config.load()
EDP_HOME = Path(os.environ.get("PAPER2EARTHDATA_FRESH_ENV_DIR")
                or (config.path(_SETTINGS["fresh_env_dir"], _SETTINGS) if _SETTINGS.get("fresh_env_dir") else None)
                or Path.home() / ".cache" / "paper2earthdata" / "edp")
# failures of the machine (network, proxy, timeouts), not of the environment: retried, and
# reported as infrastructure so they are not read as a property of the product
INFRASTRUCTURE = re.compile(r"CondaHTTPError|ConnectionError|Connection reset|Connection refused|ConnectTimeout|"
                            r"ReadTimeout|ProxyError|NewConnectionError|name resolution|HTTP 000|Max retries|"
                            r"SSLError|timed out|Network is unreachable", re.I)


def _info(ok: bool, reason: str) -> dict:
    return {"ok": bool(ok), "reason": reason, "level": "info"}


def find_conda() -> str | None:
    setting = _SETTINGS.get("conda") and str(config.path(_SETTINGS["conda"], _SETTINGS, command=True))
    for c in (os.environ.get("PAPER2EARTHDATA_CONDA"), setting and (shutil.which(setting) or setting),
              os.environ.get("CONDA_EXE"), shutil.which("conda")):
        if c and Path(c).is_file():
            return c
    for parent in Path(sys.executable).resolve().parents:  # <base>/envs/<name>/bin/python
        if (parent / "bin" / "conda").is_file():
            return str(parent / "bin" / "conda")
    return None


class EnvironmentBuildError(RuntimeError):
    def __init__(self, message: str, infrastructure: bool = False):
        super().__init__(message)
        self.infrastructure = infrastructure


# pip found no version at all of a requirement: usually a package-index request that failed for a
# moment (the same install succeeds when repeated); retried like a network error, a failure that
# persists is the product's
INDEX_MISS = re.compile(r"from versions: none|No matching distribution found", re.I)


def _pip_install(python: Path, specs: list[str], env: dict, timeout: int, attempts: int = 3) -> None:
    out = ""
    for attempt in range(attempts):
        p = subprocess.run([str(python), "-m", "pip", "install", "--no-input", "--disable-pip-version-check",
                            *specs], capture_output=True, text=True, timeout=timeout, env=env)
        if p.returncode == 0:
            return
        out = (p.stdout + p.stderr).strip()
        if not (INFRASTRUCTURE.search(out) or INDEX_MISS.search(out)):
            break
        if attempt + 1 < attempts:
            time.sleep(15 * (attempt + 1))
    raise EnvironmentBuildError(f"pip install failed: {out[-2000:]}", bool(INFRASTRUCTURE.search(out)))


def _conda(cmd: list[str], env: dict, timeout: int, attempts: int = 3) -> None:
    """Run a conda command with the libmamba solver (plugins enabled for this command only; the
    classic solver can take over an hour on conda-forge's index); fall back to the classic
    solver without plugins when libmamba is unavailable or the terms-of-service plugin refuses
    a channel non-interactively. Failures of the machine are retried."""
    fast = cmd[:2] + ["--solver", "libmamba"] + cmd[2:]
    fast_env = {**env, "CONDA_NO_PLUGINS": "false"}
    slow = cmd[:2] + ["--solver", "classic"] + cmd[2:]
    slow_env = {**env, "CONDA_NO_PLUGINS": "true"}
    use, use_env = fast, fast_env
    out = ""
    for attempt in range(attempts):
        try:
            p = subprocess.run(use, capture_output=True, text=True, timeout=timeout, env=use_env)
        except subprocess.TimeoutExpired:
            out = f"timed out after {timeout}s"
            continue
        out = p.stdout + p.stderr
        if p.returncode != 0 and use is fast and re.search(r"solver backend|CondaToSNonInteractiveError|libmamba", out):
            use, use_env = slow, slow_env
            p = subprocess.run(use, capture_output=True, text=True, timeout=timeout, env=use_env)
            out = p.stdout + p.stderr
        if p.returncode == 0:
            return
        if not INFRASTRUCTURE.search(out):
            raise EnvironmentBuildError(f"{cmd[1]} failed: {out.strip()[-2000:]}")
        time.sleep(15 * (attempt + 1))
    raise EnvironmentBuildError(f"{cmd[1]} failed after {attempts} attempts: {out.strip()[-2000:]}", infrastructure=True)


# Python is taken at major.minor: the patch release is not part of a
# product's reproducibility, and conda-forge does not carry every patch release on every platform
PYTHON_PATCH = re.compile(r"^((?:[\w-]+::)?python\s*=\s*\d+\.\d+)\.\d+\S*$")
ENV_POLICY = b"python at major.minor\n"


def _specs(env_file: Path) -> tuple[list[str], list[str], list[str]]:
    text = env_file.read_text(encoding="utf-8") if env_file.is_file() else ""
    doc = (yaml.safe_load(text) or {}) if text else {}
    deps = doc.get("dependencies") or []
    conda_specs = [PYTHON_PATCH.sub(r"\1", str(d)) for d in deps if not isinstance(d, dict)]
    pip_specs = [str(x) for d in deps if isinstance(d, dict) for x in d.get("pip") or []]
    channels = [str(c) for c in doc.get("channels") or ["conda-forge"]]
    return channels, conda_specs, pip_specs


def build_environment(env_file: Path, prefix: Path, home: Path | None = None, timeout: int = 3600) -> tuple[str | None, str]:
    """Build at ``prefix`` an environment from ``environment.yml`` alone: its conda packages
    (with the Python) solved together from its channels only, then its pip packages. Returns
    (python or None, what happened); a failure of the machine is reported with the prefix
    ``infrastructure:``."""
    home = Path(home or EDP_HOME)
    channels, conda_specs, pip_specs = _specs(env_file)
    python_spec = next((c for c in conda_specs if c.split("::")[-1].startswith("python=")), None)
    if python_spec is None or python_spec.endswith("=unknown"):
        return None, "workflow/environment.yml records no Python version"
    conda = find_conda()
    if conda is None:
        return None, "infrastructure: conda not found; cannot build an environment from environment.yml"
    # package indexes downloaded within a day are reused: conda-forge marks its index stale after
    # minutes, and re-downloading it (about 30 MB) through a slow link can time out
    env = {**os.environ, "CONDA_REGISTER_ENVS": "false", "CONDA_PKGS_DIRS": str(home / "pkgs"),
           "CONDA_LOCAL_REPODATA_TTL": "86400"}
    chan = [x for c in channels for x in ("-c", c)]
    try:
        # one solve over the Python and every conda package together; downloads are shared through
        # EDP_HOME/pkgs.
        specs = conda_specs + ([] if any(c.split("::")[-1] == "pip" for c in conda_specs) or not pip_specs else ["pip"])
        _conda([conda, "create", "--yes", "--quiet", "-p", str(prefix), "--override-channels", *chan, *specs],
               env, timeout)
        if pip_specs:
            _pip_install(Path(prefix) / "bin" / "python", pip_specs,
                         {**_clean_env(), "PIP_CACHE_DIR": str(home / "pip")}, timeout)
    except EnvironmentBuildError as exc:
        return None, ("infrastructure: " if exc.infrastructure else "") + str(exc)
    except subprocess.TimeoutExpired:
        return None, f"infrastructure: environment build timed out after {timeout}s"
    return str(Path(prefix) / "bin" / "python"), \
        f"built from environment.yml ({python_spec}, {len(conda_specs) - 1} conda and {len(pip_specs)} pip packages)"


def solve_environment(env_file: Path, home: Path | None = None, timeout: int = 900) -> tuple[bool | None, str]:
    """Solve the conda part of ``environment.yml`` without installing anything (``conda create --dry-run``): whether a
    fresh environment can be built from it on this platform. Returns (True/False, what happened); None when the machine
    failed (``infrastructure:``). Pip packages are not solved."""
    home = Path(home or EDP_HOME)
    channels, conda_specs, pip_specs = _specs(env_file)
    if not any(c.split("::")[-1].startswith("python=") for c in conda_specs):
        return False, "workflow/environment.yml records no Python version"
    conda = find_conda()
    if conda is None:
        return None, "infrastructure: conda not found"
    env = {**os.environ, "CONDA_REGISTER_ENVS": "false", "CONDA_PKGS_DIRS": str(home / "pkgs"),
           "CONDA_LOCAL_REPODATA_TTL": "86400"}
    chan = [x for c in channels for x in ("-c", c)]
    with tempfile.TemporaryDirectory() as tmp:
        try:
            _conda([conda, "create", "--dry-run", "--yes", "--quiet", "-p", str(Path(tmp) / "env"), "--override-channels",
                    *chan, *conda_specs], env, timeout)
        except EnvironmentBuildError as exc:
            return (None, f"infrastructure: {exc}") if exc.infrastructure else (False, str(exc)[-1500:])
        except subprocess.TimeoutExpired:
            return None, f"infrastructure: solve timed out after {timeout}s"
    return True, f"solvable ({len(conda_specs)} conda packages; {len(pip_specs)} pip packages not solved)"


def _env_cache_enabled() -> bool:
    return os.environ.get("PAPER2EARTHDATA_ENV_CACHE", "") not in ("", "0", "false", "no")


@contextlib.contextmanager
def _cached_environment(env_file: Path, home: Path, timeout: int):
    """Opt-in (``PAPER2EARTHDATA_ENV_CACHE=1``, for bulk grading): an environment built from byte-identical
    environment.yml text is built once under ``EDP_HOME/cache/<sha256>/`` and reused, and a specification
    that could not be built (not an infrastructure failure) fails at once on later calls. The environment
    is still built from environment.yml alone; only the repeated solve and download are saved."""
    key = hashlib.sha256(ENV_POLICY + (Path(env_file).read_bytes() if Path(env_file).is_file() else b"")).hexdigest()
    slot = home / "cache" / key
    slot.mkdir(parents=True, exist_ok=True)
    python, failed = slot / "env" / "bin" / "python", slot / "build_failed.txt"
    with _file_lock(slot / ".lock"):  # held while building only, never while the environment is in use
        if python.is_file() and (slot / "built.txt").is_file():
            built, how = str(python), (slot / "built.txt").read_text() + "; reused from the cache of identical environment.yml"
        elif failed.is_file():
            built, how = None, failed.read_text() + " (cached result for identical environment.yml)"
        else:
            shutil.rmtree(slot / "env", ignore_errors=True)
            built, how = build_environment(Path(env_file), prefix=slot / "env", home=home, timeout=timeout)
            if built:
                (slot / "built.txt").write_text(how)
            elif not how.startswith("infrastructure:"):
                failed.write_text(how)
    yield built, how


@contextlib.contextmanager
def _file_lock(path: Path):
    import fcntl
    with open(path, "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


@contextlib.contextmanager
def fresh_environment(env_file: Path, home: Path | None = None, timeout: int = 3600):
    """Yields (python or None, what happened); the environment is removed afterwards (or, with
    ``PAPER2EARTHDATA_ENV_CACHE=1``, kept in the cache of identical specifications)."""
    home = Path(home or EDP_HOME)
    if _env_cache_enabled():
        with _cached_environment(env_file, home, timeout) as res:
            yield res
        return
    (home / "work").mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="env_", dir=home / "work"))
    try:
        python, how = build_environment(env_file, prefix=tmp / "env", home=home, timeout=timeout)
        yield python, how + ("; removed after the check" if python else "")
    finally:
        subprocess.run(["chmod", "-R", "u+w", str(tmp)], capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)


def clean_environment_home(home: Path | None = None) -> str:
    """Remove the download caches and any leftover environments of the L4 check."""
    home = Path(home or EDP_HOME)
    if home.exists():
        subprocess.run(["chmod", "-R", "u+w", str(home)], capture_output=True)
        shutil.rmtree(home, ignore_errors=True)
    return str(home)


def test_machine() -> dict:
    """The machine the gate ran on, for reporting (levels are assigned on it)."""
    import platform
    conda = find_conda()
    try:
        conda_version = subprocess.run([conda, "--version"], capture_output=True, text=True, timeout=60).stdout.strip() \
            if conda else None
    except (OSError, subprocess.TimeoutExpired):
        conda_version = None
    return {"platform": platform.platform(), "machine": platform.machine(), "system": platform.system(),
            "cpu_count": os.cpu_count(), "conda": conda_version}


def _run_env(python: str, env: dict | None) -> dict:
    """``env`` (default: the caller's) without entries that point into another conda environment."""
    from .sandbox import code_run_env
    return code_run_env(python, env)


def _clean_env() -> dict:
    """The caller's environment without anything that would let the build environment leak in."""
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "CONDA_PREFIX")}
    env["PYTHONNOUSERSITE"] = "1"
    return env


def _compare(runner, got: Path, want: Path, rtol: float, atol: float, python: str) -> str:
    """The product runner's comparison, here when this interpreter can read the files, else in the
    product's build environment (for example a netCDF file when netCDF4 is not installed
    beside the gate)."""
    if str(want).lower().endswith(RASTER_SUFFIXES) and Path(got).is_file():
        st = _compare_raster(Path(got), Path(want), rtol, atol)
        if st is not None:
            return st
    try:
        return runner.compare_files(got, want, rtol, atol)[0]
    except ImportError:
        req = Path(tempfile.mkdtemp(prefix="edp_cmp_")) / "req.json"
        req.write_text(json.dumps({"op": "compare", "got": str(Path(got).resolve()), "want": str(Path(want).resolve()),
                                   "runner": str(Path(runner.__file__).resolve()),
                                   "rtol": rtol, "atol": atol, "subset": None}))
        p = subprocess.run([python, str(DATA_OPS), str(req)], capture_output=True, text=True, env=_run_env(python, None))
        shutil.rmtree(req.parent, ignore_errors=True)
        try:
            res = json.loads(p.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return f"compare_failed: {p.stderr.strip()[-200:]}"
        return res["result"]["status"] if res.get("ok") else f"compare_failed: {res.get('error')}"


def _offline(argv: list[str]) -> list[str]:
    """Reproduction runs of the workflow follow ``code_run.offline`` like the stage scripts
    (building the environment is not wrapped: it installs packages)."""
    from .sandbox import wrap
    return wrap(argv)


# Reproduction compares data files. A file in a documentation or code format (a Markdown report, a script)
# declared as a data output is recorded but not compared byte for byte: such a file may carry the run's own
# software versions or timestamps, and comparing it tests whether two environments are identical, not whether
# the data reproduce.
DATA_SUFFIXES = (".csv", ".csv.gz", ".tsv", ".parquet", ".nc", ".nc4", ".cdf", ".h5", ".hdf5", ".zarr", ".gpkg",
                 ".geojson", ".shp", ".tif", ".tiff", ".json", ".npz", ".npy", ".zip", ".gz", ".txt", ".dat")
DOCUMENT_SUFFIXES = (".md", ".rst", ".html", ".pdf", ".py", ".r", ".sh", ".ipynb", ".log")


RASTER_SUFFIXES = (".tif", ".tiff")
# georeferencing and layout tags that must agree; strip offsets and byte counts are not compared (they depend
# on the compression library: the same pixels deflate to different bytes under different zlib builds)
RASTER_TAGS = ("ImageWidth", "ImageLength", "BitsPerSample", "SampleFormat", "SamplesPerPixel", "PlanarConfiguration",
               "ModelPixelScaleTag", "ModelTiepointTag", "ModelTransformationTag", "GeoKeyDirectoryTag",
               "GeoDoubleParamsTag", "GeoAsciiParamsTag", "GDAL_NODATA")


def _compare_raster(got: Path, want: Path, rtol: float, atol: float) -> str | None:
    """A GeoTIFF by its decoded pixels and georeferencing, not its compressed bytes;
    None when this interpreter cannot decode it."""
    try:
        import numpy as np
        import tifffile
        with tifffile.TiffFile(got) as a, tifffile.TiffFile(want) as b:
            if len(a.pages) != len(b.pages):
                return "differs"
            for pa, pb in zip(a.pages, b.pages):
                ta = {t.name: t.value for t in pa.tags.values() if t.name in RASTER_TAGS}
                tb = {t.name: t.value for t in pb.tags.values() if t.name in RASTER_TAGS}
                if str(ta) != str(tb):
                    return "differs"
            x, y = a.asarray(), b.asarray()
    except ImportError:
        return None
    except Exception:  # noqa: BLE001  unreadable file: leave the runner's verdict
        return None
    if x.shape != y.shape or x.dtype != y.dtype:
        return "differs"
    if np.array_equal(x, y, equal_nan=x.dtype.kind == "f"):
        return "exact"
    if x.dtype.kind == "f" and np.allclose(x, y, rtol=rtol, atol=atol, equal_nan=True):
        return "within_tolerance"
    return "differs"


def _is_document(name: str) -> bool:
    n = name.lower()
    return n.endswith(DOCUMENT_SUFFIXES) and not n.endswith(DATA_SUFFIXES)


def _full_run(root: Path, box: Path, docs: dict, mirror: Path, python: str, timeout: int,
              out_name: str, env: dict | None = None, compare_python: str | None = None) -> tuple[dict, dict, str]:
    """Run the workflow on the mirrored inputs; returns (run record, data comparisons, error tail).
    Comparisons that need a data library run in ``compare_python`` (default: ``python``)."""
    full = box / out_name
    proc = subprocess.run(_offline([python, str(box / "workflow" / "run.py"), "--input", str(mirror), "--output", str(full)]),
                          capture_output=True, text=True, timeout=timeout, env=_run_env(python, env))
    rec = json.loads((full / "run_record.json").read_text()) if (full / "run_record.json").is_file() else {}
    if rec.get("status") != "succeeded":
        tail = next((st.get("stderr_tail", "") for st in reversed(rec.get("stages", [])) if st.get("returncode")), "")
        return rec, {}, f"{rec.get('error') or ''} {tail.strip()[-2000:] or proc.stderr[-2000:]}".strip()
    runner = _runner_module()
    comps = {}
    for o in docs["io_spec"]["outputs"]:
        if o.get("role", "data") != "data":
            continue
        if _is_document(o["name"]):
            rec.setdefault("documents_not_compared", []).append(o["name"])
            continue
        rtol, atol = runner.tolerance(docs["pipeline"], o["name"])
        comps[o["name"]] = _compare(runner, full / "data" / o["name"], root / "product" / "data" / o["name"],
                                    rtol, atol, compare_python or python)
    return rec, comps, ""


def _evidence_status(folder: Path) -> dict[str, str]:
    out = {}
    for f in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            out[f.name] = json.loads(f.read_text()).get("status")
        except (OSError, ValueError):
            out[f.name] = "unreadable"
    return out


def _sample_checks(box: Path, docs: dict, python: str, timeout: int, env: dict | None) -> dict:
    if not docs["pipeline"].get("sample", {}).get("shipped", True):
        return {"sample_check": _check(True, "no sample shipped (input not cuttable, too large or not "
                                             "redistributable); reproduction judged by the full run", "L4"),
                "changed_support": _info(False, "no sample shipped")}
    out = box / "sample_out"
    proc = subprocess.run(_offline([python, str(box / "workflow" / "run.py"), "--sample", "--output", str(out)]),
                          capture_output=True, text=True, timeout=timeout, env=_run_env(python, env))
    res = json.loads((out / "sample_check.json").read_text()) if (out / "sample_check.json").is_file() else None
    if res is None:
        try:  # run.py prints its run record on failure: report the failing stage's error
            rec = json.loads(proc.stdout)
            tail = next((st.get("stderr_tail", "") for st in reversed(rec.get("stages", [])) if st.get("returncode")), "")
            reason = f"sample run failed: {rec.get('error')}: {tail.strip().splitlines()[-1] if tail.strip() else ''}"
        except (ValueError, AttributeError):
            reason = f"sample run failed: {(proc.stdout + proc.stderr)[-2000:]}"
        return {"sample_check": _check(False, reason, "L4"), "changed_support": _info(False, "sample did not run")}
    for k, v in res["expected"].items():  # GeoTIFFs: pixels and georeferencing, not bytes (as in _compare)
        if v["status"] == "differs" and k.lower().endswith(RASTER_SUFFIXES):
            tol = _runner_module().tolerance(docs["pipeline"], k)
            st = _compare_raster(out / "data" / k, box / "workflow" / "tests" / "expected" / k, *tol)
            if st is not None:
                v["status"] = st
    bad = {k: v["status"] for k, v in res["expected"].items()
           if v["status"] not in ("exact", "within_tolerance") and not _is_document(k)}
    no_expected = not (box / "workflow" / "tests" / "expected").is_dir()
    checks = {"sample_check": _check(res["expected"] and not bad,
                                     "ok" if res["expected"] and not bad else
                                     ("no expected outputs: the workflow did not run on the sample at assembly"
                                      if no_expected else f"expected outputs differ: {bad or 'none compared'}"), "L4")}
    loc = res.get("locality", {})
    badl = {k: v["status"] for k, v in loc.items() if v["status"] not in ("exact", "within_tolerance")}
    if not docs["pipeline"]["sample"].get("locality_preserving"):
        checks["changed_support"] = _info(False, "sample not declared locality-preserving")
    else:
        checks["changed_support"] = _info(loc and not badl, "sample output matches the same subset of the delivered product"
                                          if loc and not badl else f"locality comparison failed: {badl or 'nothing compared'}")
    return checks


def _independent_checks(checks: dict, root: Path, box: Path, docs: dict, mirror: Path, fresh: str | None,
                        how: str, timeout: int, build_python: str) -> None:
    """L4: the full run repeated in the fresh environment."""
    checks["independent_environment"] = _check(fresh is not None, how, "L4")
    if how.startswith("infrastructure:"):  # the machine, not the product: re-run the gate
        checks["independent_environment"]["infrastructure"] = True
    if fresh is None:
        return
    env = _clean_env()
    rec2, comps2, err2 = _full_run(root, box, docs, mirror, fresh, timeout, "independent_out", env, build_python)
    if err2 or not rec2:
        checks["independent_reproduction"] = _check(False, f"run failed in the fresh environment: {err2}", "L4")
        return
    bad2 = {k: v for k, v in comps2.items() if v not in ("exact", "within_tolerance")}
    checks["independent_reproduction"] = _check(comps2 and not bad2, f"data outputs: {comps2}", "L4")
    mism = [w for w in rec2.get("warnings", []) if "checksum differs" in w]
    checks["input_checksums"] = _check(not mism, "declared input checksums match" if not mism else "; ".join(mism[:3]), "L4")
    want, got = _evidence_status(root / "product" / "quality" / "evidence"), \
        _evidence_status(box / "independent_out" / "quality" / "evidence")
    differ = sorted(k for k in set(want) | set(got) if want.get(k) != got.get(k))
    failed2 = [k for k, v in got.items() if v == "failed"]
    checks["independent_evidence"] = _check(
        got and not differ and not failed2,
        f"{len(got)} evidence records reproduced with the same status, none failed" if got and not differ and not failed2
        else (f"status differs: {differ[:4]}" if differ else (f"failed: {failed2[:4]}" if failed2 else "no evidence records")),
        "L4")
    checks.update(_sample_checks(box, docs, fresh, timeout, env))


def dynamic_checks(root: Path, docs: dict, input_dir: Path | None, python: str, timeout: int,
                   independent: bool = True, env_home: Path | None = None) -> dict:
    checks = {}
    box = _sandbox_copy(root)
    try:
        if input_dir is None:
            checks["full_reproduction"] = _check(False, "input_dir not given; full reproduction not run", "L3")
            return checks
        mirror = input_mirror(Path(input_dir), [i["name"] for i in docs["io_spec"].get("inputs", [])], box / "input")
        # L3: in the environment the product was built in
        rec, comps, err = _full_run(root, box, docs, mirror, python, timeout, "full_out")
        if err or not rec:
            checks["full_reproduction"] = _check(False, f"run failed: {err}", "L3")
            return checks
        bad = {k: v for k, v in comps.items() if v not in ("exact", "within_tolerance")}
        checks["full_reproduction"] = _check(comps and not bad, f"data outputs: {comps}" if comps else "no data outputs", "L3")
        ev = _evidence_status(box / "full_out" / "quality" / "evidence")
        failed = [k for k, v in ev.items() if v == "failed"]
        checks["evidence_rerun"] = _info(ev and not failed, f"{len(ev)} records re-run, none failed" if ev and not failed
                                         else (f"failed: {failed}" if failed else "evidence stages wrote no records"))
        checks["run_warnings"] = _info(True, "; ".join(rec.get("warnings", [])) or "none")
        if not checks["full_reproduction"]["ok"]:
            return checks
        # L4: from the deliverable alone
        if not independent:
            checks["independent_environment"] = _check(False, "independent reproduction not run", "L4")
            return checks
        with fresh_environment(box / "workflow" / "environment.yml", env_home, timeout) as (fresh, how):
            _independent_checks(checks, root, box, docs, mirror, fresh, how, timeout, python)
    except subprocess.TimeoutExpired:
        checks.setdefault("full_reproduction", _check(False, f"timeout after {timeout}s", "L3"))
        checks.setdefault("independent_reproduction", _check(False, f"timeout after {timeout}s", "L4"))
    finally:
        shutil.rmtree(box, ignore_errors=True)
    return checks


def assign_level(checks: dict) -> tuple[str | None, str | None]:
    """Highest level whose checks, and those of all lower levels, pass. None if L0 fails."""
    level, blocking = None, None
    for lv in LEVELS:
        bad = [k for k, c in checks.items() if c["level"] == lv and not c["ok"]]
        mine = [k for k, c in checks.items() if c["level"] == lv]
        if bad or not mine:
            blocking = f"{lv}: {', '.join(bad) if bad else 'no checks run'}"
            break
        level = lv
    return level, blocking


def validate_product(root, input_dir=None, python: str = sys.executable, run: bool = True,
                     timeout: int = 3600, independent: bool = True, env_home: Path | None = None) -> dict:
    """Validate a deliverables folder; returns {"level", "blocking", "checks"}."""
    root = Path(root).resolve()
    checks, docs = static_checks(root)
    static_level, _ = assign_level(checks)
    if run and static_level == "L2":
        checks.update(dynamic_checks(root, docs, input_dir, python, timeout, independent, env_home))
    level, blocking = assign_level(checks)
    return {"contract": "v1", "root": root.name, "level": level, "blocking": blocking, "checks": checks,
            "test_machine": test_machine() if run else None}


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Validate an executable data product (contract v1).")
    ap.add_argument("deliverables", type=Path)
    ap.add_argument("--input", type=Path, help="original input directory, for full reproduction")
    ap.add_argument("--python", default=sys.executable, help="interpreter for running the workflow")
    ap.add_argument("--static-only", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    r = validate_product(a.deliverables, a.input, a.python, run=not a.static_only)
    if a.json:
        print(json.dumps(r, indent=1))
    else:
        print(f"level {r['level']}  (blocking: {r['blocking']})")
        for k, c in r["checks"].items():
            print(f"  {'PASS' if c['ok'] else 'FAIL'}  [{c['level']}] {k:20} {c['reason']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
