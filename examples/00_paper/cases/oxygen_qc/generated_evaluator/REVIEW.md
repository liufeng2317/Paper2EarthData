# Evaluator review

## Decision and ceiling

The evaluator grades the two core CSV tables. The diagnostic PNG is deliberately not read: the evaluation interface says figures and reports requested from builders are not supplied, and `scale.json` describes a two-file product.

The maximum score is S3 (0.6). `truth_public.csv` is kind A (the authors' published mask), not an independent observation, and `scale.json` explicitly gives independent support as zero and a 0.6 ceiling. Consequently S4 and S5 are reported with `judged: false`, zero pairs, and the normal requirement of 30. They cannot decide a score.

There are two profiles and 574 levels. Vertical levels within a profile are strongly dependent, so every S3 statistic reports two independent pairs, with `required: 2`. This is all of the available author-product support. Two profiles can test these particular applications of the rules, but cannot establish broad performance across DACs, regions, profile shapes, or ocean regimes.

## Criteria

Levels are cumulative. A failure at a level caps the result below that level.

### S0 — usable structure

| ID | Pass threshold | Source |
|---|---|---|
| `core_files_readable` | Both `qc_flags.csv` and `qc_summary.csv` exist, are at most 50 MB, and parse as CSV | Request, Target product; robustness/runtime limit is evaluator judgement |
| `exact_schema` | Both exact ordered column lists match the request | Request, Target product |
| `comparable_keys` | 574 unique, non-missing `(profile_id, level_index)` keys, with exactly the input key set | Request, preserve exact keys |

The 50 MB bound is chosen judgement: the expected product is about 24 KB, so this is over 2,000 times its expected size and prevents malformed products from exhausting the two-minute budget. It does not constrain a legitimate CSV representation.

### S1 — complete requested form

| ID | Pass threshold | Source |
|---|---|---|
| `row_order` | All keys occur in exact input order | Request, Target product |
| `binary_integer_flags` | Every `qc_1`–`qc_10` and `iap_bad` cell has integer dtype and is 0 or 1 | Request, Target product |
| `summary_support_order` | Exactly one summary row for each of the two profiles, in first-appearance order | Request, Target product |

Numeric strings such as `0` parse as integers and pass. Decimal spellings such as `0.0` parse as floats and fail the explicit integer-format requirement.

### S2 — internal and physical consistency

| ID | Pass threshold | Source |
|---|---|---|
| `iap_bad_identity` | Every row equals `qc_2 OR qc_3 OR qc_4 OR qc_7 OR qc_8 OR qc_9` | Request, exact definition |
| `unavailable_checks_disabled` | Sum of `qc_1`, `qc_8`, and `qc_9` is exactly zero | Request's missing-dependency rule; article Sects. 3.1, 3.7, 3.8 |
| `stuck_value_constraint` | Sum of `qc_5` is zero | Article Sect. 3.4: Argo threshold 1 µmol kg⁻¹; both input profiles have at least seven levels and sample SDs 22.51 and 14.00 µmol kg⁻¹ |
| `profile_level_flags_uniform` | Within each profile, checks 1, 5, and 10 are constant | Article Sects. 3.1 (“data at all levels are flagged”), 3.4, 3.9 (“the entire profile is flagged”) |
| `excessive_fraction_rule` | `qc_10` must be 1 in a profile where the level-wise checks (`qc_2`, `qc_3`, `qc_4`, `qc_7`, `qc_8`, `qc_9`) flag more than 15% of levels, and must be 0 where the union of checks 1–9 flags less than 15%; between these bounds, and at exactly 15%, either value passes | Article Sect. 3.9, Argo threshold 15%; the set of prior checks counted and `>` versus `>=` are left open |
| `summary_closure` | IDs, counts, bad counts, and fractions reproduce `qc_flags.csv`; fraction absolute tolerance is `1e-12` | Request; numerical precision |

The bathymetric GEBCO field needed by check 1 and the 1° × 1° oxygen and gradient climatologies needed by checks 8 and 9 are absent. The request says to disable only a check that cannot be applied faithfully and set it to zero. Check 5 is testable from the observations and is robustly zero. Check 6 is neither judged nor required to be uniform within a profile. Sect. 3.5 makes a profile-level decision but, unlike Sects. 3.1 and 3.9, does not say that every level of a failing profile is flagged; flagging only the extrema (Fig. 7a) is also a valid reading. Its positive/negative decision is open too, because the article does not fully specify extrema simplification and attribution. On this subset the AOML profile fails under count-above-magnitude or noise-simplified readings and passes under the raw minimum-magnitude reading.

Check 10 counts “flagged levels” after the previous checks, which can mean the union of checks 1–9 or only the level-wise checks (profile-level checks such as 6 already reject the profile). When check 6 fails a whole profile, the two readings give opposite `qc_10` values. The rule therefore fixes only what both readings, and both `>` and `>=`, share. It still rejects a `qc_10` raised with no prior flags, and a missing `qc_10` where the level-wise flags alone exceed 15%.

The summary tolerance is judgement based on decimal CSV round trips. Counts and keys remain exact; `1e-12` is far below any scientifically meaningful fraction here.

### S3 — author level

Every S3 check reports `pairs: 2`, `required: 2`.

| ID | Pass threshold | Source |
|---|---|---|
| `method_qc_2` | All 574 flags exactly match the supplied depth limits | Article Sect. 3.2; supplied `global_oxygen_limits_vs_depth_1m.dat` |
| `method_qc_3` | All 574 flags exactly match the supplied temperature limits | Article Sect. 3.2; supplied `global_oxygen_limits_vs_temperature_on_1_degree.dat` |
| `method_qc_4` | All 574 flags match the saturation check | Article Sect. 3.3; supplied `oversaturation_limit_vs_depth_1m.dat`; Garcia–Gordon solubility conversion |
| `method_qc_7` | All 574 flags match the paper's spike statistic and supplied depth threshold | Article Sect. 3.6; supplied `spike_threshold_vs_depth_1m.dat` |
| `author_profile_bad_fraction` | Mean absolute difference in profile bad fractions versus kind-A flags is at most 0.052 | `truth_public.csv`; measured legitimate disabled-check result plus one-level/rounding allowance |

Linear interpolation is the evaluator's primary reading for fractional depths and temperatures. Exact equality is safe here because the following careful readings all produce the same result—zero flags—for checks 2, 3, 4, and 7:

- threshold interpolation by linear, nearest, floor, or ceiling table row;
- treating exactly-on-threshold values as passing or failing (there are none);
- for saturation, density conversion using 1.000 or 1.025 kg L⁻¹, and interpolated versus nearest oversaturation percentage;
- for spikes, leaving endpoints untested as required by the three-level statistic, with linear or nearest depth thresholds.

Thus exact agreement does not select among an open method choice on this subset. The oxygen-solubility implementation uses the Garcia and Gordon polynomial in mL L⁻¹, converts with 44.6596 µmol mL⁻¹, and uses 1.025 kg L⁻¹; the alternative density reading was explicitly checked and does not change a flag.

The authors mark 4/508 and 6/66 levels bad. A faithful builder cannot reproduce those local-climatology decisions because the needed fields were withheld, and must set checks 8 and 9 to zero. That legitimate product has a mean absolute profile-fraction difference of 0.04939. The limit 0.052 adds less than one level in the smaller profile as protection against serialization/attribution conventions. This is not a demand for the authors' exact mask.

### S4 and S5 — not judged

`independent_improvement` (S4) and `independent_block_superiority` (S5) are emitted only as unjudged checks. There are no kind-B observations, so neither improvement beyond uncertainty nor superiority in most independent blocks can be measured.

## What the references cannot test

The references cannot test the bathymetry location check, local climatological range check, local gradient range check, or whether the overview figure correctly distinguishes disabled checks. They also do not expose the authors' ten component flags—only their combined bad mask—so they cannot attribute the ten published bad levels to a particular check.

The bounded subset has an important identifiability limitation: all four reproducible observation-level component checks return zero. Therefore a genuinely executed implementation and a hard-coded all-zero table are observationally indistinguishable from product files alone. No evaluator criterion can reject the latter without also rejecting the former, contrary to the scale's “one correct outcome, not the only one” principle. The evaluator still detects invented flags, broken closures, unsupported unavailable checks, wrong summaries, and malformed structure. It cannot prove that code was run because implementation code is not part of the delivered product.

Check 6 has additional open readings: whether small alternating extrema are simplified before counting, how magnitude is associated with adjacent extrema, interpolation along the traced Figure 7 boundary, and which levels receive a profile failure. It is not a component of the requested `iap_bad`, so the evaluator constrains it only through the binary-format check and the bounds it places on `qc_10`. It does not use check 6 to decide any level.

## Tests performed

Tests used temporary folders and were removed afterward.

1. **Legitimate reading A:** linear interpolation, Garcia–Gordon saturation conversion, and unavailable checks disabled. All flags were zero and the exact summary was generated. Result: **S3, 0.6**, stopped by the independent-reference ceiling.
2. **Legitimate reading B:** nearest-table thresholds and the alternative solubility density convention were evaluated. They produced the same flags as reading A; the resulting product scored **S3, 0.6**. This measured equality, rather than an assumed tolerance, is why the four reproducible checks can require exact flags.
3. **Broken closure:** one `iap_bad` cell was changed without its component or summary. Result: **S1, 0.2**, with `IAP_BAD_IDENTITY` and `SUMMARY_CLOSURE`.
4. **Scientifically wrong but internally closed:** the first `qc_2` and `iap_bad` were set and the summary was updated consistently. Result: **S2, 0.4**, with `METHOD_QC_2`.
5. **Malformed tables:** one-column CSV files were supplied. Result: **S0, 0**, with `WRONG_SCHEMA`.

6. **Reviewer additions.** Products built by the method from `input/`, with qc_2/3/4/7 computed rather than hard-coded:
   - all-off reading (qc_6 disabled), nearest-table reading, and qc_6 failing the AOML profile with `qc_10` from the union of checks 1–9 (with `>` and `>=`): **S3**;
   - qc_6 failing the AOML profile with `qc_10` from the level-wise checks (`qc_10` = 0): **S3** (the candidate gave S1);
   - qc_6 flagging only the extremum levels (21 levels) with `qc_10` from the union: **S3** (the candidate gave S1).
   
   Sensitivity products all stay below S3: solubility left in mL L⁻¹ (**S2**); a 100% saturation threshold at all depths (**S2**); fabricated `qc_8` flags (**S1**); `iap_bad` including checks 6 and 10 (**S1**); a stuck-value check run with a wrong threshold (**S1**); `qc_10` = 1 with no prior flags (**S1**); `qc_10` = 0 with 30% of a profile's levels flagged level-wise (**S1**); non-uniform `qc_10` (**S1**). Malformed products (empty, binary garbage, directories in place of files, no files, shuffled rows, a dropped row, float-formatted flags): **S0**. Two runs on the same product gave identical output, and no file was written. Each run took about 2.3 s.

`python3 -m py_compile evaluate.py` passed. The four-product executable test (valid, broken closure, wrong method, malformed) completed in about 15 seconds total, well within the two-minute per-product limit. The evaluator catches all unexpected product exceptions and emits JSON rather than a traceback.
