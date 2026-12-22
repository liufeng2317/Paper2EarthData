"""Experiment code shared by the parts of the paper (not part of the distributed ``paper2earthdata`` package); the code
of one part is in its ``scripts/``.

cases.py        the 15 dataset cases, their task, article and inputs
registry.py     session labels: experiment folder, run, grade and check records
tasks.py        the task texts the agent was given
launch.py       session preparation, the products served over MCP, the launch script
grade.py        run conditions and grades of finished sessions
isolation.py    what a running session cannot read
evaluators/     how each case's evaluator is called
final_numbers   runs each part's scripts/numbers.py and writes its results (numbers.py: shared helpers)
parts.py        imports a part's scripts by name
tools/          the offline launcher, the Landlock sandbox and the regeneration test
paths.py        where things are, inside and outside the repository

Run from the repository root: ``PYTHONPATH=. python -m examples.00_paper.common.<module> ...``.
"""
