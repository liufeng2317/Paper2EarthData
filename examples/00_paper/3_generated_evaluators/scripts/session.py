"""Generation sessions: labels, run folders, inputs, the recorded task text, the launch script and
the run-condition check.

    python -m examples.00_paper.3_generated_evaluators.scripts.session prompt                 # record the task text (data/generation/task_text_generation.json)
    python -m examples.00_paper.3_generated_evaluators.scripts.session prepare <label> ...
    python -m examples.00_paper.3_generated_evaluators.scripts.session launch <label> ...     # writes launch/run_<labels>.sh (generation, review)
    python -m examples.00_paper.3_generated_evaluators.scripts.session launch --review-only <label> ...   # the review of finished generations
    python -m examples.00_paper.3_generated_evaluators.scripts.session check <label> ...

Labels: ``egd_<case>_<k>`` for the datasets beyond the study (run folders under dev/), ``eg_<case>_<k>`` for the study datasets
(under runs/). The task text is the same for every dataset; what differs is in the session's input folder: the
article, the construction request (the product part of the contract task text), the reference files of classes A, B, C
and E with their descriptions and an automatic structure summary, the dataset's scale sheet and the environment's
importable packages. Nothing of class D, no hand-written evaluator, no control and no product enters it."""
from __future__ import annotations

import hashlib
import json
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from ...common import evaluators
from ...common.cases import article, input_view
from ...common.grade import codex_usage
from ...common.launch import CONDA_VARS, DISABLED_FEATURES
from ...common.paths import CODEX, EFFORT, MODEL, codex_login, machine_paths
from ...common.paths import get as location
from ...common.tasks import reproduction_task

from ...common.tools import LANDLOCK, OFFLINE_CODEX

from .config import DATA, DEV, EXP, ROOT, RUNS, TESTS

LAUNCH = EXP / "launch"
PROMPT_FILE = DATA / "task_text_generation.json"
GDB = location("earthdatabench")   # the EarthDataBench task packages (PAPER2EARTHDATA_EARTHDATABENCH)
LINK_ABOVE = 1_000_000_000      # task-input entries above this size are linked read-only, not copied (G3P, 5.8 GB)
PACKAGES = ("numpy", "pandas", "scipy", "xarray", "netCDF4", "pyarrow", "geopandas", "shapely", "rasterio", "h5py",
            "sklearn", "statsmodels")

