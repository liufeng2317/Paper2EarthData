from __future__ import annotations

import csv
import hashlib
import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from obspy import UTCDateTime, read
from obspy.geodetics import locations2degrees
from obspy.taup import TauPyModel
from scipy.interpolate import CubicSpline
from scipy.signal.windows import tukey

from edp_io import input_path, output_path, params


P = params({"serialization_decimals": 8, "figure_dpi": 180})

EVENT_COLUMNS = ["id", "time", "latitude", "longitude", "depth_km", "magnitude",
                 "magnitude_type", "Me", "Me_stddev", "Me_waveforms_used", "stations", "waveforms"]
STATION_COLUMNS = ["event_id", "network", "station", "channel", "distance_deg",
                   "station_energy_magnitude", "snr", "response_status"]
META_COLUMNS = ["Network", "Station", "Location", "Channel", "Latitude", "Longitude", "Elevation",
                "Depth", "Azimuth", "Dip", "SensorDescription", "Scale", "ScaleFreq", "ScaleUnits",
                "SampleRate", "StartTime", "EndTime"]


def iso_seconds(text: str) -> float:
    return float(UTCDateTime(text))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def parse_pipe(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f, delimiter="|"))
    if not rows:
        return []
    header = [x.lstrip("#") for x in rows[0]]
    return [dict(zip(header, row)) for row in rows[1:] if row]


def query(entry: dict) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(entry["url"]).query).items()}


def duration_for(magnitude: float, rules: list) -> float:
    for upper, duration in rules:
        if upper is None or magnitude <= float(upper):
            return float(duration)
    raise ValueError("duration rules do not cover magnitude")


def medium_for(depth: float, media: list[dict]) -> dict:
    hit = [m for m in media if float(m["depth_min_inclusive"]) <= depth < float(m["depth_max_exclusive"])]
    if len(hit) != 1:
        raise ValueError(f"no unique source medium for depth {depth}")
    return hit[0]


def window_data(trace, start: float, end: float, tol: float) -> tuple[np.ndarray, bool]:
    dt = float(trace.stats.delta)
    t0 = float(trace.stats.starttime)
    n = int(trace.stats.npts)
    times = t0 + np.arange(n, dtype=np.float64) * dt
    mask = (times >= start - tol) & (times < end - tol)
    data = np.asarray(trace.data, dtype=np.float64)[mask]
    if data.size == 0:
        return data, False
    selected = times[mask]
    complete = selected[0] <= start + dt + tol and selected[-1] + dt >= end - tol
    return data, bool(complete)


