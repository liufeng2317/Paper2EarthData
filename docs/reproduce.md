# Reproducing the paper

## Experiments

| Part of the paper | Folder in `examples/00_paper/` |
| --- | --- |
| Survey of dataset papers (Introduction; Supplementary Note 1) | `1_paper_survey/` |
| Reproducing a dataset does not make its workflow reusable | `2_reproduction/` (`contract/`, `control/`) |
| Evaluation feedback resolves reconstruction failures | `2_reproduction/revision_loop/` |
| Agent-generated evaluators reduce manual development | `3_generated_evaluators/` |
| Verified workflows support consistent dataset extension | `4_extension/` |
| Reusing verified methods to build a new snow drought index | `5_new_dataset/` |

Each folder holds its data (task texts, grades, tests, measurements) in `data/` ([`examples/00_paper/README.md`](../examples/00_paper/README.md)).

## Numbers

Each folder with results holds `results.json` and `results.md`, recomputed from the grade files:

```bash
PYTHONPATH=. python -m examples.00_paper.common.final_numbers           # write
PYTHONPATH=. python -m examples.00_paper.common.final_numbers --check   # compare
```

The 95% intervals of the share of runs passing each test are in `examples/00_paper/2_reproduction/data/pass_rate_intervals.json`.

## Data

The inputs of the tasks, the evaluation references and the released products are in the data archive of the paper. Unpack it into `data/` (or set `PAPER2EARTHDATA_DATA_ARCHIVE_DIR`). The experiments take the general settings from `config.yaml` (the agent and its model, the reviewing agent, the conda environments); each dataset's own settings (its conda environments and where its article and inputs are in the archive) are in `examples/00_paper/cases/<key>/case.yaml`. The full texts of the corpus survey are not distributed.

## Agent sessions

The sessions are prepared, launched and graded with `examples/00_paper/common/` (`launch.py`, `grade.py`); the revision loop and evaluator generation run through `examples/00_paper/2_reproduction/scripts/` and `examples/00_paper/3_generated_evaluators/scripts/`. Running them needs the data archive and the Codex command-line interface. The sessions use the API keys `OPENAI_API_KEY` and, for the review of generated evaluators, `ANTHROPIC_API_KEY`, set in `.env` (`cp .env.example .env`; never committed) or in the environment; without a key they fall back to the subscription logins of Codex and Claude Code.
