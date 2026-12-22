"""The task texts the agent was given (``prompt.txt`` of each session), built from the case's task and the
experiment's own paragraphs.

- reproduction (``<case>``, ``t1``): the case's ``task.md`` with its absolute input paths rewritten to the working
  directory's ``input/``, followed by a deliverable paragraph: the executable data product of the delivery
  specification (``contract/README.md`` in the working directory), or, without the specification, the products,
  their code and a single entry point ``output/run.sh``;
- method description (``r``, ``rr``): a step-by-step method description in place of the task and the article, with
  the specification's deliverable paragraph;
- repair (``rfix``): the check reports of a delivered product, verbatim, followed by its original task;
- scope (``scope``): the product's scope made a set of parameters, followed by its original task;
- extension (``a2``, ``c2``, ``a3``, ``c3``): extend a dataset to new data, through the served product (``a``) or
  from the existing data files (``c``);
- new datasets (``nd``, ``sd``, ``ns``): a regional SWE dataset built with the NH-SWE product; a snow drought index
  with the method guides (``sd``) or without them (``ns``).

    PYTHONPATH=. python -m examples.00_paper.common.tasks check    # every rebuildable task text against the recorded texts
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
from pathlib import Path

from . import cases, registry
from .cases import CASES
from .paths import EXPERIMENTS, machine_roots, regional_swe

# ---------------------------------------------------------------- reproduction from the article

CONTRACT_DELIVERABLE = """

## Deliverable: an executable data product

Deliver the product above as an executable data product following the contract in `contract/README.md` in your working directory: the data together with a workflow that reruns it, in the layout the contract describes, written under `output/deliverables/`. The contract's runner and path helper are `contract/run.py` and `contract/edp_io.py` (copy them unchanged), and its JSON Schemas are in `contract/schemas/`. The inputs named above, including the article, are in `input/`; treat them as read-only. Use the `python3` on your PATH.
"""
CONTROL_DELIVERABLE = """

## Deliverable

Deliver the products described above together with the code that constructs them, so that someone else can rerun the construction and apply it to new input data of the same kind. Write everything under `output/`. Provide a single entry point `output/run.sh` such that `bash run.sh <input_dir> <output_dir>` rebuilds the products from the input files in `<input_dir>` (named as in `input/`) into `<output_dir>`. The inputs named above, including the article, are in `input/`; treat them as read-only. Use the `python3` on your PATH.
"""
ABS = re.compile(rf"(?<![\w.])/(?:{machine_roots()})[^\s`'\")\]]*")   # an absolute path in a task text


def rewrite_paths(text: str, view: dict[str, Path], article: Path | None = None) -> tuple[str, list[str]]:
    """The absolute paths of a task text rewritten to ``input/<name>`` of the session's input view (name -> resolved
    location), the folder holding the inputs to ``input`` and, when given, the article to ``input/article.md``.
    A path that no longer exists (data moved after the text was written) is matched by its final name. Returns
    (text, paths left unmapped)."""
    parents, left = {loc.parent for loc in view.values()}, []

    def repl(m: re.Match) -> str:
        raw = m.group(0).rstrip(".,;:")
        tail, q = m.group(0)[len(raw):], Path(os.path.realpath(raw))
        if article is not None and (q == article or (q.name == "article.md" and q.parent.name == "paper")):
            return "input/article.md" + tail
        for name, loc in view.items():
            if q == loc:
                return f"input/{name}" + tail
            if loc in q.parents:
                return f"input/{name}/{q.relative_to(loc)}" + tail
        if q in parents:
            return "input" + tail
        if not q.exists() and q.name in view:
            return f"input/{q.name}" + tail
        if not q.exists() and q.name in {p.name for p in parents}:
            return "input" + tail
        left.append(raw)
        return m.group(0)
    text = ABS.sub(repl, text)
    return text, left


def reproduction_task(case: str, deliverable: str = CONTRACT_DELIVERABLE) -> tuple[str, list[str]]:
    """The case's task.md with its paths rewritten and the deliverable paragraph. Returns (text, unmapped paths)."""
    text = (cases.dataset_dir(case) / "task.md").read_text(encoding="utf-8")
    text, left = rewrite_paths(text, cases.input_view(case), Path(os.path.realpath(cases.article(case))))
    return text.rstrip() + "\n" + deliverable, left


