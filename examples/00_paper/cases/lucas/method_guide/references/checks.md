# How we checked the result

Checks recorded with the original dataset: `validation_evidence__all_semantic_classes_present`, `validation_evidence__cluster_assignment_auditable`, `validation_evidence__csv_reopen_preservation`, `validation_evidence__declared_column_order`, `validation_evidence__finite_coordinates`, `validation_evidence__finite_frequencies`, `validation_evidence__frequency_domain`, `validation_evidence__frequency_reproduction`, `validation_evidence__map_created_from_completed_csv`, `validation_evidence__stable_numeric_sort`, `validation_evidence__three_observed_codes`, `validation_evidence__unique_point_keys`.

# Data quality report

## Conclusion

The released CSV and map pass all declared construction and validation checks. The source archive, support, code mapping, semantic assignment, and limitations are recorded sufficiently to reproduce and audit the product. No author classification, benchmark output, external statistic, or network-retrieved replacement was used to fit, name, select, or repair classes.

## Source inspection

- Archive SHA-256: `e7d2823105bd35a8e9d3d67e830f332f60f3eee304f8ff13b680cb7f96326cc1` (matches the supplied value).
- Sole member: `lucas_harmo_uf.csv`; UTF-8 with optional BOM; selected fields: `point_id`, `year`, `nuts0`, `nuts2`, `nuts3`, `th_lat`, `th_long`, `lc1`.
- Rows read: 1,351,293. Counts by year: 2006 168,401; 2009 234,623; 2012 270,272; 2015 340,143; 2018 337,854.
- Inspected missing markers were empty strings and `NA`. Target-year coordinates and LC1 were populated. NUTS3 was absent throughout 2012 and 2015 but populated in 2018 for every retained point.
- The three target years contained 948,269 records and no duplicate `(point_id, year)` keys. The workflow nevertheless declares deterministic exact-duplicate collapse and conflicting-point exclusion policies.

## Support and attributes

Across target-year point identities, 503,104 lacked at least one target survey record, 56,147 complete sequences contained a code outside the support set, and 9,539 complete E20-only sequences carried no annual agricultural information. The retained support contains 21,620 points: 19,011 all-B sequences plus 2,609 sequences mixing E20 with at least one non-perennial agricultural B code.

Retained coordinate extent is latitude 34.6993273–66.394322632 and longitude −9.800312563–33.987635109. No retained point had a coordinate disagreement across its three records. All released coordinates and administrative identifiers are verbatim 2018 source attributes; no interpolation or supplementation was performed.

## Frequency and classification evidence

Independent validation reopened the CSV and recomputed all 172,960 frequency cells from the three released LC1 columns and the declared mapping. There were zero disagreements, zero non-finite values, and zero values outside `{0, 1/3, 2/3, 1}` within `1e-12`. Frequencies were not renormalized.

The standardized eight-means fit has inertia 43,573.62273771335. The exact one-to-one semantic assignment has total standardized affinity 20.517005652221. All eight labels are present. Raw centroid value in each namesake feature and class count are:

| Semantic class | Namesake raw centroid | Points |
|---|---:|---:|
| cereals | 0.8330 | 6,988 |
| corn | 0.7680 | 2,767 |
| rapeseed | 0.4428 | 2,741 |
| sunflower | 0.4232 | 1,658 |
| pulses | 0.3750 | 1,448 |
| root_crops | 0.4480 | 1,957 |
| forage_legumes | 0.4865 | 1,312 |
| temporary_grasslands | 0.7034 | 2,749 |

The complete eight-dimensional raw and standardized centroids, internal IDs, semantic mapping, and class counts are in `quality/records/construction_provenance.json`.

## Output integrity

The CSV has the exact declared 18-column order, 21,620 unique point keys, strictly increasing numeric `point_id`, finite coordinates, and all three LC1 codes on every row. A second reopen preserved row count, identifiers, numeric frequency values, and labels. The map was generated within the construction stage from the completed in-memory rows written to the CSV and contains all 21,620 points in stable legend order.

Every JSON record in `quality/evidence/` has status `passed`. The shipped sample rerun is byte-identical to its expected CSV. A separate full fresh-directory rerun is also performed during delivery verification; its core data are required to compare exactly with this product.

## Residual limitations

These checks establish internal correctness and reproducibility, not field-level truth for unobserved years. Three survey dates cannot reconstruct annual crop order or all short rotations. E20 ambiguity and LUCAS sampling density remain material interpretation limits. Class semantics are an auditable reconstruction, not an assertion of exact equivalence to the paper's original implementation.
