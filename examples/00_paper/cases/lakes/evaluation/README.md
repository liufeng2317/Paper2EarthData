# Greenland ice-marginal lake evaluation

`evaluate.py` replays the numerical stages of the benchmark case `cryosphere/greenland_lake_inventory_series_v04` (annual geometry, area trends, comparison with the authors' results and regional statistics) with the private reference; fixed file names and the representative figure are not scored. Levels: S1 = 0.2, S2 = 0.4, S3 = 0.6 (the authors' results reproduced). The case has no independent observations, so S4 and S5 are not scored and 0.6 is the ceiling.

Run from the case directory:

```bash
python evaluation/evaluate.py --output-dir <candidate folder>
```
