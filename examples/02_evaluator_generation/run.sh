#!/usr/bin/env bash
# Writing an evaluator step by step (README.md explains each step). Needs `pip install -e ".[data]"` at the
# repository root. The base product of the tests is the Paper2EarthData case's product.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p work

# 1. Write: a working folder for a coding agent with input/: the article, the task, the input data (linked) and the
#    reference data (each file's kind in reference.json). Open work/generation/ with a coding agent; it writes the
#    evaluator into work/generation/output/evaluator/.
[ -e work/generation ] || paper2earthdata evaluator init work/generation --article input/article.md \
    --task input/task.md --input input/data --reference input/reference --link

# 2. Review: once the evaluator is written, a working folder for a second agent, preferably of another model. It sees
#    no score, corrects the evaluator in work/review/output/evaluator/ and lists its findings in
#    work/review/output/FINDINGS.md.
#        paper2earthdata evaluator review work/generation --out work/review

# 3. Check: go through paper2earthdata/evaluation/templates/CHECKLIST.md with domain experts.
#    output/ holds an evaluator written, reviewed and checked this way; the steps below use it.

# 4. Test: C1-C5 on a product known to be right and on controls made from it
paper2earthdata evaluator test output/evaluator --base ../01_paper2earthdata_case/product

# 5. Use: score a product with the evaluator
paper2earthdata evaluate ../01_paper2earthdata_case/product --evaluator output/evaluator || true
