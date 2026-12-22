# Reproducing the bounded REA phenology product

Run from the deliverables directory:

```bash
python workflow/run.py --input ../../input --output rerun
python workflow/run.py --sample
```

The input directory must contain `article.md` and the supplied `public_a/` tree. The workflow reads no network data. Scientific parameters are declared in `params.json`; overrides use the contract runner's `--params` option. The construction stage derives the raster dimensions and transform from annual MCD12Q1, verifies every input raster against it, decodes MCD12Q2 days-since-1970 to day of year, applies annual land-cover masks, and fuses the available coherent source pairs. The evidence stage reopens all outputs and checks registration, physical coherence, mask behavior, source counts, the 2014–2015 transition, and non-degenerate variation.

The sample contains a 20×10 spatial window for all years and sources. It runs the same scripts and is checked against exact expected outputs.
