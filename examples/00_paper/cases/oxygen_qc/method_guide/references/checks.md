# How we checked the result

Checks recorded with the original dataset: `validation_evidence__binary_flags`, `validation_evidence__disabled_checks_zero`, `validation_evidence__flag_schema`, `validation_evidence__iap_bad_formula`, `validation_evidence__missing_oxygen_policy`, `validation_evidence__profile_summary_closure`, `validation_evidence__row_identity_and_order`, `validation_evidence__support_coverage`.

# Data quality report

## Conclusion

The released tables satisfy the required structural and logical invariants. All eight machine-readable validation checks pass. The 574 output rows and ordered keys exactly match the 574 source observations; all flag fields are integer binary values; the declared six-component `iap_bad` formula reproduces every row; and both profile summaries close exactly.

The source contains two profiles with 508 and 66 levels. It has no missing or nonfinite values, no duplicate `(profile_id, level_index)` keys, and monotonically increasing depth within each profile. Recorded coordinate ranges are 40.8766–59.9520° N, −50.1570 to −44.3632° E, 2.3–1999.4 m depth, 3.108–24.796 °C, 34.644–36.406 PSU, and 160.091–344.016 µmol kg⁻¹ oxygen. All observations lie within the applicable global threshold-table supports.

## Check resolution

Checks were applied in paper order. Threshold curves are linearly interpolated in their published physical coordinate and never extrapolated.

- `qc_1` location: disabled. GEBCO 0.5 arcmin bathymetry and the 111 km local bottom-depth range are absent.
- `qc_2` global depth range: enabled from the 0–6499 m lower/upper table.
- `qc_3` global temperature range: enabled from the −2–32 °C lower/upper table.
- `qc_4` maximum solubility: enabled. Standard Garcia–Gordon coefficients directly yield saturation in µmol kg⁻¹ from temperature and salinity. Observed saturation percentage is compared with column 5 of the 0–200 m support table; below 200 m the paper's 100% rule applies.
- `qc_5` stuck value: enabled using the Argo population-profile standard-deviation threshold of 1 µmol kg⁻¹ and the paper's minimum of seven valid levels.
- `qc_6` multiple extrema: enabled using successive local-extremum magnitudes and the transcribed Argo Figure 7d number-versus-magnitude boundary. A profile-shape failure flags all its levels.
- `qc_7` spike: enabled using the paper's `s1 − s2` formula and the 0–6000 m threshold table. Only interior levels with two valid adjacent oxygen observations are testable.
- `qc_8` local climatological range: disabled. The 1° × 1°, 65-level lower/upper fence fields are absent.
- `qc_9` local gradient range: disabled. The location-, depth-, and level-gap-specific gradient fences are absent.
- `qc_10` excessive flagged percentage: enabled. All levels are flagged when the union of checks 1–9 strictly exceeds the paper's 15% Argo threshold.

The supplied collection is explicitly BGC-Argo, so Argo-specific thresholds are a collection property and were not inferred from individual record identities. The published oversaturation table's first column is depth and fifth is threshold percent; its intervening histogram bounds and sample count are retained in metadata but are not thresholds. The spike table's second column is the threshold; its third column is uniformly zero and unused.

## Results and limitations

Checks 2, 3, 4, 5, and 7 are enabled but produce zero flags. Check 6 flags all 508 levels of `1902802_aoml_0`, causing check 10 to flag those same levels. Disabled checks 1, 8, and 9 are zero by construction. The declared `iap_bad` mask therefore contains zero unusable observations in both profiles.

The missing local climatology dependencies materially reduce the method's outlier-detection coverage, especially because the paper identifies check 8 as its most effective module. The result must be interpreted as a faithful application of the checks supported by this bounded input package, not as equivalently complete QC to the authors' global archive. A rule flag is not proof of physical impossibility, and real extremes may be rejected.
