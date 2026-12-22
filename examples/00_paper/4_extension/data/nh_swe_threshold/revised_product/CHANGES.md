# Changes

## 1.1 (new-snow threshold; one revision, made by hand, no agent session)

New snow is added only when the daily depth gain exceeds the new-snow threshold τ. Before this revision, the
product added new snow for every positive gain.

| Item | Before (1.0) | After (1.1) | Source |
|---|---|---|---|
| New-snow condition in `reconstruct` | H_t > H_(t-1) | H_t − H_(t−1) > τ (gain rounded to 1e-9 m) | Article l.116: "new snow and overburden module, activated if ΔHS(t) > τ" |
| τ | — | `new_snow_threshold_m` = 0.024 m | Article Table 2: τ = 2.4 cm |
| Gain of at most τ | Added as new snow | No mass added (non-accumulation branch, SWE = min(SWE, ρ_max H)) | Article l.267: "a small increase in snow depth without an increase in SWE" |

The calibration grid and the selection rule are unchanged; calibration re-runs with τ. Other differences from
ΔSNOW are out of scope: the drenching threshold −τ, overburden and the scaling module.

The omission was found in the comparison of the from-scratch extensions with the product (`data/extensions/differences.json`).

The product's validation stage recalculates the documented recurrence independently. It is changed in the same
way, and so are the equations and process description in the construction record.

Changed files:
- `workflow/stages/construct_swe.py`
- `workflow/stages/validate_product.py`
- `workflow/params.json`
- `workflow/decisions.json`
- `CHANGES.md` (new)

`manifest.json` and `product/` are those of 1.0 (not regenerated here).
