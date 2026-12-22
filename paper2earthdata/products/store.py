"""Generic interface to executable data products.

One ``ProductStore`` mounts a root directory and serves every deliverables folder under it
that carries ``manifest.json`` and ``workflow/run.py`` (contract v1). It depends only on
the deliverables layout -- not on any agent runtime -- so any product built to the
contract, by any agent, is served the same way. The MCP server is a thin binding over it.

Read-only resources: summary, manifest, READMEs, io_spec, params, decisions, evidence, and
stage sources (reading a stage source is logged).

Actions:
    list_products()
    regenerate(product_id, subset=None, params=None, input_dir=None) -> job
    verify(product_id | job_id, sample=False)                          -> job
    job_status(job_id)
    query(product_id | job_id, variable, subset=None)

``subset`` is declarative: ``{"latitude": [5.0, 5.3], "time": ["1990-01", "2000-12"]}``
selects by coordinate value (NetCDF) and ``{"station": ["A", "B"]}`` by column value
(tables); the server cuts the product's original input, so a caller never builds input
files. Workflows run in a sandboxed subprocess on a copy, writing only under the state
directory. Every call is appended to ``calls.jsonl``.
"""
from __future__ import annotations

import functools
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
DATA_OPS = HERE / "data_ops.py"
SAMPLE_SUBSET = HERE / "sample_subset.py"
ROLE_DIRS = {"data": "data", "figure": "figures"}
SAFE_ID = re.compile(r"[^A-Za-z0-9_.-]+")


class ProductError(ValueError):
    """A request the store refuses (unknown product, path outside the allowed roots, ...)."""


def _json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _within(path: Path, roots: list[Path]) -> bool:
    p = Path(path).resolve()
    return any(p == r or r in p.parents for r in (Path(x).resolve() for x in roots))


def _subset_keys(pipe: dict) -> list[str]:
    """The keys a subset can use, from the pipeline's sample definition: {"dims": {...}} as
    pipeline.json declares it, or the dimensions given directly (as a hand-written contract may)."""
    sub = pipe.get("sample", {}).get("input_subset") or {}
    keys = sub.get("dims", sub) if isinstance(sub, dict) else {}
    return sorted(set(keys)) if isinstance(keys, dict) else []


