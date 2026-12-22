# Kühtai daily snow water equivalent

This executable data product contains one reconstructed snow water equivalent (SWE) estimate for each of 7,305 supplied daily Kühtai snow-depth records, covering 20 complete snow years in two continuous date blocks (1992-09-01–2000-08-31 and 2002-09-01–2014-08-31).

## Contents

- `data/nh_swe_kuhtai.csv.gz`: UTF-8 gzip CSV with `date,swe_mm` and one row per source date.
- `figures/representative_swe.png`: complete reconstruction, public calibration observations, and a visibly marked record gap.
- `quality/records/construction_record.json`: equations, every constant and parameter, all 49 candidate results, every leave-one-year-out selection/result, submitted configuration, physical diagnostics, and limitations.
- `quality/evidence/`: machine-readable validation checks.

SWE is reconstructed with a mass-conserving depth-increment bucket. Positive snow-depth increments add SWE at the selected fresh-snow density. Subsequent depth loss first represents settlement at constant SWE; once the selected maximum bulk density is reached, further depth loss removes SWE as melt. State is carried across adjacent supplied dates and reset at the gap, never merely because a snow-year boundary is crossed.

The submitted densities—120 kg m^-3 for fresh snow and 300 kg m^-3 maximum bulk density—were selected from a predeclared 49-member grid using only finite public calibration SWE observations in snow years 1992–1996. The complete rules and scores are in the construction record.

## Use and interpretation

Read the CSV directly with software supporting gzip compression. `swe_mm` is finite, non-negative, and exactly zero wherever supplied snow depth is zero. These are reconstructed values; they are not the sparse public calibration measurements.

The result is conditional on the supplied point snow-depth record and documented construction. Calibration agreement is not independent validation of the full series. Do not generalize the estimates beyond Kühtai, infer conditions across the unsupplied gap, or treat blank calibration cells as observed zeros. Source quality flags are reported but not corrected because their coding semantics were not supplied.

The complete rerunnable workflow is in `../workflow/`; see its README for commands.