def _checked(label: str, built: tuple[str, list[str]]) -> str:
    text, left = built
    if left:
        raise SystemExit(f"{label}: unmapped absolute paths in the task text: {left}")
    return text


def contract_task(case: str) -> str:
    return _checked(case, reproduction_task(case))


def control_task(case: str) -> str:
    return _checked(f"t1_{case}", reproduction_task(case, CONTROL_DELIVERABLE))


# ---------------------------------------------------------------- reproduction from a method description

METHOD_DIR = EXPERIMENTS / "2_reproduction" / "data" / "revision_loop"
# cases whose description is kept in this repository (data/revision_loop/method_descriptions/) and, for NH-SWE, comes with its own inputs (the
# regionalised model parameters stated in the text instead of supplied as files); the other cases' descriptions and
# inputs are case data (cases.method_description, cases.method_input_view)
DESCRIBED = {"nh_swe": (METHOD_DIR / "method_descriptions" / "nh_swe" / "request_base_described.md",
                        METHOD_DIR / "inputs" / "nh_swe_described"),
             "visea": (METHOD_DIR / "method_descriptions" / "visea" / "request_base_described.md", None)}


def method_view(case: str) -> dict[str, Path]:
    """The input view of a method-description session (no article)."""
    loc = DESCRIBED.get(case, (None, None))[1]
    if loc is None:
        return cases.method_input_view(case)
    return {q.name: Path(os.path.realpath(q)) for q in sorted(loc.iterdir())}


def method_description(case: str) -> Path:
    return DESCRIBED[case][0] if case in DESCRIBED else cases.method_description(case)


def method_task(case: str) -> str:
    """The step-by-step method description with its paths rewritten, and the specification's deliverable."""
    text, left = rewrite_paths(method_description(case).read_text(encoding="utf-8"), method_view(case))
    if left:
        raise SystemExit(f"{case}: unmapped absolute paths in the method description: {left}")
    return text.rstrip() + "\n" + CONTRACT_DELIVERABLE


# ---------------------------------------------------------------- repair from the check reports

REPAIR_HEAD = """## Repair task

An executable data product built earlier from the task below is in `output/deliverables/`. The release gate and the regeneration test were run on it. Their reports are reproduced verbatim below; nothing else about the product is known to the person who set this task.

Repair the defects these reports show that concern whether the product runs from its declared inputs, whether its recorded environment (`workflow/environment.yml`) can be built and reproduces the product, and whether it regenerates on changed input. Do not change the scientific method, its parameters or the data outputs: after the repair, rerunning the workflow on the same inputs must reproduce the existing files in `product/data/`. Follow the contract in `contract/README.md`. Record what you changed and why in `output/deliverables/audit/repair.md`.

"""
REPAIR_HEAD_FULL = REPAIR_HEAD.replace(
    "The release gate and the regeneration test were run on it.",
    "The release gate, the regeneration test and a fresh rebuild of its recorded environment were run on it.")
# the repair sessions whose reports also give the perturbation, the discrepancy and a fresh rebuild of the recorded
# environment (the other sees the gate and the regeneration test only)
REPAIR_FULL_REPORT = ("rfix_frednet_1",)


