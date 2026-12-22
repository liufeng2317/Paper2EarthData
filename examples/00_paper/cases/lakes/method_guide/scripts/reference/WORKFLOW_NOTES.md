# Reproducing the Greenland lake derivative

Run the complete product from a directory containing the four named inputs:

```bash
python workflow/run.py --input input --output reproduced
```

Run the shipped whole-lake sample and compare it with its expected outputs:

```bash
python workflow/run.py --sample
```

The construction stage performs archive inspection, geometry standardization, annual
union/area construction, temperature aggregation, OLS trend estimation, diagnostics,
and visualization. The validation stage independently reopens and recomputes the
scientific outputs. Parameters may be changed with `--params changes.json`; changing
the direct-water method list or trend threshold changes the scientific interpretation.

No network access or upstream satellite classification is part of this workflow.
