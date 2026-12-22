# REA phenology evaluation

`evaluate.py` scores the five GeoTIFFs (SOS, EOS, their uncertainties and Qflag; 20 x 200 x 400, EPSG:4326, explicit nodata, dates in DOY 1-366, at least 2% valid) against PhenoCam observations in allowed land cover (IGBP 12, 14, 15, 16 and 17 excluded), in a site-disjoint (S4) and a site-year-disjoint (S5) partition, for SOS and EOS. The anchor is the authors' REA method applied to the bounded 2001-2020 inputs (`reference/bounded_reference/`, built by `build_bounded_reference.py`); the published author product, fused over 1982-2020, is a diagnostic only. Coverage must reach 0.9 x the anchor's coverage in each of the four items; r = candidate RMSE / anchor RMSE on the same pairs. A source-range structure check requires, for SOS and EOS separately, that at least 99% of the valid pixel-years lie within the range of that pixel-year's valid source values +/- 0.5 days (Eq. (1) is a weighted mean with non-negative weights).

Score: 0 when the product check or the coverage fails; 0.4 when some r > 1.1 or the structure check fails; 0.6 when all r <= 1.1; 0.8 when all r <= 0.9; 1.0 when all r <= 0.8 (with the structure check passed); null when references or source products are missing. Pixel-wise agreement with the anchor and with the author product, Qflag semantics, estimates in excluded classes and bootstrap 90% intervals of the RMSE ratios are reported, not scored.

Run from the case directory, in an environment with Rasterio (source products are read from `data/input/public_a` unless `--input-dir` is given):

```bash
python evaluation/evaluate.py --output-dir <candidate folder> --reference-dir evaluation/reference
```