def spectrum(data: np.ndarray, dt: float, alpha: float, fft_min: int, target_f: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    centered = data - np.mean(data)
    w = tukey(data.size, alpha=alpha, sym=True)
    nfft = max(fft_min, 1 << max(0, (data.size - 1).bit_length()))
    freq = np.fft.rfftfreq(nfft, dt)
    amp = dt * np.abs(np.fft.rfft(centered * w, n=nfft))
    out = CubicSpline(freq, amp, bc_type="not-a-knot", extrapolate=False)(target_f)
    if not np.all(np.isfinite(out)) or np.any(out < 0):
        raise ValueError("negative_or_nonfinite_interpolated_amplitude")
    return out, w


def fmt(value: float) -> str:
    return f"{value:.{int(P['serialization_decimals'])}f}"


def main() -> None:
    subset = json.loads(input_path("event_subset_contract.json").read_text(encoding="utf-8"))
    contract = json.loads(input_path("processing_contract_v1.json").read_text(encoding="utf-8"))
    lookup = json.loads(input_path("ak135q_propagation_lookup.json").read_text(encoding="utf-8"))
    manifest = json.loads(input_path("raw/public_source_manifest.json").read_text(encoding="utf-8"))
    ids = list(subset["working_set"])

    events = {}
    for event_id in ids:
        rows = parse_pipe(input_path(f"{event_id}.txt"))
        if len(rows) != 1 or rows[0]["EventID"] != event_id:
            raise ValueError(f"invalid supplied event metadata for {event_id}")
        r = rows[0]
        events[event_id] = {
            "id": event_id, "time": r["Time"], "latitude": float(r["Latitude"]),
            "longitude": float(r["Longitude"]), "depth_km": float(r["Depth/km"]),
            "magnitude": float(r["Magnitude"]), "magnitude_type": r["MagType"],
            "origin": iso_seconds(r["Time"]),
        }

    integrity = {}
    entries = manifest["responses"]
    for entry in entries:
        path = input_path("raw/" + entry["path"])
        exists = path.is_file()
        actual_bytes = path.stat().st_size if exists else None
        actual_sha = sha256(path) if exists else None
        ok = exists and actual_bytes == int(entry["bytes"]) and actual_sha == entry["sha256"]
        integrity[entry["path"]] = {"ok": ok, "exists": exists, "expected_bytes": entry["bytes"],
                                     "actual_bytes": actual_bytes, "expected_sha256": entry["sha256"],
                                     "actual_sha256": actual_sha}

    def match_event_time(text: str, max_after: float) -> str:
        t = iso_seconds(text)
        candidates = [(t - e["origin"], eid) for eid, e in events.items() if 0 <= t - e["origin"] <= max_after]
        if not candidates:
            raise ValueError(f"cannot associate request time {text} with event")
        return min(candidates)[1]

    event_response = {}
    station_response = {}
    dataselect = []
    for entry in entries:
        q = query(entry)
        if entry["kind"] == "event":
            event_response[q["eventid"]] = entry
        elif entry["kind"] == "station":
            station_response[match_event_time(q["startbefore"], 0.01)] = entry
        elif entry["kind"] == "dataselect":
            dataselect.append((match_event_time(q["starttime"], 1800.0), entry, q))

    station_metadata = {}
    metadata_problem = {}
    for eid in ids:
        entry = station_response.get(eid)
        if entry is None:
            metadata_problem[eid] = "missing_station_response_manifest_entry"
            station_metadata[eid] = []
        elif not integrity[entry["path"]]["ok"]:
            metadata_problem[eid] = "station_response_failed_manifest_integrity"
            station_metadata[eid] = []
        else:
            rows = parse_pipe(input_path("raw/" + entry["path"]))
            station_metadata[eid] = rows

    model = TauPyModel(model=contract["travel_time_model"])
    distances = np.asarray(lookup["coordinates"]["distance_deg"], dtype=float)
    frequencies = np.asarray(lookup["coordinates"]["frequency_hz"], dtype=float)
    candidates = []
    audit = []
    request_counts = defaultdict(int)
    tol = float(contract["sample_endpoint_tolerance_seconds"])
    min_distance, max_distance = distances[0], distances[-1]

    for eid, entry, q in dataselect:
        request_counts[eid] += 1
        base = {"event_id": eid, "manifest_index": entry["index"], "manifest_path": entry["path"],
                "requested_network": q.get("network", ""), "requested_station": q.get("station", "")}
        if not integrity[entry["path"]]["ok"]:
            audit.append({**base, "status": "excluded", "reason": "waveform_failed_manifest_integrity"})
            continue
        if metadata_problem.get(eid):
            audit.append({**base, "status": "excluded", "reason": metadata_problem[eid]})
            continue
        try:
            stream = read(str(input_path("raw/" + entry["path"])), format="MSEED")
        except Exception as exc:
            audit.append({**base, "status": "excluded", "reason": "miniseed_read_error", "detail": str(exc)[:300]})
            continue
        if len(stream) == 0:
            audit.append({**base, "status": "excluded", "reason": "empty_miniseed"})
            continue
        for trace_index, tr in enumerate(stream):
            rec = {**base, "trace_index": trace_index, "trace_id": tr.id,
                   "trace_start": str(tr.stats.starttime), "trace_end": str(tr.stats.endtime),
                   "sample_rate_hz": float(tr.stats.sampling_rate), "npts": int(tr.stats.npts)}
            reason = None
            if tr.stats.channel != "BHZ":
                reason = "channel_not_BHZ"
            elif tr.stats.network != q.get("network") or tr.stats.station != q.get("station"):
                reason = "trace_identity_differs_from_request"
            meta_hits = []
            if reason is None:
                for m in station_metadata[eid]:
                    start_ok = not m["StartTime"] or iso_seconds(m["StartTime"]) <= float(tr.stats.starttime) + tol
                    end_ok = not m["EndTime"] or iso_seconds(m["EndTime"]) >= float(tr.stats.endtime) - tol
                    if (m["Network"] == tr.stats.network and m["Station"] == tr.stats.station and
                            m["Location"] == tr.stats.location and m["Channel"] == tr.stats.channel and
                            start_ok and end_ok):
                        meta_hits.append(m)
                if len(meta_hits) != 1:
                    reason = "metadata_match_count_not_one"
                    rec["metadata_match_count"] = len(meta_hits)
            if reason is not None:
                audit.append({**rec, "status": "excluded", "reason": reason})
                continue
            meta = meta_hits[0]
            try:
                scale = float(meta["Scale"])
                meta_rate = float(meta["SampleRate"])
                units = meta["ScaleUnits"].strip().lower()
                if not math.isfinite(scale) or scale <= 0:
                    raise ValueError("nonpositive_sensitivity")
                if units != "m/s":
                    raise ValueError("sensitivity_units_not_velocity")
                if not math.isclose(meta_rate, float(tr.stats.sampling_rate), rel_tol=1e-5, abs_tol=1e-8):
                    raise ValueError("metadata_waveform_sample_rate_mismatch")
                ev = events[eid]
                distance = float(locations2degrees(ev["latitude"], ev["longitude"],
                                                    float(meta["Latitude"]), float(meta["Longitude"])))
                if not (min_distance <= distance <= max_distance):
                    raise ValueError("distance_outside_lookup_domain")
                arrivals = model.get_travel_times(source_depth_in_km=ev["depth_km"],
                                                  distance_in_degree=distance, phase_list=[contract["phase"]])
                if not arrivals:
                    raise ValueError("no_ak135_P_arrival")
                arrival = ev["origin"] + float(arrivals[0].time)
                duration = duration_for(ev["magnitude"], contract["duration_rules"])
                signal_start = arrival - float(contract["pretrigger_seconds"])
                signal_end = signal_start + duration
                noise_start = max(float(tr.stats.starttime), signal_start - duration)
                noise_end = signal_start
                if noise_end - noise_start < float(contract["noise"]["minimum_seconds"]):
                    raise ValueError("noise_window_shorter_than_minimum")
                signal, signal_complete = window_data(tr, signal_start, signal_end, tol)
                noise, noise_complete = window_data(tr, noise_start, noise_end, tol)
                if not signal_complete:
                    raise ValueError("incomplete_signal_window")
                if not noise_complete:
                    raise ValueError("incomplete_noise_window")
                if signal.size < 2 or noise.size < 2:
                    raise ValueError("window_has_too_few_samples")
                dt = float(tr.stats.delta)
                signal_amp, signal_w = spectrum(signal / scale, dt, 0.1, 16384, frequencies)
                noise_amp, noise_w = spectrum(noise / scale, dt, 0.1, 16384, frequencies)
                if np.any(noise_amp <= 0):
                    raise ValueError("nonpositive_noise_amplitude")
                signal_density = signal_amp / math.sqrt(dt * float(np.sum(signal_w ** 2)))
                noise_density = noise_amp / math.sqrt(dt * float(np.sum(noise_w ** 2)))
                snr = float(np.mean(signal_density / noise_density))
                if not math.isfinite(snr) or not snr > float(contract["snr"]["minimum_exclusive"]):
                    raise ValueError("snr_not_above_exclusive_minimum")
                values = np.asarray(lookup["duration_seconds_to_values"][str(int(duration))], dtype=float)
                log_g = np.array([CubicSpline(distances, values[:, j], bc_type="not-a-knot")(distance)
                                  for j in range(frequencies.size)])
                corrected = signal_amp / np.power(10.0, log_g)
                integral = float(np.trapz(corrected ** 2, frequencies))
                medium = medium_for(ev["depth_km"], lookup["source_medium_by_depth_km"])
                rho, alpha, beta = (float(medium["density_kg_m3"]), float(medium["alpha_m_s"]),
                                    float(medium["beta_m_s"]))
                coefficient = 2.0 / (15.0 * math.pi * rho * alpha ** 5) + 1.0 / (5.0 * math.pi * rho * beta ** 5)
                energy = coefficient * integral
                if not math.isfinite(energy) or energy <= 0:
                    raise ValueError("nonpositive_or_nonfinite_energy")
                me = (2.0 / 3.0) * (math.log10(energy) - 4.4)
                if not math.isfinite(me):
                    raise ValueError("nonfinite_station_magnitude")
            except Exception as exc:
                audit.append({**rec, "status": "excluded", "reason": str(exc)})
                continue
            candidate = {"event_id": eid, "network": tr.stats.network, "station": tr.stats.station,
                         "channel": tr.stats.channel, "location": tr.stats.location,
                         "distance_deg": distance, "station_energy_magnitude": me, "snr": snr,
                         "response_status": "sensitivity_only_velocity_calibration",
                         "manifest_path": entry["path"], "trace_start": str(tr.stats.starttime),
                         "trace_index": trace_index, "audit_index": len(audit)}
            candidates.append(candidate)
            audit.append({**rec, "status": "valid_candidate", "reason": "", "network": tr.stats.network,
                          "station": tr.stats.station, "location": tr.stats.location, "channel": tr.stats.channel,
                          "distance_deg": distance, "snr": snr, "station_energy_magnitude": me,
                          "metadata": {k: meta[k] for k in META_COLUMNS}})

    groups = defaultdict(list)
    for c in candidates:
        groups[(c["event_id"], c["network"], c["station"])].append(c)
    selected = []
    for key, group in groups.items():
        group.sort(key=lambda c: (-c["snr"], c["location"], c["manifest_path"], c["trace_start"], c["trace_index"]))
        winner = group[0]
        selected.append(winner)
        audit[winner["audit_index"]]["status"] = "selected"
        audit[winner["audit_index"]]["selection_rank"] = 1
        for rank, loser in enumerate(group[1:], 2):
            audit[loser["audit_index"]]["status"] = "excluded"
            audit[loser["audit_index"]]["reason"] = "duplicate_lower_selection_rank"
            audit[loser["audit_index"]]["selection_rank"] = rank

    order = {eid: i for i, eid in enumerate(ids)}
    selected.sort(key=lambda c: (order[c["event_id"]], c["network"], c["station"], c["channel"]))
    station_path = output_path("station-energy-magnitude.csv")
    with station_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=STATION_COLUMNS, lineterminator="\n")
        w.writeheader()
        for c in selected:
            w.writerow({"event_id": c["event_id"], "network": c["network"], "station": c["station"],
                        "channel": c["channel"], "distance_deg": fmt(c["distance_deg"]),
                        "station_energy_magnitude": fmt(c["station_energy_magnitude"]), "snr": fmt(c["snr"]),
                        "response_status": c["response_status"]})

    by_event = defaultdict(list)
    for c in selected:
        by_event[c["event_id"]].append(c)
    event_rows = []
    event_diagnostics = {}
    for eid in ids:
        ev = events[eid]
        values = np.asarray([c["station_energy_magnitude"] for c in by_event[eid]], dtype=float)
        row = {k: ev[k] for k in ("id", "time", "latitude", "longitude", "depth_km", "magnitude", "magnitude_type")}
        row.update(Me="", Me_stddev="", Me_waveforms_used=0, stations=int(values.size), waveforms=int(values.size))
        diag = {"valid_selected_before_trim": int(values.size), "manifest_waveform_requests": request_counts[eid]}
        if values.size >= int(contract["minimum_stations_before_trim"]):
            quantile_method = contract["quantile_method"].split(",", 1)[0].strip()
            qlo, qhi = np.quantile(values, contract["trim_quantiles"], method=quantile_method)
            keep = (values >= qlo) & (values <= qhi)
            used = values[keep]
            if used.size:
                row["Me"] = fmt(float(np.mean(used)))
                row["Me_stddev"] = fmt(float(np.std(used, ddof=int(contract["event_stddev_ddof"]))))
                row["Me_waveforms_used"] = int(used.size)
                diag.update(eligible=True, lower_quantile=float(qlo), upper_quantile=float(qhi),
                            used_after_trim=int(used.size))
            else:
                diag.update(eligible=False, reason="no_values_after_inclusive_quantile_trim")
        else:
            diag.update(eligible=False, reason="fewer_than_minimum_stations_before_trim",
                        required=int(contract["minimum_stations_before_trim"]))
        event_rows.append(row)
        event_diagnostics[eid] = diag

    with output_path("energy-magnitude.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=EVENT_COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(event_rows)

    fig, ax = plt.subplots(figsize=(12, 6.8), constrained_layout=True)
    ax.set_facecolor("#eef4f7")
    ax.grid(color="white", linewidth=0.8)
    ax.set_xlim(-180, 180); ax.set_ylim(-90, 90)
    ax.set_xticks(np.arange(-180, 181, 60)); ax.set_yticks(np.arange(-90, 91, 30))
    estimated = [r for r in event_rows if r["Me"] != ""]
    missing = [r for r in event_rows if r["Me"] == ""]
    if estimated:
        sc = ax.scatter([r["longitude"] for r in estimated], [r["latitude"] for r in estimated],
                        c=[float(r["Me"]) for r in estimated], cmap="viridis", s=85,
                        edgecolor="black", linewidth=0.6, zorder=3)
        cb = fig.colorbar(sc, ax=ax, pad=0.02); cb.set_label("Event energy magnitude, Me (magnitude units)")
    if missing:
        ax.scatter([r["longitude"] for r in missing], [r["latitude"] for r in missing], marker="x",
                   c="crimson", s=90, linewidth=2, label="No eligible Me", zorder=4)
    for r in event_rows:
        label = f"{r['id']}\nMe={r['Me']}" if r["Me"] != "" else f"{r['id']}\nMe unavailable"
        ax.annotate(label, (r["longitude"], r["latitude"]), xytext=(5, 5), textcoords="offset points",
                    fontsize=7, zorder=5)
    if missing: ax.legend(loc="lower left")
    ax.set_xlabel("Longitude (degrees)"); ax.set_ylabel("Latitude (degrees)")
    ax.set_title("GEOFON earthquakes: sensitivity-calibrated P-wave energy magnitudes")
    fig.savefig(output_path("representative.png"), dpi=int(P["figure_dpi"]))
    plt.close(fig)

    raw_integrity = {"entries_total": len(entries), "entries_ok": sum(x["ok"] for x in integrity.values()),
                     "entries_failed": sum(not x["ok"] for x in integrity.values()), "entries": integrity}
    output_path("raw-integrity.json").write_text(json.dumps(raw_integrity, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    output_path("traceability.json").write_text(json.dumps(audit, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary = {"events": ids, "manifest_dataselect_count": len(dataselect), "valid_trace_candidates": len(candidates),
               "selected_station_measurements": len(selected), "event_diagnostics": event_diagnostics,
               "processing_contract_version": contract["version"],
               "open_choices": {"P_arrival": "first ObsPy TauP ak135 arrival returned for phase P",
                                "trace_continuity": "each unmerged continuous MiniSEED trace processed independently",
                                "event_counts": "stations and waveforms both count valid selected pre-trim station measurements"}}
    output_path("processing-summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
