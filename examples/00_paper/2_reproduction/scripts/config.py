"""Locations and fixed settings of the revision loop."""
from __future__ import annotations

from pathlib import Path

from ...common.paths import EFFORT, MODEL   # config.yaml: as every other agent session

ROOT = Path(__file__).resolve().parents[4]                 # the repository
EXP = ROOT / "examples" / "00_paper" / "2_reproduction" / "data" / "revision_loop"
RUNS = EXP / "runs"                                         # one folder per session label lp_<case>_<k>
DATA = EXP                                                  # task texts as given, target hashes, grades
# task texts of the sessions with a generated evaluator (lg_), kept with the generated evaluators: the study datasets
# (beside the same tasks with the hand-written evaluator, lp_) and the datasets beyond the study
GENERATED_EVALUATORS = ROOT / "examples" / "00_paper" / "3_generated_evaluators"
LG_PROMPTS = GENERATED_EVALUATORS / "data" / "replacing_hand_written" / "task_texts_lg.json"
LP_PROMPTS = LG_PROMPTS.with_name("task_texts_lp.json")
LG_PROMPTS_BEYOND = GENERATED_EVALUATORS / "data" / "beyond_study" / "task_texts_lg.json"
LAUNCH = EXP / "launch"                                     # launch scripts and their logs (kept readable under lock)
TARGET_HASHES = DATA / "target_hashes"                      # <case>.json, written before any lock

BUDGET = 5                  # evaluation calls per session
REGEN_FROM_CALL = 4         # the regeneration test runs from this call on even below author level
AUTHOR_LEVEL = 0.6          # agreement at the level of the author's product
DIAGNOSIS_SECTIONS = ("Symptoms", "Classification", "Changes", "Expected effect", "Previous expectation")


# lg_<case>_<k>: a construction from the article and the inputs (as lp, same task text) with a generated evaluator in the
# evaluation service in place of the hand-written one (evaluator_generation): reviewed and passed as delivered
# (E-NGPS, NH-SWE), or after the person's one-line correction (GC-Net). Whether the dataset it builds agrees with the
# authors' is measured afterwards with the hand-written evaluator and against the authors' product.
GENERATION = ROOT / "examples" / "00_paper" / "3_generated_evaluators" / "runs"
GENERATED = {"engps": GENERATION / "eg_engps_1" / "review" / "work" / "output",
             "nh_swe": GENERATION / "eg_nh_swe_1" / "review" / "work" / "output",
             "gcnet": GENERATION / "eg_gcnet_1" / "human"}
# datasets beyond the study: no first-attempt contract run, no hand-written evaluator; the evaluator is a generated evaluator
# with its review (3_generated_evaluators/scripts/beyond_study.py), and the dataset is compared afterwards with the authors' product and the
# independent observations. Code and test environments as examples.00_paper.common.cases.CASES gives them for study datasets.
BEYOND_STUDY_RUNS = GENERATED_EVALUATORS / "dev"
BEYOND_STUDY = {"fluxnet_et": {"envs": ("seismoagent", "seismoagent"), "generation": BEYOND_STUDY_RUNS / "egd_fluxnet_et_1"},
          "barium": {"envs": ("seismoagent", "seismoagent"), "generation": BEYOND_STUDY_RUNS / "egd_barium_1"},
          # GeoTIFF: needs the rasterio of this environment
          "beach_topo": {"envs": ("inversionagent", "inversionagent"), "generation": BEYOND_STUDY_RUNS / "egd_beach_topo_1"}}
GENERATED.update({c: b["generation"] / "review" / "work" / "output" for c, b in BEYOND_STUDY.items()})


def generated_reference(case: str) -> Path:
    """The reference folder the evaluator was generated with (read-only in its run)."""
    run = BEYOND_STUDY[case]["generation"] if case in BEYOND_STUDY else GENERATION / f"eg_{case}_1"
    return run / "work" / "input" / "reference"


def envs(case: str) -> tuple[str, str]:
    """(code environment, test environment) of a case."""
    from ...common.cases import CASES
    return tuple(CASES[case][1:3]) if case in CASES else BEYOND_STUDY[case]["envs"]


def code_python(case: str) -> str:
    from ...common.paths import ENVS
    return str(ENVS / envs(case)[0] / "bin" / "python")
