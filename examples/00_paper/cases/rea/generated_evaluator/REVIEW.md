# Evaluator review

## Outcome and ceiling

The evaluator grades the five scientific GeoTIFFs supplied to it. The run contract says that the two figures and reports requested during construction are not present in the evaluated product folder, so their absence is not graded.

The ceiling is **S5**. Kind-B PhenoCam observations provide 118 transition-date rows (56 SOS and 62 EOS) and 63 independent site-years at 23 sites on the subset. That is enough for the default 30-pair RMSE comparisons at S4–S5. For the S5 “most blocks” test, sites are the independent blocks; all 23 available sites are required, as permitted by the scale when fewer than 30 independent units exist.

The evaluator is deliberately sequential: failure at a level returns the preceding level. A and C are treated as two valid readings. At S3, a product is compared to both and the closer one is used for each transition variable. The comparison uses only the cells where no date-decoding or validity convention can change the set of sources (below), and the tolerances come from the measured spread between independent REA readings, not from identity with A or C.

## Criteria

| ID | Level | Requirement and threshold | Source |
|---|---:|---|---|
| `S0_READABLE` | S0 | All five named core GeoTIFFs exist and can be read. | Request, Core outputs |
| `S1_SCHEMA` | S1 | Every raster is 20 bands × 200 rows × 400 columns, EPSG:4326, transform `(0.05, 0, 0, 0, -0.05, 55)`, an explicit nodata value (a number or NaN), and a band description that contains the band's year (`2001` … `2020`, in order). Band units are optional; where written, estimate and uncertainty units must name days or DOY. | Request, Core outputs and acceptance criteria |
| `S1_SUPPORT` | S1 | Recall ≥ 0.95 for SOS and EOS on the *robust* support: year-cells of pixels that are never IGBP 12, 13, 14, 15, 16 or 17 in any year and have at least one decoded source. Leakage ≤ 0.001 onto *forbidden* year-cells: pixels in an article-excluded class (12, 14, 15, 16, 17) in all 20 years, or year-cells with no source value at all. | Request, source nodata and land-cover exclusions; Article §2.1.6 |
| `S2_RANGES` | S2 | All finite SOS/EOS are in DOY 1–366; uncertainties are nonnegative where present. | Request; Article Eq. 6 |
| `S2_COHERENCE` | S2 | Each uncertainty is finite wherever its own estimate is valid. The qflag is an integer from 0 to 4 where present, is ≥ 1 wherever both estimates are valid, and never exceeds the number of sources with a value that year (so at most 2 after 2014). Uncertainty is zero wherever only one source has a value for that variable. SOS and EOS may have different masks. | Request acceptance criteria; Article Eq. 6; task-input availability |
| `S2_UNCERTAINTY` | S2 | At least 90% of cells where both estimates are valid have qflag ≥ 2. For each variable, at least 90% of clean cells with ≥ 2 sources have positive uncertainty. Maximum uncertainty is at most 183 d. | Article Eq. 6 and fusion objective; mathematical bound for a weighted SD of values in 1–366 |
| `S2_SEASON_ORDER` | S2 | EOS > SOS on at least 95% of jointly valid cells. | Article phenological definitions; evaluator judgement |
| `S2_VARIATION` | S2 | For both transitions, median annual spatial SD is at least 5 d and SD of the 20 annual spatial means is at least 0.25 d. | Request prohibition on empty/degenerate rasters; evaluator judgement |
| `S3_SOS_PIXEL`, `S3_EOS_PIXEL` | S3 | Clean-cell pixel MAE against the closer of A or C ≤ 8.2 d (SOS) / 25.3 d (EOS). Pairs: populated 2° blocks, 30 required. | References A/C; 1.5 × the largest value among 13 REA reading products |
| `S3_*_SPACE` | S3 | Clean-cell MAE of 2° block means ≤ 2.1 d (SOS) / 23.0 d (EOS); 30 blocks required. | Same |
| `S3_*_TIME` | S3 | Clean-cell MAE of annual domain means ≤ 2.5 d (SOS) / 22.2 d (EOS). All 20 years are required; the subset has fewer than 30 independent temporal units. | Same |
| `S3_*_NOT_SIMPLE_MEAN` | S3 | On clean outlier cells, the product's mean distance from the simple source mean is ≥ 2.0 d for each variable. Outlier cells have ≥ 3 sources, two agreeing within 10 d and one (not VIPPHEN) more than 30 d away. Where VIPPHEN is present, the distance is the smaller of the distances to the mean with and without VIPPHEN. Pairs: 2° blocks, 30 required. | Article §2.2.1 and §3.3 (REA versus simple average); threshold measured between REA readings and simple-mean products |
| `S3_*_NOT_MEDIAN` | S3 | ≤ 50% of clean 3-source cells with distinct sources have a product value equal to the middle source, or to the median without VIPPHEN. | Article Eq. 1 (weighted average); threshold measured between REA readings and median products |
| `S4_*_SUPPORT` | S4 | At least 30 fixed PhenoCam comparisons per field, and at least 70% of the fixed rows where A has a value are retained. | Kind-B fixed support; anti-selection safeguard |
| `S4_RMSE` | S4 | Pooling SOS and EOS, the upper 95% confidence bound for product MSE minus author MSE is below zero. Repeated years are clustered by site. | Article §2.2.2 and §3.3 use RMSE; sampling uncertainty computed from B |
| `S5_SOS_RMSE`, `S5_EOS_RMSE` | S5 | The same upper confidence bound is below zero separately for both SOS and EOS, with at least 30 pairs each. | Article §2.2.2 and §3.3; scale requirement for every main measure |
| `S5_SITE_MAJORITY` | S5 | All 23 available sites are represented and the lower 95% normal bound on the fraction of sites with lower mean squared error is above 0.5. | Scale S5 “most blocks”; Kind-B sites |

