# Evaluation

The evaluator of NH-SWE at Kühtai, as used in the paper (`evaluate.py`, `evaluator_core.py`). It scores the product's daily snow water equivalent (`nh_swe_kuhtai.csv.gz`) in cumulative stages: S1 the fixed support, S2 physical rules, S3 (score 0.6, author level) agreement with the held-out snow-pillow observations at least as close as the authors' method, S4 and S5 further gains over it.

```bash
paper2earthdata evaluate <product> --evaluator evaluation          # or: python evaluation/evaluate.py --output-dir <product>/product/data --reference-dir evaluation/reference
```

The same folder drives the evaluation loop (`paper2earthdata evaluation-service`), in which the agent sees the reports only.

`reference/` holds the thresholds (`evaluation_contract.json`) and the reference data: the input (`public_a`), the held-out snow-pillow SWE at Kühtai (`private_b`; Kühtai observations, CC BY 4.0, doi:10.5281/zenodo.556110), the authors' method rebuilt on the same input (`private_c`) and the original Alpine calibration (`original_alpine_parameters`). The evaluator checks its own hash and those of the reference data. Do not give this folder to the agent that builds the product: it holds the held-out observations. The agent may see the evaluation report only.

`evaluator.json` describes the product data file the evaluator scores, for the tests of the evaluator (`paper2earthdata evaluator test evaluation --base product`: C1–C4 pass, C5 is not declared). `changed_inputs/` holds two changed copies of the input for the regeneration test: the last three snow years removed (`shorter_period`, the retained days must keep their values) and the snow depth of the snow year 2005 multiplied by 1.2 (`deeper_snow_2005`, that year's SWE must change).
