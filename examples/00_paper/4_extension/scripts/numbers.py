"""The numbers of the extensions, from served_products/, runs/ and the three analyses (run by
examples.00_paper.common.final_numbers)."""
from __future__ import annotations

from pathlib import Path

from ...common.numbers import EXPERIMENTS, j, read_rows


FAILED = {"c3_nh_swe_3"}   # extension run that failed (not completed)
EXTENSION = EXPERIMENTS / "4_extension"
SERVED_DATA = EXTENSION / "data" / "served_products"
MCP_GRADES = SERVED_DATA / "grades.json"
MCP_COVERAGE = SERVED_DATA / "mcp_coverage.json"
EXTENSION_RUNS = EXTENSION / "data" / "extensions"
EXTENSION_GRADES = EXTENSION_RUNS / "grades"
EXTENT = EXTENSION_RUNS / "extent.json"                               # size of the original subsets and of the new data
RUN_DIFFERENCES = EXTENSION_RUNS / "run_differences.csv"
DEVIATIONS = EXTENSION_RUNS / "differences.json"
ACCURACY = EXTENSION_RUNS / "accuracy.json"
GCNET_NETWORK = EXTENSION / "data" / "gcnet_network" / "network.csv"
FIX_ONCE = EXTENSION / "data" / "gcnet_qc_revision" / "analysis.json"
NEW_SNOW_THRESHOLD = EXTENSION / "data" / "nh_swe_threshold" / "analysis.json"
WAYS = {"a": "through_product", "c": "from_scratch"}   # first letter of an extension run label


def _scores(label: str, grade: dict) -> dict:
    return {"score": (grade.get("score") or {}).get("score")}


def mcp() -> dict:
    """The products whose scope was fixed in code, parameterised before extension; every contract product called
    through the generic MCP server."""
    g = j(MCP_GRADES)
    scope = {k: {"level": g[k]["level"], "regeneration": (g[k].get("regeneration_test") or {}).get("changed_support"),
                 "score": _scores(k, g[k])["score"]} for k in ("scope_gcnet", "scope_nh_swe", "scope_lucas")}
    mc = j(MCP_COVERAGE)["products"]
    compared = [x for r in mc.values() for x in r["steps"]["regenerate"].get("compared", {}).values()]
    steps = ("list", "describe", "read", "query", "verify_sample", "regenerate")
    return {"scope": scope,
            "mcp_coverage": {"products": len(mc), "callable": sum(r["callable"] for r in mc.values()),
                             "by_step": {s: sum(bool(r["steps"].get(s, {}).get("ok")) for r in mc.values())
                                         for s in steps},
                             "data_outputs": len(compared), "data_outputs_exact": compared.count("exact"),
                             "max_seconds": max(r["seconds"] for r in mc.values())}}


def extensions() -> dict:
    """Per extended dataset and way of extension: runs, identical pairs of runs, agreement with the validated workflow
    (by the method check for oxygen QC and NH-SWE, against the parameterised product for GC-Net and LUCAS) and reruns of
    the delivered run.sh that rebuilt the data exactly."""
    out = {}
    for p in [EXTENSION_GRADES / f"{c}.json" for c in ("gcnet", "oxygen_qc", "lucas", "nh_swe")]:
        x = j(p)
        labels = [k for k in x["runs"] if k not in FAILED]
        ways = {}
        for g in sorted({k.split("_")[0] for k in labels}):
            runs = [k for k in labels if k.startswith(g)]
            pairs = [v["identical"] for k, v in x["pairs"].items() if all(a in runs for a in k.split("~"))]
            ways[WAYS[g[0]]] = {
                "runs": len(runs), "identical_pairs": f"{sum(pairs)}/{len(pairs)}",
                "vs_reference_identical": {k: x["runs"][k].get("vs_reference", {}).get("identical") for k in runs},
                "method_identical": {k: x["runs"][k]["method_vs_original_construction"].get("identical")
                                     for k in runs if "method_vs_original_construction" in x["runs"][k]},
                "rerun_exact": sum(x["runs"][k].get("rerun", {}).get("status") == "exact" for k in runs)}
        out[p.stem] = {**ways, "failed": sorted(FAILED & set(x["runs"]))}
    return out


def extension_coverage() -> dict:
    """Size of the original GC-Net subset and of the network extension to every station (Level-0 records), and the
    number of profiles in the oxygen extension."""
    extent, network = j(EXTENT), read_rows(GCNET_NETWORK)
    original = set(extent["gcnet"]["original_stations"])
    return {"gcnet_station_hours_original": extent["gcnet"]["original_station_hours"],
            "gcnet_network_stations": len(network),
            "gcnet_network_stations_original": sum(r["site"] in original for r in network),
            "gcnet_network_stations_added": sum(r["site"] not in original for r in network),
            "gcnet_network_rows": sum(int(r["hours"]) for r in network),   # counted like the original subset
            "gcnet_network_first_year": min(int(r["start"][:4]) for r in network),
            "gcnet_network_last_year": max(int(r["end"][:4]) for r in network),
            "oxygen_profiles": extent["oxygen_qc"]["new_profiles"]}


def extension_differences() -> dict:
    """Records that differ from the validated workflow run directly on the new data: runs through the product that
    are identical, and the range of the share of differing records among the from-scratch runs, per dataset."""
    rows = [r for r in read_rows(RUN_DIFFERENCES) if r["valid"] == "True"]
    share = lambda case: [float(r["share"]) for r in rows if r["case"] == case and r["group"] == "C"]   # noqa: E731
    return {"through_product_runs": sum(r["group"] == "A" for r in rows),
            "through_product_identical": sum(r["group"] == "A" and int(r["differing"]) == 0 for r in rows),
            "from_scratch_pct": {c: {"min": round(100 * min(share(c)), 2), "max": round(100 * max(share(c)), 1)}
                                 for c in ("oxygen_qc", "gcnet", "nh_swe", "lucas")}}


