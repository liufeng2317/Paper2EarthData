# Survey of dataset papers

The survey of the dataset papers of ESSD (2,119) and Scientific Data (2,100) behind the Introduction and Supplementary Note 1. The numbers of the paper are in `results.json` (tables in `results.md`), computed from the data below by `scripts/numbers.py` (run with `python -m examples.00_paper.common.final_numbers`).

| File in `data/` | Content |
| --- | --- |
| `code_links_essd.tsv`, `code_links_scidata.tsv` | Every paper: the code links it gives, whether they open and hold code files, and the classification (`verdict`, `verdict_basis`; the strict count is `construction` with `code files at best link`), with the environment file at the best link and the evidence |
| `audit_labels.tsv` | The final label of every audited paper: 100 per stratum for construction code (counted, uncounted), updates (rule positive, rule negative) and inputs, with the stratum size |
| `audit_estimates.json` | The estimates from these labels: stratified proportions with 95% intervals, also by period of publication |
| `principles_audit.tsv` | The 40 ESSD papers audited for the construction principles: defined product, staged construction, checks separate from validation |
