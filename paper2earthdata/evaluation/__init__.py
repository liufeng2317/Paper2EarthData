"""Evaluation of a product against the published dataset, and the evaluation loop that feeds the reports back to the
agent building it.

An evaluator is a folder with ``evaluate.py`` and its reference data (``reference/``): ``python evaluate.py
--output-dir <product data folder> --reference-dir <reference>`` prints one JSON object with ``score`` (0 to 1),
optionally ``score_level``, and ``stages``: a list of ``{"stage", "passed", "reasons", "metrics"}``. The reasons and
metrics are shown to the agent in the evaluation loop: they hold what the evaluator measured, never the reference data.

spec.py         the evaluator's description (evaluator.json) and the product's data file
score.py        runs an evaluator on a product (``paper2earthdata evaluate``)
regeneration.py the workflow rerun on the evaluator's changed inputs (regeneration test)
testing.py      the tests C1-C5 of an evaluator on a base product (``paper2earthdata evaluator test``)
generation.py   the folders of the agents that write and review an evaluator (``evaluator init``, ``evaluator review``)
templates/      their task texts, and the checklist of the domain experts
service.py      the evaluation service outside the agent (``paper2earthdata evaluation-service``)
client.py       the ``evaluate`` command placed in the agent's working folder (``paper2earthdata init --evaluate``)
"""
