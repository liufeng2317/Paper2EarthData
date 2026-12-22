# Reproducing the Southern Ocean SSS correction

Run from the deliverable root:

```bash
python3 workflow/run.py --input <input-directory> --output <new-output-directory>
python3 workflow/run.py --sample
```

The workflow fits a fixed-seed Extra Trees model to ship-observed practical salinity and applies it once, in source order, to every prediction row. Parameters can be overridden with `--params changes.json`; changing them requires re-evaluating the cruise-group validation evidence.

The input article informs interpretation and quality reporting but is not needed at execution time. No identifier is a model feature. The correction is deterministic with one computational thread.
