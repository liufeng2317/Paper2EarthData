<h1 align="center">Paper2EarthData</h1>

<p align="center"><b>AI agents turn Earth science dataset papers into executable data products</b></p>

<p align="center">
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/python-%E2%89%A53.9-blue" alt="Python"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="License: MIT"></a>
  <a href="https://liufeng2317.github.io/Paper2EarthData/"><img src="https://img.shields.io/badge/docs-website-informational" alt="Website"></a>
  <a href="https://doi.org/10.5281/zenodo.25546066"><img src="https://img.shields.io/badge/DOI-10.5281%2Fzenodo.25546066-blue" alt="DOI 10.5281/zenodo.25546066"></a>
</p>

<p align="center">
  <a href="#overview">Overview</a> · <a href="#installation">Installation</a> · <a href="#quick-start">Quick start</a> · <a href="#usage">Usage</a> · <a href="#reproducing-the-paper">Reproducing the paper</a>
</p>

<p align="center">
  <img src="docs/assets/fig1.png" width="100%" alt="Paper2EarthData: a general AI agent builds an executable data product from a dataset article and its raw inputs, checked by a release gate, a regeneration test and a scientific evaluator">
</p>

<p align="center"><sub><b>Paper2EarthData.</b> <b>a</b>, A general AI agent reads a dataset article and its raw inputs and builds an executable data product under the product contract. Outside the agent's workspace, an evaluation service runs the release gate, the regeneration test and a scientific evaluator and returns feedback for revision. Verified products are called through MCP to extend a dataset in time and space, or distilled into method guides to build a new one. <b>b</b>, The product is checked for computational reproducibility (executable, portable, regenerable) and scored for fidelity to the authors' dataset (0.6: author level) and accuracy against independent observations.</sub></p>

## Overview

Paper2EarthData turns a published Earth-science dataset into an **executable data product**: the data together with the workflow that produces them, its software environment and its validation records, so that anyone (or any agent) can rerun the dataset, check it and apply it to new data. A general coding agent builds the product from the dataset article and its input data; Paper2EarthData gives the agent the product contract and checks the result.

**Highlights**

- **The gap.** Of 4,219 dataset papers surveyed in *Earth System Science Data* and *Scientific Data*, 22.9% shared the code that built their datasets.
- **Reproducing a dataset does not make its workflow reusable.** Across 15 datasets in six Earth-system spheres, workflows built under the product contract regenerated consistent data from altered inputs in 98% of runs, against 49% for an agent asked only for reusable code.
- **Evaluation feedback resolves reconstruction failures.** After revision from the evaluation reports, all 45 contract reconstructions met the fidelity and reproducibility criteria.
- **Agent-generated evaluators** extended the framework to three more datasets.
- **Consistent extension.** Reusing four verified products extended their datasets consistently in time and space, whereas workflows rebuilt from the papers diverged.
- **New datasets from verified methods.** With method guides distilled from verified workflows, the agent built a station snow drought index for the Canadian Prairies that matched independent snow surveys better than one built without them (median Spearman correlation 0.76 against 0.71).

## Installation

```bash
cd Paper2EarthData
pip install -e ".[data]"     # the library, the paper2earthdata command and the libraries of the example products
pip install -e ".[server]"   # optional: serve products to agents over MCP
cp .env.example .env         # optional: API keys of the agents (never committed)
```

