#!/usr/bin/env bash
# The Paper2EarthData case step by step (README.md explains each step). Needs `pip install -e ".[data]"` at the repository root.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p work

# 1. Prepare: a working folder for a coding agent with the article, the data (linked), the contract, the task and the
#    evaluation loop (./evaluate, answered by the evaluation service of step 2)
[ -e work/workspace ] || paper2earthdata init work/workspace --article input/article.md --input input/data \
    --task input/task.md --link --evaluate

# 2. Build: start the evaluation service, which answers the agent's ./evaluate with reports while keeping evaluation/
#    out of its reach, then open work/workspace/ with a coding agent. It builds, evaluates and revises the product in
#    work/workspace/output/deliverables/ and releases it. Stop the service with: touch work/workspace.evaluation/stop
#        paper2earthdata evaluation-service work/workspace --evaluator evaluation &
#    product/ holds a product built this way; the steps below use it.

# 3. Check: rerun the workflow from the data and compare with the delivered product (L3; --fresh adds L4, needs conda)
paper2earthdata check product --input input/data

# 4. Evaluate: score the data against the observations and the authors' method (author level: score >= 0.6)
paper2earthdata evaluate product --evaluator evaluation --json > work/evaluation.json || true
python -c "import json; r = json.load(open('work/evaluation.json')); print('score', r['score'], r['score_level'], 'author level' if r['author_level'] else 'below author level')"

# 5. Run: the workflow regenerates the dataset into work/rerun/
paper2earthdata run product --input input/data --output work/rerun

# 6. Reuse: a method guide drafted from the product, for building a related dataset
paper2earthdata guide product --out work/guide
