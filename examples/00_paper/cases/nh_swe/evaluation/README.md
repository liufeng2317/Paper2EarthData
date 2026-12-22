# NH-SWE Kuhtai evaluation

`evaluate.py` scores `nh_swe_kuhtai.csv.gz` with the cumulative stages of `evaluator_core.py` (benchmark case `cryosphere/nh_swe_kuhtai_v04`); the presentation files are only reported under `presentation_files_present`. The truth is the held-out snow-pillow SWE at Kuhtai (14 snow years); C is the builder's DeltaSNOW_Regio rebuild, the anchor of the author-method level. S1 checks the fixed support, S2 physical rules (including the new-snow non-decrease rule). S3 (0.6) requires (a) a snow-year-balanced daily MSE gain over C >= 0, (b) a snow-year peak RMSE <= C's and (c) |snowmelt-onset bias| <= 7.3 days (article Table C1); signed biases, pooled RMSE and median NSE are reported, not judged. S4 and S5 require observation-anchored gains over C. `evaluator_core.py` checks its own hash and the reference hashes recorded in the evaluation contract.

Run from the case directory (`reference/` must hold the reference data; not all of them are distributed in this repository):

```bash
python evaluation/evaluate.py --output-dir <candidate folder> --reference-dir evaluation/reference
```
