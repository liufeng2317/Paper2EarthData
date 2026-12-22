#!/usr/bin/env python3
import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

# The evaluator is read-only; in particular, do not create a local __pycache__.
sys.dont_write_bytecode = True
from reference_rebuild import load_rebuild

EVENT_COLUMNS = ["id","time","latitude","longitude","depth_km","magnitude",
                 "magnitude_type","Me","Me_stddev","Me_waveforms_used","stations","waveforms"]
STATION_COLUMNS = ["event_id","network","station","channel","distance_deg",
                   "station_energy_magnitude","snr","response_status"]


def criterion(cid, level, metric, value, threshold, passed, source,
              pairs=None, required=None, judged=True):
    return {"id": cid, "level": level, "metric": metric, "value": value,
            "threshold": threshold, "passed": bool(passed), "pairs": pairs,
            "required": required, "source": source, "judged": judged}


def finite_number(text):
    try:
        value = float(text)
        return value if math.isfinite(value) else None
    except Exception:
        return None


def bounded_csv(path, columns, max_rows):
    if not path.is_file() or path.stat().st_size > 20_000_000:
        raise ValueError("missing or oversized file")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != columns:
            raise ValueError("wrong header")
        rows = []
        for row in reader:
            if None in row or any(v is None or len(v) > 10000 for v in row.values()):
                raise ValueError("malformed row")
            rows.append(row)
            if len(rows) > max_rows:
                raise ValueError("too many rows")
    return rows


def aggregate(values):
    a = np.asarray(values, float)
    lo, hi = np.quantile(a, [0.05, 0.95], method="linear")
    kept = a[(a >= lo) & (a <= hi)]
    return float(np.mean(kept)), float(np.std(kept, ddof=0)), len(kept)


def trim_variants(values):
    """The contract trim applied to the given values, and the same trim for distinct
    (unrounded) values, which removes ceil(0.05*(n-1)) values at each end. They differ
    only where serialization rounding creates a tie at a trim bound."""
    a = np.sort(np.asarray(values, float))
    k = int(math.ceil(0.05*(len(a)-1) - 1e-12))
    kept = a[k:len(a)-k]
    return [aggregate(a), (float(np.mean(kept)), float(np.std(kept, ddof=0)), len(kept))]


def decimals(text):
    """Number of decimal places written in a numeric field (None if unparsable)."""
    try:
        text = text.strip().lower()
        mantissa, _, exponent = text.partition("e")
        digits = len(mantissa.split(".")[1]) if "." in mantissa else 0
        return digits - (int(exponent) if exponent else 0)
    except Exception:
        return None


