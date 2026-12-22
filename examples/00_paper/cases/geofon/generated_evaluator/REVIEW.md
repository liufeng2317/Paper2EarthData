# Evaluator review

## Scope and outcome

The evaluator grades the two CSV products that the evaluation interface supplies. It does not require `representative.png`, `report.md`, or workspace traceability artifacts because the evaluator brief explicitly says that requested figures and reports are not given in the product folder. The scientific traceability that can be tested is the one-to-one correspondence of released rows to valid selected raw waveform/station identities.

The evaluator rebuilds the bounded sensitivity-only method from kind-E inputs at run time (ObsPy for MiniSEED decoding and the ak135 P time). Library caches that ObsPy/matplotlib would otherwise write under `$HOME` are redirected to a temporary folder that is deleted afterwards. ObsPy is not listed in `input/ENVIRONMENT.md`; if it cannot be imported, the evaluator uses `rebuild_snapshot.py`, the stored output of the same rebuild, but only when a SHA-256 fingerprint of every file under `task_input/input` matches the frozen inputs (otherwise the rebuild is reported unavailable). With ObsPy blocked, the output is byte-identical to the live run. On the frozen inputs this produces 138 selected event/network/station BHZ measurements. Each of the 13 events has at least eight measurements (counts range from 8 to 21), so all 13 have an event estimate. It uses kind A only as the published-product benchmark and kind B (IRIS BB and HF) as independent validation.

There is no evidence ceiling below S5: independent BB and HF values exist for all 13 events, and their supplied B08/B10 partitions permit a blockwise S5 check. The evaluator can therefore award S5. In practice, the contract-faithful rebuild reaches S3, not S4, because it is not significantly better than the authors on independent broadband values.

The independent sample is smaller than the default 30. `scale.json` states that all 13 events are the available independent support, so every S3–S5 criterion reports `pairs=13, required=13`. Station comparisons contain 138 rows, but station errors within an event are clustered; they conservatively count as 13 independent event units.

## Interpretive choices

Several superficially conflicting readings were resolved before setting criteria:

- Article Sect. 2.2 describes the event value as a mean inside the 5th–95th percentile interval, while Sect. 3 calls the catalog value a median. The task says its contracts are authoritative, and `processing_contract_v1.json` fixes the linear inclusive quantiles, mean, and population standard deviation. Those definitions are used.
- The published product used full instrument response and broader catalog quality filters. This task explicitly asks for sensitivity-only velocity calibration on a bounded local subset. Consequently, kind A is not treated as an exact target for station or event values.
- The article gives a nominal 20–98 degree range, while the supplied propagation lookup and contract end at 97.5 degrees. The contract's 20–97.5 closed domain is used.
- The contract fixes ak135 P times, half-open windows, no gap filling, symmetric Tukey taper, FFT scaling, spline type, SNR, energy equation, duplicate selection, and trimming. Some points remain open, and builds made with each reading were measured (see Tests):
  - geographic or geocentric latitudes for the "spherical great-circle" distance;
  - the ak135 P-time implementation (sub-second differences);
  - sample-endpoint rounding;
  - the distance-spline boundary condition;
  - how the metadata epoch must cover the trace;
  - the optional safeguards (rejecting incomplete signal windows, merging traces);
  - serialization precision.

  Their station-Me differences are at most 0.0059 MAE and 0.021 at the 95th percentile, with events within 0.009. SNR is much more sensitive to the window position: up to 0.25 in the 95th-percentile log10 ratio.
- Serialization: the request asks for reproducibility "within the chosen serialization precision" without fixing it. In gfz2022wpnl two station values differ by only 9e-5 m.u. Rounding them to 2–3 decimals creates a tie at the lower trim bound, so a product that aggregates its own released table legitimately keeps 7 instead of 6 values (Me differs by up to 0.033). Both trim variants are accepted at S2 and S3.
- `stations` and `waveforms` are both required to equal the number of released selected rows for an event: this bounded product has one selected BHZ waveform per event/network/station. `Me_waveforms_used` is the post-trim count.
- Failed or undefined measurements may be absent. The closest borderline is GE.KAAM for gfz2022oogo (SNR 2.80, rejected; the minimum retained SNR is about 3.75). Across all measured readings, including travel-time shifts up to ±1 s, its SNR stays between 2.18 and 2.93, and every reading selects the same 138 keys, so all events are eligible. Thus exact selected-key coverage does not impose the authors' missing-value mask; it implements the task's deterministic validity and selection rules on the supplied bytes, and that rule was measured to be shared by all readings.

## Criteria and thresholds

Levels are cumulative. A failure returns the preceding level. Structural and exhaustive rule checks below S3 use null pair counts.

