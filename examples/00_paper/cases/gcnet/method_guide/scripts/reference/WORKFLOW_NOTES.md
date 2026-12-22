# Reproducing the GC-Net hourly product

From the `deliverables` directory, run:

```bash
python3 workflow/run.py --input ../../input --output rerun
```

The input directory must contain `gcnet_l0_inputs.zip`. The workflow reads the archive directly and does not modify it. Outputs are collected into `rerun/data`, `rerun/figures`, and `rerun/quality/evidence`; construction diagnostics remain in `rerun/_stages/construct`.

Run the deterministic format-preserving self-check with:

```bash
python3 workflow/run.py --sample
```

Construction scope and scientific constants are declared in `params.json`. Overrides use a JSON object passed with `--params`.

`scope_archive_members` is the exact ordered member inventory expected inside the ZIP. `scope_windows` controls output order and, for each window, its `station_id`, unique `label`, inclusive UTC `start`/`end`, parsing/QC `profile`, and source-member bindings. Supported profiles are:

- `egrip_toa5` (`sources.primary`)
- `swiss_nead` (`sources.primary`)
- `dye2_2016_toa5` (`sources.primary`)
- `dye2_2022_nead` (`sources.primary`)
- `gits_toa5` (`sources.table046` and `sources.table048`)

To use another archive of the same formats, place it under the declared logical input name `gcnet_l0_inputs.zip`, then override both scope parameters as needed. For example, an override can retain only the Swiss Camp item and change its UTC bounds; all row counts, validation slices, and figure rows are derived from that item. Input-member names may also be changed to bind a compatible file to the appropriate profile. The construction verifies that every binding is listed in `scope_archive_members`, labels are unique, bounds are valid, and paired GITS keys align exactly.

Changing the other parameters changes fixed scientific rules and produces a sensitivity run rather than the released product.
