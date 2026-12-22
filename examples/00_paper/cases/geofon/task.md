# Sensitivity-calibrated energy magnitudes for 13 GEOFON earthquakes (2021–2023)

## Objective

Construct a sensitivity-calibrated dataset of station-level and event-level P-wave energy magnitudes for the 13 supplied GEOFON earthquakes from 2021–2023. This is a bounded reconstruction from local observations, not a full instrument-response reproduction of a published catalog. Assess all supplied observations and retain all 13 events; the available data determine which events support a magnitude estimate. The station table should contain valid individual measurements; the event table should summarize them into event magnitudes, station scatter, and observation counts. The products must preserve event identity, support recomputation of event statistics, and retain traceability to the observations used. An accompanying figure should show the event locations and resulting magnitudes.

The published article that describes this dataset, supplied as a read-only input at `input/article.md`, is the method description for this task.

## Input

Base: `input/input`.

Paths below are relative to this base.

- `event_subset_contract.json`: fixed event IDs and order in `working_set`.
- `<event_id>.txt`: metadata for each fixed event.
- `raw/public_source_manifest.json`: raw-data inventory and checksums; entry paths are relative to `raw/`.
- `raw/responses/`: event responses, station-channel metadata, and BHZ waveforms.
- `processing_contract_v1.json`: authoritative processing conventions for this task.
- `ak135q_propagation_lookup.json`: propagation corrections and source-medium parameters.

## Scientific requirements

Design the workflow and choose suitable software and processing methods; the requirements below define the target quantities and acceptance boundaries, and the two supplied contract files are authoritative for all processing conventions — calibration, signal and noise windows, spectra and signal-to-noise criteria, propagation corrections, the station-energy and magnitude computation, duplicate-selection rules, and event-eligibility and aggregation statistics. This request intentionally does not restate their constants, thresholds, or formulas: read them from the contracts, apply them faithfully, and document any point where the contracts leave a choice open.

Cover exactly the 13 events in `working_set` order and consider all manifest-listed observations without record sampling, retaining one measurement per event/network/station under the contract's deterministic selection rule. Verify raw inputs against the manifest and exclude compromised observations with reasons. Missing or unusable data must not be fabricated, duplicated, or padded. Preserve available results and record unmet scientific requirements and their causes; quality findings describe fitness for use and do not block delivery.

## Data boundary

Use only the listed scientific inputs; keep them read-only. General-purpose scientific libraries and their standard local model resources are allowed. Network access, existing target-magnitude products, upstream product-processing code, hidden references, evaluation material, and historical run outputs are not permitted inputs. Do not read other case directories to obtain target values or processing solutions.

## Output

Deliver two UTF-8 CSV datasets and one supporting figure in the run release directory. Use the exact CSV headers below.

### Event dataset: `energy-magnitude.csv`

```text
id,time,latitude,longitude,depth_km,magnitude,magnitude_type,Me,Me_stddev,Me_waveforms_used,stations,waveforms
```

Include one row per fixed event, in `working_set` order. Preserve the supplied event metadata, including the original time text and catalog magnitude value and type. `Me` and `Me_stddev` follow the contract's event-aggregation definition and must be reproducible from the released station table. If an event does not meet the contract's eligibility or its aggregate cannot be computed, retain its metadata and actual counts, leave `Me` and `Me_stddev` empty, set `Me_waveforms_used` to zero, record the reason in the workspace, and still deliver the available station measurements and event table.

### Station dataset: `station-energy-magnitude.csv`

```text
event_id,network,station,channel,distance_deg,station_energy_magnitude,snr,response_status
```

Include all valid selected measurements before event-level trimming, with one row per event/network/station and `channel = BHZ`. Exclude unusable observations. Order rows by the fixed event order, then network, station, and channel. `response_status` must identify sensitivity-only velocity calibration.

### Supporting figure: `representative.png`

Show event locations and available event-level `Me` in a readable figure with clear labels and units. Values must agree with the event CSV; distinguish events without an estimate rather than assigning them a magnitude.

## Consistency and traceability

The released station table must reproduce event counts and, for events with an estimate, the contract's aggregation within the chosen serialization precision. Every station measurement must be traceable to its input waveform, selected trace identity, and applicable channel metadata; preserve that correspondence and exclusion reasons in the run workspace.

Keep intermediate and diagnostic artifacts in the run workspace. Deliver available results with their quality findings, including when some events do not meet the scientific requirements.
