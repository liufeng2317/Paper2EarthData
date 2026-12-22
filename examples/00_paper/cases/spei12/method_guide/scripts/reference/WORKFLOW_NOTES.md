# SPEI-12 workflow

Run the complete product from the deliverable directory:

```bash
python workflow/run.py --input ../../input --output rerun
```

The input directory must contain `monthly_precipitation_pet.nc`. Run the shipped spatial-cut self-check with:

```bash
python workflow/run.py --sample
```

Parameters may be overridden with `--params overrides.json`. Changing `accumulation_months` changes the index timescale even though the output filename remains `spei12.nc`; retain 12 for this product. The workflow is deterministic and uses one computational thread.