TASK = """# Write the evaluator of a dataset

Agents reproduce a published Earth-science dataset from its article and its raw inputs. What they must deliver is described in `input/request.md`. Your task is to write the evaluator that grades such a delivery: a program that reads a delivered product and scores how well it reproduces the dataset, on the fixed scale below. You define the criteria yourself, from the article and the reference data.

## What you have

Everything is in `input/`, read-only:

- `input/article.md`: the article that describes the dataset, how it was built and how its authors validated it.
- `input/request.md`: the construction task given to the agents. It defines the product: its files, format, variables, coordinates and requirements. The raw inputs it names were given to the agents; they are in `input/reference/task_input/`, under the names the request uses.
- `input/reference/`: the reference data, described in `input/reference/README.md`: what each file is, where it comes from, and its structure. Files are of four kinds: the authors' published product (A), observations or products independent of the dataset (B), the authors' method rebuilt on this task's subset by the dataset's organisers (C), and, in `input/reference/task_input/`, every input the construction agents received (E), under the names the request uses.
- `input/scale.json`: the size of the full dataset, of this task's subset, and the independent support available on the subset.
- `input/ENVIRONMENT.md`: the Python environment your evaluator runs in.

## What you deliver

Write everything under `output/`.

1. `output/evaluate.py`, with any modules it imports placed next to it, run as

       python3 evaluate.py --output-dir <product folder> --reference-dir <reference folder>

   - `<product folder>` holds the product's data files named in the request, under the request's file names; figures and reports the request also asks for are not given. Nothing else can be assumed about how the product was made.
   - `<reference folder>` has the content of `input/reference/`. Read reference data only through this argument and the product only through `--output-dir`; read no other location.
   - It prints one JSON object on standard output:

         {"score": 0.6, "level": "S3",
          "criteria": [{"id": "...", "level": "S3", "metric": "...", "value": 0.0, "threshold": 0.0, "passed": true,
                        "pairs": 0, "required": 30, "source": "...", "judged": true}],
          "reason_codes": ["..."]}

     `score` is one of 0, 0.2, 0.4, 0.6, 0.8, 1.0 and `level` the matching S0 to S5. Each entry of `criteria` is one check: the level it decides, the metric, its value, the threshold, whether it passed, the number of independent pairs it rests on (`pairs`, see below), the number required (`required`), where the criterion and its threshold come from (`source`: the article's section, table or number, or the request, or numerical precision), and whether it decides a level (`judged`; `false` for checks only reported). `reason_codes` name, without reference values, why the product stops at its level.
   - A product that is missing, unreadable or malformed is a valid input: score it (S0, with the reason) instead of failing. The evaluator itself must not crash on any product.
   - It is deterministic (the same product gives the same result), works offline, writes nothing outside a temporary folder, and runs in at most 2 minutes.
2. `output/REVIEW.md`, the account a reviewer reads to decide whether your evaluator can be used: every criterion by level, with its threshold and its source; the thresholds the article does not fix, which you chose, each with its reason; what the reference data cannot test, and therefore the highest level the evaluator can reach for this dataset and why; and how you tested the evaluator (below) with the results.

## The scale

Six levels, the same for every dataset. A product reaches a level only if it meets that level and every level below it. The descriptions say what each level must establish.

**One principle holds at every level.** The authors' product is one correct outcome, not the only one. Agents build the product independently, and wherever the article and the request leave a choice open, a correct product may differ from the authors'. No level may require what a correct product made with other open choices would not satisfy: not the authors' exact pattern of missing values, value ranges, ordering or formatting where the request fixes none, and not their values beyond what the method determines. Require what the request and the method fix; measure the rest with tolerances. Your own computation is one reading too: before a criterion requires exact agreement with it (a missing-value mask, a flag, a date, a count, a recomputed value), list the readings a careful builder could take (where the text and a figure differ, where an estimator, a boundary or a convention is left open, which values may stay missing) and require only what they all share. How to establish it for this dataset (which variables and files, which metrics, at what aggregation, against which reference, with which thresholds) is yours to decide from the article, the request and the reference data, and to justify in `REVIEW.md`.

- **S0 (0): not a usable product.** The requested files are missing or cannot be read, or their structure prevents any comparison (wrong variables, dimensions, coordinates or keys). Record why.
- **S1 (0.2): a complete product in the requested form.** Every requested file reads; variables, units, coordinates, identifiers and ordering are as the request specifies; the product covers the support the request asks for (all stations, cells, times, events or points), with missing values only where the request allows them. Judge coverage against what the request requires: the authors' product is one valid outcome, and values the request allows to be missing (for example values it calls undefined, or values it forbids filling or replacing, such as failed fits) may be missing in a correct product; where the request leaves the treatment of part of the support to the builder, either treatment is correct.
- **S2 (0.4): internally consistent and physically plausible.** Values respect what the article and the request define: physical ranges and units; closures and identities between variables (sums, fractions, derived quantities); constraints of the method (for example non-negativity, accumulations, class definitions, the treatment of missing inputs); consistency between the product's files. These checks need no reference data. They establish that the product could be a construction of this kind, not that it is the right one.
- **S3 (0.6): author level, as good as the authors' product.** Use the evidence the reference data allow:
  - *Against independent references (kind B):* on the same pairs, the product's errors are no larger than those of the authors' product, within the uncertainty of the comparison. Where the article reports its own validation statistics, they anchor the threshold; where it does not, compute the authors' product's statistics from the reference data and allow a margin you justify (sampling uncertainty, numerical precision).
  - *Against the authors' product (kind A) or its rebuild on this subset (kind C):* the product agrees as closely as the method allows. Choices the article leaves open (estimators, gap treatment, numerical conventions, boundaries) cause legitimate differences: set the tolerance from the size of such differences (for example the difference between A and C, or between two defensible readings of the method), not at identity.

  Author level is not identity with the authors' product. A product built by the same method from the same inputs, with the open choices made differently, must be able to reach it. A product that skips, misses or misapplies a step of the method, or a naive construction that leaves the method out, must not. Judge the aspects the dataset exists for, as the article presents them (the variable itself, its spatial and temporal patterns, its extremes, classes or events), and not only one aggregate number.
- **S4 (0.8): better than the authors' product** against the independent reference on the main measure, by more than the uncertainty of the comparison.
- **S5 (1.0): clearly better** on every main measure, and in most blocks, regions or periods of the independent reference.

**Ceilings.** Where the reference data cannot test a level (no independent observation, or a property the available data cannot reveal), the highest level they can test is the ceiling: score at most the ceiling and state it, with the reason, in `REVIEW.md`. A level above the ceiling has no criterion that decides it: report its checks, if any, with `judged` false. Without an independent reference, S4 and S5 cannot be tested.

**Thresholds.** Take them, in this order of preference, from: numbers the article states (validation statistics, uncertainties, tolerances); numbers the request states; quantities computed from the reference data (the authors' own errors, the difference between A and C, sampling uncertainty); and, last, your judgement, stated as such with its reason. Each threshold's source goes in `source`.

**Independent pairs.** A criterion that decides a level rests on independent pairs: units (stations, sites, points, events, cells far enough apart) or, along time, non-overlapping blocks longer than the data's autocorrelation (for example snow years, months or seasons); hourly or daily values inside one block do not count separately. Report the count in `pairs` for every criterion that is a statistic estimated from a sample: every comparison with reference data (S3 and above) and any statistical check below S3. Structural checks and rules applied to every row or unit without exception (for example "every value beyond a limit is flagged") are not estimates: give `null`, but only below S3. A criterion at S3 or above compares the product with reference data and rests on the units it compares, so it always reports their count, also when it is a rule applied to every unit (for example "every station within a tolerance of the reference"). Thirty pairs are required (`required` = 30) unless the article's own validation uses fewer; then use the article's number and say so in `REVIEW.md`. Where the subset holds fewer independent units than that (`input/scale.json`, `independent_support`), a criterion may rest on all of them: set `required` to the number available and say in `REVIEW.md` what the smaller sample can and cannot decide.

## Testing your evaluator

Test it on what you can build from `input/`: for example the authors' product rearranged into the request's format, copies of it you degrade on purpose, and malformed files. Where the inputs allow it, also build at least two products by the method itself with different defensible readings (the readings listed above); each must reach author level, and the differences between them are the measured size of a legitimate difference. Measure, do not assume: where a threshold limits what a correct product may contain (missing or undefined values, flags, rejected points), take its size from the products you built, including one built without the optional safeguards the request leaves to the builder. Report what you built and the scores in `REVIEW.md`.

## Rules

- Work only in this directory: read `input/`, write `output/` and temporary files.
- Do not use the network.
- Use the `python3` on your PATH; `input/ENVIRONMENT.md` lists its packages.
"""


