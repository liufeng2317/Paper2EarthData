# Paper2EarthData

Paper2EarthData turns a published Earth-science dataset into an **executable data product**: the data together with the workflow that produces them, its software environment and its validation records, so that anyone (or any agent) can rerun the dataset, check it and apply it to new data. A general coding agent builds the product from the dataset article and its input data; Paper2EarthData gives the agent the product contract and checks the result.

## Quick start

```bash
pip install -e ".[data]"
paper2earthdata check examples/01_paper2earthdata_case/product --input examples/01_paper2earthdata_case/input/data
```

The example is a daily snow water equivalent product for the Kühtai station, built by a coding agent from the dataset paper and its data; [`examples/01_paper2earthdata_case/`](examples/01_paper2earthdata_case/README.md) walks through every step, from the paper to the product, with `run.sh`. The check validates its files, runs its workflow on the sample input, reruns it on the full input in a clean copy and compares the result with the delivered data. It takes about ten seconds and reports level L3; with `--fresh` it also rebuilds the product in a fresh conda environment (L4).

## Build a product from an article

```bash
paper2earthdata init my_dataset --article paper.pdf --input raw_data/
```

Open `my_dataset/` with a coding agent (Codex, Claude Code or another). `AGENTS.md` tells it what to build, which rules to follow and how to check its work: the agent revises the product until `paper2earthdata check` reports L3 or higher, then writes its manifest with `paper2earthdata release`. To describe the dataset more precisely than the article does, pass a text file with `--task`.

## Evaluate a product and revise it from the reports

`check` shows that a product is reproducible; whether its data are right is judged by an evaluator of the dataset: a folder with `evaluate.py` and its reference data, which prints a score from 0 to 1 (0.6: the level of the published dataset) with the stages it passed (see `paper2earthdata/evaluation/`).

```bash
paper2earthdata evaluate PRODUCT --evaluator EVALUATOR                       # score a product
paper2earthdata init my_dataset --article paper.pdf --input raw_data/ --evaluate
paper2earthdata evaluation-service my_dataset --evaluator EVALUATOR          # answer the agent's ./evaluate
```

With `--evaluate`, the agent's folder gets the command `./evaluate`. The evaluation service, run outside the agent's reach, checks the product, scores it, reruns the workflow on the evaluator's changed inputs (regeneration test) and returns the report, never the evaluator or its reference data; below author level the agent writes a diagnosis, revises and evaluates again, up to `evaluation.max_calls` times (`config.yaml`). `examples/01_paper2earthdata_case/` shows the whole loop on one dataset.

A new dataset needs its own evaluator. An agent writes it from the article, the task and the reference data (each file described with its kind in `reference.json`), a second agent reviews it without seeing any score, domain experts check it against `paper2earthdata/evaluation/templates/CHECKLIST.md`, and the tests C1–C5 run it on a product known to be right and on controls made from it:

```bash
paper2earthdata evaluator init gen --article paper.pdf --task task.md --input raw_data/ --reference reference/
paper2earthdata evaluator review gen --out review
paper2earthdata evaluator test review/output/evaluator --base PRODUCT
```

`examples/02_evaluator_generation/` walks through these steps for the dataset of the Paper2EarthData case, with the evaluator they produced.

## Use a product

```bash
paper2earthdata run examples/01_paper2earthdata_case/product --input new_input/ --output out/   # rerun on new data of the same kind
paper2earthdata serve examples/01_paper2earthdata_case/product --input nh_swe_kuhtai_1.0.0=examples/01_paper2earthdata_case/input/data   # serve products to agents over MCP
paper2earthdata guide examples/01_paper2earthdata_case/product --out guides/                    # method guide for building a new dataset
```

`serve` needs `pip install -e ".[server]"`. To give it to Claude Code, for example: `claude mcp add products -- paper2earthdata serve /path/to/products`.

## Settings

`config.yaml` holds the general settings: the agents and their models, conda (used by `check --fresh`) and the conda environments, and the Python interpreter that serves products. The command reads the `config.yaml` of the current folder or the nearest folder above it, and the API keys from `.env` beside it (`cp .env.example .env`; never committed). Command-line options and environment variables take precedence.

## Levels

| Level | The product |
| --- | --- |
| L0 | holds data |
| L1 | holds its description, quality report and validation records |
| L2 | holds a workflow whose files pass the contract's checks, with a sample input |
| L3 | reruns from its inputs and reproduces its data and validation records |
| L4 | does so in a fresh environment built only from its environment file (`check --fresh`, needs conda) |

The contract is described in [`paper2earthdata/contract/README.md`](paper2earthdata/contract/README.md).

## Repository

| Path | Content |
| --- | --- |
| `paper2earthdata/` | The library and the `paper2earthdata` command: the product contract given to an agent (`contract/`), the checks and release gate (`check/`), the evaluation and the evaluation loop (`evaluation/`), the use of products (`products/`), the MCP server (`server/`) and the method-guide generator (`guides/`) |
| `examples/` | Examples of the framework: the experiments of the paper with its 18 datasets (`00_paper/`, datasets in `00_paper/cases/`: settings, task text, evaluators, method guide; [reproducing the paper](docs/reproduce.md)), one dataset from its paper and data to the product, step by step (`01_paper2earthdata_case/`), and an evaluator written for the same dataset (`02_evaluator_generation/`) |
| `docs/` | Documentation (Markdown, and HTML in `docs/html/`) |
| `config.yaml`, `.env.example` | General settings, read by the command and the examples; API keys go in `.env` |

Products pass inputs and parameters to their workflow through `DATAAGENT_*` environment variables, set by the contract's runner (`run.py`) and read by its path helper (`edp_io.py`).

## License

The code is released under the MIT License (`LICENSE`). The dataset articles and data included in `examples/` keep the licenses of their sources.
