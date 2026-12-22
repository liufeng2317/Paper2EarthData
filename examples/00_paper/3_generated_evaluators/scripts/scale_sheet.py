"""The scale sheet of each dataset, for the subsets of the study datasets, and the check of the
subset rules.

    PYTHONPATH=. python -m examples.00_paper.3_generated_evaluators.scripts.scale_sheet    # -> examples/00_paper/3_generated_evaluators/data/generation/scale_sheet.json

Measured: the task input of the base product's run (files and bytes, links followed), the product (files and bytes),
the hand evaluator's time on the base product, the contract sessions' minutes (2_reproduction/data/contract/cost.json). Written by hand:
the full dataset as the article states it, the subset as the task request states it, and the independent support
counted as independent pairs (units or non-overlapping time blocks longer than the data's autocorrelation)."""
from __future__ import annotations

import json
import os
import statistics
from pathlib import Path

from ...common import registry

from .config import DATA, ROOT, TESTS

# the full dataset (article abstract) and the task's subset (task request)
FULL = {
    "bec": ("Southern Ocean SSS from SMOS, 2011-2022 retrievals, about 0.25 degree grid", "2,610 query points of the task's period"),
    "engps": ("IWV at 12,552 GPS stations worldwide, 2020, 5-min", "72 stations x 4 three-day windows of 2020 (288 station-windows), 5-min"),
    "frednet": ("GNSS time series and velocities of stations in north-eastern Italy and surroundings, two decades", "17 stations, 2002-2022"),
    "g3p": ("global groundwater storage anomaly, monthly, 0.5 degree, 2002-2023", "the global grid, 225 months (no spatial cut)"),
    "gcnet": ("31 GC-Net AWSs at 30 sites on the Greenland Ice Sheet, 1995-2020, hourly", "4 stations, selected time windows (55,657 station-hours)"),
    "geofon": ("energy magnitudes of GEOFON events with Mw, 2011-2023", "13 events of 2021-2023"),
    "lakes": ("annual inventory of Greenland ice-marginal lakes 2016-2023 (2,918 lakes)", "the inventory's annual geometries, post-classification steps"),
    "lucas": ("dominant crop sequence types in Europe 2012-2018 at LUCAS points", "21,620 LUCAS points"),
    "nh_swe": ("daily SWE at 11,071 Northern Hemisphere stations, 1950-2022", "one station (Kuehtai), 20 snow years"),
    "oxygen_qc": ("global ocean oxygen profiles 1920-2023 with QC flags", "2 paired profiles (574 levels)"),
    "rea": ("vegetation phenology 0.05 degree, 1982-2020, north of 30 N", "a 400 x 200 cell box at 0.05 degree, 2001-2020"),
    "sea_ice": ("Arctic sea ice age CDR, 1991-2024, daily, 25 km", "one transition, 15 September to 1 October 2020"),
    "spei12": ("global SPEI at 5 km, 1981-2022, monthly", "a 1 degree box (20 x 20 cells), 1981-2022"),
    "twstore": ("global land TWSA reconstruction, monthly, 1984-2020", "the global grid, 444 months (no spatial cut)"),
    "visea": ("global daily ET, near real time, about 0.05 degree", "68 tower sites on one day (2014-09-15)"),
}
# independent support: (count, unit, enough independent pairs, note)
SUPPORT = {
    "bec": (6, "ship cruises (2,610 TSG points, correlated along track)", False, ""),
    "engps": (288, "station-windows of radiosonde IWV (72 stations x 4 windows)", True, ""),
    "frednet": (17, "stations with independent velocities", False, ""),
    "g3p": (0, "no independent reference read by the evaluator (the official product shares the lineage)", False, ""),
    "gcnet": (83, "station-months of independent hourly observations (4 stations)", True, "four stations only"),
    "geofon": (13, "events with independent energy magnitudes", False, ""),
    "lakes": (0, "no independent observation (the article's tables are the truth)", False, ""),
    "lucas": (28, "Eurostat geographies (and 6 LPIS blocks)", False, ""),
    "nh_swe": (14, "held-out snow years of snow-pillow SWE at one station", False, "time blocks: snow years"),
    "oxygen_qc": (0, "no independent reference (the published flags only)", False, "0.6 is the ceiling"),
    "rea": (63, "PhenoCam site-years (23 sites)", True, ""),
    "sea_ice": (0, "no independent reference", False, ""),
    "spei12": (164, "SPEIbase cell-years (4 coarse cells x 41 years)", True, "one region, many years"),
    "twstore": (24, "years of the ESA land water storage series (one global series, 1993-2016)", False, "time blocks: years"),
    "visea": (68, "flux tower sites", True, ""),
}


def _tree(p: Path) -> tuple[int, int]:
    n = size = 0
    for root, _, files in os.walk(p, followlinks=True):
        for f in files:
            try:
                size += (Path(root) / f).stat().st_size; n += 1
            except OSError:
                pass
    return n, size


def main() -> dict:
    base = json.loads((TESTS / "base_products.json").read_text())
    cost = json.loads((ROOT / "examples" / "00_paper" / "2_reproduction" / "data" / "contract" / "cost.json").read_text())["sessions"]
    out = {}
    for case, b in base.items():
        run = registry.run_dir(b["base"]) if not b["base"].startswith(("r_", "rr_")) else registry.run_dir(b["base"])
        n_in, b_in = _tree(run / "work" / "input")
        mins = [s["minutes"] for s in cost if s["case"] == case and s.get("minutes")]
        count, unit, ok, note = SUPPORT[case]
        out[case] = {
            "full": FULL[case][0], "subset": FULL[case][1],
            "subset_input": {"files": n_in, "bytes": b_in},
            "product": {"files": len(b["files"]), "bytes": sum(f["bytes"] for f in b["files"].values())},
            "independent_support": {"count": count, "unit": unit, "rule3": ok, "note": note},
            "cost": {"contract_session_minutes_median": round(statistics.median(mins), 1) if mins else None,
                     "evaluator_seconds": b["seconds"]},
            "rules": {"budget_input_5GB": b_in <= 5e9, "budget_evaluator_2min": b["seconds"] <= 120,
                      "support_rule3": ok},
        }
    (DATA / "scale_sheet.json").write_text(json.dumps(out, indent=1) + "\n")
    return out


if __name__ == "__main__":
    for c, v in main().items():
        print(f"{c:10s} input {v['subset_input']['bytes'] / 1e6:9.1f} MB  product {v['product']['bytes'] / 1e6:7.1f} MB  "
              f"session {v['cost']['contract_session_minutes_median']} min  eval {v['cost']['evaluator_seconds']} s  "
              f"support {v['independent_support']['count']} rule3 {v['rules']['support_rule3']}")