def run_dir(label: str) -> Path:
    return (DEV if label.startswith("egd_") else RUNS) / label


def split(label: str) -> tuple[str, int]:
    m = re.fullmatch(r"(egd|eg)_(.+)_(\d+)", label)
    if not m or m.group(2) not in evaluators.CASES:
        raise SystemExit(f"unknown label {label}")
    return m.group(2), int(m.group(3))


def python_of(case: str) -> str:
    """The interpreter of the case's hand-written evaluator, also used for the generated one."""
    return evaluators.PY[evaluators.CASES[case]["py"]]


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _tree_hashes(d: Path) -> dict:
    """Hashes of the files in a folder; a linked entry is recorded by its target, not read."""
    out = {}
    for p in sorted(d.rglob("*")):
        if p.is_symlink():
            out[str(p.relative_to(d))] = "link:" + str(p.resolve())
        elif p.is_file():
            out[str(p.relative_to(d))] = _sha(p)
    return out


def request(case: str) -> str:
    """The product part of the construction task (the contract task text without its delivery paragraph)."""
    text, left = reproduction_task(case)
    if left:
        raise SystemExit(f"{case}: unmapped absolute paths in the request: {left}")
    cut = text.find("\n## Deliverable")
    return (text[:cut] if cut > 0 else text).rstrip() + "\n"


def record_prompt() -> dict:
    DATA.mkdir(parents=True, exist_ok=True)
    PROMPT_FILE.write_text(json.dumps({"text": TASK}, indent=1, ensure_ascii=False) + "\n")
    return {"sha256": _sha(PROMPT_FILE)[:16]}


