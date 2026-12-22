---
name: lucas
description: How the dataset 'European LUCAS Crop-Sequence Point Product, 2012–2018' was built: steps, decisions and their reasons, data preparation, settings, checks and reference scripts. Use when building a dataset of this kind (same quantity from similar inputs, e.g. new sites, regions or periods) or one that needs a similar step.
---

# European LUCAS Crop-Sequence Point Product, 2012–2018: how it was built

## What this task is

This product contains 21,620 harmonised LUCAS points observed in all three surveys (2012, 2015, and 2018) and meeting the declared non-perennial agricultural support rule. It is an adapted, transparent reconstruction inspired by the supplied article; it is not claimed to reproduce the authors' implementation or classifications exactly.

## When to use this skill

- Building a dataset of the same kind from similar inputs: new sites, a new region or another period.
- Building a different dataset that needs one of the steps below.

The skill describes how we did it and gives our scripts as references. Follow it where the reasons below still hold,
copy what fits, and change what the new data require; record what you changed and why.

## How we did it

Survey records were joined by numeric point_id, and a point was kept only if it had one unambiguous record in each of the
three target years, every LC1 code was an enumerated non-perennial agricultural code (B11-B55) or E20, and at least one
year was a B code. For each point, eight crop-group frequencies were computed as the number of its three LC1 codes in a
declared group divided by three, without renormalization, so each is 0, 1/3, 2/3 or 1; eligible codes outside all groups
contribute zero. The eight features were population-standardized and classified by seeded 8-means (seed 20261030, 50
initializations, lowest inertia kept), one cluster per requested semantic class. Clusters were named one-to-one by
maximizing the total standardized centroid enrichment over all eight assignments, with lexicographic permutation order as
the tie rule. Coordinates and NUTS identifiers were copied verbatim from the 2018 record.

Steps:

1. **construct** (construct): Stream selected fields from the archive, select support, calculate frequencies, classify, and map. Reference script: `scripts/reference/construct.py`.
2. **validate** (evidence): Independently recompute frequency checks and validate the completed CSV. Reference script: `scripts/reference/validate.py`.

## Key decisions

| Decision | Choice | Why | Sensitivity |
| --- | --- | --- | --- |
| point_identity | Join the three survey records by numeric point_id; require all three target years. | point_id is the stable LUCAS grid identity; coordinates are attributes, not a join key. | low |
| support | Require every LC1 to be one of the explicitly enumerated B11-B55 non-perennial agricultural codes or E20, and at least one observation to be a B code. | This preserves crop-bearing sequences and mixed E20 sequences plausibly representing temporary/permanent grass confusion, while excluding sequences with no annual agricultural information. | medium |
| duplicates | Collapse exact selected-field duplicates and exclude a point if any same-year duplicate conflicts. | Exclusion avoids inventing a preference among scientifically conflicting observations; current target years contain no duplicate keys. | low |
| metadata_snapshot | Copy coordinates and NUTS identifiers verbatim from the latest parameter-selected retained survey record (2018 under the defaults). | The latest selected record provides one coherent source snapshot; under the defaults, 2018 is the only target year with NUTS3 populated and retained coordinates agree exactly across years. | low |
| classification | Seeded 8-means on all z-standardized complete frequency vectors, followed by exact one-to-one maximum standardized-centroid enrichment naming. | Standardization balances crop groups with different prevalence, analogous to correlation-based PCA; the method is deterministic, unsupervised, scalable, and auditable through raw and standardized centroids. | medium |

Alternatives that were considered: `references/decisions.md`.

## Data preparation

What the construction expected as input:

| Input | Format | Variables |
| --- | --- | --- |
| lucas_harmo_uf.zip | ZIP containing CSV |  |

Variable definitions and the outputs: `references/data.md`. An example of the input: `examples/sample_input/`.

## Settings we used

| Setting | Value |
| --- | --- |
| input_archive | lucas_harmo_uf.zip |
| archive_member | lucas_harmo_uf.csv |
| site_point_ids | [] |
| survey_years | [2012, 2015, 2018] |
| n_clusters | 8 |
| random_seed | 20261030 |
| kmeans_n_init | 50 |
| map_dpi | 240 |

Meaning and origin of each setting: `references/settings.md`.

## How we checked the result

An independent step reopened the CSV and recomputed every frequency cell from the three released LC1 codes and the
declared mapping, and checked that frequencies are finite and lie in {0, 1/3, 2/3, 1}. It checked the declared column
order, unique point keys in stable numeric order, finite coordinates and three observed LC1 codes on every row, and that
a second reopen preserves the values. It also checked that all eight semantic classes are present, that the cluster
assignment can be audited from the recorded centroids, and that the map was drawn from the completed CSV rows.

Full record: `references/checks.md`.

## Lessons and limits

The frequencies summarize only three observations separated by three years. They do not identify crops in intervening years, exact annual order, rotation length, or cyclicality. Individual fields can therefore be mischaracterized when survey timing aliases a shorter rotation. E20 treatment may include genuine transitions to permanent grassland as well as observer confusion.

The classes depend on the declared grouping, standardization, clustering, and semantic affinity rule. LUCAS points reflect a sampling design; point proportions are not area-weighted estimates without appropriate survey weights or a justified spatial model. The PNG is a sparse point display, not a raster or continuous land-cover map.


## Reference scripts

| Script | Role |
| --- | --- |
| scripts/reference/construct.py | Stream selected fields from the archive, select support, calculate frequencies, classify, and map. |
| scripts/reference/edp_io.py | Path and parameter helper for executable-data-product stage scripts. |
| scripts/reference/validate.py | Independently recompute frequency checks and validate the completed CSV. |

The scripts were written for the original dataset's folder layout and read their paths and settings through the helper `edp_io.py`; when copying, replace those calls by the paths and settings of the new dataset.

## Provenance

Original dataset: `p1c_lucas` version 1.0.0. Generated by product-to-skill from the dataset's own files (README,
decisions, settings, steps, checks and scripts).
