# European LUCAS Crop-Sequence Point Product, 2012–2018

## Objective and intended use

Construct a European sparse point product describing dominant crop-sequence types from the harmonised LUCAS surveys of 2012, 2015, and 2018. Each released point must preserve its three observed land-cover codes, contain the frequency of eight agronomically meaningful crop groups across the three surveys, and receive one deterministic semantic crop-sequence class.

The product is intended for analysing the spatial distribution and diversity of crop-sequence types and for extending the same transparent construction to later compatible LUCAS surveys. It is not a regular raster, a continuous land-cover map, or a record of the exact crop grown in every intervening year. The three survey observations provide sampled temporal frequencies rather than a complete annual rotation history.

This task is an adapted reconstruction of the paper's approach: the point-support definition, crop-group semantics, and deterministic classification are yours to reconstruct from the LUCAS land-cover semantics and the paper's intent; do not claim exact equivalence to the author's original implementation.

The published article that describes this dataset, supplied as a read-only input at `input/article.md`, is the method description for this task.

## Source data and construction boundary

Use only the following local, read-only archive:

`input/lucas_harmo_uf.zip`

The archive contains `lucas_harmo_uf.csv`, a roughly 1.60 GB harmonised LUCAS table with about 1.35 million rows and 117 columns. Its SHA-256 is:

`e7d2823105bd35a8e9d3d67e830f332f60f3eee304f8ff13b680cb7f96326cc1`

Leave the archive unchanged. Read only the source columns required for construction. Use chunked or otherwise memory-conscious reading and filter early rather than loading unrelated columns. Inspect the CSV schema, encodings, missing-value representations, coordinate ranges, duplicate keys, and year/code counts before constructing the product.

Do not use author classifications, benchmark outputs, evaluator data, external agricultural statistics, previous DataAgent runs, or network-retrieved replacements as construction or tuning inputs.

## Three-survey point support

Define the released point support from the three surveys yourself: which land-cover codes count as agricultural observations, how a cross-survey point identity is established, and how duplicate or conflicting records are handled are construction decisions that must be documented, deterministic, and reproducible. The intended support is surveyed agricultural land observed in all three survey years, excluding sequences that carry no agricultural information. Treat unexpected disagreement between your selection and the source structure as a construction problem to diagnose, not as permission to delete or invent points.

## Crop-group frequencies

For each retained point, calculate each frequency as the number of matching observed land-cover codes among the three surveys divided by three, for these eight agronomic groups:

```text
cereals, corn, rapeseed, sunflower, pulses, root_crops, forage_legumes, temporary_grasslands
```

Derive the land-cover-code-to-group mapping from the LUCAS classification semantics and document it. Codes that are agricultural but belong to none of the eight groups may participate in support without contributing to the frequencies; do not renormalize the frequencies or silently assign ungrouped codes to another group. Each frequency may take only `0`, `1/3`, `2/3`, or `1` apart from floating-point representation tolerance.

## Deterministic crop-sequence classification

Assign each retained point one deterministic class from the same eight semantic labels using the frequency fields as the complete feature space. Choose an unsupervised, deterministic classification approach, fit it once on the complete point matrix, and map its internal groups one-to-one onto the semantic labels by a documented affinity rule so that no arbitrary numeric identifier is exposed as a scientific class. Record the group centroids, the semantic assignment, and the class counts as compact stage evidence so the mapping can be audited.

## Core scientific outputs

Produce two core artifacts:

1. `lucas_crop_sequence_2012_2018.csv`, containing exactly these columns in this order:

   ```text
   point_id,nuts0,nuts2,nuts3,latitude,longitude,
   lc1_2012,lc1_2015,lc1_2018,
   cereals,corn,rapeseed,sunflower,pulses,root_crops,
   forage_legumes,temporary_grasslands,crop_sequence_type
   ```

   Use the source coordinates directly, preserve their precision, and sort rows stably by numeric `point_id`. Preserve the original land-cover codes rather than replacing them with display names.
2. `lucas_crop_sequence_map.png`, generated from the completed CSV. Plot every released point using longitude and latitude, colour points by the eight semantic classes in a stable legend order, and include class counts and readable coordinate labels. Do not interpolate the observations into polygons or a raster.

Implementation scripts, filtering diagnostics, cluster-assignment evidence, framework reports, workflow figures, manifests, and validation records are supporting provenance rather than additional core dataset products.

## Scientific quality requirements

At minimum, verify that:

- the archive hash, member name, selected source schema, and total rows read agree with the inspected input;
- support selection, duplicate handling, and identity construction are deterministic and documented;
- every output point contains one source land-cover code for each of 2012, 2015, and 2018;
- frequency values reproduce the declared code mapping and are not renormalized;
- all eight semantic classes are present and their assignment is auditable from the recorded evidence;
- output coordinates and administrative identifiers come from the retained source records without interpolation or external supplementation;
- the CSV has unique point keys, finite coordinates and frequencies, the declared column order, and stable row ordering;
- reopening the CSV preserves row count, identifiers, frequency values, and semantic labels.

Missing or invented points, arbitrary duplicate resolution, changed source coordinates, normalized frequencies, random class labels, or use of reference classifications are scientific construction failures. Minor presentation and report-format issues must not invalidate an otherwise correct point product.

## Interpretation boundary

The classes summarize three LUCAS observations separated by three-year intervals. They cannot resolve unobserved annual crops, short rotations between survey dates, or all agricultural management transitions. Classification depends on the declared crop-code grouping and on your deterministic clustering and semantic assignment. The point distribution reflects the LUCAS sampling design and should not be interpreted as an area-weighted estimate without additional sampling weights or an explicitly justified spatial model.

Author products, LPIS records, and Eurostat statistics may be used only for independent post-construction evaluation, never to fit, name, repair, or select the released classes.
