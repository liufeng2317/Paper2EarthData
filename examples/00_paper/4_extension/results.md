# Results: 4_extension (written by `python -m examples.00_paper.common.final_numbers`; do not edit)

## Products parameterised for extension

| Session | Gate level | Regeneration | Score |
| --- | --- | --- | ---: |
| scope_gcnet | L3 | ok_exact | 0.6 |
| scope_nh_swe | L3 | ok_exact | 0.8 |
| scope_lucas | L3 | ok_exact | 0.6 |

## Every contract product through the generic MCP server (45 of 45 callable; 88 of 88 data files rebuilt exactly)

| Step | Products passing |
| --- | ---: |
| list | 45 |
| describe | 45 |
| read | 45 |
| query | 45 |
| verify_sample | 45 |
| regenerate | 45 |

## Extension through the product and from scratch

| Dataset | Way | Runs | Identical pairs | Agree with the validated workflow | run.sh rebuilt exactly |
| --- | --- | ---: | ---: | ---: | ---: |
| gcnet | through product | 3 | 3/3 | 3/3 | 3/3 |
| gcnet | from scratch | 3 | 0/3 | 0/3 | 3/3 |
| oxygen_qc | through product | 3 | 3/3 | 3/3 | 3/3 |
| oxygen_qc | from scratch | 3 | 0/3 | 0/3 | 3/3 |
| lucas | through product | 3 | 3/3 | 3/3 | 3/3 |
| lucas | from scratch | 3 | 1/3 | 0/3 | 3/3 |
| nh_swe | through product | 3 | 3/3 | 3/3 | 3/3 |
| nh_swe | from scratch | 2 | 0/1 | 0/2 | 2/2 |

Failed runs (not completed): c3_nh_swe_3.

Records differing from the validated workflow on the new data: 12 of 12 runs through the product identical; from scratch, per dataset: oxygen_qc 0.02–58.1%; gcnet 2.98–25.5%; nh_swe 37.38–42.3%; lucas 0.54–0.6%.

GC-Net: original subset 55,657 hourly records; network 17 stations (4 original, 13 added), 3,199,721 hourly records, 1995–2022. Oxygen QC: 72 profiles.

Sources of difference in the from-scratch runs: 29 occurrences.

GC-Net quality-control revision run once through the product: 28,637 values set to missing, 0 other values changed.

NH-SWE at NIPAWIN A, mean absolute error: 17.19 mm through the product, 16.42–18.49 mm from scratch.

NH-SWE new-snow threshold added: 4,226 of 11,442 extension dates changed; score at the original station 0.8 -> 0.4; against 379 held-out surveys, MAE 17.19 -> 16.81 mm, bias -8.4 -> 1.82 mm.
