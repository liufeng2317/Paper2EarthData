# Build an executable data product from a dataset article

This folder holds a published dataset article (`input/{article}`) and the input data it describes (`input/`). Rebuild the dataset from these inputs and deliver it as an executable data product: the data together with the workflow that produces them, its software environment and its validation records.

## The dataset

{task}

## Rules

- Treat `input/` as read-only and use only the data in it; do not download other data.
- The article is the method description. Follow it where it specifies a choice; where it leaves a choice open, decide from the data and established practice, and record the decision with its reason in `workflow/decisions.json`.
- Follow the product contract in `contract/README.md` and write the product under `output/deliverables/`. Copy `contract/run.py` and `contract/edp_io.py` unchanged into `workflow/`; the JSON Schemas of the contract files are in `contract/schemas/`.
- Record each validation check as an evidence record in `product/quality/evidence/`.

## Check the product

Run the check and revise the product until it reports level L3 or higher:

```bash
paper2earthdata check output/deliverables --input input
```

The check validates the contract files, runs the workflow on its sample input and reruns it on the full input in a clean copy, comparing the result with `product/data/`. When it passes, release the product (this writes `manifest.json`; add `--no-fresh` if conda is not available):

```bash
paper2earthdata release output/deliverables --input input --name "<dataset name>"
```