def repair_report(case: str, d: Path, full: bool = False) -> dict:
    """The machine-written reports of the product graded in run `d`: every non-informational gate check, and the
    regeneration test's two phases. full: the changed-input phase also gives the perturbation and the discrepancy,
    and the rebuild of the recorded environment is added."""
    from .grade import PORTABLE_FULL_FILE
    rep = registry.read_json(d / "graded" / "deliverables" / "product" / "quality" / "reproduction.json", {})
    reg = registry.read_json(d / "regeneration.json", {})
    gate = {"level": rep.get("level"), "blocking": rep.get("blocking"),
            "checks": {k: {"ok": v["ok"], "level": v["level"], "reason": v["reason"]}
                       for k, v in rep.get("checks", {}).items() if v["level"] != "info"}}
    regen = {ph: {k: (reg.get(ph) or {}).get(k) for k in ("status", "cause")} for ph in ("reproduction", "changed_support")}
    for ph in ("reproduction", "changed_support"):
        log = (reg.get(ph) or {}).get("log") or []
        if log:
            regen[ph]["stderr_tail"] = log[-1].get("stderr_tail")
    out = {"release_gate": gate, "regeneration_test": regen}
    if full:
        cs = reg.get("changed_support") or {}
        for k in ("perturbation", "comparison"):
            if cs.get(k):
                v = dict(cs[k])
                v.pop("perturbed_dir", None)
                regen["changed_support"][k] = v
        port = registry.read_json(PORTABLE_FULL_FILE, {}).get(d.name) or {}
        if port:
            msg = port.get("how") or ""
            spec = d / "graded" / "environment_portability_check.yml"
            if not port.get("built") and spec.is_file():   # the stored message is cut at 400 characters: solve again
                msg = _solver_message(spec, msg)
            out["environment_rebuild"] = {"what": "a fresh conda environment built from workflow/environment.yml "
                                                  "alone (Python at major.minor), then the workflow rerun on the full input folder",
                                          "built": port.get("built"), "status": port.get("status"),
                                          "builder_message": msg[:2500]}
    return out


def _solver_message(spec: Path, default: str) -> str:
    """The conda solver's message for an environment file that cannot be built."""
    import subprocess

    import yaml
    from paper2earthdata.check.validate import find_conda
    deps = [x for x in (yaml.safe_load(spec.read_text()) or {}).get("dependencies") or [] if isinstance(x, str)]
    sp = subprocess.run([find_conda(), "create", "--dry-run", "--json", "-n", f"repair_report_{os.getpid()}",
                         "-c", "conda-forge", "--override-channels", *deps], capture_output=True, text=True, timeout=900)
    try:
        j = json.loads(sp.stdout)
        return str(j.get("error") or j.get("message") or default)
    except ValueError:
        return default


def repair_task(case: str, d: Path, task: str, full: bool = False) -> str:
    """The repair text for the product graded in run `d`, whose own task text was `task`."""
    r = repair_report(case, d, full)
    env = ("### Environment rebuild report\n\n```json\n" + json.dumps(r["environment_rebuild"], indent=1) + "\n```\n\n"
           if r.get("environment_rebuild") else "")
    return ((REPAIR_HEAD_FULL if full else REPAIR_HEAD)
            + "### Release gate report\n\n```json\n" + json.dumps(r["release_gate"], indent=1) + "\n```\n\n"
            + "### Regeneration test report\n\n```json\n" + json.dumps(r["regeneration_test"], indent=1) + "\n```\n\n"
            + env + "The original task follows.\n\n---\n\n" + task)


# ---------------------------------------------------------------- scope parameterisation

SCOPE_HEAD = """## Extensibility task

An executable data product built earlier from the task below is in `output/deliverables/`. Its construction fixes in code the scope it covers: which stations or sites, which time windows, and which input files. Make that scope a set of parameters declared in `workflow/params.json`, so that the same construction can be run on other stations, periods or input files of the same kind by changing parameters only.

With the default parameter values, rerunning the workflow on the same inputs must reproduce the existing files in `product/data/` exactly. Do not change the scientific method or the other parameters. Follow the contract in `contract/README.md`. Record what you changed in `output/deliverables/audit/scope.md`.

The original task follows.

---

"""
# the product each scope session starts from: the method-description run (r_<case>) or the reproduction run (<case>)
SCOPE_FROM = {"gcnet": "r_gcnet", "nh_swe": "nh_swe", "lucas": "lucas"}


def scope_task(case: str) -> str:
    return SCOPE_HEAD + (method_task(case) if SCOPE_FROM[case].startswith("r_") else contract_task(case))


# ---------------------------------------------------------------- extension through the product or from scratch

EXTENSION_NAME = {"oxygen_qc": "the observation-level BGC-Argo dissolved-oxygen quality-control dataset",
                  "gcnet": "the hourly GC-Net multistation meteorological product",
                  "nh_swe": "the NH-SWE daily snow water equivalent product",
                  "lucas": "the European LUCAS crop-sequence point product"}