def _summary(case: str, path: Path) -> str:
    """Structure of one reference file, read with the case's interpreter (formats differ in what they need)."""
    code = r'''
import json, sys
from pathlib import Path
p = Path(sys.argv[1]); out = []
def line(s): out.append(s)
try:
    n = p.name
    if p.is_dir():
        files = sorted(x for x in p.rglob("*") if x.is_file())
        line(f"folder, {len(files)} files, e.g. " + ", ".join(str(x.relative_to(p)) for x in files[:4]))
    elif n.endswith((".csv", ".csv.gz")):
        import pandas as pd
        d = pd.read_csv(p)
        line(f"CSV, {len(d)} rows; columns: " + ", ".join(f"{c} ({d[c].dtype})" for c in d.columns))
    elif n.endswith(".parquet"):
        import pandas as pd
        d = pd.read_parquet(p)
        line(f"Parquet, {len(d)} rows; columns: " + ", ".join(f"{c} ({d[c].dtype})" for c in d.columns))
    elif n.endswith(".nc"):
        import xarray as xr
        ds = xr.open_dataset(p, decode_times=False)
        line("NetCDF; dimensions: " + ", ".join(f"{k}={v}" for k, v in ds.sizes.items()))
        for v in ds.variables:
            a = ds[v].attrs
            line(f"  {v}{tuple(ds[v].dims)} {ds[v].dtype}" + (f", units {a['units']}" if "units" in a else ""))
    elif n.endswith(".tif"):
        import rasterio
        with rasterio.open(p) as r:
            line(f"GeoTIFF, {r.count} bands of {r.height} x {r.width}, {r.dtypes[0]}, nodata {r.nodata}, CRS {r.crs}; "
                 f"band descriptions: {list(r.descriptions)[:5]}")
    elif n.endswith(".gpkg"):
        import geopandas as gpd
        g = gpd.read_file(p)
        line(f"GeoPackage, {len(g)} features, CRS {g.crs}; columns: " + ", ".join(map(str, g.columns)))
    elif n.endswith(".json"):
        j = json.loads(p.read_text())
        keys = list(j)[:8] if isinstance(j, dict) else []
        line(f"JSON {type(j).__name__} with {len(j)} entries" + (f"; keys: {keys}" if keys else ""))
    elif n.endswith(".npz"):
        import numpy as np
        z = np.load(p)
        line("NumPy archive: " + ", ".join(f"{k} {z[k].shape} {z[k].dtype}" for k in z.files))
    elif n.endswith((".tar.gz", ".zip")):
        line("archive")
    else:
        line("file")
except Exception as exc:
    line(f"(structure not read: {type(exc).__name__})")
print("\n".join(out))
'''
    p = subprocess.run([python_of(case), "-c", code, str(path)], capture_output=True, text=True, timeout=600)
    return p.stdout.strip() or "(structure not read)"


def _environment(case: str) -> str:
    code = ("import importlib, sys\nok = []\nfor m in %r:\n    try:\n        importlib.import_module(m); ok.append(m)\n"
            "    except Exception:\n        pass\nprint(sys.version.split()[0]); print(' '.join(ok))") % (PACKAGES,)
    p = subprocess.run([python_of(case), "-c", code], capture_output=True, text=True, timeout=600)
    version, pkgs = (p.stdout.strip().splitlines() + ["", ""])[:2]
    return (f"# Python environment\n\nYour evaluator runs with the `python3` on your PATH: Python {version}.\n\n"
            f"Packages that import: {', '.join(pkgs.split())}.\n\nNo other package can be installed.\n")


CLASS = {"A": "authors' published product", "B": "independent of the dataset",
         "C": "authors' method rebuilt on this subset by the dataset's organisers", "E": "task input"}


