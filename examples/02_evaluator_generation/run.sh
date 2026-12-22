#!/usr/bin/env bash
# Writing an evaluator step by step (README.md explains each step). Needs `pip install -e ".[data]"` at the
# repository root. The base product of the tests is the Paper2EarthData case's product.
#   bash run.sh           steps 4-5 with the evaluator written, reviewed and checked for this walkthrough (output/)
#   bash run.sh --build   steps 1-2 as well: the agent and the review_agent of config.yaml write and review a new
#                         evaluator, which steps 4-5 then test and use
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p work
EVALUATOR=output/evaluator

# 1. Write: a working folder for a coding agent with input/: the article, the task, the input data (linked) and the
#    reference data (each file's kind in reference.json). The agent writes the evaluator into
#    work/generation/output/evaluator/.
[ -e work/generation ] || paper2earthdata evaluator init work/generation --article input/article.md \
    --task input/task.md --input input/data --reference input/reference --link

# 2. Review: a working folder for a second agent, preferably of another model. It sees no score, corrects the
#    evaluator in work/review/output/evaluator/ and lists its findings in work/review/output/FINDINGS.md.
#    With --build, the agent of config.yaml writes the evaluator and its review_agent reviews it (sign-in: auth in
#    config.yaml). For a new evaluator from the start, remove work/ first.
if [ "${1:-}" = "--build" ]; then
    [ -e work/generation/output/evaluator/evaluate.py ] || paper2earthdata agent work/generation
    [ -e work/review ] || paper2earthdata evaluator review work/generation --out work/review
    [ -e work/review/output/FINDINGS.md ] || paper2earthdata agent work/review --review
    EVALUATOR=work/review/output/evaluator
fi

# 3. Check: go through paper2earthdata/evaluation/templates/CHECKLIST.md with domain experts (by hand).
#    output/ holds an evaluator written, reviewed and checked this way (its check in output/CHECKLIST.md).
[ "$EVALUATOR" = output/evaluator ] || echo "step 3: check $EVALUATOR against paper2earthdata/evaluation/templates/CHECKLIST.md"

# 4. Test: C1-C5 on a product known to be right and on controls made from it
paper2earthdata evaluator test $EVALUATOR --base ../01_paper2earthdata_case/product || true

# 5. Use: score a product with the evaluator
paper2earthdata evaluate ../01_paper2earthdata_case/product --evaluator $EVALUATOR || true
