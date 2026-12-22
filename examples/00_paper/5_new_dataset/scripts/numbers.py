"""The numbers of the new dataset, from data/1_swe_from_product/, data/2_drought_index_with_guides/ and data/3_drought_index_without_guides/ (run by
examples.00_paper.common.final_numbers)."""
from __future__ import annotations

import statistics

from pathlib import Path

from ...common.paths import method_guides
from ...common.numbers import EXPERIMENTS, j, pct


NEW = EXPERIMENTS / "5_new_dataset"
REGIONAL_GRADES = NEW / "data" / "1_swe_from_product" / "grades.json"
REGIONAL_MANIFEST = NEW / "data" / "1_swe_from_product" / "inputs_manifest.json"
DROUGHT_GRADES = NEW / "data" / "2_drought_index_with_guides" / "grades.json"
DROUGHT_MANIFEST = NEW / "data" / "2_drought_index_with_guides" / "inputs_manifest.json"
DROUGHT_SUMMARY = NEW / "data" / "2_drought_index_with_guides" / "summary.json"
DROUGHT_HISTORY = NEW / "data" / "2_drought_index_with_guides" / "documented_droughts.json"


def new_dataset() -> dict:
    """The NH-SWE product extended to the Prairie stations through MCP (nd runs), and the station snow drought index
    built with the method guides (sd runs): its size, the values each run delivered, and the winters before
    documented droughts."""
    g, regional = {**j(REGIONAL_GRADES), **j(DROUGHT_GRADES)}, j(REGIONAL_MANIFEST)["totals"]
    nd = [f"nd_nh_swe_{k}" for k in (1, 2, 3)]
    ext = {"stations": regional["stations"], "heldout_obs": regional["heldout_obs"],
           "heldout_snow_years": regional["heldout_snow_years"], "runs": len(nd),
           "stations_equal_to_construction": {k: g[k]["m2"]["stations_equal"] for k in nd}}
    manifest = j(DROUGHT_MANIFEST)
    sd = [f"sd_nh_swe_{k}" for k in (1, 2, 3)]
    periods = manifest["periods"].values()
    starts, ends = sorted(p[0] for p in periods), sorted(p[1] for p in periods)
    new = {"stations": manifest["stations"], "validation_stations": manifest["validation_stations"],
           "skills_offered": len(method_guides()),
           "snow_years": sum(p[1] - p[0] + 1 for p in periods),   # station-snow-years of the output periods
           "period_start_median": statistics.median(starts), "period_end_median": statistics.median(ends),
           "stations_to_2020": sum(e >= 2020 for e in ends),
           "dates_specified": g[sd[0]]["completeness"]["dates_specified"],   # three target dates per snow year
           "heldout_index_points": j(DROUGHT_SUMMARY)["heldout_index_points"],
           "runs": {k: {"values": g[k]["completeness"]["values"], "skills_read": sorted(g[k]["u"]["skills_read"])}
                    for k in sd}}
    assert new["dates_specified"] == 3 * new["snow_years"]
    ap = j(DROUGHT_HISTORY)   # snow drought extent on 1 March, series years as calendar years of 1 March
    first, last, years = ap["years_with_series"]["mar1"]
    new["before_droughts"] = {"series_first_year": first + 1, "series_last_year": last + 1, "series_years": years,
                              "widest_year": ap["top_years_mar1"][0][0] + 1, "widest_share": ap["top_years_mar1"][0][1],
                              "documented": ap["documented_droughts"]}
    return {"regional_extension": ext, "new_dataset": new}


def md_new_dataset(o: dict) -> list[str]:
    r, n = o["regional_extension"], o["new_dataset"]
    h = n["before_droughts"]
    return ["## Regional extension of NH-SWE through MCP", "",
            f"{r['stations']} stations; held-out surveys {r['heldout_obs']:,} in {r['heldout_snow_years']} snow years; "
            f"stations equal to the original construction, per run: "
            f"{', '.join(str(v) for v in r['stations_equal_to_construction'].values())}.", "",
            "## Station snow drought index built with the method guides", "",
            f"{n['stations']} stations ({n['validation_stations']} with surveys), {n['snow_years']:,} station-snow-years "
            f"(median period {n['period_start_median']}–{n['period_end_median']}; {n['stations_to_2020']} stations to "
            f"2020), {n['dates_specified']:,} requested values, {n['heldout_index_points']:,} held-out survey values; "
            f"{n['skills_offered']} method guides offered.", "",
            "| Run | Values delivered | Guides read |", "| --- | ---: | --- |",
            *[f"| {k} | {v['values']:,} | {', '.join(v['skills_read'])} |" for k, v in n["runs"].items()], "",
            f"Widest snow drought on 1 March, {h['series_first_year']}–{h['series_last_year']}: {h['widest_year']} "
            f"({pct(h['widest_share'])} of stations).", "",
            "| Drought year | Share of stations in snow drought on 1 March before it | Percentile |", "| --- | ---: | ---: |",
            *[f"| {y} | {pct(d['share'])} | {d['percentile']} |" for y, d in h["documented"].items()]]


def numbers() -> dict:
    return new_dataset()


def tables(o: dict) -> list[str]:
    return md_new_dataset(o)