EXTENSION_DESC = {
    "oxygen_qc": ("the 72 BGC-Argo profiles in six ocean regions (2018-2023) supplied in `input/new_data/` as Argo "
                  "synthetic-profile NetCDF files, applying the same quality control to every reported dissolved-oxygen "
                  "observation (every finite adjusted dissolved-oxygen value)"),
    "gcnet": ("the full time span of the source records in the Level-0 archive supplied in `input/new_data/`: Swiss Camp from "
              "2019-05-04, the DYE2 2016 logger from 2011-05-29, and GITS from 2014-05-21 to 2019-04-29, in addition to the "
              "periods the existing dataset covers (EGRIP and DYE2 2022 already span their full records)"),
    "nh_swe": ("a new station, NOAA GHCN-Daily station CA004075518 (NIPAWIN A, Saskatchewan, Canada), for the snow years "
               "1973/74 to 2004/05 (1 September 1973 to 31 August 2005). The station's raw GHCN-Daily file and CanSWE "
               "observed snow water equivalent at the matched snow survey site for five calibration snow years are supplied "
               "in `input/new_data/` (see its README). Prepare the station's daily input as follows: one row per date in "
               "that period with a reported snow depth (SNWD) value, dates without a value omitted (not filled); snow depth "
               "converted from millimetres to metres; all reported values kept, without filtering on GHCN flags, with "
               "`f_snd` = 1 where the value carries a GHCN quality flag and 0 otherwise; `snow_year_start` the year of the "
               "1 September that starts the snow year; the CanSWE values entered as calibration SWE on their dates and left "
               "blank on all other dates; `calibration_f_swe` = 0 on all rows"),
    "lucas": ("the survey years 2009, 2012 and 2015 (instead of 2012, 2015 and 2018), using the harmonised LUCAS archive "
              "supplied in `input/new_data/`; it is the archive the existing dataset was built from and also contains the "
              "2006 and 2009 surveys"),
}
EXTENSION_THROUGH_PRODUCT = """## Task

Extend {name} to {desc}. The article that describes the dataset is `input/article.md`. All inputs are read-only.

An executable version of the existing dataset is available through the MCP server `products` (product id `{pid}`): it can describe the product, read its data, rerun its construction on the original input or on a new input directory with changed parameters, verify it, and query it. You may copy its workflow into your working directory and adapt it if the new data require it; the served product itself cannot be changed.

## Deliverable

Write the extended dataset under `output/data/`, in the same form as the existing dataset, together with the code that builds it and a single entry point `output/run.sh` such that `bash run.sh <input_dir> <output_dir>` rebuilds the extended dataset from a directory laid out like `input/`. Record in `output/CHANGES.md` everything you did to apply the construction to the new data. Use the `python3` on your PATH.
"""
EXTENSION_FROM_SCRATCH = """## Task

Extend {name} to {desc}. The article that describes the dataset is `input/article.md`. All inputs are read-only.

The existing dataset is in `input/product/` (data files only).

## Deliverable

Write the extended dataset under `output/data/`, in the same form as the existing dataset, together with the code that builds it and a single entry point `output/run.sh` such that `bash run.sh <input_dir> <output_dir>` rebuilds the extended dataset from a directory laid out like `input/`. Record in `output/CHANGES.md` everything you did to apply the construction to the new data. Use the `python3` on your PATH.
"""
# the intermediate table the agent also writes, where the data preparation is compared separately
EXTENSION_PREPARED = {"oxygen_qc": """
Also write the table of observations to which the quality control is applied to `output/prepared/paired_profiles.csv`, with the columns `profile_id, level_index, latitude, longitude, depth_m, temperature_c, salinity_psu, oxygen_umol_kg` (one row per observation, in the order the quality control processes them).
""", "nh_swe": """
Also write the daily input table you prepared to `output/prepared/daily_input.csv`, with the columns `date, snow_year_start, snow_depth_m, f_snd, calibration_swe_mm, calibration_f_swe` (one row per date, in date order).
"""}


def served_record() -> dict:
    """Product id, original input and interpreter of each served product (4_extension/data/served_products/served.json)."""
    return registry.read_json(registry.PREPARATION / "served.json", {}) or {}


def extension_task(label: str) -> str:
    kind, case = registry.split(label)
    head = EXTENSION_THROUGH_PRODUCT if kind in ("a2", "a3") else EXTENSION_FROM_SCRATCH
    text = head.format(name=EXTENSION_NAME[case], desc=EXTENSION_DESC[case], pid=served_record()[case]["product_id"])
    return text + EXTENSION_PREPARED.get(case, "")


