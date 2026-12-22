"""Construct the bounded GC-Net hourly product, QC audit, and overview figure."""
from __future__ import annotations

import csv
import io
import json
import math
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np

from edp_io import input_path, output_path, params


P = params({
    "scope_archive_members": [
        "EGRIP/2015_TOA5_24.Table046.dat",
        "EGRIP/2016_TOA5_24.Table046.dat",
        "EGRIP/2017_TOA5_24.Table046.dat",
        "EGRIP/2018_TOA5_24.Table046.dat",
        "EGRIP/2019_TOA5_24.Table046.dat",
        "SWISS_CAMP/transmission_v1.0.csv",
        "DYE2/transmission_v1.2.csv",
        "DYE2_2016/2017_TOA5_8.Table046.dat",
        "GITS/2019_TOA5_4.Table046.dat",
        "GITS/2019_TOA5_4.Table048.dat",
    ],
    "scope_windows": [
        {"station_id":"EGRIP", "label":"EGRIP", "profile":"egrip_toa5", "start":"2014-05-17T20:00:00Z", "end":"2019-05-21T18:00:00Z", "sources":{"primary":"EGRIP/2019_TOA5_24.Table046.dat"}},
        {"station_id":"SWISS_CAMP", "label":"Swiss Camp", "profile":"swiss_nead", "start":"2021-05-27T00:00:00Z", "end":"2021-08-05T14:00:00Z", "sources":{"primary":"SWISS_CAMP/transmission_v1.0.csv"}},
        {"station_id":"DYE2", "label":"DYE2 2016", "profile":"dye2_2016_toa5", "start":"2016-04-28T03:00:00Z", "end":"2016-10-15T13:00:00Z", "sources":{"primary":"DYE2_2016/2017_TOA5_8.Table046.dat"}},
        {"station_id":"DYE2", "label":"DYE2 2022", "profile":"dye2_2022_nead", "start":"2022-06-16T00:00:00Z", "end":"2022-10-07T05:00:00Z", "sources":{"primary":"DYE2/transmission_v1.2.csv"}},
        {"station_id":"GITS", "label":"GITS 2018", "profile":"gits_toa5", "start":"2018-05-25T18:00:00Z", "end":"2018-10-07T11:00:00Z", "sources":{"table046":"GITS/2019_TOA5_4.Table046.dat", "table048":"GITS/2019_TOA5_4.Table048.dat"}},
    ],
    "marker_low": 23.15,
    "marker_high": 23.65,
    "packet_temperature_low": -50.0,
    "packet_temperature_high": 10.0,
    "sustained_hours": 24,
    "pressure_min_hpa": 600.0,
    "daily_support_fraction": 0.75,
    "gits_temperature_factor": 1.00018,
    "gits_wind_factor": 1.0302,
    "pressure_tolerance_hpa": 100.0,
    "rh_max_percent": 105.0,
    "station_elevation_m": {"EGRIP": 2653.0, "SWISS_CAMP": 1138.0, "DYE2": 2165.0, "GITS": 1887.0},
    "rh_min_percent": 0.0,
    "ta_median_window_hours": 9,
    "ta_median_tolerance_c": 9.5,
})

VARS = ["TA2", "P", "RH1", "VW2", "DW2"]
SENTINELS = {-999.0, -7999.0}


