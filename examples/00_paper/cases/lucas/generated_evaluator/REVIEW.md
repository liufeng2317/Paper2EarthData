# Evaluator review: European LUCAS crop sequences, 2012–2018

## Scope and decision rule

`evaluate.py` grades the requested CSV. The map and provenance reports are not supplied to the evaluator under the evaluation interface, so they are not scored. Levels are cumulative: failure at S1 yields S0, failure at S2 yields S1, and so on. Structural and row-wise rules below S3 have `pairs=null`; every comparison with A or B at S3 and above reports pairs.

The scientific core is (1) source-backed three-survey point support, (2) the eight frequencies implied by the three codes, (3) a deterministic, semantically named eight-way partition, and (4) agreement with the two independent validation sources. Eurostat is the primary frequency measure. LPIS block class distributions are the second main measure.

## Careful readings allowed

The article fixes the crop mappings in Sect. 2.3.1 and Table 2, but the adapted request deliberately leaves several construction choices open. On support, a careful builder may:
- exclude E20 as permanent grassland;
- retain E20 when it is mixed with B codes in one or two years, as Sect. 2.3.1 does;
- retain E20 only in 2018, as the Discussion describes;
- drop the 229 sequences whose three codes all fall outside the eight groups (the request excludes "sequences that carry no agricultural information" and says ungrouped codes "may" participate in support; the organisers' LPIS filter does the same).

The source has no duplicate point-year rows, and the theoretical coordinates and NUTS fields are identical across years (NUTS3 exists only in 2018), so those leave no open choice. On classification, a builder may choose Ward/HCPC (with or without k-means consolidation), Ward on all standardized components, or k-means on the standardized frequencies, with any seed. Semantic naming may use any documented one-to-one affinity rule. The source coordinates and administrative fields are not open choices once a point is retained.

Clustering the *unstandardized* frequencies is not counted as a legitimate reading. FactoMineR `PCA()` standardizes by default, and the article's "eigenvalues higher than or close to 1" criterion only makes sense for standardized variables. Measured on this subset, raw-feature k-means or Ward produces classes whose labels the article's Table 3 contradicts: the class forced onto "pulses and cereals" is 67% cereals and 3% pulses, against Table 3's 37% pulses.

The evaluator therefore defines an unambiguous core as author-product points whose three codes are all B codes belonging to one of the eight groups: 17,341 points. Every support reading above contains it. The remaining author points are optional: the E20-mixed ones, and those with an ungrouped code. The evaluator does not demand the author's E20 mask, the author's treatment of ungrouped codes, exact class boundaries, class counts, row formatting (integral IDs written as `26401962.0` are accepted; frequencies may be rounded to two decimals), or exact label assignment at boundary feature vectors. It does require one label for identical feature vectors, because the request makes the frequency matrix the complete feature space.

## Criteria and thresholds

### S0 — usable structure

- `readable` / `schema`: the requested CSV must exist, be readable and nonempty, and have exactly the 18 requested columns in the requested order. Source: request, “Core scientific outputs”. A malformed product is caught and returned as S0 JSON.

### S1 — complete requested form

- `complete_values`: all required fields must be nonmissing; coordinates and frequencies must be finite; point IDs must be integral numeric strings. Threshold: every row. Source: request, “Scientific quality requirements”.
- `keys_order`: point IDs must be unique and strictly increasing numerically. Threshold: every row. Source: request, “Core scientific outputs”.
- `core_coverage`: at least 99% of the 17,341 reference points whose three codes are all grouped B codes must be present. Source: article Sect. 2.3.1 and request support definition ("may participate" for ungrouped codes). The 1% allowance is a judgement threshold for deterministic duplicate/conflict decisions. Points containing E20, or an ungrouped code, are not required. Every support reading built from the input covers 100% of this core.
- `source_identity`: at most 0.5% of delivered IDs may be absent from the source-backed A product. Source: request prohibition on invented points. The small judgement allowance prevents the author’s open support reading from becoming the only permitted one; such rows still face all internal rules, but their provenance cannot be confirmed by the compact references.
- `source_fields`: on every matched ID, NUTS fields and all three codes must equal the source-backed values and coordinates must agree within `5e-8` degrees. Source: request requirement to use source fields directly; the tolerance is numerical precision and is far below source spatial precision.

### S2 — internal and physical consistency

- `frequency_mapping`: maximum absolute error from direct code counts divided by three is at most `0.01`. Mappings are cereals B11–B15/B18/B19; corn B16; rapeseed B32; sunflower B31; pulses B33/B41; root crops B21–B23; forage legumes B51/B52; temporary grasslands B53/B55/E20. Source: article Sect. 2.3.1 and Table 2. The tolerance admits decimal rounding of the CSV down to two places (maximum error 0.005; the article itself writes 0.33/0.67), which the request calls a presentation issue. It remains far below the smallest scientific error: a wrong code mapping changes a frequency by 1/3, and renormalization by at least 1/6.
- `physical_constraints`: every frequency is in [0,1] and each row sum is at most 1 (ungrouped codes are not renormalized), both within the same `0.01` rounding tolerance, latitude is in [30,72], and longitude in [-32,45]. Threshold: every row. The frequency rules come from article Sect. 2.3.1; the broad European coordinate box is a judgement check intended only to catch swaps or units errors.
- `deterministic_classes`: exactly the eight requested semantic labels must occur, and every identical eight-frequency vector must have one label. Threshold: every feature pattern. Source: request, “Deterministic crop-sequence classification”.
- `semantic_affinity`: the declared label-to-centroid association must be the minimum-total-squared-distance one-to-one assignment to prototypes: 100% cereals, 100% temporary grassland, and 50% cereals plus 50% named crop for each mixed label. Source: request affinity requirement. Squared Euclidean distance and these transparent prototypes are a judgement choice matching the label semantics; this checks naming rather than imposing author boundaries.

### S3 — author level

- `method_partition`: adjusted Rand index (ARI) against A on matched LUCAS points must be at least `0.60`. Pairs are all matched spatial points; required is 30. Source: article Sect. 2.3.2. This is not an identity test. Twenty-five rebuilds from the task input are legitimate readings. They cover four support readings (article, strict-B, E20-only-in-2018, zero-group sequences dropped, and their combinations) and four methods: standardized-PCA Ward with and without consolidation, Ward on all eight standardized components, and k-means on standardized frequencies with several seeds. They measured ARI 0.803–1.000. The threshold is 1 − 2 × (1 − 0.803). It rejects:
  - rule-based labelling with no clustering: dominant group 0.452, nearest prototype 0.508;
  - clustering of unstandardized frequencies: k-means/Ward 0.335–0.540;
  - a 2-component PCA: 0.297.
- `eurostat_author_level`: compute each product frequency mean for 27 countries and the EU, subtract the independent Eurostat observed-area share, take RMSE over eight crops within each geography, then RMSE over geographies. All 28 available geographies are required (`pairs=required=28`, rather than 30 because that is all the supplied independent support). Threshold is the A error plus 1.96 jackknife standard errors across geographies. In the supplied references A is `0.0497742` and the threshold is `0.0653004`. Source: article Eq. (1) and Sect. 3.2.2; uncertainty from B.
- `lpis_author_level`: in each of six supplied independent French blocks, compare the eight product class proportions at the public NUTS3 code with the area-weighted raw-LPIS target using total-variation distance, then average blocks. All six blocks are required (`pairs=required=6` because only six are supplied). Threshold is A plus 1.96 block-jackknife standard errors: A `0.247855`, threshold `0.313215`. Source: article Sect. 3.2.1 and B reconstruction. Six blocks can decide a coarse author-level check but not reproduce the article’s full 22-region analysis.

Eurostat uses 224 crop-geography cells, but the reported independent count is 28 geographies, not 224 correlated cells. LPIS uses fields only to construct six block targets; the independent count is six blocks, not the number of fields or classes.

### S4 — resolved improvement

- `eurostat_better`: the same geography-balanced Eurostat RMSE must be strictly below A minus 1.96 geography-jackknife standard errors. The supplied threshold is `0.0342480`, with `pairs=required=28`. Source: scale S4 and B sampling uncertainty. This demands an improvement larger than comparison uncertainty on the primary frequency measure.

### S5 — clear improvement everywhere important

- `lpis_clearly_better`: mean LPIS block TV must be strictly below A minus 1.96 block-jackknife standard errors, `0.182494` for these references, with `pairs=required=6`. Source: scale S5 and B sampling uncertainty.
- `lpis_most_blocks`: at least four of six blocks must improve on A by each block's supplied `required_gain`. Each gain is 25% of the measured gap from A to the attainable raw-frequency prototype allocation. Threshold: 4 blocks, `pairs=required=6`. Source: scale S5 and `lpis_targets.json` reconstruction. S5 also inherits the resolved Eurostat improvement from S4, so both main independent measures and most blocks must improve.

## Thresholds chosen rather than stated by the article

The article supplies validation anchors (EU R² above 0.99, crop-country R² about 0.71–0.98, French national R² 0.75/RMSE 0.04), but not tolerances for this adapted point product. Consequently:

- `5e-8` (coordinates) is a serialization tolerance, not a scientific allowance; the request requires the source precision to be preserved.
- `0.01` (frequencies) admits rounding to two decimals and is far below the 1/6 smallest scientific frequency error.
- 99% core coverage and 0.5% unmatched support accommodate the request’s explicit support/duplicate discretion while retaining essentially the complete source-backed core.
- the broad coordinate box only detects physically impossible European locations.
- ARI 0.60 is empirical. It is twice the largest measured deviation of a legitimate rebuild (lowest ARI 0.803) below identity. It lies above every rule-based, raw-feature or truncated-PCA construction measured (≤ 0.54).
- The Eurostat and LPIS S3 thresholds (A + 1.96 jackknife SE) were checked against all legitimate rebuilds:
  - Eurostat: the six support readings reach 0.0498–0.0633, against 0.0653. Dropping every point with any ungrouped code reaches 0.0922; it biases crop shares upward and correctly fails.
  - LPIS: the legitimate rebuilds reach 0.200–0.289, against 0.313.
- S3/S4/S5 independent thresholds use two-sided 95% jackknife margins around A. This accounts for the small number of genuinely independent geographies or blocks without treating crop cells or fields as independent replicates.
- four of six means “most”; the per-block gain is supplied with B and is 25% of the empirically attainable improvement, avoiding an arbitrary absolute TV decrement.

## Reference limits and ceiling

The references cannot verify the omitted map PNG, stage evidence, code documentation, archive-hash check, whether clustering was literally fitted once, or the duplicate-resolution history. The CSV can reveal deterministic results but not execution provenance. It also cannot validate exact annual rotations between survey years, because neither LUCAS nor the product observes them. Only six LPIS blocks are available, all in France, and Eurostat is aggregated, so improvements outside those supports cannot be claimed as universal.

There is nevertheless no imposed ceiling below S5 for the scored CSV: independent B evidence exists for both core frequencies (28 Eurostat geographies) and semantic class patterns (six LPIS blocks), and S5 explicitly requires improvement on both plus most blocks. Thus the highest reachable level is S5, with the geographic limitations above. Were either B file unavailable or unusable, the evaluator would need a ceiling of S3; that is not the supplied case.

## Tests performed

All tests ran offline with the documented command and emitted parseable single-object JSON. Runtime is 5–8 seconds, below two minutes. Two runs on the same product give byte-identical output, and nothing is written to the product or reference folders. Products were built from `task_input/lucas_harmo_uf.zip` (columns `point_id, year, nuts0-3, th_lat, th_long, lc1`), unless they are copies of A.

| Test product | Result | Purpose |
|---|---:|---|
| Published A under the requested filename | S3 | Baseline; Eurostat `0.0498`, LPIS `0.2479`; no false S4. |
| Rebuild: article support, standardized PCA (7 comps) + Ward, no consolidation | S3 | Reproduces A exactly (ARI 1.000; identical class counts). |
| Rebuilds: article support, HCPC with consolidation / Ward on 8 comps / standardized k-means (seeds 0, 1, 7); naming by prototype, centroid-share or rank rule | S3 | ARI 0.860–0.943; LPIS 0.201–0.235; all three naming rules give the same mapping. |
| Rebuilds: strict-B support (19,011), with HCPC, Ward, standardized k-means (seeds 0, 7) | S3 | ARI 0.803–0.962; Eurostat 0.0570; LPIS 0.215–0.289. |
| Rebuilds: E20 only in 2018 (19,566) | S3 | ARI 0.899–0.978; Eurostat 0.0524. |
| Rebuilds: zero-group sequences dropped (21,391) and strict-B without them (18,782) | S3 | ARI 0.821–0.921; Eurostat 0.0543/0.0633 (the candidate gave S0: coverage 0.988). |
| A with integral IDs written as floats; frequencies rounded to 6 or 2 decimals | S3 | Presentation only (the candidate gave S0 / S1). |
| Rebuilds dropping every point with any ungrouped code (19,806) | S2 | Eurostat 0.0922: crop shares biased upward. |
| Unstandardized k-means (seeds 0, 42) / Ward, on article, strict-B, zero-dropped, grouped-only supports | S2 | Misapplied method; ARI 0.335–0.540 (the candidate gave S3 to most). |
| Labels by dominant group / nearest prototype (no clustering) | S2 | Naive construction; ARI 0.452/0.508 (the candidate gave S3). |
| 2-component PCA + Ward; 12-cluster k-means folded to 8 | S2 | Misapplied; ARI 0.297, or LPIS 0.338. |
| E20 not counted, frequencies renormalized, two class names swapped, labels shuffled, one class only | S1 | Arithmetic or semantic inconsistency. |
| 5% points dropped; 9,539 all-E20 points added; duplicate IDs; unsorted rows; 10% of coordinates moved | S0 | Incomplete or non-source support, or broken order. |
| Empty folder, one-column CSV, header only, binary file, missing values, text frequencies, text IDs | S0 | Scored without crashing. |

The rebuilds were fitted on the complete eight-frequency matrix, not copied from author labels. The spread among the legitimate rebuilds is the measured size of a legitimate difference, and every threshold above leaves room for it.
