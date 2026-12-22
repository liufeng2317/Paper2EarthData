# Reproducing the enhanced GNSS IWV product

From the `deliverables` directory, run:

```bash
python3 workflow/run.py --input ../../../input --output rerun
python3 workflow/run.py --sample
```

The first command reconstructs the full product. The second executes the shipped one-station-window self-check. Scientific constants and screening thresholds are declared in `params.json`; overrides may be supplied with `--params changes.json`. Inputs remain read-only and temporary extraction is run-local.
