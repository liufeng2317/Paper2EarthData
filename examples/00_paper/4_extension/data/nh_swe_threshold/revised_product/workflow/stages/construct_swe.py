from __future__ import annotations

import csv
import datetime as dt
import gzip
import itertools
import json
import math
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt

from edp_io import input_path, output_path, params


P = params({
    "input_file": "kuhtai_daily_input.csv.gz",
    "site_label": "Kühtai",
    "date_windows": [
        {"start_date": "1992-09-01", "end_date": "2000-08-31"},
        {"start_date": "2002-09-01", "end_date": "2014-08-31"},
    ],
    "fresh_density_candidates_kg_m3": [60, 80, 100, 120, 140, 160, 180],
    "maximum_density_candidates_kg_m3": [300, 350, 400, 450, 500, 550, 600],
    "date_gap_days": 1,
    "zero_depth_tolerance_m": 0.0,
    "new_snow_threshold_m": 0.024,
    "output_decimals": 3,
    "figure_dpi": 150,
})


def read_rows(path):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["_date"] = dt.date.fromisoformat(r["date"])
        r["_depth"] = float(r["snow_depth_m"])
        r["_cal"] = None if r["calibration_swe_mm"] == "" else float(r["calibration_swe_mm"])
    return rows


def select_scope(rows):
    """Select inclusive date windows without changing source order."""
    configured = P["date_windows"]
    if not isinstance(configured, list):
        raise ValueError("date_windows must be an array")
    if not configured:
        for r in rows:
            r["_scope_block"] = 0
        return list(rows)
    windows = []
    for i, item in enumerate(configured):
        if not isinstance(item, dict) or set(item) != {"start_date", "end_date"}:
            raise ValueError("each date_windows item must contain only start_date and end_date")
        start = dt.date.fromisoformat(item["start_date"])
        end = dt.date.fromisoformat(item["end_date"])
        if start > end:
            raise ValueError(f"date window {i} starts after it ends")
        windows.append((start, end))
    for i, (start, end) in enumerate(windows):
        for other_start, other_end in windows[:i]:
            if start <= other_end and other_start <= end:
                raise ValueError("date_windows must not overlap")
    selected = []
    for r in rows:
        matches = [i for i, (start, end) in enumerate(windows) if start <= r["_date"] <= end]
        if matches:
            r["_scope_block"] = matches[0]
            selected.append(r)
    if not selected:
        raise ValueError("date_windows selected no input records")
    return selected


def reconstruct(rows, fresh_density, maximum_density):
    """Mass-conserving depth-increment bucket, reset only at discontinuous blocks."""
    out = []
    swe = 0.0
    previous_depth = 0.0
    for i, r in enumerate(rows):
        if (i == 0 or r.get("_scope_block") != rows[i - 1].get("_scope_block")
                or (r["_date"] - rows[i - 1]["_date"]).days != P["date_gap_days"]):
            swe = 0.0
            previous_depth = 0.0
        depth = r["_depth"]
        if depth <= P["zero_depth_tolerance_m"]:
            swe = 0.0
        elif round(depth - previous_depth, 9) > P["new_snow_threshold_m"]:
            # v1.1: new snow only when the depth gain exceeds tau (article l.116, Table 2: tau = 2.4 cm);
            # a gain of at most tau adds no mass (article l.267). Rounded so that a gain of exactly tau in the
            # supplied depths is not counted as larger through floating-point error.
            swe += (depth - previous_depth) * fresh_density
        else:
            # At fixed/lower depth, settlement raises density without changing mass.
            # Once maximum density is reached, excess mass capacity is lost as melt.
            swe = min(swe, depth * maximum_density)
        out.append(max(0.0, swe))
        previous_depth = depth
    return out


def metrics(rows, model, years):
    pairs = [(model[i], r["_cal"]) for i, r in enumerate(rows)
             if r["_cal"] is not None and int(r["snow_year_start"]) in years]
    errors = [a - b for a, b in pairs]
    return {
        "n": len(errors),
        "rmse_mm": math.sqrt(sum(e * e for e in errors) / len(errors)),
        "bias_mm": sum(errors) / len(errors),
        "mae_mm": sum(abs(e) for e in errors) / len(errors),
    }


def rank_key(result):
    return (result["rmse_mm"], abs(result["bias_mm"]), result["candidate_id"])


all_rows = read_rows(input_path(P["input_file"]))
# Calibration uses eligible observations in the selected input file, independent of
# the requested output window, so a period without SWE observations remains runnable.
cal_years = sorted({int(r["snow_year_start"]) for r in all_rows if r["_cal"] is not None})
if not cal_years:
    raise ValueError("selected input_file contains no finite public calibration SWE")
