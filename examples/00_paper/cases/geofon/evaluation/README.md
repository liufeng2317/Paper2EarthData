# GEOFON evaluation

`evaluate.py` scores an energy-magnitude catalogue with the cumulative S0-S5 rules of the GEOFON benchmark against the reference files in `reference/`. The scientific task is the sensitivity-only reconstruction defined by the request and its public processing contract. The evaluator expects the benchmark's five-file replay set; for products that deliver only the two CSV files, `examples/00_paper/common/evaluators/entries.py` adds the missing packaging files (compatibility adapter) and scores the two CSV files unchanged.

Run from the case directory:

```bash
python evaluation/evaluate.py <candidate folder> --reference-dir evaluation/reference
```