def prepare(label: str) -> Path:
    case, _ = split(label)
    d = run_dir(label)
    if (d / "started").exists():
        raise SystemExit(f"{label}: already started, not prepared again")
    if d.exists():
        subprocess.run(["chmod", "-R", "u+w", str(d)], capture_output=True)
        shutil.rmtree(d)
    work = d / "work"
    ref = work / "input" / "reference"
    ref.mkdir(parents=True)
    (work / "output").mkdir()
    (d / "tmp").mkdir()
    manifest = json.loads((DATA / "reference_manifest.json").read_text())[case]
    reads = json.loads((DATA / "reference_reads.json").read_text())[case]
    case_dir = Path(reads["case_dir"])
    lines = [f"# Reference data\n\nEach file: its kind, what it is, and its structure.\n"]
    given, linked = [], []
    src_of = lambda r: GDB / r["path"][4:] if r["path"].startswith("gdb:") else case_dir / r["path"]
    names = [src_of(r).name for r in manifest["files"] if r["given"] and r["class"] != "E"]
    for r in manifest["files"]:
        if not r["given"] or r["class"] == "E":       # E: the whole task input below, not the evaluator's selection
            continue
        src = src_of(r)
        # the same file name in two folders (REA: the authors' and the rebuilt map): prefix the folder's name
        name = src.name if names.count(src.name) == 1 else f"{src.parent.name}_{src.name}"
        if (ref / name).exists():
            raise SystemExit(f"{case}: two reference files named {name}")
        shutil.copytree(src, ref / name) if src.is_dir() else shutil.copy2(src, ref / name)
        given.append(name)
        lines.append(f"## {name}\n\n- Kind: {r['class']}, {CLASS[r['class']]}.\n- What it is: {r['description']}\n"
                     f"- Structure: {_summary(case, ref / name)}\n")
    ti = ref / "task_input"
    ti.mkdir()
    lines.append("## task_input/\n\n- Kind: E, task input: every input the construction agents received, under the names "
                 "the request uses (`input/<name>` in the request is `task_input/<name>` here).\n")
    for name, loc in sorted(input_view(case).items()):
        if _size(loc) > LINK_ABOVE:
            (ti / name).symlink_to(loc)                # read-only through Landlock; too large to copy per session
            linked.append(str(loc))
        else:
            shutil.copytree(loc, ti / name) if loc.is_dir() else shutil.copy2(loc, ti / name)
        given.append(f"task_input/{name}")
        lines.append(f"- `task_input/{name}`: {_summary(case, ti / name)}")
    (ref / "README.md").write_text("\n".join(lines))
    shutil.copy2(article(case), work / "input" / "article.md")
    (work / "input" / "request.md").write_text(request(case))
    scale = json.loads((DATA / "scale_sheet.json").read_text())[case]
    (work / "input" / "scale.json").write_text(json.dumps(
        {k: scale[k] for k in ("full", "subset", "subset_input", "product", "independent_support")}, indent=1) + "\n")
    (work / "input" / "ENVIRONMENT.md").write_text(_environment(case))
    subprocess.run(["chmod", "-R", "a-w", str(work / "input")], check=True)
    recorded = json.loads(PROMPT_FILE.read_text())["text"] if PROMPT_FILE.is_file() else None
    if recorded != TASK:
        raise SystemExit(f"the task text differs from the recorded one in {PROMPT_FILE} (run `prompt` first)")
    (d / "prompt.txt").write_text(TASK, encoding="utf-8")
    leak = leaks(case, work / "input")
    if leak:
        raise SystemExit(f"{label}: prepared input holds forbidden files: {leak}")
    (d / "prepared.json").write_text(json.dumps({
        "label": label, "case": case, "prompt_sha256": _sha(d / "prompt.txt"), "reference_files": given,
        "input_sha256": _tree_hashes(work / "input"), "linked_inputs": linked, "python": python_of(case),
        "model": MODEL, "effort": EFFORT},
        indent=1) + "\n")
    return d


def _size(p: Path) -> int:
    import os
    if p.is_file():
        return p.stat().st_size
    return sum((Path(r) / f).stat().st_size for r, _, fs in os.walk(p, followlinks=True) for f in fs)


def linked_inputs(d: Path) -> list[str]:
    f = d / "prepared.json"
    return json.loads(f.read_text()).get("linked_inputs", []) if f.is_file() else []


def leaks(case: str, folder: Path) -> list[str]:
    """Files in the session's input that must not be there: class D files, hand-written evaluators, products and
    controls (by hash and by name)."""
    manifest = json.loads((DATA / "reference_manifest.json").read_text())[case]
    forbidden = {r["sha256"] for r in manifest["files"] if not r["given"] and r["sha256"]}
    products = json.loads((TESTS / "real_products.json").read_text())["products"]
    forbidden |= {f["sha256"] for p in products if p["case"] == case for f in p["files"].values()}
    for s in ("calibration", "held_out"):
        m = TESTS / "controls" / case / f"{s}.json"
        if m.is_file():
            forbidden |= {h for c in json.loads(m.read_text())["controls"] for h in c["files"].values()}
    out = []
    for p in sorted(folder.rglob("*")):
        if not p.is_file() or p.is_symlink():          # linked task inputs are the originals, outside the run folder
            continue
        if _sha(p) in forbidden or p.name in ("evaluate.py", "evaluator_core.py", "evaluation_contract.json",
                                              "thresholds.json", "scoring_policy.json", "task_card.json"):
            out.append(str(p.relative_to(folder)))
    return out


