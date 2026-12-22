# TWSTORE executable workflow

Run the complete reconstruction from the supplied bounded input directory:

```bash
python run.py --input /path/to/input --output /path/to/result
```

Run the shipped one-region deterministic self-check with `python run.py --sample`.
Parameters may be overridden with `--params changes.json`; all supported parameters and bounds are in `params.json`. Construction uses only the declared local inputs. The SLR-DORIS candidate, temporal blocking, EOF synthesis, uncertainty propagation, figure construction, and reopened-file checks are implemented in the three stage scripts.