def dt(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def iso(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def number(value) -> float:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return math.nan
    return math.nan if not math.isfinite(x) or x in SENTINELS else x


def toa5(zf: zipfile.ZipFile, name: str):
    stream = io.TextIOWrapper(zf.open(name), encoding="utf-8-sig", newline="")
    reader = csv.reader(stream)
    first = next(reader)
    header = next(reader)
    units = next(reader)
    processing = next(reader)
    rows = [dict(zip(header, row)) for row in reader]
    stream.close()
    if any(len(row) != len(header) for row in (list(r.values()) for r in rows)):
        raise ValueError(f"Malformed row width in {name}")
    return rows, {"format_header": first, "fields": header, "units": units, "processing": processing}


def nead(zf: zipfile.ZipFile, name: str):
    text = zf.read(name).decode("utf-8-sig")
    fields = units = None
    metadata = {}
    rows = []
    for line in text.splitlines():
        if line.startswith("# fields = "):
            fields = next(csv.reader([line[len("# fields = "):]]))
        elif line.startswith("# units = "):
            units = next(csv.reader([line[len("# units = "):]]))
        elif line.startswith("# ") and " = " in line:
            key, value = line[2:].split(" = ", 1)
            metadata[key] = value
        elif line and not line.startswith("#"):
            if fields is None:
                raise ValueError(f"NEAD data precede field declaration in {name}")
            values = next(csv.reader([line]))
            if len(values) != len(fields):
                raise ValueError(f"Malformed row width in {name}")
            rows.append(dict(zip(fields, values)))
    if metadata.get("timezone") != "0" or metadata.get("field_delimiter") != ",":
        raise ValueError(f"Unexpected NEAD time/delimiter metadata in {name}")
    return rows, {"fields": fields, "units": units, "metadata": metadata}


def toa_time(row) -> datetime:
    return datetime.strptime(row["TIMESTAMP"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)


def nead_time(row) -> datetime:
    return datetime.fromisoformat(row["timestamp"]).astimezone(timezone.utc)


def assert_unique(rows, time_fn, label):
    keys = [time_fn(r) for r in rows]
    if len(keys) != len(set(keys)):
        raise ValueError(f"Duplicate timestamps in {label}")


def sustained_mask(rows, time_fn, predicate, minimum):
    """Indices in exact-hour contiguous runs satisfying predicate for minimum hours."""
    out = set()
    start = 0
    while start < len(rows):
        if not predicate(rows[start]):
            start += 1
            continue
        end = start + 1
        while (end < len(rows) and predicate(rows[end]) and
               time_fn(rows[end]) - time_fn(rows[end - 1]) == timedelta(hours=1)):
            end += 1
        if end - start >= minimum:
            out.update(range(start, end))
        start = end
    return out


def plateau_mask(rows, time_fn, field, minimum):
    def valid_value(row):
        return number(row[field])
    out = set()
    start = 0
    while start < len(rows):
        v = valid_value(rows[start])
        if not math.isfinite(v):
            start += 1
            continue
        end = start + 1
        while end < len(rows):
            nv = valid_value(rows[end])
            if not math.isfinite(nv) or nv != v or time_fn(rows[end]) - time_fn(rows[end - 1]) != timedelta(hours=1):
                break
            end += 1
        if end - start >= minimum:
            out.update(range(start, end))
        start = end
    return out


def packet_corrupt(row):
    count = 0
    for key, value in row.items():
        if key == "timestamp":
            continue
        x = number(value)
        if math.isfinite(x) and P["marker_low"] <= x <= P["marker_high"]:
            count += 1
    return count >= 2


def isa_pressure_hpa(elevation_m):
    """International Standard Atmosphere pressure (hPa) at a geometric elevation (m)."""
    return 1013.25 * (1.0 - 2.25577e-5 * elevation_m) ** 5.25588


def plausibility_checks(mapping, station):
    """v1.1: station-independent plausibility checks on mapped values, applied after every profile's own QC.

    P outside the ISA pressure at the station elevation +/- pressure_tolerance_hpa; RH1 above rh_max_percent;
    VW2 exactly 0 over >= sustained_hours exact-hour-contiguous records (VW2 and DW2 set missing)."""
    elevations = P["station_elevation_m"]
    if station not in elevations:
        raise ValueError(f"No station elevation for {station!r} in station_elevation_m")
    p_ref = isa_pressure_hpa(float(elevations[station]))
    times = sorted(mapping)
    stuck = sustained_mask(times, lambda t: t, lambda t: mapping[t][0]["VW2"] == 0.0, P["sustained_hours"])
    stuck_times = {times[i] for i in stuck}
    for when in times:
        vals, reasons = mapping[when]
        reasons = defaultdict(list, {k: list(v) for k, v in reasons.items()})
        if math.isfinite(vals["P"]) and abs(vals["P"] - p_ref) > P["pressure_tolerance_hpa"]:
            vals["P"] = math.nan; reasons["P"].append("pressure_outside_isa_tolerance_100_hpa")
        if math.isfinite(vals["RH1"]) and vals["RH1"] > P["rh_max_percent"]:
            vals["RH1"] = math.nan; reasons["RH1"].append("rh_above_105_percent")
        if when in stuck_times:
            for var in ("VW2", "DW2"):
                if math.isfinite(vals[var]): vals[var] = math.nan; reasons[var].append("wind_speed_zero_ge_24h")
        mapping[when] = (vals, reasons)


def plausibility_checks_v12(mapping):
    """v1.2: RH1 below rh_min_percent; TA2 differing by more than ta_median_tolerance_c from the median of the valid
    TA2 values in the centred ta_median_window_hours window (at least three values, itself included). The medians are
    taken before any value is removed."""
    half = int(P["ta_median_window_hours"]) // 2
    ta = {t: v["TA2"] for t, (v, _) in mapping.items() if math.isfinite(v["TA2"])}
    spikes = set()
    for when, x in ta.items():
        near = [ta[when + timedelta(hours=k)] for k in range(-half, half + 1) if when + timedelta(hours=k) in ta]
        if len(near) >= 3 and abs(x - float(np.median(near))) > P["ta_median_tolerance_c"]:
            spikes.add(when)
    for when in sorted(mapping):
        vals, reasons = mapping[when]
        reasons = defaultdict(list, {k: list(v) for k, v in reasons.items()})
        if math.isfinite(vals["RH1"]) and vals["RH1"] < P["rh_min_percent"]:
            vals["RH1"] = math.nan; reasons["RH1"].append("rh_below_0_percent")
        if when in spikes:
            vals["TA2"] = math.nan; reasons["TA2"].append("ta_spike_vs_window_median")
        mapping[when] = (vals, reasons)


def add_reason(qc, window, variable, reason, n=1):
    qc[(window, variable, reason)] += n


def source_map(rows, time_fn, mapper, label):
    assert_unique(rows, time_fn, label)
    return {time_fn(row): mapper(row, i) for i, row in enumerate(rows)}


def base_values(mapping, when, qc, window):
    if when not in mapping:
        for var in VARS:
            add_reason(qc, window, var, "source_hour_absent")
        return {var: math.nan for var in VARS}
    values, reasons = mapping[when]
    for var in VARS:
        if not math.isfinite(values[var]) and not reasons.get(var):
            add_reason(qc, window, var, "source_missing_or_sentinel")
        for reason in reasons.get(var, []):
            add_reason(qc, window, var, reason)
    return values


def daily_stats(records, start, end, variable, circular=False):
    by_day = defaultdict(list)
    for row in records:
        x = row[variable]
        if math.isfinite(x):
            by_day[row["_time"].date()].append(x)
    day = start.date()
    last = end.date()
    xs, ys, support = [], [], []
    while day <= last:
        d0 = datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc)
        lo, hi = max(start, d0), min(end, d0 + timedelta(hours=23))
        expected = int((hi - lo).total_seconds() // 3600) + 1
        vals = by_day.get(day, [])
        required = math.ceil(P["daily_support_fraction"] * expected)
        value = math.nan
        if len(vals) >= required:
            if circular:
                radians = np.deg2rad(vals)
                value = float(np.rad2deg(np.arctan2(np.mean(np.sin(radians)), np.mean(np.cos(radians)))) % 360.0)
            else:
                value = float(np.mean(vals))
        xs.append(d0); ys.append(value); support.append({"date": day.isoformat(), "expected": expected, "finite": len(vals), "required": required, "value": None if not math.isfinite(value) else value})
        day += timedelta(days=1)
    return xs, ys, support


def main():
    windows = P["scope_windows"]
    archive_members = P["scope_archive_members"]
    supported = {"egrip_toa5", "swiss_nead", "dye2_2016_toa5", "dye2_2022_nead", "gits_toa5"}
    if not windows:
        raise ValueError("scope_windows must contain at least one window")
    labels = [w.get("label") for w in windows]
    if len(labels) != len(set(labels)) or any(not x for x in labels):
        raise ValueError("Each scope window must have a non-empty unique label")
    member_formats = {}
    for w in windows:
        if w.get("profile") not in supported:
            raise ValueError(f"Unsupported scope profile {w.get('profile')!r}; choose from {sorted(supported)}")
        if not w.get("station_id") or dt(w["start"]) > dt(w["end"]):
            raise ValueError(f"Invalid station or time bounds in scope window {w!r}")
        required = ("table046", "table048") if w["profile"] == "gits_toa5" else ("primary",)
        for role in required:
            name = w.get("sources", {}).get(role)
            if not name or name not in archive_members:
                raise ValueError(f"Scope window {w['label']!r} source {role!r} is absent from scope_archive_members")
            fmt = "nead" if w["profile"].endswith("_nead") else "toa5"
            if name in member_formats and member_formats[name] != fmt:
                raise ValueError(f"Archive member {name!r} is assigned conflicting formats")
            member_formats[name] = fmt

    archive = input_path("gcnet_l0_inputs.zip")
    qc = Counter()
    diagnostics = {"archive": {}, "sources": {}, "gits_alignment": {}}
    parsed = {}
    with zipfile.ZipFile(archive) as zf:
        names = zf.namelist()
        if names != archive_members:
            raise ValueError(f"Archive inventory/order differs: {names}")
        diagnostics["archive"] = {"member_count": len(names), "members": names}
        for name in names:
            if name in member_formats:
                parsed[name] = (nead if member_formats[name] == "nead" else toa5)(zf, name)

    for name in names:
        if name not in parsed:
            continue
        rows, header = parsed[name]
        tf = nead_time if member_formats[name] == "nead" else toa_time
        assert_unique(rows, tf, name)
        times = [tf(r) for r in rows]
        diagnostics["sources"][name] = {"rows": len(rows), "fields": header["fields"], "start_utc": iso(min(times)), "end_utc": iso(max(times)), "duplicate_timestamps": 0}

    def map_transmission(row, i, rhfield, saturation=None):
        vals = {v: number(row[src]) for v, src in {"TA2":"TA2", "P":"P", "RH1":rhfield, "VW2":"VW2", "DW2":"DW2"}.items()}
        reasons = defaultdict(list); corrupt = packet_corrupt(row)
        if corrupt:
            for var, src in {"TA2":"TA2", "P":"P", "RH1":rhfield, "VW2":"VW2", "DW2":"DW2"}.items():
                raw = number(row[src])
                if math.isfinite(raw) and P["marker_low"] <= raw <= P["marker_high"]:
                    vals[var] = math.nan; reasons[var].append("corrupt_packet_primary_marker")
            rawta = number(row["TA2"])
            if math.isfinite(vals["TA2"]) and (rawta < P["packet_temperature_low"] or rawta > P["packet_temperature_high"]):
                vals["TA2"] = math.nan; reasons["TA2"].append("corrupt_packet_temperature_range")
        if saturation is not None and i in saturation and math.isfinite(vals["RH1"]):
            vals["RH1"] = math.nan; reasons["RH1"].append("dual_rh_saturation_ge_24h")
        if math.isfinite(vals["DW2"]): vals["DW2"] %= 360.0
        return vals, reasons

    maps = {}
    gits_diagnostics = {}
    for w in windows:
        label, profile = w["label"], w["profile"]
        if profile == "gits_toa5":
            g46 = parsed[w["sources"]["table046"]][0]
            g48 = parsed[w["sources"]["table048"]][0]
            keys46 = [(r["TIMESTAMP"], r["RECORD"]) for r in g46]
            keys48 = [(r["TIMESTAMP"], r["RECORD"]) for r in g48]
            if keys46 != keys48:
                raise ValueError(f"GITS key sets, order, or RECORD alignment differ for {label}")
            gits_diagnostics[label] = {"passed": True, "rows_each": len(keys46), "exact_ordered_timestamp_record_keys": True}
            def mapper(pair, i):
                a, b = pair; rawp = number(b["pressure_Avg"])
                vals = {"TA2":number(a["tc_air_Avg(2)"]), "P":rawp + 400.0 if math.isfinite(rawp) else math.nan,
                        "RH1":number(a["rh_Avg(1)"]), "VW2":number(a["U_Avg(2)"]), "DW2":number(b["Dir_Avg(2)"])}
                if math.isfinite(vals["TA2"]): vals["TA2"] *= P["gits_temperature_factor"]
                if math.isfinite(vals["VW2"]): vals["VW2"] *= P["gits_wind_factor"]
                if math.isfinite(vals["DW2"]): vals["DW2"] %= 360.0
                return vals, {}
            pairs = list(zip(g46, g48))
            maps[label] = source_map(pairs, lambda p: toa_time(p[0]), mapper, label)
            continue

        rows = parsed[w["sources"]["primary"]][0]
        if profile == "egrip_toa5":
            plateau = plateau_mask(rows, toa_time, "pressure_Avg", P["sustained_hours"])
            stagnant = sustained_mask(rows, toa_time, lambda r: all(number(r[f]) == 0.0 for f in ("U_Avg(2)", "U_Max(2)", "U_Std(2)")), P["sustained_hours"])
            def mapper(row, i):
                rawp = number(row["pressure_Avg"]); p = rawp + 300.0 if math.isfinite(rawp) else math.nan
                vals = {"TA2":number(row["tc_air_Avg(2)"]), "P":p, "RH1":number(row["rh_Avg(1)"]), "VW2":number(row["U_Avg(2)"]), "DW2":number(row["Dir_Avg(2)"])}
                reasons = defaultdict(list)
                if math.isfinite(p) and p < P["pressure_min_hpa"]: vals["P"] = math.nan; reasons["P"].append("pressure_below_600_hpa")
                if i in plateau and math.isfinite(p): vals["P"] = math.nan; reasons["P"].append("pressure_exact_plateau_ge_24h")
                if i in stagnant:
                    if math.isfinite(vals["VW2"]): vals["VW2"] = math.nan; reasons["VW2"].append("wind_sensor_stagnation_ge_24h")
                    if math.isfinite(vals["DW2"]): vals["DW2"] = math.nan; reasons["DW2"].append("wind_sensor_stagnation_ge_24h")
                if math.isfinite(vals["DW2"]): vals["DW2"] %= 360.0
                return vals, reasons
            maps[label] = source_map(rows, toa_time, mapper, label)
        elif profile == "swiss_nead":
            saturation = sustained_mask(rows, nead_time, lambda r: number(r["RH1"]) == 100.0 and number(r["RH2"]) == 100.0, P["sustained_hours"])
            maps[label] = source_map(rows, nead_time, lambda r,i: map_transmission(r,i,"RH2",saturation), label)
        elif profile == "dye2_2022_nead":
            maps[label] = source_map(rows, nead_time, lambda r,i: map_transmission(r,i,"RH1"), label)
        elif profile == "dye2_2016_toa5":
            def mapper(row, i):
                rawp = number(row["pressure_Avg"])
                vals = {"TA2":number(row["tc_air_Avg(2)"]), "P":rawp + 400.0 if math.isfinite(rawp) else math.nan,
                        "RH1":number(row["rh_Avg(1)"]), "VW2":math.nan, "DW2":number(row["Dir_Avg(2)"])}
                if math.isfinite(vals["DW2"]): vals["DW2"] %= 360.0
                return vals, {"VW2":["unsupported_channel"]}
            maps[label] = source_map(rows, toa_time, mapper, label)
    for w in windows:  # v1.1: the same plausibility checks for every window and profile
        plausibility_checks(maps[w["label"]], w["station_id"])
        plausibility_checks_v12(maps[w["label"]])  # v1.2
    if len(gits_diagnostics) == 1:
        diagnostics["gits_alignment"] = next(iter(gits_diagnostics.values()))
    elif gits_diagnostics:
        diagnostics["gits_alignment"] = gits_diagnostics

    records = []
    window_records = {}
    window_summary = []
    for w in windows:
        station, label, start_s, end_s = w["station_id"], w["label"], w["start"], w["end"]
        start, end = dt(start_s), dt(end_s); current = start; local = []
        while current <= end:
            vals = base_values(maps[label], current, qc, label)
            if w["profile"] == "dye2_2016_toa5" and current not in maps[label]:
                add_reason(qc, label, "VW2", "unsupported_channel")
            row = {"station_id":station, "timestamp":iso(current), **vals, "_time":current, "_window":label}
            records.append(row); local.append(row); current += timedelta(hours=1)
        window_records[label] = local
        window_summary.append({"station_id":station, "window":label, "start_utc":start_s, "end_utc":end_s, "rows":len(local)})

    csv_path = output_path("gcnet_multistation_hourly.csv")
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["station_id", "timestamp", *VARS])
        for row in records:
            writer.writerow([row["station_id"], row["timestamp"], *[("" if not math.isfinite(row[v]) else repr(row[v])) for v in VARS]])

    # Reopen the released CSV and use that serialization as the sole figure/statistic source.
    released_by_window = {}
    with csv_path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        released = list(reader)
    offset = 0
    for summary in window_summary:
        local = []
        for raw in released[offset:offset + summary["rows"]]:
            local.append({"_time":dt(raw["timestamp"]), **{v:number(raw[v]) for v in VARS}})
        released_by_window[summary["window"]] = local
        offset += summary["rows"]

    daily_support = {}
    fig, axes = plt.subplots(len(windows), 2, figsize=(15, 3.2 * len(windows)), constrained_layout=True, squeeze=False)
    for i, w in enumerate(windows):
        label, start_s, end_s = w["label"], w["start"], w["end"]
        local = released_by_window[label]; start, end = dt(start_s), dt(end_s)
        tx, ty, ts = daily_stats(local, start, end, "TA2")
        dx, dy, ds = daily_stats(local, start, end, "DW2", circular=True)
        daily_support[label] = {"TA2":ts, "DW2":ds}
        axes[i,0].plot(tx, ty, linewidth=0.9, color="#b43b2b")
        good = [(x,y) for x,y in zip(dx,dy) if math.isfinite(y)]
        axes[i,1].scatter([x for x,y in good], [y for x,y in good], s=7, color="#245a9b", edgecolors="none")
        axes[i,0].set_ylabel(f"{label}\nTA2 (°C)")
        axes[i,1].set_ylabel(f"{label}\nDW2 (degrees)")
        axes[i,1].set_ylim(0, 360); axes[i,1].set_yticks([0,90,180,270,360])
        for ax in axes[i]:
            ax.grid(True, alpha=0.2); ax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=3, maxticks=7)); ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m", tz=timezone.utc)); ax.set_xlabel("UTC time")
    axes[0,0].set_title("Daily arithmetic mean upper-level air temperature")
    axes[0,1].set_title("Daily circular mean upper-level wind-from direction")
    fig.suptitle(f"GC-Net selected station windows (daily values require ≥{P['daily_support_fraction'] * 100:g}% hourly support)", fontsize=14)
    fig.savefig(output_path("gcnet_multistation_overview.png"), dpi=160)
    plt.close(fig)

    qc_doc = {
        "windows": window_summary,
        "counts": [{"window":w, "variable":v, "reason":r, "count":n} for (w,v,r),n in sorted(qc.items())],
        "final_missingness": [{"window":w["label"], "variable":v, "missing":sum(not math.isfinite(row[v]) for row in window_records[w["label"]]), "finite":sum(math.isfinite(row[v]) for row in window_records[w["label"]])} for w in windows for v in VARS],
        "daily_support": daily_support,
    }
    output_path("qc_counts.json").write_text(json.dumps(qc_doc, indent=2) + "\n", encoding="utf-8")
    output_path("source_diagnostics.json").write_text(json.dumps(diagnostics, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