| ID | Level | Check and pass threshold | Source and rationale |
|---|---:|---|---|
| `S0_READABLE_SCHEMA` | S0 | Both UTF-8 CSVs (a byte-order mark is accepted) exist, are bounded in size/rows, parse, and have the exact requested headers | Request, Output. Missing, unreadable, oversized, or malformed products are safely scored S0. |
| `S1_EVENT_SUPPORT` | S1 | Exactly 13 rows in `working_set` order; time text and magnitude type exact; supplied numeric metadata within `1e-6` | Request and `event_subset_contract.json`; `1e-6` is serialization precision. |
| `S1_STATION_COVERAGE` | S1 | Ordered station keys exactly equal all valid deterministic selections (138 here), without duplicates | Request and processing contract. The rebuild derives coverage from E, rather than copying an A missing mask. |
| `S1_CHANNEL_CALIBRATION_LABEL` | S1 | Every row is BHZ and the status text identifies both sensitivity calibration and velocity (`velocity` or `m/s`) | Request, exact channel and calibration semantics; wording itself is open. |
| `S2_STATION_PHYSICS` | S2 | Every distance is 20–97.5 degrees, SNR is strictly greater than 3, and finite station Me is in [-2, 10] | Article Sect. 2.1 and processing contract. The broad Me bound is a chosen physical sanity bound, deliberately not the A value range. |
| `S2_EVENT_AGGREGATION` | S2 | Recomputed Me and population SD agree within the product's serialization precision: half a unit of the written decimals of the event's station Me plus half a unit of the written decimals of `Me` (resp. `Me_stddev`). The trim is either the contract's quantile trim of the released values or the same trim for distinct values (⌈0.05(n−1)⌉ removed per end); they differ only at rounding ties. `Me_waveforms_used` equals the accepted variant's count; `stations` and `waveforms` equal the released row count; eligibility exact | Processing contract; request ("within the chosen serialization precision", "station table must reproduce event counts"). |
| `S3_STATION_METHOD_MAE` | S3 | Mean absolute station-Me error versus the E rebuild <= 0.012 m.u. | Kind-C-style organizer rebuild from E. About twice the largest MAE measured between defensible readings (0.0059, geocentric latitudes); 2-decimal serialization adds ≤ 0.0025. |
| `S3_STATION_METHOD_TAIL` | S3 | 95th percentile absolute station-Me error <= 0.04 m.u. | Same source; about twice the largest measured 95th percentile between readings (0.021). This prevents a good mean from hiding skipped or misapplied processing for a substantial tail. |
| `S3_DISTANCE_METHOD` | S3 | Maximum absolute distance error <= 0.5 degree | Contract spherical distance. Geographic vs geocentric latitudes differ by up to 0.362° here (0.385° at most), plus 0.05° for 0.1° serialization. It still rejects wrong event/station pairing. |
| `S3_SNR_METHOD` | S3 | 95th percentile `abs(log10(product/reference SNR))` <= 0.30 | Kind-E rebuild. The SNR is window-position sensitive: defensible readings reach 0.17 (geocentric) and 0.18–0.25 (P time ±0.5–1 s). Wrong SNR definitions measured at ≥ 0.43 (no taper 0.43, median 0.55, ratio of means 0.84, time-domain RMS 1.23, power 3.4). |
| `S3_EVENT_METHOD_MAX` | S3 | Every event Me within 0.015 m.u. + half a unit of the product's Me decimals of the rebuild aggregate. The reference is either the contract aggregate of the rebuild or the same aggregate of the rebuild rounded to the product's station-Me decimals (rounding-tie trim) | E rebuild; the largest event difference between defensible readings is 0.009. The per-event maximum catches a step misapplied to some events (90 s table for 120 s events: 0.037). |
| `S3_INDEPENDENT_BB` | S3 | Product BB RMSE <= author BB RMSE + 0.118; here the evaluated threshold is about 0.342 m.u. | Kinds A/B plus article Sect. 5 workflow SD 0.118. It accommodates the mandated sensitivity-only branch. |
| `S3_INDEPENDENT_HF` | S3 | Product HF RMSE <= author HF RMSE + 0.118; here about 0.397 m.u. | Same rationale. Both independent measures must pass. |
| `S4_BROADBAND_IMPROVEMENT` | S4 | BB RMSE < author BB RMSE - `0.175/sqrt(13)`; here about 0.175 m.u. | Article Sect. 4.1 BB residual SD 0.175, kinds A/B, and the available 13 event units. BB is the main measure because its band overlaps the task's 0.012–1 Hz band. One standard error is the chosen sampling-uncertainty margin. |
| `S5_ALL_MEASURES_BB` | S5 | Same significant-improvement rule for BB | Article Sect. 4.1 and kinds A/B. |
| `S5_ALL_MEASURES_HF` | S5 | HF RMSE < author HF RMSE - `0.234/sqrt(13)`; here about 0.214 m.u. | Article Sect. 4.1 HF residual SD 0.234 and kinds A/B. |
| `S5_MOST_EVENTS_IN_BLOCKS` | S5 | In each combination of BB/HF and B08/B10, product absolute error beats A for strictly more than half of events; reported value is the minimum fraction and threshold is 0.5 | Scale S5 and the only independent blocks supplied by kind B. Requiring all four majorities makes improvement broad rather than aggregate-only. |

