from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from core import evaluate


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--reference-dir", required=True)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.output_dir, args.reference_dir), sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