def extension_analyses() -> dict:
    """Sources of difference of the from-scratch runs, the GC-Net quality-control revision run once through the
    product, the accuracy of the NH-SWE extensions, and the NH-SWE new-snow threshold added to the product."""
    fix = j(FIX_ONCE)["measure2_extensions"]
    nh = next(c for c in j(ACCURACY)["cells"] if c["case"] == "nh_swe")
    s4 = j(NEW_SNOW_THRESHOLD)
    dates, author, heldout = (s4["measure2_extension_replaced"], s4["measure3_author_product"],
                              s4["measure4_heldout"])
    return {"difference_occurrences": len(j(DEVIATIONS)["differences"]),
            "quality_control_revision": {"values_updated": sum(v for chk in fix["removed_by_check"].values()
                                                               for v in chk.values()),
                                         "other_values_changed": fix["added_or_changed_values"]},
            "nh_swe_accuracy_mm": {"through_product": max(nh["mae_A"]), "from_scratch_min": min(nh["mae_C"]),
                                   "from_scratch_max": max(nh["mae_C"])},
            "nh_swe_new_snow_threshold": {
                "extension_dates": dates["dates"], "extension_dates_changed": dates["dates_changed"],
                "score_before": author["v1_0"]["score"], "score_after": author["v1_1"]["score"],
                "heldout": heldout["v1_0"]["matched"],
                "mae_before_mm": heldout["v1_0"]["mae_mm"], "mae_after_mm": heldout["v1_1"]["mae_mm"],
                "bias_before_mm": heldout["v1_0"]["bias_mm"], "bias_after_mm": heldout["v1_1"]["bias_mm"]}}


def md_mcp(o: dict) -> list[str]:
    m = o["mcp_coverage"]
    return ["## Products parameterised for extension", "", "| Session | Gate level | Regeneration | Score |",
            "| --- | --- | --- | ---: |", *[f"| {k} | {v['level']} | {v['regeneration']} | {v['score']} |"
                                          for k, v in o["scope"].items()], "",
            f"## Every contract product through the generic MCP server ({m['callable']} of {m['products']} callable; "
            f"{m['data_outputs_exact']} of {m['data_outputs']} data files rebuilt exactly)", "",
            "| Step | Products passing |", "| --- | ---: |", *[f"| {s} | {n} |" for s, n in m["by_step"].items()]]


def md_extension(o: dict) -> list[str]:
    d, an = o["extension_differences"], o["extension_analyses"]
    cv, q, nh, th = o["extension_coverage"], an["quality_control_revision"], an["nh_swe_accuracy_mm"], \
        an["nh_swe_new_snow_threshold"]
    lines = ["## Extension through the product and from scratch", "",
             "| Dataset | Way | Runs | Identical pairs | Agree with the validated workflow | run.sh rebuilt exactly |",
             "| --- | --- | ---: | ---: | ---: | ---: |"]
    for case, x in o["extensions"].items():
        for way in WAYS.values():
            s = x[way]
            agree = s["method_identical"] or s["vs_reference_identical"]
            lines.append(f"| {case} | {way.replace('_', ' ')} | {s['runs']} | {s['identical_pairs']} | "
                         f"{sum(bool(v) for v in agree.values())}/{len(agree)} | {s['rerun_exact']}/{s['runs']} |")
    return lines + [
        "", f"Failed runs (not completed): {', '.join(sorted(FAILED))}.", "",
        f"Records differing from the validated workflow on the new data: {d['through_product_identical']} of "
        f"{d['through_product_runs']} runs through the product identical; from scratch, per dataset: "
        + "; ".join(f"{c} {v['min']}–{v['max']}%" for c, v in d["from_scratch_pct"].items()) + ".", "",
        f"GC-Net: original subset {cv['gcnet_station_hours_original']:,} hourly records; network "
        f"{cv['gcnet_network_stations']} stations ({cv['gcnet_network_stations_original']} original, "
        f"{cv['gcnet_network_stations_added']} added), {cv['gcnet_network_rows']:,} hourly records, "
        f"{cv['gcnet_network_first_year']}–{cv['gcnet_network_last_year']}. Oxygen QC: {cv['oxygen_profiles']} profiles.", "",
        f"Sources of difference in the from-scratch runs: {an['difference_occurrences']} occurrences.", "",
        f"GC-Net quality-control revision run once through the product: {q['values_updated']:,} values set to missing, "
        f"{q['other_values_changed']} other values changed.", "",
        f"NH-SWE at NIPAWIN A, mean absolute error: {nh['through_product']} mm through the product, "
        f"{nh['from_scratch_min']}–{nh['from_scratch_max']} mm from scratch.", "",
        f"NH-SWE new-snow threshold added: {th['extension_dates_changed']:,} of {th['extension_dates']:,} extension dates "
        f"changed; score at the original station {th['score_before']} -> {th['score_after']}; against {th['heldout']} "
        f"held-out surveys, MAE {th['mae_before_mm']} -> {th['mae_after_mm']} mm, bias {th['bias_before_mm']} -> "
        f"{th['bias_after_mm']} mm."]


def numbers() -> dict:
    mc = mcp()
    return {"scope": mc["scope"], "mcp_coverage": mc["mcp_coverage"], "extensions": extensions(),
            "extension_coverage": extension_coverage(), "extension_differences": extension_differences(),
            "extension_analyses": extension_analyses()}


def tables(o: dict) -> list[str]:
    return [*md_mcp(o), "", *md_extension(o)]