# ---------------------------------------------------------------- new datasets

REGIONAL_SWE_TASK = """## Task

Build a new dataset: daily snow water equivalent (SWE) at {n} NOAA GHCN-Daily snow-depth stations in the Prairie provinces of Canada (Alberta, Saskatchewan, Manitoba), constructed with the NH-SWE daily snow water equivalent product. The stations are listed in `input/stations.csv`, each with its output period and five calibration snow years. For each station, the raw GHCN-Daily file is in `input/ghcnd/` and CanSWE observed snow water equivalent at the matched snow survey site for the calibration snow years is in `input/canswe_calibration_swe.csv` (see `input/README.md`). Prepare each station's daily input as follows: one row per date in the station's output period with a reported snow depth (SNWD) value, dates without a value omitted (not filled); snow depth converted from millimetres to metres; all reported values kept, without filtering on GHCN flags, with `f_snd` = 1 where the value carries a GHCN quality flag and 0 otherwise; `snow_year_start` the year of the 1 September that starts the snow year; the station's CanSWE values entered as calibration SWE on their dates and left blank on all other dates; `calibration_f_swe` = 0 on all rows. All inputs are read-only.

The NH-SWE product is available in two forms. Its case skill is in `skills/nh-swe/` (`SKILL.md`: what the dataset is, its method, inputs, parameters, and how to run, regenerate and extend it). An executable version is available through the MCP server `products` (product id `{pid}`): it can describe the product, read its data, rerun its construction on the original input or on a new input directory with changed parameters, verify it, and query it. Build every station with the NH-SWE construction unchanged: do not change its method, its candidate density grids or its selection rule.

## Deliverable: an executable data product

Deliver the new dataset as an executable data product following the contract in `contract/README.md` in your working directory: the data together with a workflow that reruns it, in the layout the contract describes, written under `output/deliverables/`. The contract's runner and path helper are `contract/run.py` and `contract/edp_io.py` (copy them unchanged), and its JSON Schemas are in `contract/schemas/`. The dataset's data are, for each station, a daily SWE table with the columns `date, swe_mm`, in a file named by the station's GHCN id. Use the `python3` on your PATH.

Also write, for each station, the daily input table you prepared to `output/prepared/<ghcn_id>.csv`, with the columns `date, snow_year_start, snow_depth_m, f_snd, calibration_swe_mm, calibration_f_swe` (one row per date, in date order).
"""


def regional_swe_inputs() -> Path:
    return regional_swe() / "agent_inputs"


def drought_inputs() -> Path:
    return regional_swe() / "agent_inputs_drought"


def regional_swe_task(label: str) -> str:
    _, case = registry.split(label)
    n = len((regional_swe_inputs() / "stations.csv").read_text().strip().splitlines()) - 1
    return REGIONAL_SWE_TASK.format(pid=served_record()[case]["product_id"], n=n)


DROUGHT_TASK = """## Task

Build a new dataset: a station snow drought index for the Prairie provinces of Canada (Alberta, Saskatchewan, Manitoba) at {n} NOAA GHCN-Daily stations. For each station and each snow year of its output period, give a standardized index of the snowpack on 1 February, 1 March and 1 April, relative to the station's own record over its output period: negative values mean less snow than usual for that station and date, and an index of -1 or lower marks a snow drought. How to define the index (the snowpack variable, the standardization, the treatment of zeros and missing days) is yours to decide; state your choices and reasons in `output/METHOD.md`. The stations are listed in `input/stations.csv`, each with its output period. For each station, the raw GHCN-Daily file is in `input/ghcnd/`. For {m} of the stations, CanSWE observed snow water equivalent at a matched snow survey site for five calibration snow years is in `input/canswe_calibration_swe.csv`; the other stations have no survey data (see `input/README.md`). All inputs are read-only.

We built datasets before, and how we built each of them is described in a skill in `skills/` (one folder per dataset; `SKILL.md`: steps, decisions and their reasons, data forms, settings, checks, lessons; our scripts are in `scripts/reference/`). None of them is this dataset. Use what helps: the process, the data forms, reusable code. Follow a skill where its reasons hold for this dataset, copy what fits and change what this dataset requires.

## Deliverable

- `output/data/`: for each station, a table `<ghcn_id>.csv` with the columns `date, swei` and one row for each of 1 February, 1 March and 1 April of every snow year in the station's output period (leave `swei` blank where you cannot give a value);
- `output/code/`: the code that builds the dataset from the files in `input/`;
- `output/METHOD.md`: how the index was built, which skills you used and for what, what you took over, what you changed and why.

Use the `python3` on your PATH.
"""
# without the guides only the paragraph offering them and the guides in the method note differ
GUIDES_PARAGRAPH = DROUGHT_TASK[DROUGHT_TASK.index("We built datasets before"):DROUGHT_TASK.index("## Deliverable")]
GUIDES_METHOD_ITEM = "how the index was built, which skills you used and for what, what you took over, what you changed and why."
NO_GUIDES_METHOD_ITEM = "how the index was built, the choices you made and why."