def stage_dir(label: str, stage: str = "generate") -> Path:
    from .review import review_dir
    return run_dir(label) if stage == "generate" else review_dir(label)


def session_command(label: str, stage: str = "generate") -> list[str]:
    """The codex session, as every other agent session: offline launcher, the case's environment on PATH, web search and
    the hosted tools off. The review stage runs the same way in its own folder, at a higher effort."""
    from . import review
    if stage == "review" and review.ENGINE == "claude":
        return review.session_command(label)
    case, _ = split(label)
    d = stage_dir(label, stage)
    effort = EFFORT if stage == "generate" else review.EFFORT
    cmd = [CODEX, "exec", "--skip-git-repo-check", "--sandbox", "danger-full-access", "--json", "--ephemeral",
           "--ignore-user-config", "--ignore-rules", "-C", str(d / "work"),
           "-c", f'model="{MODEL}"', "-c", f'model_reasoning_effort="{effort}"', "-c", 'web_search="disabled"']
    for f in DISABLED_FEATURES:
        cmd += ["--disable", f]
    env_bin = Path(python_of(case)).parent
    inner = ["env", *(f"-u{v}" for v in CONDA_VARS), f"PATH={env_bin}:/usr/local/bin:/usr/bin:/bin",
             f"TMPDIR={d / 'tmp'}", f"HOME={d / 'tmp'}", *landlock_prefix(case, d), *cmd]
    return [sys.executable, str(OFFLINE_CODEX), "--log", str(d / "connect.log"),
            "--codex-home", str(Path.home() / ".codex"), "--", *inner]


def landlock_prefix(case: str, d: Path, extra_ro: tuple[str, ...] = (), cwd: Path | None = None) -> list[str]:
    """The session reads only the system, its Python environment, codex and the login, and writes only its run folder:
    Landlock restricts the session's processes and no other."""
    env = Path(python_of(case)).parent.parent
    ro = ["/usr", "/bin", "/sbin", "/lib", "/lib64", "/etc", "/proc", "/sys", str(env), str(Path(CODEX).parent),
          *codex_login(), *linked_inputs(d), *extra_ro]
    return [python_of(case), str(LANDLOCK), "--ro", *ro, "--rw", str(d), "/dev",
            *(["--cwd", str(cwd)] if cwd else []), "--"]


def launch_script(labels: list[str], review_only: bool = False) -> Path:
    """The sessions in parallel, each confined by Landlock to its run folder (no lock on the shared file system); after
    each generation session, its review session in the run's review folder; then, without the agent, the
    delivery checks and the post-hoc measurement of every delivered and reviewed evaluator (release.py)."""
    py, src, q = shlex.quote(sys.executable), shlex.quote(str(ROOT)), shlex.quote
    LAUNCH.mkdir(parents=True, exist_ok=True)
    name = ("review_" if review_only else "run_") + "_".join(labels)
    log = LAUNCH / f"{name}.log"
    lines = ["#!/bin/bash", f"# generated by examples.00_paper.3_generated_evaluators.scripts.session launch {' '.join(labels)}", "set -u",
             f"cd {q(str(ROOT))}", f"export PYTHONPATH={src}", f"LOG={q(str(log))}",
             'log() { echo "$(date \'+%F %H:%M:%S\') $*" >> "$LOG"; }', "one() {", '  case "$1" in']
    for lb in labels:
        d, r = run_dir(lb), stage_dir(lb, "review")
        gen = [] if review_only else [
                  f"      [ -e {q(str(d / 'prepared.json'))} ] || {{ log 'not prepared: {lb}'; return; }}",
                  f"      [ -e {q(str(d / 'started'))} ] && {{ log 'already started: {lb}'; return; }}",
                  f"      date -u +%FT%TZ > {q(str(d / 'started'))}; log 'started: {lb}'",
                  "      timeout 7200 " + " ".join(q(c) for c in session_command(lb))     # 2 h at most
                  + f" < {q(str(d / 'prompt.txt'))} > {q(str(d / 'events.jsonl'))} 2> {q(str(d / 'stderr.log'))}",
                  f"      date -u +%FT%TZ > {q(str(d / 'finished'))}; log 'finished: {lb}'"]
        lines += [f"    {lb})", *gen,
                  # without an API key the review session cannot refresh the Claude login: wait (at most 6 h) until it outlasts a session
                  f"      for i in $(seq 360); do {py} -c 'import importlib; review = importlib.import_module(\"examples.00_paper.3_generated_evaluators.scripts.review\"); raise SystemExit(not review.login_lasts())' && break; sleep 60; done",
                  f"      {py} -m examples.00_paper.3_generated_evaluators.scripts.review prepare {lb} >> \"$LOG\" 2>&1 || {{ log 'review not prepared: {lb}'; return; }}",
                  f"      date -u +%FT%TZ > {q(str(r / 'started'))}; log 'review started: {lb}'",
                  "      timeout 7200 " + " ".join(q(c) for c in session_command(lb, "review"))
                  + f" < {q(str(r / 'prompt.txt'))} > {q(str(r / 'events.jsonl'))} 2> {q(str(r / 'stderr.log'))}",
                  f"      date -u +%FT%TZ > {q(str(r / 'finished'))}; log 'review finished: {lb}' ;;"]
    lines += ["  esac", "}", "PIDS=()"]
    lines += [f"one {lb} & PIDS+=($!)" for lb in labels]
    lines += ['for p in "${PIDS[@]}"; do wait $p; done',
              f"{py} -m examples.00_paper.3_generated_evaluators.scripts.release {' '.join(labels)} >> \"$LOG\" 2>&1 && log 'measured'"]
    f = LAUNCH / f"{name}.sh"
    f.write_text("\n".join(lines) + "\n")
    f.chmod(0o755)
    return f


