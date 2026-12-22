"""Construct paper-aligned observation-level oxygen QC flags."""
from __future__ import annotations

import csv
import json
import math
from collections import OrderedDict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from edp_io import input_path, output_path, params


P = params({
    "instrument_type": "argo",
    "argo_stuck_std_umol_kg": 1.0,
    "argo_excessive_flag_fraction": 0.15,
    "minimum_profile_levels": 7,
    "deep_supersaturation_limit_percent": 100.0,
    "supersaturation_transition_depth_m": 200.0,
})

INPUT_COLUMNS = ["profile_id", "level_index", "latitude", "longitude", "depth_m",
                 "temperature_c", "salinity_psu", "oxygen_umol_kg"]
FLAG_COLUMNS = ["profile_id", "level_index"] + [f"qc_{i}" for i in range(1, 11)] + ["iap_bad"]
DISABLED = {1: "GEBCO 0.5 arcmin bathymetry is not supplied.",
            8: "The paper's 1 degree x 1 degree, 65-level local oxygen fences are not supplied.",
            9: "The paper's location/depth/gap-specific local oxygen-gradient fences are not supplied."}


def number(text):
    if text is None or not str(text).strip():
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def read_support(name, ncols):
    rows = []
    with input_path(name).open(encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, 1):
            if not line.strip():
                continue
            values = [float(v) for v in line.split()]
            if len(values) != ncols:
                raise ValueError(f"{name}:{lineno}: expected {ncols} columns")
            rows.append(values)
    if not rows or any(b[0] <= a[0] for a, b in zip(rows, rows[1:])):
        raise ValueError(f"{name}: first column must be strictly increasing")
    return rows


def interp(table, x, column):
    """Linear interpolation without extrapolation; table first column is the coordinate."""
    if x is None or x < table[0][0] or x > table[-1][0]:
        return None
    lo, hi = 0, len(table) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if table[mid][0] < x:
            lo = mid + 1
        elif table[mid][0] > x:
            hi = mid - 1
        else:
            return table[mid][column]
    a, b = table[hi], table[lo]
    weight = (x - a[0]) / (b[0] - a[0])
    return a[column] + weight * (b[column] - a[column])


def oxygen_solubility_umol_kg(temp_c, salinity):
    """Garcia-Gordon oceanographic O2 solubility coefficient equation (umol kg-1)."""
    if temp_c is None or salinity is None or temp_c <= -273.15:
        return None
    ts = math.log((298.15 - temp_c) / (273.15 + temp_c))
    # These are the micromole-per-kilogram coefficients, not the alternative
    # millilitre-per-litre coefficient set sometimes used with the same transform.
    a = (5.80818, 3.20684, 4.11890, 4.93845, 1.01567, 1.41575)
    b = (-0.00701211, -0.00725958, -0.00793334, -0.00554491)
    c0 = -1.32412e-7
    exponent = sum(coef * ts ** power for power, coef in enumerate(a))
    exponent += salinity * (sum(coef * ts ** power for power, coef in enumerate(b)) + c0 * salinity)
    return math.exp(exponent)


def argo_extrema_profile_fails(oxygen):
    """Test whether the profile lies right of the transcribed Argo curve in Fig. 7d."""
    extrema = [i for i in range(1, len(oxygen) - 1)
               if oxygen[i - 1] is not None and oxygen[i] is not None and oxygen[i + 1] is not None
               and (oxygen[i] - oxygen[i - 1]) * (oxygen[i + 1] - oxygen[i]) < 0]
    magnitudes = sorted((abs(oxygen[b] - oxygen[a]) for a, b in zip(extrema, extrema[1:])), reverse=True)
    # magnitude on the threshold line at each whole number of extrema (article Fig. 7 transcription).
    line = {7: 9.0, 8: 7.0, 9: 6.0, 10: 5.0, 11: 4.95, 12: 4.9,
            13: 4.85, 14: 4.8, 15: 4.75, 16: 4.7}
    return any(len(magnitudes) >= count and magnitudes[count - 1] > threshold
               for count, threshold in line.items())