candidates = []
models = {}
for idx, (fresh, maximum) in enumerate(itertools.product(
        P["fresh_density_candidates_kg_m3"], P["maximum_density_candidates_kg_m3"]), 1):
    cid = f"C{idx:02d}"
    model = reconstruct(all_rows, fresh, maximum)
    models[cid] = model
    score = metrics(all_rows, model, set(cal_years))
    candidates.append({"candidate_id": cid, "fresh_density_kg_m3": fresh,
                       "maximum_density_kg_m3": maximum, **score})

folds = []
for held_out in cal_years:
    train_years = set(cal_years) - {held_out}
    train_scores = []
    for c in candidates:
        s = metrics(all_rows, models[c["candidate_id"]], train_years)
        train_scores.append({"candidate_id": c["candidate_id"], **s})
    chosen = min(train_scores, key=rank_key)
    test = metrics(all_rows, models[chosen["candidate_id"]], {held_out})
    folds.append({"held_out_snow_year_start": held_out,
                  "training_years": sorted(train_years),
                  "selected_candidate_id": chosen["candidate_id"],
                  "training_result": chosen, "held_out_result": test,
                  "all_training_candidate_results": train_scores})

selected = min(candidates, key=rank_key)
rows = select_scope(all_rows)
swe = reconstruct(rows, selected["fresh_density_kg_m3"], selected["maximum_density_kg_m3"])
decimals = int(P["output_decimals"])
with output_path("nh_swe_kuhtai.csv.gz").open("wb") as raw:
    with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed:
        import io
        with io.TextIOWrapper(compressed, encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["date", "swe_mm"])
            for r, value in zip(rows, swe):
                w.writerow([r["date"], f"{value:.{decimals}f}"])

# Plot each continuous block separately so no line bridges the gap.
blocks = []
start = 0
for i in range(1, len(rows)):
    if (rows[i].get("_scope_block") != rows[i - 1].get("_scope_block") or
            (rows[i]["_date"] - rows[i - 1]["_date"]).days != P["date_gap_days"]):
        blocks.append((start, i))
        start = i
blocks.append((start, len(rows)))
fig, ax = plt.subplots(figsize=(13, 5.8), dpi=P["figure_dpi"])
for j, (a, b) in enumerate(blocks):
    ax.plot([r["_date"] for r in rows[a:b]], swe[a:b], color="#1764ab", lw=1.15,
            label="Reconstructed SWE" if j == 0 else None)
cal_dates = [r["_date"] for r in rows if r["_cal"] is not None]
cal_values = [r["_cal"] for r in rows if r["_cal"] is not None]
ax.scatter(cal_dates, cal_values, s=8, color="#d1495b", alpha=0.65, linewidths=0,
           label="Public calibration SWE (observed)", zorder=3)
if len(blocks) > 1:
    gap_start = rows[blocks[0][1] - 1]["_date"]
    gap_end = rows[blocks[1][0]]["_date"]
    ax.axvspan(gap_start, gap_end, color="0.9", hatch="//", edgecolor="0.7", alpha=0.7,
               label="No supplied records")
ax.set(title=f"{P['site_label']} daily snow water equivalent reconstruction", xlabel="Date",
       ylabel="Snow water equivalent (mm)")
ax.set_ylim(bottom=0)
ax.grid(True, alpha=0.22)
ax.xaxis.set_major_locator(mdates.YearLocator(2))
ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
ax.legend(loc="upper right", frameon=True)
fig.tight_layout()
fig.savefig(output_path("representative_swe.png"))
plt.close(fig)

densities = [v / r["_depth"] for r, v in zip(rows, swe) if r["_depth"] > 0]
year_peaks = defaultdict(float)
for r, v in zip(rows, swe):
    year_peaks[r["snow_year_start"]] = max(year_peaks[r["snow_year_start"]], v)
sorted_density = sorted(densities)
def percentile(p):
    return sorted_density[round((len(sorted_density) - 1) * p)]

