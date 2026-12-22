# Paper2EarthData

Code and data accompanying the paper *AI agents turn Earth science dataset papers into executable data products*.

Paper2EarthData turns a published Earth-science dataset into an executable data product: the data together with the workflow that produces them, its software environment and its validation records, under a set of reproducibility rules (the product contract). A general coding agent builds the product from the dataset article and its input data and revises it until the checks pass. Verified products can be called through the Model Context Protocol (MCP) to extend a dataset, or compiled into method guides to build a new one.

## Quick start

```bash
pip install -e ".[data]"
paper2earthdata check examples/01_paper2earthdata_case/product --input examples/01_paper2earthdata_case/input/data
```

The check reruns the example product (daily snow water equivalent at Kühtai) from its input and reports its level (L3) in about ten seconds. [`examples/01_paper2earthdata_case/`](../examples/01_paper2earthdata_case/README.md) walks through every step, from the dataset paper and its data to the product: `bash examples/01_paper2earthdata_case/run.sh` runs the steps on the delivered product, and `run.sh --build` first lets the coding agent of `config.yaml` build a new product in its sandbox.

## Commands

| Command | What it does |
| --- | --- |
| `paper2earthdata init DIR --article FILE --input DIR` | Prepares a working folder for a coding agent: the article, the inputs, the contract and the task (`AGENTS.md`); `--evaluate` adds the evaluation loop (`./evaluate`) |
| `paper2earthdata agent DIR` | Runs the coding agent of `config.yaml` (Codex or Claude Code, signed in by subscription or with the API key in `.env`, as `agent.auth` says) in a folder prepared with `init` or `evaluator init`, until it is done; `--review` runs the `review_agent` in a folder prepared with `evaluator review`; the agent runs in a sandbox that sees only its folder (`--no-sandbox` to run it without) |
| `paper2earthdata check PRODUCT --input DIR` | Assigns the product its level (L0–L4) without writing anything; `--fresh` adds the rebuild in a fresh conda environment (L4) |
| `paper2earthdata release PRODUCT --input DIR --name NAME` | Runs the same checks and writes `manifest.json` |
| `paper2earthdata evaluate PRODUCT --evaluator DIR` | Scores the product's data with an evaluator of the dataset (author level: 0.6) and reruns the workflow on its changed inputs |
| `paper2earthdata evaluation-service DIR --evaluator DIR` | Answers the `./evaluate` requests of an agent's folder prepared with `init --evaluate`: checks, scores and reports, up to `evaluation.max_calls` times |
| `paper2earthdata evaluator init DIR --article FILE --task FILE --input DIR --reference DIR` | Prepares a working folder for an agent that writes an evaluator; `evaluator review` prepares one for a second agent that reviews it; `evaluator test EVALUATOR --base PRODUCT` runs the tests C1–C5 |
| `paper2earthdata run PRODUCT --input DIR --output DIR` | Reruns the workflow on new input of the same kind |
| `paper2earthdata serve DIR` | Serves the products in `DIR` over MCP (`pip install -e ".[server]"`) |
| `paper2earthdata guide PRODUCT --out DIR` | Compiles the product into a method guide |

The contract is described in [`paper2earthdata/contract/README.md`](../paper2earthdata/contract/README.md).

## Repository

| Path | Content |
| --- | --- |
| `paper2earthdata/` | The library and the command: the launch of the coding agent in its sandbox (`agent.py`, `landlock.py`), the product contract given to an agent (`contract/`), the checks and release gate (`check/`), the evaluation and the evaluation loop (`evaluation/`), the use of products (`products/`), the MCP server (`server/`) and the method-guide generator (`guides/`) |
| `examples/00_paper/` | The experiments of the paper: their data and code ([Reproducing the paper](reproduce.md)) |
| `examples/00_paper/cases/` | The 18 datasets of the paper: settings, task text, hand-written and generated evaluators, method guide ([Datasets](cases.md)) |
| `examples/01_paper2earthdata_case/` | One dataset step by step: the paper and data given to the agent (`input/`), the evaluator kept from it (`evaluation/`), the commands (`run.sh`; `--build`: the agent builds a new product) and a product built from them (`product/`) |
| `examples/02_evaluator_generation/` | An evaluator for the same dataset step by step: what the writing agent is given (`input/`: the paper, the task, the data and the reference data), the evaluator written, reviewed and checked with the review's findings and the checklist (`output/`) and the commands (`run.sh`; `--build`: two agents write and review a new evaluator) |

## Pages

- [Website](https://liufeng2317.github.io/Paper2EarthData/) (`docs/website.html`)
- [Datasets](cases.md)
- [Reproducing the paper](reproduce.md)