def write_csv(path, columns, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    if P["instrument_type"] != "argo":
        raise ValueError("This bounded product declares BGC-Argo profiles; instrument_type must be 'argo'")
    with input_path("paired_profiles.csv").open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != INPUT_COLUMNS:
            raise ValueError(f"unexpected observation schema: {reader.fieldnames}")
        source = list(reader)
    if len({(r["profile_id"], r["level_index"]) for r in source}) != len(source):
        raise ValueError("(profile_id, level_index) keys must be unique")

    depth_limits = read_support("public_support/global_oxygen_limits_vs_depth_1m.dat", 3)
    temp_limits = read_support("public_support/global_oxygen_limits_vs_temperature_on_1_degree.dat", 3)
    oversat = read_support("public_support/oversaturation_limit_vs_depth_1m.dat", 5)
    spike_limits = read_support("public_support/spike_threshold_vs_depth_1m.dat", 3)

    flags = [{"profile_id": r["profile_id"], "level_index": r["level_index"],
              **{f"qc_{i}": 0 for i in range(1, 11)}, "iap_bad": 0} for r in source]
    profiles = OrderedDict()
    for index, row in enumerate(source):
        profiles.setdefault(row["profile_id"], []).append(index)

    # Checks 2 and 3: published lower/upper envelopes. Missing oxygen fails the gross range check.
    for i, row in enumerate(source):
        depth, temp, oxygen = number(row["depth_m"]), number(row["temperature_c"]), number(row["oxygen_umol_kg"])
        if oxygen is None:
            flags[i]["qc_2"] = 1
        else:
            lower, upper = interp(depth_limits, depth, 1), interp(depth_limits, depth, 2)
            if lower is not None and (oxygen < lower or oxygen > upper):
                flags[i]["qc_2"] = 1
            lower, upper = interp(temp_limits, temp, 1), interp(temp_limits, temp, 2)
            if lower is not None and (oxygen < lower or oxygen > upper):
                flags[i]["qc_3"] = 1

        # Check 4: oxygen relative to standard saturation, with the depth-dependent percent limit.
        salinity = number(row["salinity_psu"])
        saturation = oxygen_solubility_umol_kg(temp, salinity)
        if oxygen is not None and saturation is not None and depth is not None:
            limit = (interp(oversat, depth, 4) if depth <= P["supersaturation_transition_depth_m"]
                     else P["deep_supersaturation_limit_percent"])
            if limit is not None and 100.0 * oxygen / saturation > limit:
                flags[i]["qc_4"] = 1

    for indices in profiles.values():
        oxygen = [number(source[i]["oxygen_umol_kg"]) for i in indices]
        valid = [v for v in oxygen if v is not None]
        # Check 5: Argo frozen/stuck profile, applied only for profiles with >=7 valid levels.
        if len(valid) >= P["minimum_profile_levels"]:
            mean = sum(valid) / len(valid)
            std = math.sqrt(sum((v - mean) ** 2 for v in valid) / len(valid))
            if std < P["argo_stuck_std_umol_kg"]:
                for i in indices:
                    flags[i]["qc_5"] = 1
        # Check 6: Argo multiple-extrema curve; a failure is a profile-level shape failure.
        if len(valid) >= P["minimum_profile_levels"] and argo_extrema_profile_fails(oxygen):
            for i in indices:
                flags[i]["qc_6"] = 1
        # Check 7: only an interior level with two valid adjacent observations is testable.
        for pos in range(1, len(indices) - 1):
            before, current, after = oxygen[pos - 1], oxygen[pos], oxygen[pos + 1]
            depth = number(source[indices[pos]]["depth_m"])
            threshold = interp(spike_limits, depth, 1)
            if None not in (before, current, after, threshold):
                s1 = abs(current - 0.5 * (before + after))
                s2 = abs(0.5 * (after - before))
                if s1 - s2 > threshold:
                    flags[indices[pos]]["qc_7"] = 1

    # Checks 1, 8, 9 remain zero. Check 10 uses the union of checks 1--9 and Argo's 15% threshold.
    for indices in profiles.values():
        rejected = sum(any(flags[i][f"qc_{q}"] for q in range(1, 10)) for i in indices)
        if rejected / len(indices) > P["argo_excessive_flag_fraction"]:
            for i in indices:
                flags[i]["qc_10"] = 1
    for row in flags:
        row["iap_bad"] = int(any(row[f"qc_{q}"] for q in (2, 3, 4, 7, 8, 9)))

    write_csv(output_path("qc_flags.csv"), FLAG_COLUMNS, flags)
    summary = []
    for profile_id, indices in profiles.items():
        count = sum(flags[i]["iap_bad"] for i in indices)
        summary.append({"profile_id": profile_id, "n_levels": len(indices), "n_iap_bad": count,
                        "iap_bad_fraction": format(count / len(indices), ".17g")})
    write_csv(output_path("qc_summary.csv"),
              ["profile_id", "n_levels", "n_iap_bad", "iap_bad_fraction"], summary)

    metadata = {
        "title": "Paper-aligned oxygen QC for the supplied bounded BGC-Argo profile subset",
        "method_reference": {"citation": "Gouretski et al. (2024), Earth System Science Data 16, 5503-5536",
                             "doi": "10.5194/essd-16-5503-2024"},
        "input_inventory": {"rows": len(source), "profiles": len(profiles), "columns": INPUT_COLUMNS,
                            "row_order": "preserved", "key_unique": True,
                            "missing_by_column": {c: sum(not str(r[c]).strip() for r in source) for c in INPUT_COLUMNS}},
        "support_tables": {
            "depth_limits": {"rows": len(depth_limits), "columns": ["depth_m", "lower_umol_kg", "upper_umol_kg"],
                             "supported_depth_m": [depth_limits[0][0], depth_limits[-1][0]],
                             "column_ranges": [[min(r[j] for r in depth_limits), max(r[j] for r in depth_limits)] for j in range(3)]},
            "temperature_limits": {"rows": len(temp_limits), "columns": ["temperature_c", "lower_umol_kg", "upper_umol_kg"],
                                   "supported_temperature_c": [temp_limits[0][0], temp_limits[-1][0]],
                                   "column_ranges": [[min(r[j] for r in temp_limits), max(r[j] for r in temp_limits)] for j in range(3)]},
            "oversaturation": {"rows": len(oversat), "columns": ["depth_m", "histogram_lower_depth", "histogram_upper_depth", "sample_count", "threshold_percent"],
                               "supported_depth_m": [oversat[0][0], oversat[-1][0]], "threshold_column": 5,
                               "column_ranges": [[min(r[j] for r in oversat), max(r[j] for r in oversat)] for j in range(5)]},
            "spike": {"rows": len(spike_limits), "columns": ["depth_m", "threshold_umol_kg", "unused_zero"],
                      "supported_depth_m": [spike_limits[0][0], spike_limits[-1][0]], "threshold_column": 2,
                      "column_ranges": [[min(r[j] for r in spike_limits), max(r[j] for r in spike_limits)] for j in range(3)]}},
        "checks": {
            "qc_1": {"status": "disabled", "reason": DISABLED[1],
                     "consequence": "No profile can be rejected for inconsistency between deepest observation and local bottom depth; all qc_1 flags are zero."},
            "qc_2": {"status": "enabled", "method": "Linear interpolation of depth lower/upper limits; strict outside comparison; no extrapolation."},
            "qc_3": {"status": "enabled", "method": "Linear interpolation of temperature lower/upper limits; strict outside comparison; no extrapolation."},
            "qc_4": {"status": "enabled", "method": "Garcia-Gordon O2 solubility in umol kg-1; observed/saturation percent compared with table column 5 through 200 m and 100% below 200 m."},
            "qc_5": {"status": "enabled", "method": "Argo whole-profile population oxygen SD <1 umol kg-1, at least 7 valid oxygen levels."},
            "qc_6": {"status": "enabled", "method": "Successive local-extremum magnitudes tested against the transcribed Argo Fig. 7d line; whole profile flagged."},
            "qc_7": {"status": "enabled", "method": "Paper s1-s2 formula on source-adjacent levels; linear depth interpolation of spike threshold; endpoints untested."},
            "qc_8": {"status": "disabled", "reason": DISABLED[8],
                     "consequence": "Local water-mass oxygen outliers cannot be detected; all qc_8 flags are zero and the declared iap_bad mask has reduced coverage."},
            "qc_9": {"status": "disabled", "reason": DISABLED[9],
                     "consequence": "Locally anomalous vertical-gradient pairs cannot be detected; all qc_9 flags are zero and the declared iap_bad mask has reduced coverage."},
            "qc_10": {"status": "enabled", "method": "Whole profile flagged when union of qc_1..qc_9 strictly exceeds Argo 15% threshold."}},
        "iap_bad_definition": "qc_2 OR qc_3 OR qc_4 OR qc_7 OR qc_8 OR qc_9",
        "missing_data_policy": "No values are imputed. Missing/nonfinite oxygen fails qc_2; any rule needing a missing ancillary value is not evaluated for that row.",
        "interpretation": "A flag is a rule violation, not proof of physical impossibility. Thresholds may reject real extremes and may need revision as observing systems and benchmark collections evolve. This is a bounded paired-profile QC subset, not the complete IAP 1920-2023 product and not its bias-adjusted or 10 m interpolated product."
    }
    output_path("method_metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")

    counts = [sum(r[f"qc_{q}"] for r in flags) for q in range(1, 11)]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.2), constrained_layout=True)
    colors = ["#b9b9b9" if q in DISABLED else "#2878b5" for q in range(1, 11)]
    bars = axes[0].bar(range(1, 11), counts, color=colors, edgecolor="#333333", linewidth=.5)
    for q in DISABLED:
        bars[q - 1].set_hatch("///")
        axes[0].text(q, max(counts + [1]) * .03, "disabled", rotation=90, ha="center", va="bottom", fontsize=7)
    axes[0].set(title="Observation flags by automated check", xlabel="QC check", ylabel="Flagged observations", xticks=range(1, 11))
    names = [r["profile_id"] for r in summary]
    fractions = [float(r["iap_bad_fraction"]) for r in summary]
    axes[1].barh(range(len(names)), fractions, color="#d9534f")
    axes[1].set(title="Unusable mask by profile", xlabel="iap_bad fraction", yticks=range(len(names)), yticklabels=names, xlim=(0, 1))
    axes[1].invert_yaxis()
    fig.suptitle("Dissolved-oxygen QC overview (bounded BGC-Argo subset)", fontsize=12)
    fig.savefig(output_path("oxygen_qc_overview.png"), dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
