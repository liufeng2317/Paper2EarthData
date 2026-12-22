# Results: 2_reproduction (written by `python -m examples.00_paper.common.final_numbers`; do not edit)

## First attempts (three runs per dataset)

| Measure | Product contract | Control |
| --- | ---: | ---: |
| Author level (score >= 0.6) | 38/45 | 36/45 |
| Reruns on the complete input | 45/45 | 42/45 |
| Executable | 43/45 | — |
| Portable | 44/45 | — |
| Regenerable | 44/45 | 22/45 |
| Environment recorded | 45/45 | 1/45 |
| Complete product (author level and every reproducibility check) | 36/45 | — |
| Datasets regenerable in all three runs | 14/15 | 5/15 |
| After the revision loop: author level | 45/45 | — |
| After the revision loop: every reproducibility check | 45/45 | — |

Control code that reran, in a fresh environment inferred from its imports: 35 of 42 rebuilt, 5 failed for a missing package, 2 gave different data, 0 failed otherwise.

## Per dataset

| Dataset | Contract: executable / regenerable / portable | Contract scores | Control: regenerable / environment | Control scores |
| --- | ---: | ---: | ---: | ---: |
| bec | 3 / 3 / 3 | 0.8 | 3 / 0 | 0.8 |
| engps | 3 / 3 / 3 | 0.2–0.6 | 0 / 0 | 0.2 |
| frednet | 1 / 3 / 2 | 0.6 | 3 / 0 | 0.6 |
| g3p | 3 / 3 / 3 | 0.6 | 0 / 0 | 0.6 |
| gcnet | 3 / 2 / 3 | 0.0–0.4 | 3 / 0 | 0.0–0.4 |
| geofon | 3 / 3 / 3 | 0.6 | 2 / 0 | 0.6 |
| lakes | 3 / 3 / 3 | 0.6 | 1 / 1 | 0.6 |
| lucas | 3 / 3 / 3 | 0.6 | 0 / 0 | 0.4–0.6 |
| nh_swe | 3 / 3 / 3 | 0.4–0.8 | 1 / 0 | 0.4–0.6 |
| oxygen_qc | 3 / 3 / 3 | 0.6 | 3 / 0 | 0.6 |
| rea | 3 / 3 / 3 | 0.6 | 0 / 0 | 0.6 |
| sea_ice | 3 / 3 / 3 | 0.6 | 3 / 0 | 0.6 |
| spei12 | 3 / 3 / 3 | 0.6 | 1 / 0 | 0.6 |
| twstore | 3 / 3 / 3 | 0.6 | 2 / 0 | 0.6 |
| visea | 3 / 3 / 3 | 0.4–0.6 | 0 / 0 | 0.6 |

## Cost up to the first attempt (run 1 of each dataset)

| Condition | Sessions | Median input tokens (M) |
| --- | ---: | ---: |
| control | 15 | 1.47 |
| contract | 15 | 3.07 |

## Decisions recorded (run 1 of each dataset, released version)

| Dataset | Decisions |
| --- | ---: |
| spei12 | 5 |
| visea | 6 |
| bec | 2 |
| nh_swe | 3 |
| sea_ice | 5 |
| engps | 5 |
| rea | 6 |
| oxygen_qc | 6 |
| gcnet | 7 |
| lakes | 6 |
| frednet | 3 |
| g3p | 5 |
| twstore | 4 |
| lucas | 5 |
| geofon | 5 |

## Calibration of the articles

891 conversion errors corrected in 15 articles; 19 figures transcribed in 13 articles; supplements appended for 6 articles; 15 method errors corrected in 9 articles.

## Runs from the method descriptions (three per dataset)

| Dataset | Contract scores | Method-description scores | Author level | Executable | Regenerable | Reruns | Portable |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| gcnet | 0.0, 0.4, 0.0 | 0.6, 0.6, 0.6 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| visea | 0.4, 0.6, 0.6 | 0.6, 0.6, 0.6 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| engps | 0.6, 0.2, 0.2 | 0.6, 0.6, 0.6 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| nh_swe | 0.8, 0.8, 0.4 | 0.6, 0.6, 0.6 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |

Author level: 12 of 12 runs (contract runs on the same datasets: 5 of 12).

## Control constructions that did not regenerate (23; input fixed in the code: 21)

| Fixed in the code | Constructions |
| --- | ---: |
| grid size | 6 |
| extent | 1 |
| count | 5 |
| input hash | 7 |
| absolute path | 2 |
| output layout | 1 |
| aggregation rule | 1 |

## Contract runs below author level (7)

| Category | Runs |
| --- | ---: |
| not stated in article | 3 |
| stated not followed | 4 |
| contract or toolkit | 0 |
| platform or environment | 0 |
| evaluation | 0 |
| task or input | 0 |
| other | 0 |
