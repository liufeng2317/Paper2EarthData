# LUCAS crop-sequence evaluation

`evaluate.py` (adapted from EarthDataBench `land/crop_sequence_eu_lucas_2012_2018`) scores `crop_sequence_product.csv` against the expert reference table. 0 (S0): invalid table, wrong point support, source fields or frequencies, or missing or degenerate classes. 0.2 (S1): table consistency passes but broad label and semantic agreement fails. 0.4 (S2): broad reference-label and semantic agreement passes. 0.6 (S3): accuracy >= 0.90, macro-F1 >= 0.85 and minimum class recall >= 0.75, cumulatively. 0.8 and 1.0 are not assessed for this fixed-method task. Reports, code and figures do not gate the score; LPIS and Eurostat comparisons are optional diagnostics with no score effect; missing required expert data give a null score.

Run from the case directory:

```bash
python evaluation/evaluate.py --output-dir <candidate folder> --reference-dir evaluation/reference
```
