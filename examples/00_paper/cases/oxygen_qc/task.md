# Global Ocean Oxygen Profile Quality-Control Dataset

## Objective and intended use

Construct an observation-level quality-control dataset for the supplied paired core and BGC-Argo dissolved-oxygen profiles. Apply the automated oxygen checks described by Gouretski et al. (2024), retain a separate flag for every check, and summarize the resulting unusable-observation mask by profile.

The product is intended for testing and reusing archived ocean-profile QC methods on new profile collections. The supplied profiles are a bounded public subset; do not describe the result as the complete 1920–2023 IAP global oxygen product or as a reconstruction of its later bias-adjustment and 10 m interpolation stages.

## Source data and method reference

Use only the following local, read-only scientific inputs:

- profile observations: `input/paired_profiles.csv`;
- published QC support tables: `input/public_support`.

Use *A consistent ocean oxygen profile dataset with new quality control and bias assessment* by Gouretski et al. (2024), DOI `10.5194/essd-16-5503-2024`, as the scientific method reference. A local read-only article transcription is available at:

- `input/article.md`.

Do not modify the input files, read benchmark reference products or evaluator internals, retrieve replacement task data from the network, or copy results from earlier runs. Inspect and record the actual input schema, row count, profile count, ordering, missingness, units, and the structure and supported ranges of every threshold table before implementing the checks.

## Scientific definition

The input table contains:

```text
profile_id,level_index,latitude,longitude,depth_m,temperature_c,salinity_psu,oxygen_umol_kg
```

Treat each row as one observed profile level. Preserve the original row order and the exact `(profile_id, level_index)` keys. Do not add, remove, merge, reorder, interpolate, or synthesize observed levels. Missing measurements must remain missing and must never be converted into valid oxygen observations.

Implement the paper's automated oxygen checks as `qc_1` through `qc_10`, in the paper's declared order, reading each check's definition, thresholds, unit conventions, and support-table usage from the supplied article transcription and support tables. Resolving the paper's conventions — including unit conversions and the interpretation of support values — is part of the scientific work: document your resolution of each. If a check cannot be applied faithfully with the bounded inputs, disable only that check, set its flag to zero, and record the missing dependency and consequence explicitly.

## Target product

Produce these core scientific tables:

1. `qc_flags.csv`, with exactly one row per input observation and columns in this order:

   ```text
   profile_id,level_index,qc_1,qc_2,qc_3,qc_4,qc_5,qc_6,qc_7,qc_8,qc_9,qc_10,iap_bad
   ```

   Every `qc_*` value must be integer `0` or `1`. Define `iap_bad` exactly as:

   ```text
   qc_2 OR qc_3 OR qc_4 OR qc_7 OR qc_8 OR qc_9
   ```

2. `qc_summary.csv`, with one row per profile and columns in this order:

   ```text
   profile_id,n_levels,n_iap_bad,iap_bad_fraction
   ```

   Preserve first-appearance profile order; the summary counts and fractions must close exactly against the observation-level table.

3. One concise `oxygen_qc_overview.png` diagnostic figure derived from the released tables and source observations, distinguishing disabled checks from enabled checks that produced zero flags.

The implementation code belongs to the stage execution workspace and is not a scientific output.

## Scientific quality requirements

At minimum, verify that:

- the output row count, row order, and `(profile_id, level_index)` keys exactly match the input;
- every QC column and `iap_bad` contains only integer `0` or `1` values, and `iap_bad` is reproduced exactly from the declared six component flags;
- profile summary counts and fractions close exactly against the observation-level table;
- missing input measurements are not silently repaired, imputed, or classified as valid observations;
- each enabled check has a documented method and source table, while each disabled check has a concrete missing-dependency reason;
- the implementation is deterministic and depends on scientific variables and published support rather than record identities.

Fabricated measurements, target-label leakage, unsupported replacement thresholds, or inconsistent observation/profile summaries are scientific construction failures. Presentation and report-format issues must not invalidate otherwise correct core QC tables.

## Interpretation boundary

These flags represent application of the paper-aligned QC method to the supplied bounded paired-profile subset. A flag identifies a rule violation, not proof that an observation is physically impossible. The paper notes that real extremes may be rejected and that thresholds may require revision as observing systems and benchmark collections evolve. Preserve this limitation in the released metadata.