**Clean cells.** A clean cell is a year-cell where every decoded source value lies in a plausible window: SOS 30–250, EOS 150–366. Sources are decoded as MCD12Q2 raw days since 1970-01-01 converted to DOY of the year, and VIPPHEN, GIMMS3g and GIMMS4g values in 1–366. On these cells, every reading of the source dates selects the same values. Those readings include keeping wrap-around EOS values (DOY 1–60), discarding them, adding 365, and dropping implausible dates. The windows only choose which cells are compared. They never limit what the product may contain. Clean cells are 85% of C's valid SOS and 69% of C's valid EOS.

For paired RMSE tests, the statistic is based on the difference of squared errors, so a bound below zero is exactly evidence that the product RMSE is lower. The standard error is computed across site-level means rather than treating repeated years at one site as independent. Reported `pairs` remain the actual fixed site-year transition pairs; the S5 block criterion reports sites.

## Thresholds chosen by the evaluator

The article fixes DOY semantics, the uncertainty identity, the excluded land classes and the REA equations. It does not fix the following operational tolerances.

- **Robust support, 0.95 recall and 0.001 leakage.** The article names the classes to exclude but not the land-cover year: 14.5% of pixels change between an excluded and a vegetated class over 2001–2020. Urban (IGBP 13) is a non-vegetated class that a builder may also exclude; it covers 8.9% of the annually eligible year-cells. Recall is therefore measured on pixels that are never excluded, non-urban and have a source. Every land-cover reading keeps those pixels: annual, single-year, majority-class, or with urban removed. Measured recall on that support: C 0.999, 13 readings 0.991–1.000; the 0.95 threshold keeps room for optional reliability or minimum-source safeguards. Leakage is measured on pixels excluded in all 20 years or on year-cells with no source. Every reading leaves those cells empty, so 0.001 is only a numerical allowance. The product with no land mask leaks 0.40.
- **90% multi-source and positive-disagreement rates.** Fusion is the dataset's purpose, and Eq. 6 is zero only for one source or exact agreement. Readings and C: multi-source fraction 0.977–1.000; positive uncertainty on ≥ 0.979 of clean multi-source cells. The positive-uncertainty share is measured on clean cells, so readings that drop implausible EOS or unreliable VIPPHEN values are not penalised. Before that change, such readings scored 0.85.
- **183 d maximum uncertainty.** This is the mathematical maximum weighted standard deviation for DOY values bounded by 1 and 366, rounded upward by 0.5 d; it is not fitted to A or C.
- **95% seasonal ordering.** A few input retrievals cross or contain outliers, so exact ordering would impose an unstated rejection convention. C and the readings gave 0.981–1.000.
- **5 d spatial SD and 0.25 d annual-mean SD.** These are conservative degeneracy screens, far below real variability (spatial SD ≥ 19 d in all built products).
- **S3 agreement tolerances.** A and C differ by 19.9/7.7/8.3 d (SOS pixel/block/annual) and 40.9/10.0/10.9 d (EOS) on all cells; A is built from the full-resolution 1982–2020 inputs. Thirteen REA reading products were built from the task inputs (list under Tests). On clean cells, their distance to the closer of A/C was at most 5.45/1.41/1.65 d for SOS and 16.9/15.3/14.8 d for EOS. The EOS readings sit 13–15 d from C even on clean cells, because the weighting choices left open by Eqs. 2–5 (B reference, ε estimator, exponents) move the estimate between MCD12Q2 and GIMMS4g, which differ by tens of days. Each tolerance is 1.5 × the largest reading value, a judgement margin for readings not built. The article's 7.1 d (§4.2) measures sensitivity to dataset combinations; it is not a tolerance for agreement with a rebuild, so it is no longer used.
- **2.0 d departure from the simple mean.** Readings: 4.1–10.3 d (SOS) and 3.6–13.7 d (EOS); C 7.3/15.4. Simple-mean products: 0.0 d, with or without VIPPHEN reliability filtering and wrap-EOS removal, and 0.23 d once rounded to whole days. The threshold sits about halfway between these.
- **50% median share.** Readings 0.01–0.25 (the highest from whole-day rounding and VIPPHEN filtering), C 0.02–0.03, median products 1.00.
- **2° blocks.** The native 0.05° cells are strongly spatially dependent. Non-overlapping 2° blocks (about 140–220 km across in this region) yield 48 populated independent spatial units, above the required 30.
- **70% independent-support retention.** Fixed-support rows occur in cells that defensible land/source masks may exclude. Retention by reading: annual land mask 0.885/0.887 (SOS/EOS); majority-class land mask 0.769/0.790; at least two sources 0.827/0.774. The previous 0.80 sat at the author reading's own value and rejected the other readings. 0.70 is about one binomial standard error (0.055 at n ≈ 56) below the lowest reading.
- **95% confidence and zero improvement boundary.** S4 requires the entire uncertainty interval to favor the product; equality is not improvement. S5 additionally requires this separately for each field and a lower confidence bound above 50% of sites.

