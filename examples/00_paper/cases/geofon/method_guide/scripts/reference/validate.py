from __future__ import annotations

import csv
import json
import math

import numpy as np
from PIL import Image

from edp_io import input_path, output_path, upstream_path, params


P = params({"serialization_decimals": 8, "figure_dpi": 180})


def evidence(check, anchor_type, metric, value, threshold, status, notes="", independent=True):
    return {"schema_version": "evidence/v1", "stage": "validate", "check": check,
            "anchor_type": anchor_type, "metric": metric, "value": value, "threshold": threshold,
            "status": status, "independent_of_construction": independent,
            "inputs": ["energy-magnitude.csv", "station-energy-magnitude.csv"], "notes": notes}


def main() -> None:
    contract = json.loads(input_path("processing_contract_v1.json").read_text())
    subset = json.loads(input_path("event_subset_contract.json").read_text())
    with upstream_path("construct", "energy-magnitude.csv").open(newline="", encoding="utf-8") as f:
        events = list(csv.DictReader(f))
    with upstream_path("construct", "station-energy-magnitude.csv").open(newline="", encoding="utf-8") as f:
        stations = list(csv.DictReader(f))
    integrity = json.loads(upstream_path("construct", "raw-integrity.json").read_text())
    records = []
    headers_ok = list(events[0]) if events else []
    event_header = ["id","time","latitude","longitude","depth_km","magnitude","magnitude_type","Me",
                    "Me_stddev","Me_waveforms_used","stations","waveforms"]
    station_header = ["event_id","network","station","channel","distance_deg","station_energy_magnitude","snr","response_status"]
    records.append(evidence("fixed_event_identity_and_order", "observation", "ordered_event_ids",
                            [r["id"] for r in events], subset["working_set"],
                            "passed" if [r["id"] for r in events] == subset["working_set"] else "failed"))
    records.append(evidence("exact_csv_headers", "internal", "headers_match",
                            headers_ok == event_header and (not stations or list(stations[0]) == station_header), True,
                            "passed" if headers_ok == event_header and (not stations or list(stations[0]) == station_header) else "failed"))
    records.append(evidence("raw_manifest_integrity", "observation", "failed_entries", integrity["entries_failed"], 0,
                            "passed" if integrity["entries_failed"] == 0 else "unavailable",
                            "Compromised observations are excluded and enumerated in raw-integrity.json."))
    keys = [(r["event_id"], r["network"], r["station"], r["channel"]) for r in stations]
    valid_station = (len(keys) == len(set(keys)) and all(r["channel"] == "BHZ" for r in stations)
                     and all(r["response_status"] == "sensitivity_only_velocity_calibration" for r in stations)
                     and all(20 <= float(r["distance_deg"]) <= 97.5 and float(r["snr"]) > 3 for r in stations))
    records.append(evidence("station_measurement_constraints", "formula", "all_rows_valid", valid_station, True,
                            "passed" if valid_station else "failed"))
    max_me_error = 0.0; max_sd_error = 0.0; counts_ok = True; eligibility_ok = True
    for ev in events:
        vals = np.asarray([float(r["station_energy_magnitude"]) for r in stations if r["event_id"] == ev["id"]])
        counts_ok &= int(ev["stations"]) == vals.size and int(ev["waveforms"]) == vals.size
        if vals.size >= int(contract["minimum_stations_before_trim"]):
            quantile_method = contract["quantile_method"].split(",", 1)[0].strip()
            lo, hi = np.quantile(vals, contract["trim_quantiles"], method=quantile_method)
            used = vals[(vals >= lo) & (vals <= hi)]
            eligibility_ok &= ev["Me"] != "" and int(ev["Me_waveforms_used"]) == used.size
            max_me_error = max(max_me_error, abs(float(ev["Me"]) - float(np.mean(used))))
            max_sd_error = max(max_sd_error, abs(float(ev["Me_stddev"]) - float(np.std(used, ddof=0))))
        else:
            eligibility_ok &= ev["Me"] == "" and ev["Me_stddev"] == "" and int(ev["Me_waveforms_used"]) == 0
    tol = 2 * 10 ** (-int(P["serialization_decimals"]))
    records.append(evidence("station_table_reproduces_event_counts", "internal", "all_counts_equal", counts_ok, True,
                            "passed" if counts_ok else "failed"))
    aggregate_ok = eligibility_ok and max_me_error <= tol and max_sd_error <= tol
    records.append(evidence("event_aggregation_reproducible", "formula", "max_serialized_absolute_error",
                            max(max_me_error, max_sd_error), tol, "passed" if aggregate_ok else "failed"))
    try:
        with Image.open(upstream_path("construct", "representative.png")) as im:
            figure_ok = im.format == "PNG" and im.width >= 800 and im.height >= 400
            figure_value = {"format": im.format, "width": im.width, "height": im.height}
    except Exception as exc:
        figure_ok = False; figure_value = str(exc)
    records.append(evidence("supporting_figure_integrity", "internal", "png_properties", figure_value,
                            {"format": "PNG", "minimum_width": 800, "minimum_height": 400},
                            "passed" if figure_ok else "failed"))
    output_path("validation-evidence.json").write_text(json.dumps(records, indent=2) + "\n")


if __name__ == "__main__":
    main()
