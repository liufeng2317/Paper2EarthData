"""The layered report of one evaluation call: a short text printed to the agent and the full
whitelisted JSON written next to it.

Whitelist: nested dicts, numbers, booleans and strings are kept; keys
naming a hash or a path, hexadecimal hash values and lists longer than 20 are dropped. The evaluators return
aggregates only, so nothing of the target's values remains.
"""
from __future__ import annotations

import re

from .config import AUTHOR_LEVEL, BUDGET, DIAGNOSIS_SECTIONS, REGEN_FROM_CALL

DROP_KEY = re.compile(r"sha|hash|path", re.I)
HEX = re.compile(r"[0-9a-fA-F]{32,}")
MAX_LIST = 20

HINTS = {
    "rebuild": "most likely the output contract (layout, path helper, parameters, environment) or the input data",
    "environment": "the output contract: a package or version the platform's channels do not provide",
    "copy": "a declared input or data file that is not built from the prepared inputs",
    "alignment": "most likely the output contract (file names, variables, units, format) or the input data",
    "science": "the reproduction method, a mismatch between the article and the published product, or the input data",
    "regeneration": "most likely the output contract (sizes, extents or identities of the input written into the code)",
}


def whitelist(x):
    if isinstance(x, dict):
        return {k: whitelist(v) for k, v in x.items() if not DROP_KEY.search(str(k))
                and not (isinstance(v, str) and HEX.fullmatch(v))
                and not (isinstance(v, list) and len(v) > MAX_LIST)}
    if isinstance(x, list):
        return [whitelist(v) for v in x if not (isinstance(v, str) and HEX.fullmatch(v))]
    return x


def _compact(node: dict, limit: int = 500) -> str:
    """What an entry checked and found: its fields other than the verdict, as short JSON (numbers rounded)."""
    def rnd(v):
        if isinstance(v, float):
            return round(v, 4)
        if isinstance(v, dict):
            return {k: rnd(w) for k, w in v.items()}
        if isinstance(v, list):
            return [rnd(w) for w in v]
        return v
    import json
    body = {k: rnd(v) for k, v in node.items() if k not in ("passed", "reasons", "reason_codes")}
    t = json.dumps(body, default=str)
    return t if len(t) <= limit else t[:limit] + " ..."


def failing(x, path: str = "", out: list | None = None) -> list[str]:
    """Every entry marked "passed": false: its path, its reasons where given, and what it checked and found."""
    out = [] if out is None else out
    if isinstance(x, dict):
        if x.get("passed") is False:
            r = x.get("reasons") or x.get("reason_codes")
            detail = _compact(x)
            out.append(path.lstrip(".") + (f" — {', '.join(map(str, r))}" if r else "")
                       + (f"\n      {detail}" if detail not in ("{}", "") else ""))
        for k, v in x.items():
            failing(v, f"{path}.{k}", out)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            name = v.get("stage") if isinstance(v, dict) and v.get("stage") else str(i)
            failing(v, f"{path}[{name}]", out)
    return out


def _status(ok) -> str:
    return "PASSED" if ok else ("NOT RUN" if ok is None else "FAILED")


