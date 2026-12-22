# Experiments

One folder per part of the paper, numbered in the order of the paper:

| Folder | Part of the paper |
| --- | --- |
| `1_paper_survey/` | Introduction; Supplementary Note 1 (analysis of dataset papers) |
| `2_reproduction/` | Reproducing a dataset does not make its workflow reusable; Evaluation feedback resolves reconstruction failures; Supplementary Note 2 |
| `3_generated_evaluators/` | Agent-generated evaluators reduce manual development; Supplementary Note 4 |
| `4_extension/` | Verified workflows support consistent dataset extension; Supplementary Note 3 |
| `5_new_dataset/` | Reusing verified methods to build a new snow drought index; Supplementary Note 3 |
| `cases/` | The 18 datasets: settings (`case.yaml`), task text, hand-written and generated evaluators, method guide |
| `common/` | Code shared by the parts: case table, label registry, task texts, session preparation and launch, grading, isolation, the evaluator calls, the session tools (`tools/`) and `final_numbers`, which runs each part's `scripts/numbers.py` |

Each part holds its data in `data/` (task texts as given, grades, tests, measurements), its code in `scripts/` (the sessions, grading and preparation specific to the part, and `numbers.py`, which computes its numbers), and the numbers of the paper in `results.json` and `results.md`, written by `python -m examples.00_paper.common.final_numbers`. The released products are in the data archive.
