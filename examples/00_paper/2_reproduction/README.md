# Reproduction and revision

The reproduction of the 15 datasets (Supplementary Note 2). `scripts/` holds the revision loop (sessions, evaluation service, isolation); `data/pass_rate_intervals.json` holds the 95% intervals of the share of runs passing each test, by condition. `data/article_calibration.json` counts the corrections made to the 15 articles before the experiments (text conversion, figures transcribed, method errors).

Runs are labelled `rt2_<case>_<k>` (with the product contract) and `rt1_<case>_<k>` (control), k = 1 to 3; the released products are in the data archive.

| Folder | Content |
| --- | --- |
| `data/contract/` | The 45 runs with the product contract: the task text of each dataset (`task_texts.json`), the scores and the tests of each run (`runs.json`: rerun on the complete input, executable, regenerable, environment recorded, portable), the revision of the two products the release gate failed, from its report (`release_gate_revisions.json`), the method decisions recorded by run 1 as first delivered (`decisions.json`) and the time and tokens of run 1 (`cost.json`) |
| `data/control/` | The 45 control runs, asked only for the products and reusable code, without the contract and the revision loop: task texts, scores and tests (`runs.json`), what the constructions that did not regenerate fixed in their code (`not_regenerable.json`), the code that reran in a fresh environment inferred from its imports (`fresh_environment.json`) and the time and tokens of run 1 (`cost.json`) |
| `data/revision_loop/` | The seven contract runs below author level, revised from the evaluation reports (`sessions.json`: the score of each evaluation call and the released product; task texts in `task_texts.json`; the method decisions of the products released from run 1 in `decisions.json`), the cause of each of the seven (`failure_causes.json`), and three runs per dataset from step-by-step method descriptions written by domain experts (`method_descriptions.json`; the descriptions of NH-SWE and VISEA in `method_descriptions/`, those of GC-Net and E-NGPS in the data archive) |
