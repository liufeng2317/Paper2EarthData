"""The numbers of the reproduction and the revision loop, from contract/, control/ and revision_loop/ (run by
examples.00_paper.common.final_numbers)."""
from __future__ import annotations

from pathlib import Path

from ...common.numbers import AUTHOR_LEVEL, CASES, EXPERIMENTS, j


# reproduction: three contract runs (rt2_<case>_<k>) and three control runs (rt1_<case>_<k>) per dataset, and the
# revision loop of the contract runs below author level
REPRODUCTION = EXPERIMENTS / "2_reproduction"
CONTRACT = REPRODUCTION / "data" / "contract"
CONTROL = REPRODUCTION / "data" / "control"
LOOP = REPRODUCTION / "data" / "revision_loop"
# causes of the contract runs below author level (data/revision_loop/failure_causes.json)
FAILURE_CATEGORIES = ("not_stated_in_article", "stated_not_followed", "contract_or_toolkit", "platform_or_environment",
                      "evaluation", "task_or_input", "other")


def load_runs() -> dict:
    """The final measures of every contract and control run."""
    return {**j(CONTRACT / "runs.json"), **j(CONTROL / "runs.json")}


def _case(label: str) -> str:
    return label.split("_", 1)[1].rsplit("_", 1)[0]


def _per_dataset(runs: dict, measures: tuple) -> dict:
    out = {}
    for label, r in runs.items():
        out.setdefault(_case(label), []).append(r)
    return {c: {"runs": len(rs), **{m: sum(bool(r[m]) for r in rs) for m in measures},
                "score_min": min(r["score"] for r in rs), "score_max": max(r["score"] for r in rs)}
            for c, rs in sorted(out.items())}


def _fresh_environment(labels: list[str]) -> dict:
    """Control runs that reran their data, run again in a fresh environment inferred from the packages their code
    imports: rebuilt, failed for a missing package, or ran with different data under current package versions."""
    rec = j(CONTROL / "fresh_environment.json")
    tested = [rec[k] for k in labels if k in rec]
    out = {"reproduced_runs": len(labels), "tested": len(tested),
           **{c: tested.count(c) for c in ("rebuilt", "missing_package", "output_differs", "other")}}
    out["failed"] = out["tested"] - out["rebuilt"]
    return out


def first_attempts() -> dict:
    """The first attempts of the 45 contract and the 45 control runs, the contract products after the revision loop
    (from the evaluation reports, and from the release gate's report for the products it failed), and the control code
    in a fresh environment."""
    runs = load_runs()
    contract = {k: v for k, v in runs.items() if k.startswith("rt2_")}
    control = {k: v for k, v in runs.items() if k.startswith("rt1_")}
    gate = {k: v for k, v in j(CONTRACT / "release_gate_revisions.json").items() if v["revised"]}
    loop = {f"rt2_{v['case']}_{k.rsplit('_', 1)[1]}": v for k, v in j(LOOP / "sessions.json").items()}

    def after(k: str, v: dict) -> tuple[bool, bool]:
        """(author level, every reproducibility check) of the released product of a contract run."""
        if k in loop:
            f, s = loop[k]["final"], loop[k]["levels"][loop[k]["released"] - 1]
            regen = (f.get("regeneration_test") or {}).get("changed_support", "")
            return (s >= AUTHOR_LEVEL, f["checks"]["full_reproduction"]["ok"]
                    and str(loop[k]["portable"]["status"]).startswith("ok") and str(regen).startswith("ok"))
        checks = all(v[m] for m in ("reproduced", "regenerable")) and \
            (bool(v["executable"]) or k in gate) and (bool(v["portable"]) or (k in gate and gate[k]["portable"]))
        return v["score"] >= AUTHOR_LEVEL, checks
    contract_measures = ("reproduced", "executable", "regenerable", "environment_record", "portable")
    control_measures = ("reproduced", "regenerable", "environment_record")
    by_contract = _per_dataset(contract, contract_measures)
    by_control = _per_dataset(control, control_measures)
    assert all(x["runs"] == 3 for x in (*by_contract.values(), *by_control.values()))

    def totals(rs: dict, measures: tuple, by: dict) -> dict:
        return {"runs": len(rs), **{m: sum(bool(v[m]) for v in rs.values()) for m in measures},
                "author_level": sum(v["score"] >= AUTHOR_LEVEL for v in rs.values()),
                "datasets": len(by), "datasets_regenerable_all": sum(x["regenerable"] == x["runs"] for x in by.values())}
    out = {"contract": totals(contract, contract_measures, by_contract),
           "control": totals(control, control_measures, by_control)}
    # a complete product is at author level, reruns, and is executable, portable and regenerable
    out["contract"]["complete"] = sum(v["score"] >= AUTHOR_LEVEL and
                                      all(v[m] for m in ("reproduced", "executable", "portable", "regenerable"))
                                      for v in contract.values())
    final = [after(k, v) for k, v in contract.items()]
    out["contract"]["after_revision"] = {"author_level": sum(a for a, _ in final), "every_check": sum(c for _, c in final)}
    out["control_fresh_environment"] = _fresh_environment([k for k, v in control.items() if v["reproduced"]])
    out["per_dataset"] = {c: {"contract": by_contract[c], "control": by_control[c]} for c in by_contract}
    return out


