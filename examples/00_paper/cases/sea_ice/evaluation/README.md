# Sea-ice age evaluation

`evaluate.py` scores the sea-ice age product in stages: S1 readable (0.0), S2 usable: source date, grid, masks and at least 90% valid-source coverage (0.2), S3 scientifically consistent: closure of the class concentrations against the observed final-day SIC and the physical bound that, without surviving ice, age cannot exceed one year plus the 16-day offset (0.4), S4 similarity of the two broad ice classes with the author reference at >= 90% author-valid coverage (0.6). S5 (1.0) needs an independent validation that this case does not have; that is not a failure. The author's age formula is reported as the diagnostic `author_age_formula_ok`. `continuous_similarity_score` = 0.6 x clip(1 - (first-year MAE + surviving-ice MAE)/2, 0, 1) is a diagnostic. Candidates represent 1 October whereas the author reference is an October monthly product.

Run from the case directory:

```bash
python evaluation/evaluate.py --output-dir <candidate folder> --reference-dir evaluation/reference
```
