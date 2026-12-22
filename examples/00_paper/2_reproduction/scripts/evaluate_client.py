#!/usr/bin/env python3
"""evaluate: the outside evaluation of your product.

Run it from your working directory: ./evaluate        (./evaluate --help prints this text)
It submits a request, waits while the evaluation reruns and tests your product (a few minutes; progress is printed
every 30 seconds) and prints the layered report. The full report is written to .evaluate/responses/<id>.json.

__RULES__"""
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REQ, RESP = HERE / ".evaluate" / "requests", HERE / ".evaluate" / "responses"
WAIT = 3600


def main() -> int:
    if len(sys.argv) > 1:
        print(__doc__.strip())
        return 0
    REQ.mkdir(parents=True, exist_ok=True)
    rid = time.strftime("%Y%m%dT%H%M%S") + f"_{os.getpid()}"
    tmp = REQ / f".{rid}.json"
    tmp.write_text(json.dumps({"id": rid, "time": time.time()}))
    tmp.rename(REQ / f"{rid}.json")
    print(f"evaluate: request {rid} submitted; the evaluation reruns and tests your product, this takes a few minutes",
          flush=True)
    t0 = time.time()
    out = RESP / f"{rid}.txt"
    while not out.exists():
        if time.time() - t0 > WAIT:
            print("evaluate: no report after 60 minutes; the evaluation service is not answering", flush=True)
            return 1
        time.sleep(5)
        s = int(time.time() - t0)
        if s % 30 < 5:
            print(f"evaluate: still running ({s} s)", flush=True)
    print(out.read_text(), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
