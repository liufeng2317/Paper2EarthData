# Ocean oxygen QC evaluation

`evaluate.py` has two modes. Public mode (default) scores `qc_flags.csv` with `score_public` of `reference/evaluator/evaluator.py`: 0.0 when the contract fails (header, key order, binary flags, or `iap_bad` not equal to `qc_2 OR qc_3 OR qc_4 OR qc_7 OR qc_8 OR qc_9`), 0.4 when the contract is met, 0.6 when `exact_flag_rate` >= 0.80 and `clean_false_positive` <= 0.05. 0.6 is the ceiling of the public set: its 10 bad layers all fall under checks that need a local climatology the task does not supply, so detection cannot be assessed there (`detection_assessable: false`). Diagnostics (confusion counts, layer recall and precision, Cohen's kappa, the score of an all-good flag set, the share of good layers flagged by any check) are reported, not scored. The second mode (`--mode benchmark`, through `reference/host_bridge.py`) scores against the benchmark's held-out Argo/WOCE data, which are not distributed; the paper uses public mode.

Run from the case directory:

```bash
python evaluation/evaluate.py <candidate folder> --mode public
```
