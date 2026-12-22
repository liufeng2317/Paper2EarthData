# Kühtai SWE executable workflow

Run the full product from this directory:

```bash
python run.py --input ../../../input/input_open --output rerun_output
```

Run the shipped deterministic sample check with `python run.py --sample`. All scope and scientific parameters are declared once in `params.json` and accessed by both stages through `edp_io`; an override JSON can be supplied with `--params`.

Scope is controlled by `input_file`, `site_label`, and `date_windows`. `input_file` is relative to the directory passed with `--input`; it selects a single-station gzip CSV with the documented schema. `site_label` supplies the station/site name in human-readable metadata and the figure. `date_windows` is an array of inclusive `{start_date, end_date}` objects; windows may not overlap, source order is preserved, and model state resets at each window boundary. An empty array selects every input date. For example:

```json
{
  "input_file": "another_station.csv.gz",
  "site_label": "Another station",
  "date_windows": [{"start_date": "2005-09-01", "end_date": "2010-08-31"}]
}
```

Changing a candidate grid changes the predeclared search and should be accompanied by a new construction review. Density selection continues to use eligible public calibration observations in the selected input file even when they fall outside the requested output windows; this lets an output period without calibration observations use the same documented calibration method.

The construction stage reads the compressed source CSV, performs the auditable calibration search, and writes the data, figure, and construction record. The validation stage independently recalculates the recurrence and checks the delivered structure and scientific invariants.
