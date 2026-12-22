#!/usr/bin/env python3
"""evaluate: score your product against the published dataset.

Run it from this working folder: ./evaluate
It asks the evaluation service, which runs outside this folder, to check the product in output/deliverables and to
score its data with an evaluator you cannot see. It waits for the report (a few minutes) and prints it; the full
report is written to .evaluate/responses/<id>.json.
"""
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REQ, RESP = HERE / ".evaluate" / "requests", HERE / ".evaluate" / "responses"


def main() -> int:
    if len(sys.argv) > 1:
        print(__doc__.strip())
        return 0
    REQ.mkdir(parents=True, exist_ok=True)
    RESP.mkdir(parents=True, exist_ok=True)
    rid = time.strftime("%Y%m%dT%H%M%S") + f"_{os.getpid()}"
    (REQ / f".{rid}").write_text(json.dumps({"id": rid}))
    (REQ / f".{rid}").rename(REQ / f"{rid}.json")
    print(f"evaluate: request {rid} submitted, waiting for the report", flush=True)
    start = time.time()
    while not (RESP / f"{rid}.txt").is_file():
        time.sleep(5)
        if time.time() - start > 3600:
            print("evaluate: no report after an hour; is the evaluation service running?")
            return 1
    print((RESP / f"{rid}.txt").read_text())
    return 0


if __name__ == "__main__":
    sys.exit(main())