The thresholds not directly fixed by the article/request are the S2 Me sanity range, the serialization-derived aggregation tolerance, the S3 rebuild tolerances, and the one-standard-error decision margin for S4/S5. Their reasons are stated in the table. The S3 rebuild tolerances are set from the measured spread between products built with different defensible readings (Tests), not chosen. The 0.118, 0.175, and 0.234 values themselves are article measurements.

## What cannot be tested

The references cannot verify the requested PNG's readability or agreement, workspace-only exclusion reasons, provenance narrative, or retained trace identity outside the identities inferable from released keys. These are omitted rather than silently scored. Kind B contains event magnitudes, not station observations, so station quality is tested against the deterministic E rebuild and only event-level quality is independently validated. The B08/B10 labels provide two blocks but no geographic regions or long time periods; S5 therefore uses those blocks and event-majority wins, and makes no unsupported regional claim.

## Tests performed

All tests ran offline with the documented command. A normal evaluation of a readable product takes about 13–15 seconds with the live rebuild (3 s with the snapshot fallback), comfortably below two minutes. Output is deterministic (byte-identical on repeat runs). With an empty `$HOME`, nothing is written there, and no temporary folder remains.

**Products built by the method with different defensible readings.** Each is one change from the contract reading. All select the same 138 keys and all score **S3**:
- distance from geocentric latitudes;
- P window shifted by ±0.1, ±0.5 and ±1 s (travel-time implementation);
- iasp91 times;
- periodic Tukey window;
- natural or linear distance spline;
- haversine formula;
- metadata epoch covering the whole trace or the origin time;
- optional safeguards: rejecting incomplete signal windows, merging traces;
- first-arrival P phase set;
- 98° bound;
- larger FFT padding;
- linear detrend;
- serializations at 2, 3, 4 and 6 decimals, with Me aggregated either from the released (rounded) table or from unrounded values;
- geocentric + 2 decimals + distance at 0.1°;
- UTF-8 with byte-order mark.

Largest measured differences between them: station-Me MAE 0.0059 and 95th percentile 0.021; event 0.009 (0.033 with the rounding-tie trim); distance 0.362°; log10 SNR 95th percentile 0.25.

**Products that skip, miss or misapply a step, and naive constructions:**

| Test product | Result | Failing criterion |
|---|---:|---|
| 90 s propagation table for the 120 s events | S2 | `S3_EVENT_METHOD_MAX` 0.037 |
| Nearest-node distance lookup | S2 | station MAE 0.0137, p95 0.054 |
| 90 s window for every event | S2 | station MAE 0.0145, p95 0.118 |
| Single source medium | S2 | station MAE 0.145 |
| One-sided amplitude doubling | S2 | station MAE 0.40 |
| SNR-normalised spectrum in the energy | S2 | station MAE 1.29 |
| No propagation correction | S1 | Me out of range |
| No taper; power-ratio, median, ratio-of-means or time-domain SNR | S0 | `S1_STATION_COVERAGE` (120–139 rows) |
| One station of an 8-station event dropped | S0 | `S1_STATION_COVERAGE` |
| Published A event values forced by shifting internally consistent station rows | S2 | station MAE 0.151 |
| IRIS BB values forced the same way | S2 | station MAE 0.248 |
| Station and event Me set to catalogue Mw | S2 | station MAE 0.365 |
| All station Me +0.05 / +0.35, events recomputed | S2 | station MAE 0.05 / 0.35 |
| Gaussian noise σ = 0.05 on station Me | S2 | station MAE 0.040 |
| One SNR set to the forbidden value 3 | S1 | `S2_STATION_PHYSICS` |
| One station Me unparsable (`1e`) | S1 | `S2_STATION_PHYSICS` |
| One event Me written as `nan` | S1 | `S2_EVENT_AGGREGATION` |
| Empty, wrong-header, missing, binary CSVs | S0 | `S0_READABLE_SCHEMA` |

Two deviations from the contract cannot be separated from the legitimate spread and reach S3: SNR without window normalisation (most noise windows are a full 90 s, so the SNR changes little) and linear detrend. Neither changes coverage or any Me by more than 0.001.
