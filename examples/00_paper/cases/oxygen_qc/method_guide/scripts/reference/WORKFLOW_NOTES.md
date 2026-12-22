# Reproducing the bounded oxygen QC product

Run from the deliverable root:

```bash
python3 workflow/run.py --input ../../../input --output rerun
python3 workflow/run.py --sample
```

The input directory must preserve the names in `io_spec.json`. The workflow uses only source observations and the four supplied public-support tables. It never modifies inputs, interpolates observed levels, or retrieves data. Parameters are documented in `params.json`; overrides are accepted through the runner's `--params` option, although changing scientific thresholds produces a deliberate variant rather than the released product.

`construct_qc.py` writes the two tables, method metadata, and PNG. `validate_qc.py` independently checks the required invariants and emits one evidence record per validation check. Checks 1, 8, and 9 remain disabled because their published spatial dependencies were not supplied.
