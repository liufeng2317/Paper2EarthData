# Re-running the G3P-comparable product

From `deliverables/`, run:

```bash
python3 workflow/run.py --input ../../input --output rerun
python3 workflow/run.py --sample
```

The input directory is the directory containing `G3P/`. Construction never reads the official `GWSA` file; only the dependent validation stage does. Parameters can be overridden with a JSON object passed through `--params` as described in the contract runner help.

The workflow keeps the supplied 250-km filtering, aligns components by calendar month to available TWS months, applies the strict majority-land mask, calculates the equation-1 residual, and propagates component uncertainty in quadrature. The in-situ scan is deliberately bounded by `max_wells_per_region`.