Python ≥ 3.9. Building products needs a coding agent (Codex, Claude Code or another), signed in by subscription or API key (see [Settings](#settings)); the fresh-environment check (`check --fresh`, level L4) needs conda.

## Quick start

```bash
paper2earthdata check examples/01_paper2earthdata_case/product --input examples/01_paper2earthdata_case/input/data
```

The example is a daily snow water equivalent product for the Kühtai station, built by a coding agent from the dataset paper and its data; [`examples/01_paper2earthdata_case/`](examples/01_paper2earthdata_case/README.md) walks through every step, from the paper to the product, with `run.sh`. The check validates its files, runs its workflow on the sample input, reruns it on the full input in a clean copy and compares the result with the delivered data. It takes about ten seconds and reports level L3; with `--fresh` it also rebuilds the product in a fresh conda environment (L4).

To run the whole example:

```bash
bash examples/01_paper2earthdata_case/run.sh           # check, evaluate, rerun and reuse the delivered product, in under a minute
bash examples/01_paper2earthdata_case/run.sh --build   # first let the coding agent of config.yaml build a new product from the paper
```

With `--build`, the agent builds, evaluates and revises the product in its sandbox while the evaluation service answers its `./evaluate`; this takes from minutes to an hour and needs the agent signed in (see [Settings](#settings)).

## Usage

### Build a product from an article

```bash
paper2earthdata init my_dataset --article paper.pdf --input raw_data/
```

Run the coding agent of `config.yaml` in it with `paper2earthdata agent my_dataset` (Codex or Claude Code, its model and reasoning effort, signed in by subscription or API key; see [Settings](#settings)), or open `my_dataset/` with a coding agent yourself. `AGENTS.md` tells it what to build, which rules to follow and how to check its work: the agent revises the product until `paper2earthdata check` reports L3 or higher, then writes its manifest with `paper2earthdata release`. To describe the dataset more precisely than the article does, pass a text file with `--task`.

### Evaluate a product and revise it from the reports

`check` shows that a product is reproducible; whether its data are right is judged by an evaluator of the dataset: a folder with `evaluate.py` and its reference data, which prints a score from 0 to 1 (0.6: the level of the published dataset) with the stages it passed (see `paper2earthdata/evaluation/`).

```bash
paper2earthdata evaluate PRODUCT --evaluator EVALUATOR                       # score a product
paper2earthdata init my_dataset --article paper.pdf --input raw_data/ --evaluate
paper2earthdata evaluation-service my_dataset --evaluator EVALUATOR          # answer the agent's ./evaluate
```

With `--evaluate`, the agent's folder gets the command `./evaluate`. The evaluation service, run outside the agent's reach, checks the product, scores it, reruns the workflow on the evaluator's changed inputs (regeneration test) and returns the report, never the evaluator or its reference data; below author level the agent writes a diagnosis, revises and evaluates again, up to `evaluation.max_calls` times (`config.yaml`). `examples/01_paper2earthdata_case/` shows the whole loop on one dataset.

### Write an evaluator for a new dataset

A new dataset needs its own evaluator. An agent writes it from the article, the task and the reference data (each file described with its kind in `reference.json`), a second agent reviews it without seeing any score, domain experts check it against `paper2earthdata/evaluation/templates/CHECKLIST.md`, and the tests C1–C5 run it on a product known to be right and on controls made from it:

```bash
paper2earthdata evaluator init gen --article paper.pdf --task task.md --input raw_data/ --reference reference/
paper2earthdata agent gen                      # the agent of config.yaml writes the evaluator
paper2earthdata evaluator review gen --out review
paper2earthdata agent review --review          # or open review/ with a second coding agent yourself
paper2earthdata evaluator test review/output/evaluator --base PRODUCT
```

[`examples/02_evaluator_generation/`](examples/02_evaluator_generation/README.md) walks through these steps for the dataset of the Paper2EarthData case, with the evaluator they produced; its `run.sh --build` has the two agents of `config.yaml` write and review a new one.

### Use a product

```bash
paper2earthdata run examples/01_paper2earthdata_case/product --input new_input/ --output out/   # rerun on new data of the same kind
paper2earthdata serve examples/01_paper2earthdata_case/product --input nh_swe_kuhtai_1.0.0=examples/01_paper2earthdata_case/input/data   # serve products to agents over MCP
paper2earthdata guide examples/01_paper2earthdata_case/product --out guides/                    # method guide for building a new dataset
```

`serve` needs `pip install -e ".[server]"`. To give it to Claude Code, for example: `claude mcp add products -- paper2earthdata serve /path/to/products`.

### Settings

`config.yaml` holds the general settings: the agents (the one that builds products and the one that reviews generated evaluators), their models, how they sign in and whether they run in the sandbox, conda (used by `check --fresh`) and the conda environments, and the Python interpreter that serves products. The command reads the `config.yaml` of the current folder or the nearest folder above it, and the API keys from `.env` beside it (`cp .env.example .env`; never committed). Command-line options and environment variables take precedence.

`paper2earthdata agent` signs the agent in one of two ways, set by `agent.auth` in `config.yaml`:

| `auth` | Set up once | When the agent runs |
| --- | --- | --- |
| `subscription` | `codex login` (ChatGPT account) or `claude auth login` (Claude account); on a server without a browser, `claude setup-token` and its token in `CLAUDE_CODE_OAUTH_TOKEN` in `.env` | API keys in the environment are not passed on, so that the subscription is used |
| `api` | `OPENAI_API_KEY` (Codex) or `ANTHROPIC_API_KEY` (Claude Code) in `.env` | the run stops if the key is missing |

Left empty, `auth` takes the API key where one is set, else the subscription. `codex login status` and `claude auth status` show the login.

With `sandbox: true` (the default), `paper2earthdata agent` confines the agent with Landlock (Linux 5.13+, no privileges needed): it writes only its working folder and its own folder beside it (`<folder>.agent/`: home, temporary files, its sessions), and reads only these, the system, the Python environment, the `paper2earthdata` package, `config.yaml` and the inputs linked into its folder. The evaluator and its reference data, the rest of the repository, `.env` and the agent's other sessions stay out of its reach; the network is not restricted. Inside the sandbox conda is not available, so the agent releases with `--no-fresh` and the fresh-environment check (`check --fresh`, L4) runs afterwards. `--no-sandbox` (or `sandbox: false`) runs the agent without it.

## Product levels

| Level | The product |
| --- | --- |
| L0 | holds data |
| L1 | holds its description, quality report and validation records |
| L2 | holds a workflow whose files pass the contract's checks, with a sample input |
| L3 | reruns from its inputs and reproduces its data and validation records |
| L4 | does so in a fresh environment built only from its environment file (`check --fresh`, needs conda) |

The contract is described in [`paper2earthdata/contract/README.md`](paper2earthdata/contract/README.md). Products pass inputs and parameters to their workflow through `DATAAGENT_*` environment variables, set by the contract's runner (`run.py`) and read by its path helper (`edp_io.py`).

## Reproducing the paper

The experiments of the paper are in [`examples/00_paper/`](examples/00_paper/README.md), one folder per part, each with its data (task texts, grades, tests, measurements) in `data/`:

| Part of the paper | Folder in `examples/00_paper/` |
| --- | --- |
| Survey of dataset papers (Introduction; Supplementary Note 1) | `1_paper_survey/` |
| Reproducing a dataset does not make its workflow reusable | `2_reproduction/` (`contract/`, `control/`) |
| Evaluation feedback resolves reconstruction failures | `2_reproduction/revision_loop/` |
| Agent-generated evaluators reduce manual development | `3_generated_evaluators/` |
| Verified workflows support consistent dataset extension | `4_extension/` |
| Reusing verified methods to build a new snow drought index | `5_new_dataset/` |

The 18 datasets (15 in the study, 3 built with generated evaluators only) are in `examples/00_paper/cases/`, listed in [Datasets](docs/cases.md). Running the agent sessions needs the data archive of the paper; see [Reproducing the paper](docs/reproduce.md).

## Repository

```text
Paper2EarthData/
├── paper2earthdata/               the library and the paper2earthdata command
│   ├── agent.py, landlock.py      launching the coding agent of config.yaml, in its sandbox
│   ├── contract/                  the product contract given to an agent: runner, path helper, schemas
│   ├── check/                     the levels L0–L4 and the release gate
│   ├── evaluation/                scoring, the evaluation service and loop, writing and testing evaluators
│   ├── products/                  the use of products
│   ├── server/                    the MCP server
│   └── guides/                    the method-guide generator
├── examples/
│   ├── 00_paper/                  the experiments of the paper and its 18 datasets (cases/)
│   ├── 01_paper2earthdata_case/   one dataset from its paper and data to the product, step by step
│   └── 02_evaluator_generation/   an evaluator written for the same dataset, step by step
├── docs/                          documentation (Markdown, HTML in docs/html/) and the website (website.html)
├── config.yaml                    general settings, read by the command and the examples
└── .env.example                   template of the API keys (.env)
```

## License

The code is released under the MIT License ([`LICENSE`](LICENSE)). The dataset articles and data included in `examples/` keep the licenses of their sources.