record = {
    "schema_version": "nh-swe-construction/v1",
    "product": f"{P['site_label']} daily SWE reconstructed from supplied daily snow depth",
    "approach": {
        "name": "mass-conserving depth-increment bucket",
        "justification": "A self-contained analogue of the article's temporal ΔSNOW concept. It uses preceding depth, represents new snow, observed settlement/densification and melt, and requires no forbidden meteorological or model inputs.",
        "equations": [
            "For H_t=0: SWE_t=0.",
            "For H_t-H_(t-1)>tau: SWE_t=SWE_(t-1)+rho_fresh*(H_t-H_(t-1)) (tau = new_snow_threshold_m, article Table 2).",
            "For 0<H_t and H_t-H_(t-1)<=tau: SWE_t=min(SWE_(t-1),rho_max*H_t).",
            "With H in m and density in kg m^-3, H*rho is numerically SWE in mm."
        ],
        "process_interpretation": {
            "fresh_snow": "A measured depth increment larger than tau is a new layer represented by rho_fresh; a smaller increment adds no mass (version 1.1, article l.116 and l.267).",
            "densification": "A depth decline retains SWE while implied bulk density remains at or below rho_max; thus observed settlement supplies the densification trajectory.",
            "melt": "When retaining prior SWE would exceed rho_max, SWE is reduced to rho_max times observed depth; zero depth empties the pack.",
            "state": "Previous depth and SWE carry across every adjacent day, including snow-year boundaries. Both reset before the first row of each discontinuous date block; zero depth empties SWE but does not otherwise create an artificial annual reset."
        }
    },
    "parameters_and_constants": {
        "submitted_fresh_density_kg_m3": selected["fresh_density_kg_m3"],
        "submitted_maximum_density_kg_m3": selected["maximum_density_kg_m3"],
        "date_continuity_days": P["date_gap_days"],
        "zero_depth_tolerance_m": P["zero_depth_tolerance_m"],
        "new_snow_threshold_m": P["new_snow_threshold_m"],
        "output_decimals_mm": decimals,
        "physical_justification": "Candidate bounds are within the article's published calibration ranges (fresh 50–200 and maximum 300–600 kg m^-3). Maximum density is a capacity/phase-transition parameter, not post-hoc clipping."
    },
    "calibration": {
        "used": True,
        "observations": "Only finite calibration_swe_mm values in the selected input file; blanks are excluded, never zero-filled. Source flags are retained in the input but no undocumented flag filtering is imposed.",
        "predeclared_candidate_grid": {
            "fresh_density_kg_m3": P["fresh_density_candidates_kg_m3"],
            "maximum_density_kg_m3": P["maximum_density_candidates_kg_m3"]
        },
        "predeclared_selection_rule": "Minimise RMSE over eligible public observations; break exact ties by smaller absolute bias, then lexicographic candidate ID. The submitted configuration applies this rule to all five public years. Generalisation check is leave-one-snow-year-out: choose on four years and score once on the held-out year.",
        "metric_definitions": {"error": "reconstructed minus observed, mm", "rmse": "sqrt(mean(error^2))", "bias": "mean(error)", "mae": "mean(abs(error))"},
        "all_candidate_results_full_calibration": candidates,
        "all_fold_results": folds,
        "submitted_configuration": selected
    },
    "source_handling": {
        "input_file": P["input_file"], "site_label": P["site_label"],
        "configured_date_windows": P["date_windows"],
        "input_row_count_before_date_scope": len(all_rows),
        "row_count": len(rows), "continuous_blocks": len(blocks),
        "block_date_ranges": [[rows[a]["date"], rows[b - 1]["date"]] for a, b in blocks],
        "calibration_observation_count": sum(r["_cal"] is not None for r in rows),
        "reconstructed_vs_observed": "nh_swe_kuhtai.csv.gz contains reconstructed values only. Calibration observations remain distinct and appear only as the red observed overlay in the figure and as calibration metrics in this record."
    },
    "physical_checks": {
        "finite_nonnegative_count": sum(math.isfinite(v) and v >= 0 for v in swe),
        "zero_depth_zero_swe_count": sum(r["_depth"] == 0 and v == 0 for r, v in zip(rows, swe)),
        "positive_depth_density_kg_m3": {"minimum": min(densities), "p05": percentile(.05), "median": percentile(.5), "p95": percentile(.95), "maximum": max(densities)},
        "density_outside_candidate_physical_envelope_50_600_count": sum(x < 50 or x > 600 for x in densities),
        "annual_peak_swe_mm": dict(year_peaks),
        "nonzero_daily_change_count": sum(swe[i] != swe[i - 1] for i in range(1, len(swe))),
        "interpretation": "Density is diagnosed, not hidden by density clipping. The upper bound follows algebraically from the melt capacity. Low diagnosed values, if present, arise just after low-density fresh accumulation and are reported explicitly. Annual peaks and daily changes test temporal non-degeneracy."
    },
    "limitations": f"Conditional on supplied point snow depth at {P['site_label']} and this two-parameter construction. Calibration agreement is not independent validation, SWE calibration may be sparse or unavailable outside the calibration years in the selected file, source flags are not corrected without supplied semantics, and no inference is made across date/window gaps or beyond the selected site."
}
output_path("construction_record.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
