"""The numbers of the survey of dataset papers, from data/ (run by examples.00_paper.common.final_numbers)."""
from __future__ import annotations

from pathlib import Path

from ...common.numbers import EXPERIMENTS, ci, j, pct, read_rows, wilson


CORPUS = EXPERIMENTS / "1_paper_survey"
CODE_LINKS = CORPUS / "data"                               # code_links_<journal>.tsv: every paper's code links classified
CODE_STRICT = "code files at best link"                     # strict count: construction code seen at a link that opens
PRINCIPLES = CORPUS / "data" / "principles_audit.tsv"      # audit of the construction principles (40 ESSD papers)
AUDIT_100 = CORPUS / "data" / "audit_estimates.json"       # estimates from the audits of 100 papers per stratum (audit_labels.tsv)
PERIODS = {"2009-2015": (2009, 2015), "2016-2019": (2016, 2019), "2020-2022": (2020, 2022), "2023-2026": (2023, 2026)}


def code_links() -> dict:
    """Construction code by the strict count, per journal and both together: the paper's classification is construction
    code and code files were seen at the link it gives, a link that still opens."""
    out, both = {}, []
    for key, name in (("essd", "ESSD"), ("scidata", "Scientific Data")):
        rows = read_rows(CODE_LINKS / f"code_links_{key}.tsv", delimiter="\t")
        code = lambda r: r["verdict"] == "construction" and r["verdict_basis"] == CODE_STRICT   # noqa: E731
        env = lambda r: code(r) and r["best_link_env_file"] == "True"                          # noqa: E731

        def share(sub, f):
            k = sum(1 for r in sub if f(r))
            return {"count": k, "n": len(sub), "fraction": round(k / len(sub), 4), "ci95": wilson(k, len(sub))}
        out[key] = {"journal": name, "papers": len(rows), "construction_code": share(rows, code),
                    "construction_code_and_environment_file": share(rows, env),
                    "construction_code_by_period": {p: share([r for r in rows if a <= int(r["year"]) <= b], code)
                                                    for p, (a, b) in PERIODS.items()}}
        both.append(out[key]["construction_code"])
    k, n = sum(x["count"] for x in both), sum(x["n"] for x in both)
    out["both"] = {"papers": n, "construction_code": {"count": k, "n": n, "fraction": round(k / n, 4),
                                                      "ci95": wilson(k, n)}}
    return out


def audits() -> dict:
    """Estimates from the audits of 100 papers per stratum (construction code corrected by the audit of the strict
    count, update demand, inputs, updates with code), and the counts of the code audit."""
    a = j(AUDIT_100)
    keep = lambda x: {k: x[k] for k in ("estimate", "ci95")}   # noqa: E731
    out = {k: {journal: keep(a[k][journal]) for journal in ("essd", "scidata", "both")}
           for k in ("construction_code", "update_demand", "inputs_all_obtainable", "updates_with_code",
                     "updated_with_code_of_updated")}
    out["code_audit"] = {journal: {m: {k: a["code_audit"][journal][m][k] for k in ("k", "n")}
                                   for m in ("precision", "missed")} for journal in ("essd", "scidata")}
    return out


def principles() -> dict:
    """Share of the audited ESSD papers that follow each construction principle."""
    rows = read_rows(PRINCIPLES, delimiter="\t")
    names = ("defined_product", "staged_construction", "checks_separate_from_validation")
    return {"audited_papers": len(rows), **{n: round(sum(r[n] == "True" for r in rows) / len(rows), 4) for n in names}}


def md_corpus(o: dict) -> list[str]:
    cl, a, pr = o["code_links_strict"], o["audit_100"], o["principles"]
    cell = lambda x: f"{pct(x['fraction'])} ({ci(x['ci95'])})"   # noqa: E731
    est = lambda x: f"{pct(x['estimate'])} ({ci(x['ci95'])})"   # noqa: E731
    return ["## Construction code, strict count (all papers of both journals)", "",
            f"| Measure | ESSD (n = {cl['essd']['papers']:,}) | Scientific Data (n = {cl['scidata']['papers']:,}) |"
            f" Both (n = {cl['both']['papers']:,}) |", "| --- | ---: | ---: | ---: |",
            f"| Construction code | {cell(cl['essd']['construction_code'])} | {cell(cl['scidata']['construction_code'])} | "
            f"{cell(cl['both']['construction_code'])} |",
            *[f"| ... {p} | {cell(cl['essd']['construction_code_by_period'][p])} | "
              f"{cell(cl['scidata']['construction_code_by_period'][p])} | |" for p in PERIODS],
            f"| Construction code and an environment file | {cell(cl['essd']['construction_code_and_environment_file'])} | "
            f"{cell(cl['scidata']['construction_code_and_environment_file'])} | |", "",
            "## Audits of 100 papers per stratum", "",
            "| Measure | ESSD | Scientific Data | Both |", "| --- | ---: | ---: | ---: |",
            *[f"| {label} | {est(a[k]['essd'])} | {est(a[k]['scidata'])} | {est(a[k]['both'])} |"
              for k, label in (("construction_code", "Construction code (strict count, corrected by the audit)"),
                               ("update_demand", "Updated, extended or ongoing"),
                               ("inputs_all_obtainable", "All inputs obtainable"),
                               ("updates_with_code", "Updated, with construction code"),
                               ("updated_with_code_of_updated", "Construction code, of the updated"))],
            *[f"| Strict count: {label} | {a['code_audit']['essd'][m]['k']}/{a['code_audit']['essd'][m]['n']} | "
              f"{a['code_audit']['scidata'][m]['k']}/{a['code_audit']['scidata'][m]['n']} | |"
              for m, label in (("precision", "counted papers with construction code"),
                               ("missed", "uncounted papers with construction code"))], "",
            f"## Construction principles (audit of {pr['audited_papers']} ESSD papers)", "",
            "| Principle | Papers |", "| --- | ---: |",
            *[f"| {k.replace('_', ' ')} | {pct(v)} |" for k, v in pr.items() if k != "audited_papers"]]


def numbers() -> dict:
    return {"corpus": {"code_links_strict": code_links(), "audit_100": audits(), "principles": principles()}}


def tables(o: dict) -> list[str]:
    return md_corpus(o["corpus"])