## Open readings and limits of the references

Careful builders can reasonably differ on several points:

- the land-cover year and any extra excluded class such as urban;
- the moving-average window, detrending and target series of ε in Eq. 5, and the reference of B in Eq. 3 (yearly ensemble or climatological mean);
- the exponents in Eq. 2, iteration start and convergence;
- whether VIPPHEN reliability removes values;
- how wrap-around or implausible dates are decoded (about 14–16% of the VIPPHEN and GIMMS4g EOS values are DOY 1–60);
- whether single-source cells are kept;
- what the single qflag layer counts (SOS, EOS, either, or both) and whether it writes 0 or nodata where nothing contributed;
- floating-point versus integer-day output.

The evaluator requires only what these readings share: article exclusions on pixels every reading excludes, actual source availability, per-variable uncertainty identities, fusion rather than single-source copying, weighting that departs from the simple mean and median, and agreement with A/C on clean cells within the measured reading spread. VIP/GIMMS3g are never permitted after 2014.

The authors' published product A does not apply the article's cropland exclusion (it is valid on 99% of IGBP 12 cells); the request requires following the article where it specifies the exclusions, so a product delivered with A's mask would fail `S1_SUPPORT`. A masked with the article's classes reaches S3.

The references cannot reveal the exact weights used by a submitted product, prove provenance or absence of target leakage, verify determinism from a single delivered copy, or check construction evidence and the two figures because those are absent under the evaluator run contract. There is no reference uncertainty raster, so uncertainty is tested through Eq. 6 consequences and source-count coherence rather than identity. On EOS the open weighting choices leave a wide legitimate spread (above), so EOS agreement alone rejects only shifts larger than about 10 d. The SOS measures and the two weighting-signature checks carry most of the method sensitivity. The signature checks compare against the mean and median of all decoded sources, and of those sources without VIPPHEN. A simple mean over another source subset could escape them; none of the request's optional safeguards other than VIPPHEN reliability produces such a subset on clean cells.

