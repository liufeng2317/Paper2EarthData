# Decisions and their reasons

Where the method left a choice: what we chose, what else was possible, why, and how much the result depends on it.

## point_identity (step construct; low sensitivity)

- Choice: Join the three survey records by numeric point_id; require all three target years.
- Alternatives: Coordinate-based join; Use source row id
- Why: point_id is the stable LUCAS grid identity; coordinates are attributes, not a join key.

## support (step construct; medium sensitivity)

- Choice: Require every LC1 to be one of the explicitly enumerated B11-B55 non-perennial agricultural codes or E20, and at least one observation to be a B code.
- Alternatives: Require all three codes to be B codes; Admit all agricultural or permanent covers
- Why: This preserves crop-bearing sequences and mixed E20 sequences plausibly representing temporary/permanent grass confusion, while excluding sequences with no annual agricultural information.

## duplicates (step construct; low sensitivity)

- Choice: Collapse exact selected-field duplicates and exclude a point if any same-year duplicate conflicts.
- Alternatives: Keep first row; Keep last row
- Why: Exclusion avoids inventing a preference among scientifically conflicting observations; current target years contain no duplicate keys.

## metadata_snapshot (step construct; low sensitivity)

- Choice: Copy coordinates and NUTS identifiers verbatim from the latest parameter-selected retained survey record (2018 under the defaults).
- Alternatives: Mix latest nonmissing fields across years; Interpolate coordinates; Use 2012 identifiers
- Why: The latest selected record provides one coherent source snapshot; under the defaults, 2018 is the only target year with NUTS3 populated and retained coordinates agree exactly across years.

## classification (step construct; medium sensitivity)

- Choice: Seeded 8-means on all z-standardized complete frequency vectors, followed by exact one-to-one maximum standardized-centroid enrichment naming.
- Alternatives: Hierarchical clustering; Rule-based supervised naming; Expose numeric cluster IDs
- Why: Standardization balances crop groups with different prevalence, analogous to correlation-based PCA; the method is deterministic, unsupervised, scalable, and auditable through raw and standardized centroids.

