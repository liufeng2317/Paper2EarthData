# Reproducing the GEOFON sensitivity-calibrated energy magnitudes

Run from the deliverables directory with the supplied scientific input directory:

```bash
python3 workflow/run.py --input ../../input/input --output rerun
```

The runner verifies paths, executes construction and evidence stages, and collects the two CSV files, PNG, and evidence records into a product-shaped output. To run the shipped deterministic fixture and compare it with both expected and delivered data:

```bash
python3 workflow/run.py --sample
```

`serialization_decimals` and `figure_dpi` can be overridden with a JSON parameter file. Scientific constants are not tunable here: they are read from the supplied authoritative processing and propagation contracts.