class ProductStore:
    def __init__(self, root: Path | str, state_dir: Path | str, *, python: str | None = None,
                 allowed_input_roots: list[Path | str] | None = None, input_overrides: dict[str, str] | None = None,
                 python_overrides: dict[str, str] | None = None,
                 timeout: int = 3600, memory_gb: float = 32.0, max_query_bytes: int = 200_000_000):
        self.root = Path(root).resolve()
        self.state = Path(state_dir).resolve()
        self.state.mkdir(parents=True, exist_ok=True)
        self.python = python or sys.executable
        self.python_overrides = dict(python_overrides or {})  # product id -> its code environment
        self.allowed_input_roots = [Path(p).resolve() for p in (allowed_input_roots or [])]
        self.input_overrides = {k: Path(v) for k, v in (input_overrides or {}).items()}
        self.timeout, self.memory_gb, self.max_query_bytes = timeout, memory_gb, max_query_bytes
        self._jobs: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._counter = itertools.count(1)
        self._products: dict[str, Path] = {}
        self.refresh()

    # ------------------------------------------------------------------ discovery and logging

    def refresh(self) -> None:
        found: dict[str, Path] = {}
        # a mounted root may hold symbolic links to deliverables folders; a deliverables folder
        # is not searched further
        manifests = []
        for dp, dirs, files in os.walk(self.root, followlinks=True):
            if "manifest.json" in files:
                manifests.append(Path(dp) / "manifest.json")
                dirs.clear()
        for manifest in sorted(manifests):
            d = manifest.parent
            if not (d / "workflow" / "run.py").is_file() or "__pycache__" in d.parts:
                continue
            m = _json(manifest, {})
            if m.get("schema_version") != "deliverables/v1":
                continue
            p = m.get("product", {})
            pid = SAFE_ID.sub("_", f"{p.get('name', d.name)}@{p.get('version', '0')}")
            if pid in found:
                pid = SAFE_ID.sub("_", f"{pid}@{d.relative_to(self.root)}")
            found[pid] = d
        self._products = found

    def _log(self, kind: str, name: str, args: dict, status: str, seconds: float, **extra) -> None:
        rec = {"time": _now(), "kind": kind, "name": name, "args": args, "status": status,
               "seconds": round(seconds, 3), **extra}
        with self._lock, (self.state / "calls.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, default=str) + "\n")

    def _product(self, pid: str) -> Path:
        if pid not in self._products:
            self.refresh()
        if pid not in self._products:
            raise ProductError(f"unknown product {pid!r}; known: {sorted(self._products)}")
        return self._products[pid]

    # ------------------------------------------------------------------ resources

    def list_products(self, search: str | None = None) -> list[dict]:
        """Products served here; ``search`` keeps those whose id, name, description, title or
        variable names contain every word of it (case-insensitive)."""
        out = []
        words = [w for w in (search or "").lower().split() if w]
        for pid, d in sorted(self._products.items()):
            m = _json(d / "manifest.json", {})
            entry = {"product_id": pid, "name": m.get("product", {}).get("name"),
                     "version": m.get("product", {}).get("version"),
                     "level": m.get("maturity", {}).get("level"),
                     "description": m.get("product", {}).get("description")}
            if words:
                io = _json(d / "workflow" / "io_spec.json", {})
                readme = (d / "product" / "README.md").read_text(encoding="utf-8", errors="replace")[:400] \
                    if (d / "product" / "README.md").is_file() else ""
                text = " ".join([pid, str(entry["name"]), str(entry["description"]), readme] +
                                [o.get("name", "") for o in io.get("outputs", [])] +
                                [v.get("name", "") for o in io.get("outputs", []) for v in o.get("variables", [])]).lower()
                if not all(w in text for w in words):
                    continue
            out.append(entry)
        return out

    def resource(self, pid: str, name: str) -> str:
        """Read-only text of one product resource."""
        d = self._product(pid)
        files = {"manifest": d / "manifest.json", "readme": d / "product" / "README.md",
                 "workflow_readme": d / "workflow" / "README.md", "io_spec": d / "workflow" / "io_spec.json",
                 "params": d / "workflow" / "params.json", "decisions": d / "workflow" / "decisions.json",
                 "pipeline": d / "workflow" / "pipeline.json",
                 "quality_report": d / "product" / "quality" / "data_quality_report.md"}
        if name == "summary":
            return json.dumps(self.summary(pid), indent=1)
        if name == "evidence":
            recs = [_json(p, {}) for p in sorted((d / "product" / "quality" / "evidence").glob("*.json"))]
            return json.dumps(recs, indent=1)
        if name == "sample_input":
            return json.dumps(self._sample_files(d), indent=1)
        if name.startswith("sample_input/"):
            # one file of the shipped sample input: its structure and first rows or lines -- an example of the
            # input the workflow expects
            root = (d / "workflow" / "tests" / "sample_input").resolve()
            path = (root / name.split("/", 1)[1]).resolve()
            if root not in path.parents or not path.is_file():
                raise ProductError(f"no sample input file {name.split('/', 1)[1]!r}; see read(name='sample_input')")
            res = self._data_op({"op": "schema", "src": str(path)}, self.state / "ops" / "schema", pid)
            return json.dumps(res, indent=1, default=str)
        if name.startswith("stage/"):
            stage = name.split("/", 1)[1]
            path = d / "workflow" / "stages" / f"{SAFE_ID.sub('_', stage).removesuffix('.py')}.py"
            if not path.is_file():
                raise ProductError(f"no stage source {stage!r}")
            return path.read_text(encoding="utf-8")
        if name not in files:
            raise ProductError(f"unknown resource {name!r}; known: summary, evidence, stage/<name>, sample_input, "
                               f"sample_input/<path>, {sorted(files)}")
        if not files[name].is_file():
            raise ProductError(f"{name} not present in product {pid!r}")
        return files[name].read_text(encoding="utf-8")

    @staticmethod
    def _sample_files(d: Path) -> list[dict]:
        root = d / "workflow" / "tests" / "sample_input"
        return [{"path": str(f.relative_to(root)), "bytes": f.stat().st_size}
                for f in sorted(root.rglob("*")) if f.is_file()] if root.is_dir() else []

    def summary(self, pid: str) -> dict:
        """What the product is, its inputs, outputs, parameters, evidence and limits -- from
        its own files, so a caller can use it without reading code."""
        d = self._product(pid)
        m = _json(d / "manifest.json", {})
        io = _json(d / "workflow" / "io_spec.json", {})
        pipe = _json(d / "workflow" / "pipeline.json", {})
        params = _json(d / "workflow" / "params.json", {}).get("parameters", {})
        decisions = _json(d / "workflow" / "decisions.json", {}).get("decisions", [])
        recs = [_json(p, {}) for p in sorted((d / "product" / "quality" / "evidence").glob("*.json"))]
        readme = (d / "product" / "README.md").read_text(encoding="utf-8") if (d / "product" / "README.md").is_file() else ""
        lim = re.search(r"(?ims)^#+\s*(intended use and )?limitations?\b.*?$\n(.*?)(?=^#+\s|\Z)", readme)
        by = lambda key: {k: sum(1 for r in recs if r.get(key) == k) for k in sorted({r.get(key) for r in recs})}
        return {
            "product_id": pid, "name": m.get("product", {}).get("name"), "version": m.get("product", {}).get("version"),
            "description": m.get("product", {}).get("description"), "maturity_level": m.get("maturity", {}).get("level"),
            # the declared structure of every input and output (columns or variables with units, dimensions), as
            # io_spec records it, so a caller can prepare new input in the expected form
            "inputs": [{k: i.get(k) for k in ("name", "format", "description", "dimensions", "variables", "optional")
                        if i.get(k) not in (None, "", [], {})} for i in io.get("inputs", [])],
            "outputs": [{k: o.get(k) for k in ("name", "role", "format", "description", "dimensions", "variables")
                         if o.get(k) not in (None, "", [], {})} for o in io.get("outputs", [])],
            "sample_input": self._sample_files(d),
            "parameters": {k: {x: v.get(x) for x in ("value", "type", "minimum", "maximum", "enum", "description")
                               if v.get(x) is not None} for k, v in params.items()},
            "method_decisions": [{k: x.get(k) for k in ("choice", "alternatives", "sensitivity")} for x in decisions],
            "evidence": {"records": len(recs), "by_status": by("status"), "by_anchor": by("anchor_type"),
                         # what each check measured and how (metric definitions live here, not in code)
                         "checks": [{k: (str(r[k])[:300] if k in ("value", "notes", "anchor") else r[k])
                                     for k in ("check", "status", "anchor_type", "metric", "value", "threshold",
                                               "anchor", "notes") if r.get(k) not in (None, "")} for r in recs]},
            "regeneration": {"locality_preserving": pipe.get("sample", {}).get("locality_preserving"),
                             "sample": pipe.get("sample", {}).get("description"),
                             "subset_keys": _subset_keys(pipe)},
            "limitations": (lim.group(2).strip()[:2000] if lim else None),
        }

    # ------------------------------------------------------------------ sandbox and jobs

    def _sandbox_env(self) -> dict:
        env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR") if k in os.environ}
        # Best effort against network use: no proxies, and none inherited. Not a firewall.
        env.update(PYTHONHASHSEED="0", no_proxy="*", NO_PROXY="*")
        return env

    def _run(self, argv: list[str], cwd: Path, timeout: int | None = None) -> subprocess.CompletedProcess:
        limit = int(self.memory_gb * (1 << 30))

        def limits():  # applied in the child only
            import resource
            resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        # memory_gb <= 0: no address-space limit (allocators such as Arrow's reserve far more
        # virtual memory than they use: a limit can fail a product that uses much less)
        return subprocess.run(argv, cwd=cwd, env=self._sandbox_env(), capture_output=True, text=True,
                              timeout=timeout or self.timeout, preexec_fn=limits if limit > 0 else None)

    def _python(self, pid: str | None) -> str:
        return self.python_overrides.get(pid, self.python) if pid else self.python

    def _data_op(self, request: dict, workdir: Path, pid: str | None = None) -> dict:
        workdir.mkdir(parents=True, exist_ok=True)
        req = workdir / f"op_{next(self._counter)}.json"
        req.write_text(json.dumps(request))
        p = self._run([self._python(pid), str(DATA_OPS), str(req)], cwd=workdir)
        try:
            res = json.loads(p.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            raise ProductError(f"data operation failed: {(p.stderr or p.stdout)[-600:]}")
        if not res.get("ok"):
            raise ProductError(res.get("error", "data operation failed"))
        return res["result"]

    def _new_job(self, kind: str, pid: str, args: dict) -> tuple[str, Path]:
        job_id = f"job-{time.strftime('%Y%m%dT%H%M%S', time.gmtime())}-{next(self._counter):03d}"
        jdir = self.state / "jobs" / job_id
        jdir.mkdir(parents=True)
        job = {"job_id": job_id, "kind": kind, "product_id": pid, "args": args, "state": "running",
               "started": _now(), "dir": str(jdir)}
        with self._lock:
            self._jobs[job_id] = job
        (jdir / "job.json").write_text(json.dumps(job, indent=1))
        return job_id, jdir

    def _finish(self, job_id: str, **fields) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.update(fields, finished=_now())
        Path(job["dir"], "job.json").write_text(json.dumps(job, indent=1, default=str))

    def _spawn(self, job_id: str, fn, *args) -> None:
        def work():
            try:
                self._finish(job_id, state="succeeded", result=fn(*args))
            except subprocess.TimeoutExpired:
                self._finish(job_id, state="failed", error=f"timeout after {self.timeout}s")
            except Exception as exc:  # recorded on the job, never raised into the caller's thread
                self._finish(job_id, state="failed", error=f"{type(exc).__name__}: {exc}")
        threading.Thread(target=work, daemon=True).start()

    def job_status(self, job_id: str, wait_seconds: float = 0) -> dict:
        """State of a job; with ``wait_seconds`` (at most 300) wait while it is running, so a caller
        needs one call per wait instead of polling."""
        end = time.time() + max(0.0, min(float(wait_seconds or 0), 300.0))
        while True:
            job = self._jobs.get(job_id) or _json(self.state / "jobs" / SAFE_ID.sub("_", job_id) / "job.json")
            if not job:
                raise ProductError(f"unknown job {job_id!r}")
            if job.get("state") != "running" or time.time() >= end:
                return {k: v for k, v in job.items() if k != "dir"}
            time.sleep(1.0)

    def wait(self, job_id: str, timeout: float = 7200, poll: float = 0.5) -> dict:
        end = time.time() + timeout
        while time.time() < end:
            st = self.job_status(job_id)
            if st["state"] != "running":
                return st
            time.sleep(poll)
        raise TimeoutError(job_id)

    # ------------------------------------------------------------------ inputs

    def original_input(self, pid: str) -> Path:
        """The input the product was built from: override, else the product's audit record."""
        if pid in self.input_overrides:
            return self.input_overrides[pid]
        d = self._product(pid)
        ref = _json(d / "audit" / "run_reference.json", {})
        if ref.get("input_view"):
            view = self.state / "inputs" / pid
            view.mkdir(parents=True, exist_ok=True)
            for entry in ref["input_view"].values():
                link = view / entry["name"]
                if not link.exists() and not link.is_symlink():
                    link.symlink_to(entry["location"])
            return view
        if ref.get("input_dir"):
            return Path(ref["input_dir"])
        raise ProductError(f"product {pid!r} records no input location; configure an input override")

    def _prepare_input(self, pid: str, jdir: Path, subset: dict | None, input_dir: str | None) -> tuple[Path, dict]:
        """The job's input folder, and the indices kept per cut dimension ({"ranges", "values"})."""
        if input_dir:
            if subset:  # a subset cuts the original input; it is never applied to another one silently
                raise ProductError("give either subset (of the original input) or input_dir, not both")
            if not _within(Path(input_dir), self.allowed_input_roots + [self.original_input(pid)]):
                raise ProductError(f"input_dir {input_dir!r} is outside the allowed input roots")
            return Path(input_dir).resolve(), {}
        original = self.original_input(pid)
        if not subset:
            return original, {}
        io = _json(self._product(pid) / "workflow" / "io_spec.json", {})
        target = jdir / "input"
        target.mkdir()
        ranges: dict = {}
        picked: dict = {}
        cut_any, deferred, cut_pairs = False, [], []
        for item in io.get("inputs", []):
            src, dst = original / item["name"], target / item["name"]
            dst.parent.mkdir(parents=True, exist_ok=True)
            res = None
            if src.is_file() and src.name.endswith((".nc", ".nc4", ".csv", ".csv.gz", ".parquet")):
                try:
                    res = self._data_op({"op": "cut", "src": str(src), "dst": str(dst), "subset": subset}, jdir / "ops", pid)
                except ProductError as exc:
                    if not re.search(r"unknown (dimension|column)", str(exc)):
                        raise
            if res is not None:
                cut_any = True
                ranges.update(res.get("index_ranges") or {})
                picked.update(res.get("index_values") or {})
                cut_pairs.append((str(src), str(dst)))
            else:
                deferred.append((src, dst))
        for src, dst in deferred:  # tables indexing a cut dimension through <dim>_index follow the cut
            col = next((f"{d}_index" for d in list(ranges) + list(picked)), None)
            if col and src.name.endswith((".csv", ".csv.gz", ".parquet")):
                dim = col[:-6]
                kept = picked[dim] if dim in picked else range(*ranges[dim])
                try:
                    self._data_op({"op": "cut", "src": str(src), "dst": str(dst),
                                   "subset": {col: {"values": [str(v) for v in kept]}}}, jdir / "ops", pid)
                    cut_pairs.append((str(src), str(dst)))
                    continue
                except ProductError:
                    pass
            if src.is_file() and src.suffix == ".json":  # a manifest of the inputs: refreshed below
                shutil.copy2(src, dst)
            else:
                dst.symlink_to(src.resolve())
        if not cut_any:
            raise ProductError(f"no input of {pid!r} has the dimensions or columns {sorted(subset)}")
        if cut_pairs:  # input manifests name the cut files' new checksums, sizes and row counts
            spec = jdir / "ops" / "refresh.json"
            spec.write_text(json.dumps({"refresh": {"sample_dir": str(target), "cut": cut_pairs}}))
            self._run([self._python(pid), str(SAMPLE_SUBSET), str(spec)], cwd=jdir)
        return target, {"ranges": ranges, "values": picked}

    # ------------------------------------------------------------------ actions

    def _logged(kind: str):
        def deco(fn):
            @functools.wraps(fn)
            def wrapper(self, *args, **kwargs):
                t0 = time.time()
                try:
                    out = fn(self, *args, **kwargs)
                    self._log(kind, fn.__name__, {"args": args, **kwargs}, "ok", time.time() - t0)
                    return out
                except Exception as exc:
                    self._log(kind, fn.__name__, {"args": args, **kwargs}, f"error: {exc}"[:300], time.time() - t0)
                    raise
            return wrapper
        return deco

    @_logged("resource")
    def read(self, pid: str, name: str) -> str:
        text = self.resource(pid, name)
        if name.startswith("stage/"):
            self._log("resource", "source_read", {"product_id": pid, "stage": name}, "ok", 0.0, source_read=True)
        return text

    @_logged("tool")
    def regenerate(self, product_id: str, subset: dict | None = None, params: dict | None = None,
                   input_dir: str | None = None) -> dict:
        d = self._product(product_id)
        job_id, jdir = self._new_job("regenerate", product_id, {"subset": subset, "params": params, "input_dir": input_dir})
        self._spawn(job_id, self._regenerate, product_id, d, jdir, subset, params, input_dir)
        return {"job_id": job_id, "state": "running"}

    def _regenerate(self, pid, d, jdir, subset, params, input_dir) -> dict:
        shutil.copytree(d / "workflow", jdir / "workflow", ignore=shutil.ignore_patterns("__pycache__", "tests"))
        inp, kept = self._prepare_input(pid, jdir, subset, input_dir)
        argv = [self._python(pid), str(jdir / "workflow" / "run.py"), "--input", str(inp), "--output", str(jdir / "output")]
        if params:
            (jdir / "params.json").write_text(json.dumps(params))
            argv += ["--params", str(jdir / "params.json")]
        p = self._run(argv, cwd=jdir)
        rec = _json(jdir / "output" / "run_record.json", {})
        if rec.get("status") != "succeeded":
            raise ProductError(f"workflow failed: {rec.get('error') or (p.stderr or p.stdout)[-600:]}")
        report = self._difference_report(pid, d, jdir, subset, params, input_dir, kept)
        (jdir / "output" / "difference_report.json").write_text(json.dumps(report, indent=1))
        return {"output": str(jdir / "output"), "difference_report": report, "warnings": rec.get("warnings", []),
                "evidence": self._evidence_summary(jdir / "output" / "quality" / "evidence")}

    def _difference_report(self, pid, d, jdir, subset, params, input_dir, kept) -> dict:
        """Each data output against the delivered product: as a whole for a reproduction; for a
        subset of a locality-preserving product, against the delivered output cut by the same
        subset (outputs without the subset's dimensions or columns are not compared)."""
        io = _json(d / "workflow" / "io_spec.json", {})
        pipe = _json(d / "workflow" / "pipeline.json", {})
        tol = pipe.get("reproduction", {}).get("tolerance", {}).get("default", {})
        out = {"relation": "reproduction" if not (subset or params or input_dir) else "changed", "outputs": {}}
        local = pipe.get("sample", {}).get("locality_preserving") and subset and not (params or input_dir)
        for o in io.get("outputs", []):
            if o.get("role", "data") != "data":
                continue
            got, want = jdir / "output" / "data" / o["name"], d / "product" / "data" / o["name"]
            entry: dict = {"summary": self._data_op({"op": "summary", "src": str(got)}, jdir / "ops", pid)}
            if local:
                cut = jdir / "delivered_subset" / o["name"]
                try:
                    self._data_op({"op": "cut", "src": str(want), "dst": str(cut), "subset": subset}, jdir / "ops", pid)
                    want = cut
                except ProductError as exc:
                    entry["compared_with_delivered"] = {"status": "not_compared", "reason": str(exc)[:300]}
                    want = None
            if want is not None and (out["relation"] == "reproduction" or local):
                entry["compared_with_delivered"] = self._data_op(
                    {"op": "compare", "got": str(got), "want": str(want), "runner": str(jdir / "workflow" / "run.py"),
                     "rtol": tol.get("rtol", 1e-9), "atol": tol.get("atol", 1e-12), "subset": None}, jdir / "ops", pid)
            out["outputs"][o["name"]] = entry
        if kept and (kept.get("ranges") or kept.get("values")):
            out["input_indices_kept"] = kept
        return out

    def _evidence_summary(self, folder: Path) -> dict:
        recs = [_json(p, {}) for p in sorted(Path(folder).glob("*.json"))]
        return {"records": len(recs),
                "by_status": {s: sum(r.get("status") == s for r in recs) for s in sorted({r.get("status") for r in recs})},
                "failed": [r.get("check") for r in recs if r.get("status") == "failed"]}

    @_logged("tool")
    def verify(self, target: str, sample: bool = False) -> dict:
        """Re-run the product's own checks: the delivered product (``target`` = product id),
        or a regeneration job (``target`` = job id). ``sample`` runs the quick self-check."""
        if target.startswith("job-"):
            job = self.job_status(target)
            if job.get("state") != "succeeded":
                raise ProductError(f"job {target} has not succeeded")
            return {"target": target, "state": "succeeded",
                    "evidence": self._evidence_summary(Path(job["result"]["output"]) / "quality" / "evidence")}
        d = self._product(target)
        job_id, jdir = self._new_job("verify", target, {"sample": sample})
        self._spawn(job_id, self._verify, target, d, jdir, sample)
        return {"job_id": job_id, "state": "running"}

    def _verify(self, pid, d, jdir, sample) -> dict:
        shutil.copytree(d / "workflow", jdir / "workflow", ignore=shutil.ignore_patterns("__pycache__"))
        if sample:
            shutil.copytree(d / "product", jdir / "product")
            self._run([self._python(pid), str(jdir / "workflow" / "run.py"), "--sample", "--output", str(jdir / "sample")],
                      cwd=jdir)
            res = _json(jdir / "sample" / "sample_check.json")
            if res is None:
                rec = _json(jdir / "sample" / "run_record.json", {})
                raise ProductError(f"sample run failed: {rec.get('error')}")
            return {"sample_check": res}
        # evidence stages on the delivered outputs: seed each construct stage's output group. When
        # an evidence stage would read an output the product does not ship (an intermediate the
        # workflow regenerates), the whole workflow is re-run instead and its data compared with
        # the delivered product, so the evidence is about what was delivered.
        pipe = _json(d / "workflow" / "pipeline.json", {})
        stages_dir = jdir / "output" / "_stages"
        missing = []
        for st in pipe.get("stages", []):
            if st.get("role") == "evidence":
                continue
            group = stages_dir / (st.get("output_group") or st["name"])
            group.mkdir(parents=True, exist_ok=True)
            for name in st.get("outputs", []):
                for cand in (d / "product" / "data" / name, d / "product" / "figures" / name,
                             d / "product" / "quality" / "records" / name):
                    if cand.is_dir():
                        shutil.copytree(cand, group / name)
                        break
                    if cand.is_file():
                        shutil.copy2(cand, group / name)
                        break
                else:
                    missing.append(name)
        full = bool(missing)
        if full:
            shutil.rmtree(jdir / "output", ignore_errors=True)
        argv = [self._python(pid), str(jdir / "workflow" / "run.py"), "--input", str(self.original_input(pid)),
                "--output", str(jdir / "output")] + ([] if full else ["--stages", "evidence"])
        p = self._run(argv, cwd=jdir)
        rec = _json(jdir / "output" / "run_record.json", {})
        if rec.get("status") != "succeeded":
            raise ProductError(f"{'workflow' if full else 'evidence stages'} failed: "
                               f"{rec.get('error') or (p.stderr or p.stdout)[-600:]}")
        mode = {"mode": "evidence stages on the delivered outputs"}
        if full:
            io = _json(d / "workflow" / "io_spec.json", {})
            tol = pipe.get("reproduction", {}).get("tolerance", {}).get("default", {})
            mode = {"mode": "full re-run (the evidence stages read intermediates the product does not ship: "
                            f"{sorted(missing)[:6]})",
                    "data_compared_with_delivered": {
                        o["name"]: self._data_op({"op": "compare", "got": str(jdir / "output" / "data" / o["name"]),
                                                  "want": str(d / "product" / "data" / o["name"]),
                                                  "runner": str(jdir / "workflow" / "run.py"),
                                                  "rtol": tol.get("rtol", 1e-9), "atol": tol.get("atol", 1e-12),
                                                  "subset": None}, jdir / "ops", pid).get("status")
                        for o in io.get("outputs", []) if o.get("role", "data") == "data"}}
        return {"evidence": self._evidence_summary(jdir / "output" / "quality" / "evidence"),
                "records_dir": str(jdir / "output" / "quality" / "evidence"), **mode}

    @_logged("tool")
    def query(self, target: str, variable: str, subset: dict | None = None, preview: int = 20,
              output: str | None = None) -> dict:
        """Statistics and a small preview of one variable (or table column, or GeoTIFF band) of
        the delivered product or of a regeneration job; the full subset is written to a file.
        ``output`` names the data file when several hold the variable."""
        if target.startswith("job-"):
            job = self.job_status(target)
            if job.get("state") != "succeeded":
                raise ProductError(f"job {target} has not succeeded")
            data, pid = Path(job["result"]["output"]) / "data", job["product_id"]
        else:
            pid = target
            data = self._product(target) / "product" / "data"
        io = _json(self._product(pid) / "workflow" / "io_spec.json", {})
        outputs = [o for o in io.get("outputs", []) if o.get("role", "data") == "data"]
        if output:
            outputs = [o for o in outputs if o["name"] == output]
            if not outputs:
                raise ProductError(f"no data output {output!r}")
        named = [o for o in outputs if variable in [v.get("name") for v in o.get("variables", [])]]
        qdir = self.state / "queries"
        errors = []
        for o in named or outputs:
            src = data / o["name"]
            if not src.is_file():
                continue
            suffix = "".join(Path(o["name"]).suffixes) or ".out"
            out = qdir / f"q{time.strftime('%Y%m%dT%H%M%S', time.gmtime())}_{next(self._counter):03d}{suffix}"
            try:
                res = self._data_op({"op": "query", "src": str(src), "variable": variable, "subset": subset or {},
                                     "out": str(out), "preview": max(0, min(int(preview), 200))}, qdir / "ops", pid)
            except ProductError as exc:
                errors.append(f"{o['name']}: {exc}")
                continue
            if out.stat().st_size > self.max_query_bytes:
                out.unlink()
                raise ProductError(f"subset larger than {self.max_query_bytes} bytes; narrow the subset")
            return dict(res, source=o["name"])
        raise ProductError(f"variable {variable!r} not found; " + "; ".join(errors)[:600])
