"""Which files each hand-written evaluator actually reads.

    PYTHONPATH=. python -m examples.00_paper.3_generated_evaluators.scripts.reference_audit [case ...]
        -> examples/00_paper/3_generated_evaluators/data/generation/reference_reads.json

Each evaluator scores one product at author level from the inventory (inventory.py), through the same dispatcher as every
grading (examples.00_paper.common.evaluators.evaluate), with a small LD_PRELOAD library that logs every open/openat/fopen of the
evaluator process and its children. C-level readers (netCDF, GDAL, Arrow) are seen as well, which Python's audit hooks
miss. Files of the case folder other than the evaluator's own code are kept; library, system and temporary files are
dropped."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from ...common import evaluators

from .config import AUTHOR_LEVEL, DATA, ROOT, TESTS
from ...common.paths import ENVS

SHIM = r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/syscall.h>
static void logp(const char *p) {
    const char *f = getenv("P2D_OPEN_LOG");
    if (!f || !p) return;
    int fd = syscall(SYS_openat, AT_FDCWD, f, O_WRONLY | O_APPEND | O_CREAT, 0644);
    if (fd < 0) return;
    char cwd[4096] = "";
    if (p[0] != '/' && getcwd(cwd, sizeof cwd)) { write(fd, cwd, strlen(cwd)); write(fd, "/", 1); }
    write(fd, p, strlen(p)); write(fd, "\n", 1); close(fd);
}
#define WRAP_OPEN(name) int name(const char *p, int fl, ...) { \
    static int (*real)(const char *, int, ...) = 0; if (!real) real = dlsym(RTLD_NEXT, #name); \
    mode_t m = 0; if (fl & (O_CREAT | O_TMPFILE)) { va_list a; va_start(a, fl); m = va_arg(a, int); va_end(a); } \
    logp(p); return real(p, fl, m); }
WRAP_OPEN(open)
WRAP_OPEN(open64)
#define WRAP_OPENAT(name) int name(int d, const char *p, int fl, ...) { \
    static int (*real)(int, const char *, int, ...) = 0; if (!real) real = dlsym(RTLD_NEXT, #name); \
    mode_t m = 0; if (fl & (O_CREAT | O_TMPFILE)) { va_list a; va_start(a, fl); m = va_arg(a, int); va_end(a); } \
    logp(p); return real(d, p, fl, m); }
WRAP_OPENAT(openat)
WRAP_OPENAT(openat64)
#define WRAP_FOPEN(name) FILE *name(const char *p, const char *mo) { \
    static FILE *(*real)(const char *, const char *) = 0; if (!real) real = dlsym(RTLD_NEXT, #name); \
    logp(p); return real(p, mo); }
WRAP_FOPEN(fopen)
WRAP_FOPEN(fopen64)
"""

DROP = ("/proc/", "/dev/", "/sys/", "/etc/", "/usr/", "/lib", "/tmp/", "/run/", str(ENVS.parent) + "/", "/home/")


def _shim(tmp: Path) -> Path:
    src, lib = tmp / "openlog.c", tmp / "openlog.so"
    src.write_text(SHIM)
    subprocess.run(["gcc", "-shared", "-fPIC", "-O1", "-o", str(lib), str(src), "-ldl"], check=True)
    return lib


def _product(case: str, rows: list[dict]) -> dict:
    """An author-level product of the case, contract runs first (their files are the most complete)."""
    order = {"contract": 0, "curated": 1, "revision_loop": 2, "no_specification": 3}
    ok = [r for r in rows if r["case"] == case and not r["duplicate_of"] and r["score"] is not None
          and r["score"] >= AUTHOR_LEVEL and not r["missing_files"]]
    return sorted(ok, key=lambda r: (order[r["group"]], r["label"]))[0]


def audit(case: str, product: dict, lib: Path, tmp: Path) -> dict:
    folder = Path(tempfile.mkdtemp(dir=tmp, prefix=f"{case}_"))
    for name, f in product["files"].items():
        p = Path(f["path"]); p = p if p.is_absolute() else ROOT / p
        dst = folder / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(p.read_bytes())
    log = tmp / f"{case}.log"
    env = {"LD_PRELOAD": str(lib), "P2D_OPEN_LOG": str(log)}
    old = {k: os.environ.get(k) for k in env}
    case_dir = (evaluators.REPRO / evaluators.CASES[case]["dir"]).resolve()
    try:
        os.environ.update(env)   # the dispatcher passes its environment to the evaluator's process
        res = evaluators.evaluate({"case": case, "product_dir": str(folder), "condition": "paper"})
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    seen = []
    for line in (log.read_text().splitlines() if log.is_file() else []):
        p = os.path.normpath(line)
        if p.startswith(DROP) or p.endswith((".py", ".pyc", ".so")) or "__pycache__" in p or p.startswith(str(tmp)):
            continue
        if p not in seen:
            seen.append(p)
    reads = []
    for p in seen:
        q = Path(p)
        if not q.is_file():
            continue
        real = q.resolve()
        inside = q.is_relative_to(case_dir) or real.is_relative_to(case_dir)
        reads.append({"path": str(q.relative_to(case_dir)) if q.is_relative_to(case_dir) else p,
                      "resolved": str(real), "inside_case": inside, "bytes": real.stat().st_size})
    return {"product": product["label"], "score": res.get("score"), "status": res.get("status"),
            "case_dir": str(case_dir), "reads": reads}


def main(cases: list[str]) -> dict:
    rows = json.loads((TESTS / "real_products.json").read_text())["products"]
    cases = cases or sorted({r["case"] for r in rows})
    out_file = DATA / "reference_reads.json"
    out = json.loads(out_file.read_text()) if out_file.is_file() else {}
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        lib = _shim(tmp)
        for c in cases:   # one at a time: the log is chosen through the process environment
            out[c] = audit(c, _product(c, rows), lib, tmp)
            print(c, out[c]["status"], out[c]["score"], len(out[c]["reads"]), "files", flush=True)
    out_file.write_text(json.dumps(dict(sorted(out.items())), indent=1) + "\n")
    return out


if __name__ == "__main__":
    main(sys.argv[1:])
