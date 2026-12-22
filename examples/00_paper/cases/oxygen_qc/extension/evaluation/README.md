# Ocean oxygen QC extension evaluation

`evaluate.py` is the evaluator of `examples/00_paper/cases/oxygen_qc/evaluation/` in public mode, used for the extension. `assess.py` is an offline, unscored assessment of saved outputs against the bounded task (structure, keys, flag consistency and the summary counts). `../collect_argo_multibasin_snapshot.py` builds the multi-basin BGC-Argo snapshot used as new data.

Run from the case directory:

```bash
python extension/evaluation/evaluate.py <candidate folder> --mode public
python extension/evaluation/assess.py <candidate folder>
```
