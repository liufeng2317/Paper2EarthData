# Reproducing the Arctic sea-ice-age transition product

Run from the deliverable directory with Python 3:

```bash
python workflow/run.py --input input --output rerun
```

The input directory must contain `public_a_open.tar.gz` and `article.md`. The workflow decodes CF packing and masks, selects transitions from decoded time bounds, constructs the NetCDF, reopens it for the figure, and independently writes validation evidence. Tunable constants are in `params.json`; override them with `--params changes.json`.

For the shipped deterministic self-check:

```bash
python workflow/run.py --sample
```

The sample intentionally uses the complete small bounded archive: cutting the spatial support would alter forward-advection boundary behaviour.