def cost() -> dict:
    """Median input tokens of a session up to its first attempt (run 1 of each dataset)."""
    out = {}
    for name, d in (("control", CONTROL), ("contract", CONTRACT)):
        s = j(d / "cost.json")["summary"]
        out[name] = {"sessions": s["sessions"],
                     "median_input_mtokens": round(s["median_input_tokens"] / 1e6, 2)}
    return out


def decisions() -> dict:
    """Method decisions recorded by the contract product of run 1 of each dataset, released version (for a run revised
    in the revision loop, the product it released)."""
    first, released = j(CONTRACT / "decisions.json"), j(LOOP / "decisions.json")
    return {c: len(released.get(f"lc_{c}_1", first[f"rt2_{c}_1"])) for c in CASES}


def article_calibration() -> dict:
    """Corrections made to the 15 articles before the experiments (data/article_calibration.json)."""
    return j(REPRODUCTION / "data" / "article_calibration.json")


def method_descriptions() -> dict:
    """Three runs from an expert's step-by-step method description in place of the article, for the four datasets
    with a contract run below author level; the contract runs' scores beside them."""
    md, contract = j(LOOP / "method_descriptions.json"), load_runs()
    measures = ("executable", "regenerable", "reproduced", "portable")
    out = {}
    for label, r in md.items():
        out.setdefault(r["case"], {"runs": {}})["runs"][label] = {m: r[m] for m in (*measures, "score")}
    for case, x in out.items():
        rs = x["runs"].values()
        x.update({"contract_scores": [contract[f"rt2_{case}_{k}"]["score"] for k in (1, 2, 3)],
                  "author_level": sum(r["score"] >= AUTHOR_LEVEL for r in rs), **{m: sum(r[m] for r in rs) for m in measures}})
    summary = {"datasets": len(out), "runs": sum(len(r["runs"]) for r in out.values()),
               **{m: sum(r[m] for r in out.values()) for m in ("author_level", *measures)},
               "contract_author_level": sum(x >= AUTHOR_LEVEL for r in out.values() for x in r["contract_scores"])}
    return {"datasets": out, "summary": summary}


def failures() -> dict:
    """What the control constructions that did not regenerate fixed in their code, and the cause of each contract run
    below author level. The lists of runs are checked against the per-run measures."""
    control, contract, runs = j(CONTROL / "not_regenerable.json"), j(LOOP / "failure_causes.json"), load_runs()
    assert {x["run"] for x in control} == {k for k, v in runs.items() if k.startswith("rt1_") and not v["regenerable"]}
    assert {x["run"] for x in contract} == \
        {k for k, v in runs.items() if k.startswith("rt2_") and v["score"] < AUTHOR_LEVEL}
    by_category = {name: sum(x["cause"] == name for x in contract) for name in FAILURE_CATEGORIES}
    mechanisms = ("grid_size", "extent", "count", "input_hash", "absolute_path", "output_layout", "aggregation_rule")
    return {"control_not_regenerable": {
                "constructions": len(control),
                "by_mechanism": {m: sum(x["fixed_in_code"] == m for x in control) for m in mechanisms},
                # the size, extent or identity of the input fixed in the code (behind the absolute paths too)
                "input_fixed": sum(x["fixed_in_code"] in mechanisms[:5] for x in control)},
            "contract_below_author_level": {
                "runs": len(contract), "by_category": by_category,
                "contract_platform_or_evaluation": sum(by_category[k] for k in FAILURE_CATEGORIES[2:5])}}