def half_unit(text):
    """Half a unit in the last written decimal place of a numeric field."""
    d = decimals(text)
    return 0.5 if d is None else 0.5*10.0**-d


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--reference-dir", required=True)
    args = parser.parse_args()
    criteria, reasons = [], []
    out, ref = Path(args.output_dir), Path(args.reference_dir)

    # S0: safely parse both requested data products.
    try:
        event_rows = bounded_csv(out/"energy-magnitude.csv", EVENT_COLUMNS, 100)
        station_rows = bounded_csv(out/"station-energy-magnitude.csv", STATION_COLUMNS, 10000)
        readable = True
    except Exception as exc:
        readable = False
        event_rows, station_rows = [], []
        reasons.append("S0_MISSING_UNREADABLE_OR_MALFORMED_CSV")
    criteria.append(criterion("S0_READABLE_SCHEMA", "S0", "both_exact_csv_schemas_readable",
                              int(readable), 1, readable, "Request: Output exact CSV headers"))
    if not readable:
        return emit(0, criteria, reasons)

    # Rebuild kind-E support. Failure is handled and never turns a bad product into a crash.
    try:
        ids, events, reference_station = load_rebuild(ref)
        expert = json.loads((ref/"expert.json").read_text())
        independent = json.loads((ref/"independent.json").read_text())
        reference_ok = len(reference_station) > 0
    except Exception:
        ids, events, reference_station, expert, independent = [], {}, [], {}, {}
        reference_ok = False

    # S1 event identity, order, and supplied metadata.
    event_contract = reference_ok and [r["id"] for r in event_rows] == ids
    if event_contract:
        for row, eid in zip(event_rows, ids):
            e = events[eid]
            checks = [row["time"] == e["time"], row["magnitude_type"] == e["magtype"]]
            for name, expected in [("latitude", e["lat"]), ("longitude", e["lon"]),
                                   ("depth_km", e["depth"]), ("magnitude", e["mag"])]:
                value = finite_number(row[name])
                checks.append(value is not None and abs(value-expected) <= 1e-6)
            event_contract = event_contract and all(checks)
    criteria.append(criterion("S1_EVENT_SUPPORT", "S1", "ordered_events_with_exact_metadata",
                              sum(1 for r in event_rows if r.get("id") in ids), 13,
                              event_contract, "Request: fixed working_set order and preserved metadata"))

    expected_keys = [(r["event_id"],r["network"],r["station"],r["channel"])
                     for r in reference_station]
    product_keys = [(r["event_id"],r["network"],r["station"],r["channel"])
                    for r in station_rows]
    coverage = reference_ok and product_keys == expected_keys and len(set(product_keys)) == len(product_keys)
    criteria.append(criterion("S1_STATION_COVERAGE", "S1", "ordered_selected_station_keys",
                              len(product_keys), len(expected_keys) if reference_ok else 138,
                              coverage, "Request and processing_contract_v1: all observations, deterministic selection"))
    status_ok = bool(station_rows) and all(
        r["channel"] == "BHZ" and "sensitiv" in r["response_status"].lower()
        and ("velocity" in r["response_status"].lower() or "m/s" in r["response_status"].lower())
        for r in station_rows)
    criteria.append(criterion("S1_CHANNEL_CALIBRATION_LABEL", "S1",
                              "all_BHZ_and_sensitivity_velocity_status", int(status_ok), 1,
                              status_ok, "Request: channel BHZ; response_status identifies sensitivity-only velocity calibration"))
    s1 = event_contract and coverage and status_ok
    if not s1:
        if not reference_ok: reasons.append("S1_REFERENCE_REBUILD_UNAVAILABLE")
        if not event_contract: reasons.append("S1_EVENT_SUPPORT_OR_METADATA")
        if not coverage: reasons.append("S1_STATION_COVERAGE_SELECTION_OR_ORDER")
        if not status_ok: reasons.append("S1_CHANNEL_OR_CALIBRATION_STATUS")
        return emit(0, criteria, reasons)

    # S2 physical constraints and cross-file/event aggregation identities.
    parsed = []
    plausible = True
    for row in station_rows:
        d = finite_number(row["distance_deg"]); me = finite_number(row["station_energy_magnitude"])
        snr = finite_number(row["snr"])
        plausible &= d is not None and 20 <= d <= 97.5 and me is not None and -2 <= me <= 10
        plausible &= snr is not None and snr > 3
        parsed.append((d, me, snr))
    criteria.append(criterion("S2_STATION_PHYSICS", "S2",
                              "fraction_finite_in_range_and_snr_gt_3",
                              (sum(None not in (d, m, s) and 20 <= d <= 97.5 and -2 <= m <= 10 and s > 3
                                   for d,m,s in parsed)/len(parsed)) if parsed else 0,
                              1.0, plausible, "Article Sect. 2.1 and processing_contract_v1: distance and exclusive SNR threshold"))
    grouped = defaultdict(list); station_precision = defaultdict(float)
    for row, (_, me, _) in zip(station_rows, parsed):
        grouped[row["event_id"]].append(me)
        station_precision[row["event_id"]] = max(station_precision[row["event_id"]],
                                                 half_unit(row["station_energy_magnitude"]))
    aggregation_ok = True; max_aggregation_error = 0.0; max_tolerance = 0.0
    for row in event_rows:
        vals = grouped[row["id"]]
        count = len(vals)
        if any(v is None for v in vals):
            ok = False  # already failed S2_STATION_PHYSICS; nothing to recompute
        elif count >= 8:
            out_me, out_std = finite_number(row["Me"]), finite_number(row["Me_stddev"])
            nums = [finite_number(row[x]) for x in ("Me_waveforms_used","stations","waveforms")]
            ok = out_me is not None and out_std is not None and all(x is not None for x in nums)
            if ok:
                # Within the chosen serialization precision (request): rounding of the
                # released station values (s) plus rounding of Me / Me_stddev themselves.
                # A rounding tie at a trim bound changes the trimmed set, so both trim
                # variants are accepted (aggregate of released or of unrounded values).
                s = station_precision[row["id"]]
                tol_me = s + half_unit(row["Me"]) + 1e-9
                tol_sd = s + half_unit(row["Me_stddev"]) + 1e-9
                variants = [v for v in trim_variants(vals)
                            if abs(out_me-v[0]) <= tol_me and abs(out_std-v[1]) <= tol_sd
                            and nums[0] == v[2]]
                err = min(max(abs(out_me-v[0]), abs(out_std-v[1])) for v in trim_variants(vals))
                max_aggregation_error = max(max_aggregation_error, err)
                max_tolerance = max(max_tolerance, tol_me, tol_sd)
                ok &= bool(variants) and nums[1] == count and nums[2] == count
        else:
            ok = row["Me"] == "" and row["Me_stddev"] == "" and row["Me_waveforms_used"] == "0"
        aggregation_ok &= ok
    criteria.append(criterion("S2_EVENT_AGGREGATION", "S2",
                              "maximum_Me_or_stddev_recomputation_error", max_aggregation_error,
                              max_tolerance, aggregation_ok,
                              "processing_contract_v1: minimum 8, linear 5th-95th trim, mean, ddof=0; "
                              "request: within the chosen serialization precision (half a unit of the "
                              "written decimals of station Me and of Me/Me_stddev)"))
    if not (plausible and aggregation_ok):
        if not plausible: reasons.append("S2_NONPHYSICAL_OR_METHOD_CONSTRAINT")
        if not aggregation_ok: reasons.append("S2_EVENT_STATION_INCONSISTENCY")
        return emit(0.2, criteria, reasons)

    # S3 method rebuild and author-level independent validation (13 event units).
    ref_by_key = {k:r for k,r in zip(expected_keys,reference_station)}
    station_errors, distance_errors, snr_log_errors = [], [], []
    for key, row in zip(product_keys, station_rows):
        rr = ref_by_key[key]
        station_errors.append(abs(float(row["station_energy_magnitude"])-rr["station_energy_magnitude"]))
        distance_errors.append(abs(float(row["distance_deg"])-rr["distance_deg"]))
        snr_log_errors.append(abs(math.log10(float(row["snr"])/rr["snr"])))
    station_mae = float(np.mean(station_errors)); station_p95 = float(np.quantile(station_errors,.95))
    c1 = station_mae <= .012
    distance_max = max(distance_errors)
    snr_log_p95 = float(np.quantile(snr_log_errors,.95))
    c2a = station_p95 <= .04
    c2b = distance_max <= .5
    c2c = snr_log_p95 <= .30
    criteria.append(criterion("S3_STATION_METHOD_MAE", "S3", "station_Me_mean_absolute_error",
                              station_mae, .012, c1, "Kind C rebuild from kind E; twice the largest MAE "
                              "measured between defensible readings (0.0059, geocentric latitudes)",
                              pairs=13, required=13))
    criteria.append(criterion("S3_STATION_METHOD_TAIL", "S3", "station_Me_95th_absolute_error",
                              station_p95, .04, c2a, "Kind C rebuild from kind E; about twice the largest "
                              "95th percentile measured between defensible readings (0.021)",
                              pairs=13, required=13))
    criteria.append(criterion("S3_DISTANCE_METHOD", "S3", "maximum_distance_absolute_error_deg",
                              distance_max, .5, c2b, "processing_contract_v1 spherical distance; geographic vs "
                              "geocentric latitude readings differ by up to 0.36 deg here (0.385 at most), "
                              "plus 0.05 for 0.1-deg serialization",
                              pairs=13, required=13))
    criteria.append(criterion("S3_SNR_METHOD", "S3", "95th_absolute_log10_SNR_ratio",
                              snr_log_p95, .30, c2c, "Kind C rebuild from kind E; above the measured spread of "
                              "defensible readings (0.17 geocentric, 0.21 for +-0.5 s P time), below wrong "
                              "SNR definitions (>= 0.43)",
                              pairs=13, required=13))
    product_me = {r["id"]: float(r["Me"]) for r in event_rows}
    reference_group = defaultdict(list)
    for r in reference_station: reference_group[r["event_id"]].append(r["station_energy_magnitude"])
    # Reference event Me: the contract aggregate of the rebuild, and the same aggregate of
    # the rebuild rounded to the product's station precision (a product that aggregates its
    # own released table inherits the trim set of its rounding ties).
    product_station_decimals = defaultdict(lambda: 12)
    for r in station_rows:
        d = decimals(r["station_energy_magnitude"])
        if d is not None:
            product_station_decimals[r["event_id"]] = min(product_station_decimals[r["event_id"]], d)
    def event_error(k):
        v = reference_group[k]
        refs = [aggregate(v)[0], aggregate(np.round(v, max(0, product_station_decimals[k])))[0]]
        return min(abs(product_me[k]-x) for x in refs)
    event_max = max(event_error(k) for k in ids)
    event_threshold = .015 + max(half_unit(r["Me"]) for r in event_rows if r["Me"].strip())
    c3 = event_max <= event_threshold
    criteria.append(criterion("S3_EVENT_METHOD_MAX", "S3", "event_Me_max_absolute_error_vs_rebuild",
                              event_max, event_threshold, c3,
                              "Kind C rebuild; largest event difference between defensible readings 0.009 "
                              "(geocentric) with margin, plus half a unit of the product's Me serialization",
                              pairs=13, required=13))
    independent_pass = True
    for measure in ("bb","hf"):
        p_rmse = math.sqrt(np.mean([(product_me[k]-independent[k][measure])**2 for k in ids]))
        a_rmse = math.sqrt(np.mean([(expert[k]-independent[k][measure])**2 for k in ids]))
        threshold = a_rmse + .118
        passed = p_rmse <= threshold
        independent_pass &= passed
        criteria.append(criterion("S3_INDEPENDENT_"+measure.upper(), "S3",
                                  "RMSE_vs_IRIS_"+measure, p_rmse, threshold, passed,
                                  "Kind A vs B baseline plus article Sect. 5 measured 0.118 workflow dispersion",
                                  pairs=13, required=13))
    if not (c1 and c2a and c2b and c2c and c3 and independent_pass):
        if not (c1 and c2a and c2b and c2c and c3): reasons.append("S3_METHOD_REBUILD_DISAGREEMENT")
        if not independent_pass: reasons.append("S3_BELOW_AUTHOR_VALIDATION_QUALITY")
        return emit(.4, criteria, reasons)

    # S4: broadband is the main measure because it overlaps the task's broad band.
    bb_product = math.sqrt(np.mean([(product_me[k]-independent[k]["bb"])**2 for k in ids]))
    bb_author = math.sqrt(np.mean([(expert[k]-independent[k]["bb"])**2 for k in ids]))
    bb_uncertainty = .175/math.sqrt(13)  # article BB residual SD, subset event count
    s4_threshold = bb_author-bb_uncertainty
    s4 = bb_product < s4_threshold
    criteria.append(criterion("S4_BROADBAND_IMPROVEMENT", "S4", "RMSE_vs_IRIS_bb",
                              bb_product, s4_threshold, s4,
                              "Article Sect. 4.1 BB residual SD 0.175 / sqrt(13), kinds A and B",
                              pairs=13, required=13))
    if not s4:
        reasons.append("S4_NO_SIGNIFICANT_BROADBAND_IMPROVEMENT")
        return emit(.6, criteria, reasons)

    # S5: significant improvement on BB and HF, and event wins in both supplied blocks.
    all_measures = True; block_wins = True; min_fraction = 1.0
    for measure, sigma in (("bb",.175),("hf",.234)):
        p = math.sqrt(np.mean([(product_me[k]-independent[k][measure])**2 for k in ids]))
        a = math.sqrt(np.mean([(expert[k]-independent[k][measure])**2 for k in ids]))
        threshold = a-sigma/math.sqrt(13)
        passed = p < threshold; all_measures &= passed
        criteria.append(criterion("S5_ALL_MEASURES_"+measure.upper(), "S5",
                                  "RMSE_vs_IRIS_"+measure, p, threshold, passed,
                                  "Article Sect. 4.1 residual SD and kinds A/B; one-SE improvement",
                                  pairs=13, required=13))
        for block in ("B08","B10"):
            members=[k for k in ids if independent[k].get("partition")==block]
            fraction=np.mean([abs(product_me[k]-independent[k][measure])
                              < abs(expert[k]-independent[k][measure]) for k in members])
            min_fraction=min(min_fraction,float(fraction)); block_wins &= fraction > .5
    criteria.append(criterion("S5_MOST_EVENTS_IN_BLOCKS", "S5",
                              "minimum_event_win_fraction_across_measure_blocks", min_fraction,
                              .5, block_wins, "Scale S5 most blocks; kind B partitions B08/B10",
                              pairs=13, required=13))
    if not (all_measures and block_wins):
        reasons.append("S5_NOT_CLEARLY_BETTER_ON_ALL_MEASURES_AND_BLOCKS")
        return emit(.8, criteria, reasons)
    return emit(1.0, criteria, reasons)


def emit(score, criteria, reasons):
    score = float(score)
    level = "S"+str(int(round(score*5)))
    print(json.dumps({"score": score, "level": level, "criteria": criteria,
                      "reason_codes": list(dict.fromkeys(reasons))}, allow_nan=False,
                     separators=(",",":")))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        print(json.dumps({"score":0,"level":"S0","criteria":[],
                          "reason_codes":["S0_EVALUATOR_GUARDED_PRODUCT_FAILURE"]},
                         separators=(",",":")))