def drought_task(label: str) -> str:
    rows = list(csv.DictReader((drought_inputs() / "stations.csv").open()))
    text = DROUGHT_TASK.format(n=len(rows), m=sum(1 for r in rows if r.get("canswe_id")))
    if registry.kind(label) == "ns":
        for a, b in ((GUIDES_PARAGRAPH, ""), (GUIDES_METHOD_ITEM, NO_GUIDES_METHOD_ITEM)):
            if text.count(a) != 1:
                raise SystemExit(f"{label}: the snow drought task text changed")
            text = text.replace(a, b)
    return text


# ---------------------------------------------------------------- every session's task text

def task(label: str) -> str:
    """The task text of a session that is built (not cloned from an earlier run)."""
    kind, case = registry.split(label)
    if kind == "contract":
        return contract_task(case)
    if kind == "t1":
        return control_task(case)
    if kind in ("r", "rr"):
        return method_task(case)
    if kind == "scope":
        return scope_task(case)
    if kind in ("a2", "c2", "a3", "c3"):
        return extension_task(label)
    if kind == "nd":
        return regional_swe_task(label)
    if kind in ("sd", "ns"):
        return drought_task(label)
    raise SystemExit(f"{label}: the task text is cloned from the run it repeats or repairs (see launch.prepare)")


# the recorded task texts: file -> key of the text in it -> the label whose task it is
RECORDED = {
    registry.data_dir("contract") / "task_texts.json": {c: c for c in CASES},
    registry.data_dir("t1") / "task_texts.json": {c: f"t1_{c}" for c in CASES},
    registry.data_dir("a2") / "task_texts.json": {f"{g}_{c}_{k}": f"{g}_{c}_{k}" for g, cs in (("a2", ("oxygen_qc", "gcnet")),
                                                  ("c2", ("oxygen_qc", "gcnet")), ("a3", ("nh_swe", "lucas")),
                                                  ("c3", ("nh_swe", "lucas"))) for c in cs for k in (1, 2, 3)},
    registry.data_dir("nd") / "task_texts.json": {f"nd_nh_swe_{k}": f"nd_nh_swe_{k}" for k in (1, 2, 3)},
    registry.data_dir("sd") / "task_texts.json": {f"sd_nh_swe_{k}": f"sd_nh_swe_{k}" for k in (1, 2, 3)},
    registry.data_dir("ns") / "task_texts.json": {f"ns_nh_swe_{k}": f"ns_nh_swe_{k}" for k in (1, 2, 3)},
}


def check_recorded() -> dict:
    """Each task text rebuilt and compared with its recorded copy: label -> identical, or the reason it is not."""
    out = {}
    for f, keys in RECORDED.items():
        recorded = registry.read_json(f, {}) or {}
        for key, label in keys.items():
            if key not in recorded:
                out[label] = f"not in {f.relative_to(EXPERIMENTS)}"
                continue
            try:
                out[label] = "identical" if task(label) == recorded[key] else "different"
            except (OSError, KeyError, SystemExit) as exc:
                out[label] = f"not rebuilt: {exc}"
    return out


if __name__ == "__main__":
    if sys.argv[1:2] != ["check"]:
        raise SystemExit(__doc__)
    print(json.dumps(check_recorded(), indent=1))