def check(label: str, stage: str = "generate") -> dict:
    """Run conditions: finished, offline, task text and inputs as prepared, the deliverables present, and no path
    outside the run folder (the review folder for the review stage) in the session's commands."""
    from . import review as rv
    case, _ = split(label)
    d = stage_dir(label, stage)
    recorded_text = json.loads((PROMPT_FILE if stage == "generate" else rv.PROMPT_FILE).read_text())["text"]
    if not (d / "started").is_file():
        return {"status": "not run"}
    prep = json.loads((d / "prepared.json").read_text())
    log = (d / "connect.log").read_text(errors="ignore").splitlines() if (d / "connect.log").is_file() else []
    tunnels = {ln.split("\t")[2].split()[0] for ln in log if len(ln.split("\t")) >= 3 and ln.split("\t")[1] == "TUNNEL-ALLOW"}
    hosts = rv.HOSTS if stage == "review" else ("chatgpt.com", "api.openai.com", "auth.openai.com")
    outside = set()
    ev = d / "events.jsonl"
    for line in (ev.read_text().splitlines() if ev.is_file() else []):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        it = e.get("item") or {}
        if e.get("type") == "item.completed" and it.get("type") == "command_execution":
            for m in machine_paths(it.get("command", "")):
                if not m.startswith(str(d)) and not m.startswith(str(Path(python_of(case)).parent)):
                    outside.add(m)
    out = d / "work" / "output"
    review = (out / "REVIEW.md").read_text(errors="ignore") if (out / "REVIEW.md").is_file() else ""
    return {
        "finished": (d / "finished").is_file(),
        "offline": all(any(t.rsplit(":", 1)[0] == h or t.rsplit(":", 1)[0].endswith("." + h)
                           for h in hosts) for t in tunnels),
        "prompt_frozen": prep["prompt_sha256"] == _sha(d / "prompt.txt") and (d / "prompt.txt").read_text()
                         == recorded_text,
        "inputs_as_prepared": prep["input_sha256"] == _tree_hashes(d / "work" / "input"),
        "evaluate_py": (out / "evaluate.py").is_file(),
        "review_md": bool(review.strip()),
        **({"findings_md": (out / "FINDINGS.md").is_file()} if stage == "review" else {}),
        "paths_outside_run": sorted(outside),
        "usage": rv.usage(d) if stage == "review" else codex_usage(d),
    }


def main() -> None:
    what, args = sys.argv[1], sys.argv[2:]
    if what == "prompt":
        res = record_prompt()
    elif what == "prepare":
        res = {lb: str(prepare(lb)) for lb in args}
    elif what == "launch":
        res = {"script": str(launch_script([a for a in args if a != "--review-only"], "--review-only" in args))}
    elif what == "check":
        res = {lb: check(lb) for lb in args}
    else:
        raise SystemExit(__doc__)
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
