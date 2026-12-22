# Write an evaluator for a dataset

This folder holds a published dataset article (`input/article.md`), the task that a product of this dataset fulfils (`input/task.md`), the input data of that task (`input/data/`) and reference data (`output/evaluator/reference/`, each file described with its kind in `reference.json`). Write an evaluator: a program that scores any product built for the task by how closely it reproduces the published dataset.

## What to deliver, in `output/evaluator/`

- `evaluate.py`: `python evaluate.py --output-dir <the product's data folder> --reference-dir <reference folder>` prints one JSON object: `score` (0 to 1), `score_level` and `stages`, a list of `{"stage", "passed", "reasons", "metrics"}`. The stages are cumulative: S1 (score 0.2) the product's records and format as the task requires; S2 (0.4) physical and internal consistency; S3 (0.6, author level) agreement with the reference as close as the published dataset's own; S4 and S5 (0.8, 1.0) closer than that. A product scores the level of the last stage it passes in order. `reasons` and `metrics` are shown to the agent that builds the product: report what you measured, never reference values.
- `evaluator.json`: the product data file and its columns (`data_file`, `keys`, `values`), the rewrites that keep the data (`rewrites`: `float_format`, and `column_order` and `row_order` where the task leaves the order of the columns or rows open), and optionally where the report counts independent pairs (`independent_pairs`: `{"path": "stages.S3.metrics.<name>", "minimum": <n>}`).
- `REVIEW.md`: every criterion with its stage, what it checks, its threshold, the source of the threshold (article section, task, or the quantity measured on which reference file) and why.
- Optionally `changed_inputs/<name>/`: a copy of the input folder changed in one way (records removed: `{"kind": "subset"}`, or values changed: `{"kind": "modified", "between": {"<column>": ["<first>", "<last>"]}}`, in `change.json`), on which a correct workflow must still run (see the paper2earthdata documentation of the regeneration test).

## Design principles

- A reproduction delivers one correct product; an evaluator must accept every product that a correct reading of the article can yield and reject degraded ones. The authors' product and your own reading are each only one reading: where the article leaves a choice open, require only what all readings share and measure the rest with a tolerance.
- Derive each threshold first from the article, the task or quantities measured on the reference data, and only then from judgment; never set a threshold at a value measured on one product.
- Judge author level against a reference suited to the inputs of the task. When the task's inputs differ from the authors', use an independent reference (observations not used in the construction).
- Read the data as any correct product may write them: by column names rather than positions, with missing values kept as missing, class labels as the article or task names them.

## Rules

Work offline and only with the files of this folder. Test the evaluator on products written in different ways, not only on ones you built yourself: the same data with other column orders, number formats or compression must score the same.
