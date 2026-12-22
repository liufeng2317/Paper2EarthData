# Review an evaluator

`candidate/` holds an evaluator written for the dataset of `input/article.md` and the task `input/task.md`, with its review sheet `candidate/REVIEW.md` and its reference data. You see no score of any product. Review the evaluator and deliver a corrected copy in `output/evaluator/` (it starts as a copy of the candidate) and your findings in `output/FINDINGS.md`.

Check every criterion against the article, the task and the reference data:

- Would every correct reading of the article pass it? Relax criteria that reject a legitimate reading, and requirements on wording, encoding or order that the task does not fix.
- Is each threshold derived from the article, the task or a reference quantity, and not set at a value measured on one product?
- Does author level rest on a reference suited to the task's inputs?
- Does the reader keep missing values, accept the formats the task allows and find columns by name?
- Is anything the agent must not see (reference values) reported in `reasons` or `metrics`?

Change only what a finding requires and record each change in `FINDINGS.md` with its reason. Work offline and only with the files of this folder.
