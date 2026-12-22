# FReDNet velocity workflow

Run the complete product from the reproduction snapshot directory:

```bash
python run.py --input ../../../input/reproduction_igb14_2002_2022 --output /tmp/frednet-product
```

Run the shipped one-station self-check with `python run.py --sample`. The construction stage first verifies every entry in `public_manifest.json`, when supplied, then parses the declared PBO grammar and applies the method contract. The evidence stage checks the released table, method diagnostics, convergence, frame declaration and figure readability.

`README.md` and `execution_output_contract.json` are optional declared inputs because the full public manifest records and verifies them, while compatible or sample inputs may omit both when their manifest does not list them.

The three scientific method parameters are exposed for contract completeness, but the authoritative `method_contract.json` fixes their production values and the stage refuses conflicting overrides. `days_per_year` controls the time coordinate; `figure_dpi` affects presentation only.
