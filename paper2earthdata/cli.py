"""The ``paper2earthdata`` command.

    paper2earthdata init    <dir> --article FILE --input DIR [--task FILE] [--link]
    paper2earthdata agent   <dir> [--task TEXT] [--review] [--no-sandbox]
    paper2earthdata check   <product> [--input DIR] [--python PY] [--fresh] [--json]
    paper2earthdata release <product> --input DIR --name NAME [--version V] [--description TEXT] [--python PY] [--no-fresh]
    paper2earthdata run     <product> --input DIR --output DIR [--params FILE] [--sample] [--python PY]
    paper2earthdata serve   <products dir> [--state DIR] [--input ID=DIR] [--python PY]
    paper2earthdata guide   <product> --out DIR [--name NAME]

``init`` prepares a working folder for a coding agent (article, inputs, the contract kit and the task in
``AGENTS.md``); ``agent`` runs the coding agent of config.yaml in such a folder; ``check`` assigns a product its level (L0-L4) without writing anything; ``release`` runs the same
checks and writes ``manifest.json``; ``run`` reruns a product's workflow on new input; ``serve`` serves products over
the Model Context Protocol; ``guide`` compiles a product into a method guide.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
DEFAULT_TASK = "The dataset described in the article, at the coverage and resolution it states."


def init(a) -> int:
    from .contract.kit import write_contract_kit
    root = Path(a.dir)
    if root.exists() and any(root.iterdir()):
        sys.exit(f"{root} is not empty")
    article, inputs = Path(a.article), Path(a.input)
    if not article.is_file() or not inputs.is_dir():
        sys.exit("--article must be a file and --input a directory")
    (root / "input").mkdir(parents=True)
    for src in sorted(inputs.iterdir()):
        dst = root / "input" / src.name
        if a.link:
            dst.symlink_to(src.resolve())
        elif src.is_dir():
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
    name = "article" + "".join(article.suffixes)
    shutil.copy2(article, root / "input" / name)
    write_contract_kit(root / "contract")
    (root / "output").mkdir()
    task = Path(a.task).read_text().strip() if a.task else DEFAULT_TASK
    text = (PACKAGE / "contract" / "AGENTS.md").read_text().replace("{article}", name).replace("{task}", task)
    if a.evaluate:   # the evaluation loop: ./evaluate asks the evaluation service, which runs outside this folder
        from .evaluation.score import settings
        from .evaluation.service import instructions
        s = settings()
        text = text.rstrip() + "\n\n" + instructions(s["author_level"])
        shutil.copy2(PACKAGE / "evaluation" / "client.py", root / "evaluate")
        (root / "evaluate").chmod(0o755)
    (root / "AGENTS.md").write_text(text)
    (root / "CLAUDE.md").write_text("@AGENTS.md\n")
    print(f"{root}: open it with a coding agent (the task is in AGENTS.md), or run: paper2earthdata agent {root}")
    return 0


def agent(a) -> int:
    from .agent import TASK, run
    return run(a.dir, a.task or TASK, "review_agent" if a.review else "agent", False if a.no_sandbox else None)


def _report(r: dict) -> None:
    print(f"level {r['level']}" + (f"  (next level blocked by: {r['blocking']})" if r["blocking"] else ""))
    for k, c in r["checks"].items():
        status = ("PASS" if c["ok"] else "note" if c["level"] == "info"
                  else "skip" if c["reason"].endswith("not run") else "FAIL")   # e.g. L4 without --fresh
        print(f"  {status}  [{c['level']}] {k:24} {c['reason']}")


def evaluate(a) -> int:
    from .evaluation.score import score, settings, summary, text
    level = settings()["author_level"]
    summ = summary(score(a.product, a.evaluator, a.reference, a.python), level)
    from .evaluation.regeneration import changed_inputs, test
    if changed_inputs(a.evaluator) and not a.no_regeneration:
        summ["regeneration"] = test(a.product, a.evaluator, a.python)
    if a.json:
        print(json.dumps(summ, indent=1))
    else:
        print("\n".join(text(summ, level)))
        for r in summ.get("regeneration", []):
            print(f"regeneration {r['name']} ({r['kind']}): {'passed' if r['passed'] else 'FAILED'}, {r['reason']}")
    return 0 if summ["author_level"] and all(r["passed"] for r in summ.get("regeneration", [])) else 1


def evaluator(a) -> int:
    from .evaluation import generation
    if a.action == "init":
        root = generation.init(a.dir, a.article, a.task, a.input, a.reference, a.link)
        print(f"{root}: open it with a coding agent, or run: paper2earthdata agent {root}\n"
              f"It writes the evaluator into output/evaluator/. Then:\n"
              f"  paper2earthdata evaluator review {root} --out <review folder>   # a second agent reviews it")
    elif a.action == "review":
        root = generation.review(a.dir, a.out)
        print(f"{root}: open it with a second coding agent, or run: paper2earthdata agent {root} --review\n"
              f"It corrects output/evaluator/ and writes output/FINDINGS.md.\n"
              f"Check the result against {generation.HERE / 'templates' / 'CHECKLIST.md'}, then test it:\n"
              f"  paper2earthdata evaluator test {root}/output/evaluator --base <a product known to be right>")
    else:
        from .evaluation import testing
        from .evaluation.score import settings
        res = testing.run(a.dir, a.base, a.python, settings()["author_level"])
        print(json.dumps(res, indent=1) if a.json else "\n".join(testing.text(res)))
        return 0 if res["passed"] else 1
    return 0


def evaluation_service(a) -> int:
    from .evaluation.service import serve
    serve(a.workspace, a.evaluator, a.reference, a.state, a.python, a.max_calls)
    return 0


def check(a) -> int:
    from .check.validate import validate_product
    r = validate_product(a.product, a.input, a.python, independent=a.fresh)
    print(json.dumps(r, indent=1)) if a.json else _report(r)
    return 0 if r["level"] in ("L3", "L4") else 1


def release(a) -> int:
    from .check.release import release_gate
    r = release_gate(a.product, a.input, a.python, name=a.name, version=a.version,
                     description=a.description, independent=not a.no_fresh)
    _report(r)
    print(f"wrote {r['manifest']}")
    return 0


def run(a) -> int:
    cmd = [a.python, str(Path(a.product) / "workflow" / "run.py"), "--input", str(a.input), "--output", str(a.output)]
    if a.params:
        cmd += ["--params", str(a.params)]
    if a.sample:
        cmd.append("--sample")
    return subprocess.call(cmd)


def serve(a) -> int:
    from .server.mcp_server import main as server
    argv = ["--root", str(a.products), "--state", str(a.state), "--python", a.python]
    for x in a.input:
        argv += ["--input", x]
    server(argv)
    return 0


def guide(a) -> int:
    from .guides.generate import build
    skill = build(a.product, a.out, a.name)
    print(f"{skill}: fill the <!-- FILL --> markers (see paper2earthdata/guides/SKILL.md), then check it with\n"
          f"  python -m paper2earthdata.guides.check {skill}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="paper2earthdata", description="Executable data products from dataset articles.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    python = {"default": sys.executable, "help": "interpreter that runs the product's workflow (default: this one)"}

    p = sub.add_parser("init", help="prepare a working folder for a coding agent")
    p.add_argument("dir")
    p.add_argument("--article", required=True, help="the dataset article (PDF, Markdown or text)")
    p.add_argument("--input", required=True, help="folder with the input data the article describes")
    p.add_argument("--task", help="text file describing the dataset to build (default: the one in the article)")
    p.add_argument("--link", action="store_true", help="link the inputs instead of copying them")
    p.add_argument("--evaluate", action="store_true",
                   help="add the evaluation loop: ./evaluate in the folder, answered by evaluation-service")
    p.set_defaults(fn=init)

    p = sub.add_parser("agent", help="run the coding agent of config.yaml in a folder prepared with init")
    p.add_argument("dir", type=Path)
    p.add_argument("--task", help='what the agent is asked (default: "Carry out AGENTS.md.")')
    p.add_argument("--review", action="store_true",
                   help="run the review_agent of config.yaml, for a folder prepared with evaluator review")
    p.add_argument("--no-sandbox", action="store_true",
                   help="run the agent without the sandbox (by default it sees only its folder; see config.yaml)")
    p.set_defaults(fn=agent)

    p = sub.add_parser("check", help="assign a product its level (L0-L4); writes nothing")
    p.add_argument("product", type=Path)
    p.add_argument("--input", type=Path, help="the full input, for the rerun (without it: at most L2)")
    p.add_argument("--python", **python)
    p.add_argument("--fresh", action="store_true", help="also rebuild in a fresh conda environment (L4)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=check)

    p = sub.add_parser("release", help="check a product and write its manifest.json")
    p.add_argument("product", type=Path)
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--version", default="1.0.0")
    p.add_argument("--description", default="", help="one line on what the product holds")
    p.add_argument("--python", **python)
    p.add_argument("--no-fresh", action="store_true", help="skip the fresh-environment rebuild (level at most L3)")
    p.set_defaults(fn=release)

    p = sub.add_parser("evaluate", help="score a product against the published dataset with an evaluator")
    p.add_argument("product", type=Path)
    p.add_argument("--evaluator", type=Path, required=True, help="folder with evaluate.py and reference/")
    p.add_argument("--reference", type=Path, help="reference data (default: <evaluator>/reference)")
    p.add_argument("--python", **python)
    p.add_argument("--json", action="store_true")
    p.add_argument("--no-regeneration", action="store_true", help="skip the rerun on the evaluator's changed inputs")
    p.set_defaults(fn=evaluate)

    p = sub.add_parser("evaluator", help="write, review and test an evaluator of a dataset")
    p.add_argument("action", choices=("init", "review", "test"),
                   help="init: a folder for the agent that writes it; review: a folder for a second agent; "
                        "test: the tests C1-C5 on a base product")
    p.add_argument("dir", type=Path, help="init: the new folder; review: the init folder; test: the evaluator")
    p.add_argument("--article", help="init: the dataset article")
    p.add_argument("--task", help="init: the task text of the products to evaluate")
    p.add_argument("--input", help="init: the input data of the task")
    p.add_argument("--reference", type=Path, help="init: reference data, described in reference.json")
    p.add_argument("--link", action="store_true", help="init: link the input data instead of copying them")
    p.add_argument("--out", type=Path, help="review: the new folder")
    p.add_argument("--base", type=Path, help="test: a product known to be right (at author level)")
    p.add_argument("--python", **python)
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=evaluator)

    p = sub.add_parser("evaluation-service", help="answer the ./evaluate requests of an agent's working folder")
    p.add_argument("workspace", type=Path, help="the folder prepared with init --evaluate")
    p.add_argument("--evaluator", type=Path, required=True, help="folder with evaluate.py and reference/")
    p.add_argument("--reference", type=Path, help="reference data (default: <evaluator>/reference)")
    p.add_argument("--state", type=Path, help="calls and product copies (default: <workspace>.evaluation/)")
    p.add_argument("--max-calls", type=int, help="evaluations allowed (default: config.yaml, else 5)")
    p.add_argument("--python", **python)
    p.set_defaults(fn=evaluation_service)

    p = sub.add_parser("run", help="rerun a product's workflow on new input")
    p.add_argument("product", type=Path)
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--params", type=Path, help="JSON file with parameter overrides")
    p.add_argument("--sample", action="store_true", help="run on the product's sample input and check the result")
    p.add_argument("--python", **python)
    p.set_defaults(fn=run)

    p = sub.add_parser("serve", help="serve products over the Model Context Protocol (stdio)")
    p.add_argument("products", type=Path, help="folder searched for products")
    p.add_argument("--state", type=Path, default=Path("paper2earthdata-state"), help="folder for jobs and logs")
    p.add_argument("--input", action="append", default=[], metavar="PRODUCT_ID=DIR", help="a product's full input")
    p.add_argument("--python", **python)
    p.set_defaults(fn=serve)

    p = sub.add_parser("guide", help="compile a product into a method guide")
    p.add_argument("product", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--name")
    p.set_defaults(fn=guide)

    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