PhenoCam coverage is geographically concentrated (mostly 2018–2020 in this box, when only MCD12Q2 and GIMMS4g exist), so S4/S5 establish improvement only on that fixed support. PhenoCam is not used at S3. C and the readings are significantly worse than A on EOS there (site-clustered lower bound of the MSE difference +350 d² for C and +92 d² for one reading), because A comes from different inputs. In those two-source years REA equals the simple mean, so the comparison cannot separate them either. These limits do not lower the formal ceiling, because a genuine independent B reference exists and supports both main measures. They do limit what an S5 score means.

## Tests performed

All products were written as GeoTIFFs in the requested form and scored offline through the command-line interface. The REA products were built from the decoded task inputs by an independent implementation of Eqs. 1–6, with per-variable masks, per-variable Eq. 6 uncertainty and a qflag.

| Test product | Result | Relevant observation |
|---|---:|---|
| C as delivered (own SOS/EOS masks, source SD uncertainty, qflag = max count) | S3 (0.6) | Agreement 0; stops at independent improvement (C is worse than A on PhenoCam). |
| A masked with the article's annual land-cover exclusion | S3 (0.6) | Agreement 0; improvement over itself is zero. |
| R1 REA, ε from the ensemble-mean series (window 5) | S3 | Clean SOS 4.80/1.17/1.45, EOS 16.1/14.2/13.7; departure 8.8/8.9 d. |
| R2 B against climatology, per-source ε, window 3 | S3 | Weakest departure from the mean (4.1/3.6 d); EOS block 13.4. |
| R3 ε as SD of detrended series; R4 exponents m=n=2; R8 per-source ε; R10 window 3 | S3 | Clean SOS ≤ 4.92/1.19/1.45; EOS ≤ 16.7/14.9/14.4. |
| R5 wrap-EOS (<150) dropped + VIPPHEN reliability ≤ 2; R11 wrap-EOS dropped + per-source ε | S3 | Positive-uncertainty share 0.85 on all cells, ≥ 0.99 on clean cells; median share 0.25. |
| R6 majority-class land cover + urban excluded; R13 majority-class + qflag = min | S3 | Robust recall 1.000, leakage 0; PhenoCam retention 0.77/0.79. |
| R7 at least two sources, whole-day rounding | S3 | Robust recall 0.991; median share 0.23. |
| R9 first-year land cover, qflag = SOS count | S3 | qflag 0/nodata where only EOS is valid. |
| R12 = R1 with NaN nodata, descriptions `year 2001`, no units, qflag 0 written where nothing contributed | S3 | Metadata variants accepted. |
| N1 simple mean; N8 mean without wrap-EOS; N9/N11 mean with VIPPHEN reliability filter (≤ 2 / ≤ 0); N10 mean rounded | S2 (0.4) | `NOT_SIMPLE_MEAN` 0.0–0.23 d (< 2.0); agreement measures alone would pass. |
| N2 per-cell median | S2 | `NOT_MEDIAN` 1.00 (> 0.5). |
| N7 REA shifted +15 d; N12 EOS-only +12 d | S2 | All shifted measures fail (SOS block 8.4 > 2.1; EOS 26–29 > 22–25). |
| N3 GIMMS4g only; N4 MCD12Q2 only | S1 (0.2) | Multi-source fraction 0. |
| N6 VIPPHEN/GIMMS3g 2014 values imputed into 2015–2020 | S1 | qflag exceeds available sources. |
| N5 REA without land-cover exclusion | S0 (0) | Leakage 0.40 onto always-excluded pixels. |
| Empty folder, missing files, corrupt TIFFs, 10-band file, transposed grid, all-NaN, constant, no nodata, no descriptions, nonexistent folder | S0 (0) | Valid JSON with a reason code; no exception escaped. |

Evaluation takes about 13 s per complete product, well below two minutes; repeated runs give byte-identical JSON. The evaluator writes no files.