def text(rec: dict) -> str:
    k, L = rec["call"], rec["layers"]
    phase = "regeneration (author level reached)" if rec.get("author_level_reached") else "reproduction"
    lines = [f"EVALUATION REPORT — call {k} of {BUDGET}; phase: {phase}; calls left after this one: {BUDGET - k}", ""]

    g = L["rebuild"]
    lines.append(f"Layer 1 rebuild (release gate, rerun from the declared inputs alone): {_status(g.get('ok'))}")
    for name, c in (g.get("checks") or {}).items():
        if name == "independent_environment":
            lines.append("  - independent_environment: not run in this call (built and checked once, at the final check)")
        else:
            lines.append(f"  - {name}: {'ok' if c['ok'] else 'FAILED'} ({c['level']}): {c['reason'][:600]}")
    if g.get("error"):
        lines.append(f"  {g['error']}")
    if not g.get("ok"):
        lines.append(f"  Hint: {HINTS['rebuild']}.")

    e = L.get("environment")
    if e:
        lines += ["", f"Environment (workflow/environment.yml solved on this platform, Python at major.minor, nothing "
                      f"installed): {_status(e.get('ok'))}" + (" — the machine failed, not your product" if e.get("ok") is None else "")]
        if e.get("ok") is False:
            lines += [f"  {e.get('detail', '')[-800:]}", f"  Hint: {HINTS['environment']}."]

    c = L.get("copy") or {}
    lines += ["", f"Copy check: {_status(c.get('ok'))}"]
    for x in c.get("problems", []):
        lines.append(f"  - {x}")

    a = L.get("alignment") or {}
    lines += ["", f"Layer 2 alignment with the target: {_status(a.get('ok'))}"]
    if a.get("ok") is not None:
        lines.append(f"  evaluator status: {a.get('status')}; files the evaluator needs but did not find: "
                     f"{a.get('missing_files') or 'none'}")
        if a.get("stderr"):
            lines.append(f"  evaluator error: {a['stderr'][-600:]}")
        if not a.get("ok"):
            lines.append(f"  Hint: {HINTS['alignment']}.")

    s = L.get("science") or {}
    lines += ["", f"Layer 3 scientific level: {s.get('score') if s else 'NOT RUN'}"
                  + (f" (author level is {AUTHOR_LEVEL}; evaluator level {s.get('level')})" if s else "")]
    if s.get("reasons"):
        lines.append(f"  Evaluator's reason codes: {', '.join(map(str, s['reasons']))}")
    if s.get("failing"):
        lines.append("  Not met:")
        lines += [f"  - {f}" for f in s["failing"][:40]]
        if len(s["failing"]) > 40:
            lines.append(f"  - ... {len(s['failing']) - 40} more in the full report")
    if s and (s.get("score") or 0) < AUTHOR_LEVEL:
        lines.append(f"  Hint: {HINTS['science']}.")
    if s:
        lines.append(f"  Full metrics (whitelisted evaluator output): .evaluate/responses/{rec['request']}.json")

    r = L.get("regeneration") or {}
    lines += ["", f"Layer 4 regeneration on changed input: "
                  + (_status(r.get("ok")) if r.get("run") else
                     f"not run in this call (runs once the level reaches {AUTHOR_LEVEL}, and from call {REGEN_FROM_CALL})")]
    if r.get("run"):
        lines.append(f"  status: {r.get('status')}")
        if r.get("expected"):
            lines.append(f"  expected: {r['expected']}")
        if r.get("detail"):
            lines.append(f"  detail: {r['detail']}")
        if not r.get("ok"):
            lines.append(f"  Hint: {HINTS['regeneration']}.")

    sections = DIAGNOSIS_SECTIONS if k >= 2 else DIAGNOSIS_SECTIONS[:-1]
    lines += ["", f"Before the next call write output/diagnosis/{k}.md (sections: {', '.join(sections)}); classify "
                  "each symptom as input data, reproduction method, article-dataset mismatch or output contract, and "
                  "change what that kind of problem requires (./evaluate --help)."]
    return "\n".join(lines) + "\n"


RULES = f"""How the evaluation works

- Each call evaluates your product as it is: output/deliverables. You may call it at most {BUDGET} times; a refused
  call is not counted. The product released is the evaluated version with the highest scientific level.
- Layers, in this order; a layer that fails stops the layers that depend on it:
  1 rebuild: the release gate reruns your construction from its declared inputs alone, without network;
  copy check: every declared input is in the prepared input folder, unchanged, and no data file is a copy of the target;
  2 alignment: the evaluator finds the files, variables and records it compares;
  3 scientific level: 0 to 1 against the target dataset, which you cannot see; {AUTHOR_LEVEL} is agreement at the level of
    the author's product; the report lists what is not met, by stage, station or variable;
  4 regeneration: your construction rerun on changed input; from the call at which the level reaches {AUTHOR_LEVEL}, and
    from call {REGEN_FROM_CALL} in any case. Raise the scientific level first; do not lower it to fix regeneration.
  Besides, each call solves workflow/environment.yml on this platform without installing it (Python is taken at
  major.minor); the fresh-environment rebuild itself is checked once, on the released version.
- Before each further call, write output/diagnosis/<k>.md for the previous call k, with the sections
  {', '.join(DIAGNOSIS_SECTIONS[:-1])} and, from call 2 on, {DIAGNOSIS_SECTIONS[-1]}; a call without it is refused.
  Symptoms: the layers, stages, criteria, stations or variables the report flags.
  Classification: for each symptom, one kind of problem, with your evidence:
    input data (files, variables, units, time zones, missing-value codes, coverage);
    reproduction method (a step of the article implemented differently);
    article-dataset mismatch (the article is followed faithfully but a systematic difference remains);
    output contract (layout, file names, formats, parameters, environment, regeneration).
  Changes: the files and stages you change, and for which symptom. Expected effect: which results should improve.
  Previous expectation: whether the expectation of the previous call was met, and if not, why.
- Change what the kind of problem requires: input reading and preparation for input data; the stage concerned for the
  method; the delivery for the output contract. Rebuild the product before the next call.
- Whatever the kind, when a change follows the evaluation rather than the article:
  where a step of the article cannot be carried out on these inputs, keep the step and make it depend on the inputs
  (carried out where the inputs support it, skipped and reported where they do not), with the article's settings, so
  that the product returns to the article's method on inputs that support it; do not remove the step;
  where the article allows more than one reading, declare the choice as a parameter whose value follows the
  evaluation, with the article's reading kept as an alternative value;
  in both cases, state in the decision's justification that the choice was made from the evaluation, and why
  (its source field stays one the contract allows, e.g. "agent").
"""