def md_reproduction(o: dict) -> list[str]:
    ct, cn = o["contract"], o["control"]
    row = lambda label, m: f"| {label} | {ct[m]}/{ct['runs']} | {cn[m]}/{cn['runs']} |" if m in cn else \
        f"| {label} | {ct[m]}/{ct['runs']} | — |"   # noqa: E731
    pd_ = o["per_dataset"]
    rng = lambda x: f"{x['score_min']}–{x['score_max']}" if x["score_min"] != x["score_max"] else f"{x['score_min']}"  # noqa: E731
    fe = o["control_fresh_environment"]
    return ["## First attempts (three runs per dataset)", "",
            "| Measure | Product contract | Control |", "| --- | ---: | ---: |",
            row("Author level (score >= 0.6)", "author_level"), row("Reruns on the complete input", "reproduced"),
            row("Executable", "executable"), row("Portable", "portable"), row("Regenerable", "regenerable"),
            row("Environment recorded", "environment_record"), row("Complete product (author level and every reproducibility check)", "complete"),
            f"| Datasets regenerable in all three runs | {ct['datasets_regenerable_all']}/{ct['datasets']} | "
            f"{cn['datasets_regenerable_all']}/{cn['datasets']} |",
            f"| After the revision loop: author level | {ct['after_revision']['author_level']}/{ct['runs']} | — |",
            f"| After the revision loop: every reproducibility check | {ct['after_revision']['every_check']}/{ct['runs']} | — |", "",
            f"Control code that reran, in a fresh environment inferred from its imports: {fe['rebuilt']} of "
            f"{fe['tested']} rebuilt, {fe['missing_package']} failed for a missing package, {fe['output_differs']} gave "
            f"different data, {fe['other']} failed otherwise.", "",
            "## Per dataset", "",
            "| Dataset | Contract: executable / regenerable / portable | Contract scores | Control: regenerable / "
            "environment | Control scores |", "| --- | ---: | ---: | ---: | ---: |",
            *[f"| {c} | {x['contract']['executable']} / {x['contract']['regenerable']} / {x['contract']['portable']} | "
              f"{rng(x['contract'])} | {x['control']['regenerable']} / {x['control']['environment_record']} | "
              f"{rng(x['control'])} |" for c, x in pd_.items()]]


def md_control(o: dict) -> list[str]:
    return ["## Cost up to the first attempt (run 1 of each dataset)", "",
            "| Condition | Sessions | Median input tokens (M) |", "| --- | ---: | ---: |",
            *[f"| {k} | {v['sessions']} | {v['median_input_mtokens']} |"
              for k, v in o["cost"].items()]]


def md_contract(o: dict) -> list[str]:
    ac = o["article_calibration"]
    return ["## Decisions recorded (run 1 of each dataset, released version)", "",
            "| Dataset | Decisions |", "| --- | ---: |", *[f"| {c} | {n} |" for c, n in o["decisions_recorded"].items()],
            "", "## Calibration of the articles", "",
            f"{ac['conversion_fixes']} conversion errors corrected in {ac['articles']} articles; {ac['figures_transcribed']} "
            f"figures transcribed in {ac['articles_with_figures_transcribed']} articles; supplements appended for "
            f"{ac['articles_with_supplement']} articles; {ac['method_errors']} method errors corrected in "
            f"{ac['articles_with_method_errors']} articles."]


def md_method_descriptions(o: dict) -> list[str]:
    s = o["method_descriptions"]["summary"]
    return ["## Runs from the method descriptions (three per dataset)", "",
            "| Dataset | Contract scores | Method-description scores | Author level | Executable | Regenerable | "
            "Reruns | Portable |", "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |",
            *[f"| {c} | {', '.join(str(x) for x in r['contract_scores'])} | "
              f"{', '.join(str(x['score']) for x in r['runs'].values())} | {r['author_level']}/3 | {r['executable']}/3 | "
              f"{r['regenerable']}/3 | {r['reproduced']}/3 | {r['portable']}/3 |"
              for c, r in o["method_descriptions"]["datasets"].items()], "",
            f"Author level: {s['author_level']} of {s['runs']} runs (contract runs on the same datasets: "
            f"{s['contract_author_level']} of {s['runs']})."]


def md_failures(o: dict) -> list[str]:
    f = o["failures"]
    c, t = f["control_not_regenerable"], f["contract_below_author_level"]
    return [f"## Control constructions that did not regenerate ({c['constructions']}; input fixed in the code: "
            f"{c['input_fixed']})", "", "| Fixed in the code | Constructions |", "| --- | ---: |",
            *[f"| {m.replace('_', ' ')} | {n} |" for m, n in c["by_mechanism"].items()], "",
            f"## Contract runs below author level ({t['runs']})", "", "| Category | Runs |", "| --- | ---: |",
            *[f"| {k.replace('_', ' ')} | {n} |" for k, n in t["by_category"].items()]]


def numbers() -> dict:
    reps = first_attempts()
    return {**{k: reps[k] for k in ("contract", "control", "control_fresh_environment", "per_dataset")},
            "cost": cost(), "decisions_recorded": decisions(), "article_calibration": article_calibration(),
            "method_descriptions": method_descriptions(), "failures": failures()}


def tables(o: dict) -> list[str]:
    return [*md_reproduction(o), "", *md_control(o), "", *md_contract(o), "", *md_method_descriptions(o), "",
            *md_failures(o)]

