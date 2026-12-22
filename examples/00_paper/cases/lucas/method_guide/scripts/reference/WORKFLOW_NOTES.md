# Reproducing the LUCAS crop-sequence point product

Run from the deliverable root with Python 3:

```bash
python workflow/run.py --input ../../input --output rerun
python workflow/run.py --sample
```

By default the input directory contains `lucas_harmo_uf.zip`. Scope parameters in `params.json` select the archive, its CSV member, exactly three increasing survey years, and an optional list of point IDs (empty means all sites). The runner does not hard-code a row count, so compatible regional subsets can be processed when they still contain at least eight distinct frequency vectors. The cluster count and all other scientific parameters are unchanged. `decisions.json` documents alternatives and justifications.

For example, save an overrides object and pass it with `--params`:

```json
{
  "input_archive": "compatible_lucas.zip",
  "archive_member": "compatible_lucas.csv",
  "survey_years": [2015, 2018, 2022],
  "site_point_ids": [12345678, 23456789]
}
```

The contract keeps the declared artifact filename `lucas_crop_sequence_2012_2018.csv` stable across parameterized runs; its `lc1_<year>` columns and contents reflect the chosen years.

The construction stage streams the parameter-selected archive member and retains only eight source columns for the three selected years and sites. It then joins by `point_id`, computes unnormalised frequencies, z-standardizes the eight features, fits the deterministic classifier once, writes the CSV, and plots the completed rows. The evidence stage reopens the CSV and recomputes its frequency fields from the released LC1 codes.
