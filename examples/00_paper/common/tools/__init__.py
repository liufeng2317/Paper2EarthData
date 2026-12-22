"""Command-line tools that the experiment and framework code run as plain scripts, often under another interpreter.

offline_codex.py       runs a coding-agent session in a network namespace that reaches only the model service
landlock.py            confines a command and its children to listed paths (Landlock), for sessions and evaluators
regeneration_test.py   reruns a delivered construction on its own input and on a changed input, and compares the
                       result with the delivered product
"""
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
OFFLINE_CODEX = TOOLS / "offline_codex.py"
REGENERATION_TEST = TOOLS / "regeneration_test.py"
LANDLOCK = TOOLS / "landlock.py"
