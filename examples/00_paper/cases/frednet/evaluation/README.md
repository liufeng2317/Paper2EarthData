# FReDNet evaluation

`evaluate.py` scores a GNSS velocity table (`velocity_estimates.csv` with `method.json`) on a fixed station set with at least 4.5 years of data, against the authors' published velocities and the NGL MIDAS IGS14 velocities, both in mm/year in the task's IGb14 frame (no alignment fitted to the candidate). Horizontal error is mean(hypot(dN, dE)) and vertical error mean(abs(dU)), judged separately. Score: 0 when the basic checks fail; 0.4 when they pass but the author level is not reached; 0.6 when both the horizontal and the vertical MAE are at most the author's MAE + 0.05 mm/year; null when a reference is missing. Higher levels are not assessed. The external velocities cross-check processing results; they are not ground truth. Reports, figures and code are not checked and submitted code is not executed. Reference sources: author velocities https://zenodo.org/records/8055800 and https://geodesy.unr.edu/velocities/midas.IGS14.txt (format: https://geodesy.unr.edu/velocities/midas.readme.txt); the fixed comparison set is described in `reference/comparison_manifest.json` (reference data are in the data archive, not in this repository).

Run from the case directory:

```bash
python evaluation/evaluate.py --candidate-dir <candidate folder>
```
