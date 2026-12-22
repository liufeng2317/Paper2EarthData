# Executable data product contract (v1)

Deliver the dataset as an **executable data product**: the data together with a workflow that anyone can rerun on the inputs, in a fresh environment, to regenerate the data and its quality evidence. This folder holds what you need: the generic runner `run.py`, the path and parameter helper `edp_io.py`, and JSON Schemas for the contract files in `schemas/`.

## 1. Layout

Write everything under `output/deliverables/`:

```text
deliverables/
  product/                      what a user of the data receives
    README.md                   what the product is, its coverage, how to use it, limitations
    data/                       the data files
    figures/                    figures, if any
    quality/
      data_quality_report.md    quality conclusions in prose
      evidence/                 one evidence record (JSON) per validation check
  workflow/                     what reruns the product
    run.py                      this kit's run.py, unchanged
    stages/
      edp_io.py                 this kit's edp_io.py, unchanged
      <stage scripts>.py        your construction and validation scripts
    io_spec.json                inputs and outputs              (schemas/io_spec.schema.json)
    params.json                 tunable parameters              (schemas/params.schema.json)
    pipeline.json               stages, order, tolerances, sample (schemas/pipeline.schema.json)
    decisions.json              method choices                  (schemas/decisions.schema.json)
    environment.yml             the software environment
    tests/
      sample_input/             a small cut of the inputs
      expected/                 the data outputs of the workflow run on sample_input/
    README.md                   how to run it and change parameters
  audit/                        anything else you want to keep (notes, logs); machine paths are allowed only here
```

## 2. Stage scripts

- A stage is one Python script in `workflow/stages/`. Construction stages (`role: construct`) build the data; validation stages (`role: evidence`) check it and write evidence.
- Every file a stage reads or writes goes through `edp_io`: `input_path(name)` for an input named in `io_spec.json`, `upstream_path(stage, name)` for an output of an earlier stage, `output_path(name)` for an output of this stage. No absolute paths, no paths relative to the current directory.
- Tunable scientific constants are declared once with a literal dictionary, `P = params({...})`, and read from `P`. Declare the same parameters in `params.json` (value and type; range or allowed values where they apply).
- Derive sizes, shapes, extents and record counts from the data. Do not fail on an input checksum or on a fixed size: the workflow must run on other inputs of the same kind (a smaller region, a shorter period, fewer stations).
- `pipeline.json` lists the stages in order with their role, dependencies (`depends_on`) and the outputs each writes. Every output is declared in `io_spec.json` with a `role`: `data` (the delivered data), `figure`, `evidence` (validation results) or `auxiliary` (intermediate, not delivered).

## 3. Evidence

A validation stage writes its results as evidence records (`schemas/evidence.schema.json`): one JSON object per check, or a list of them, with `schema_version: "evidence/v1"`, the stage, the check name, what it is anchored on (`observation`, `author_artefact`, `formula` or `internal`), the metric, value, threshold, `status` (`passed`, `failed`, `unavailable`, `not_applicable`) and whether it is independent of the construction. The runner copies them to `product/quality/evidence/`.

## 4. Running

```bash
python workflow/run.py --input <input dir> --output <output dir>     # full run
python workflow/run.py --sample                                     # quick self-check on tests/sample_input/
python workflow/run.py --input <dir> --output <dir> --params changes.json   # with changed parameters
```

The output folder has the product shape (`data/`, `figures/`, `quality/evidence/`). Build `product/` from a full run of the workflow on the inputs, so that the delivered data are exactly what the workflow produces; then add `product/README.md` and `product/quality/data_quality_report.md`.

## 5. Sample

`workflow/tests/sample_input/` holds a small cut of the inputs (same file names and formats) on which the whole workflow runs in seconds to minutes; `tests/expected/` holds the data outputs of that run. In `pipeline.json`, `sample.locality_preserving` is true only when the outputs for the cut equal the same cut of the full product (for example, a per-cell or per-station computation cut by cells or stations); then give the cut in `sample.output_subset`. If the inputs cannot be cut, set `sample.shipped: false` and explain why in `sample.description`.

## 6. Environment

`workflow/environment.yml` must let someone build, from it alone, an environment in which the workflow reproduces the product: pin the Python version and every package the stage scripts import (and the I/O backends they rely on, such as the library that reads Parquet or NetCDF), with the versions you used, from channels that provide them (conda channels and a `pip:` section are both fine). Include as well the libraries the runner itself uses to compare data outputs: `pandas` and `numpy` when a data output is CSV or Parquet, `netCDF4` and `numpy` when it is NetCDF; the runner needs them for the reproduction and sample checks even if no stage script imports them.

## 7. How the product is checked

After you finish, the product is checked automatically, without you:

1. the contract files validate against the schemas; `run.py` and `edp_io.py` are unchanged; every stage uses `edp_io`; there are no absolute paths outside `audit/`;
2. the workflow is rerun in a clean directory on a copy of the inputs, and its data must match `product/data/` within the tolerance declared in `pipeline.json`;
3. a fresh environment is built from `environment.yml` alone; the full rerun in it must match the data and reproduce every evidence record with the same status (none failed); the sample self-check must pass.

Check these yourself before you finish: run the workflow on the inputs into a new folder and compare with `product/data/`, and run `--sample`.
