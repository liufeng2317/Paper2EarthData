"""MCP server over a ``ProductStore`` (stdio transport). Requires the ``mcp`` SDK (2.x)."""
from __future__ import annotations

import argparse
import json
import time
from typing import Any

from mcp.server.mcpserver import MCPServer

from ..products import ProductError, ProductStore

INSTRUCTIONS = (
    "Executable data products: each product is a dataset plus the workflow that built it, its parameters, "
    "method decisions and evidence. Start with list_products (or the resource product://list; search narrows it) "
    "and describe, which also lists every quality check with its metric and value. regenerate rebuilds a product, "
    "optionally for a subset (e.g. {\"latitude\": [5.0, 5.3], \"time\": [\"1990-01\", \"2000-12\"]} by coordinate "
    "value, or {\"station\": [\"A\", \"B\", \"C\"]} by column value; [lo, hi] of two numbers or two dates is an "
    "inclusive range, a date bound covering its whole year, month or day, any other list selects the listed "
    "values; {\"min\": lo, \"max\": hi} and {\"values\": [...]} are explicit; a variable along one dimension, such as a "
    "site class, selects by its values, e.g. {\"igbp\": [\"GRA\"]}), with changed parameters, or on new input data "
    "(input_dir: a folder laid out like the product's original input, i.e. the files named in its io_spec); it "
    "returns a job_id -- "
    "call job_status with wait_seconds (up to 300) until the state is succeeded or failed. To run a product on new data, "
    "prepare a folder in the form its inputs declare (describe lists their structure; read sample_input/<path> shows an "
    "example of each input file) and pass it as input_dir. verify re-runs the product's own checks. query returns "
    "statistics and a preview of one variable and writes the full subset to a file."
)


def _ok(value: Any) -> str:
    return json.dumps(value, indent=1, default=str)


def build_server(store: ProductStore) -> MCPServer:
    server = MCPServer(name="paper2earthdata-products", instructions=INSTRUCTIONS)

    def guarded(fn, *args, **kwargs) -> str:
        try:
            return _ok(fn(*args, **kwargs))
        except ProductError as exc:
            return _ok({"error": str(exc)})

    def logged(name: str, fn, *args) -> str:
        # list_products, describe and job_status are not logged by the store (it logs reads and actions); log them here
        # so the call record covers every tool an agent uses
        t0 = time.time()
        try:
            value, status = fn(*args), "ok"
        except ProductError as exc:
            value, status = {"error": str(exc)}, f"error: {exc}"[:300]
        store._log("tool", name, {"args": list(args)}, status, time.time() - t0)
        return _ok(value)

    @server.tool(description="List the executable data products served here (id, name, version, maturity level); "
                             "search keeps those matching all its words (name, description, variables).")
    def list_products(search: str | None = None) -> str:
        return logged("list_products", store.list_products, search)

    @server.resource("product://list", name="list", mime_type="application/json")
    def product_list() -> str:
        return _ok(store.list_products())

    @server.tool(description="What a product is: inputs and outputs with their declared structure (columns or variables, "
                             "units, dimensions), the files of its sample input, parameters with allowed values, method "
                             "decisions, evidence summary, regeneration options and limitations.")
    def describe(product_id: str) -> str:
        return logged("describe", store.summary, product_id)

    @server.tool(description="Read one product file: manifest, readme, workflow_readme, io_spec, params, decisions, "
                             "pipeline, quality_report, evidence, stage/<stage name> (construction source code), "
                             "sample_input (the files of the shipped sample input), or sample_input/<path> (the structure "
                             "and first rows of one sample input file: an example of the input the workflow expects).")
    def read(product_id: str, name: str) -> str:
        return guarded(store.read, product_id, name)

    @server.tool(description="Rebuild a product, optionally for a subset of its input (by coordinate, column value, or "
                             "the values of a variable along one dimension), with changed parameters, or on new input "
                             "data: input_dir is a folder laid out like the product's original input (the files named in "
                             "its io_spec), within the input roots this server allows; subset and input_dir cannot be "
                             "combined. Returns a job_id; call job_status with wait_seconds.")
    def regenerate(product_id: str, subset: dict | None = None, params: dict | None = None,
                   input_dir: str | None = None) -> str:
        return guarded(store.regenerate, product_id, subset=subset, params=params, input_dir=input_dir)

    @server.tool(description="State of a regenerate or verify job; on success includes the output folder, a difference "
                             "report against the delivered product and the evidence summary. wait_seconds (up to 300) "
                             "waits while the job is running.")
    def job_status(job_id: str, wait_seconds: float = 0) -> str:
        return logged("job_status", store.job_status, job_id, wait_seconds)

    @server.tool(description="Re-run the product's own checks on the delivered product (target = product_id) or on a "
                             "regeneration (target = job_id). sample=true runs the quick self-check. Returns a job_id "
                             "for products; poll job_status.")
    def verify(target: str, sample: bool = False) -> str:
        return guarded(store.verify, target, sample=sample)

    @server.tool(description="Statistics, coordinate ranges and a small preview of one variable (or table column, or "
                             "GeoTIFF band; 'all' for every band) of a product or a regeneration job, optionally for a "
                             "subset; the full subset is written to a file. output names the data file when several "
                             "hold the variable.")
    def query(target: str, variable: str, subset: dict | None = None, preview: int = 20,
              output: str | None = None) -> str:
        return guarded(store.query, target, variable, subset=subset, preview=preview, output=output)

    for name in ("summary", "manifest", "readme", "io_spec", "params", "decisions", "evidence"):
        def make(n):
            def read_resource(product_id: str) -> str:
                return store.read(product_id, n)
            return read_resource
        server.resource(f"product://{{product_id}}/{name}", name=name, mime_type="application/json"
                        if name not in ("readme",) else "text/markdown")(make(name))
    return server


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Serve executable data products over MCP (stdio).")
    ap.add_argument("--root", required=True, help="directory searched for deliverables folders")
    ap.add_argument("--state", required=True, help="writable directory for jobs, queries and the call log")
    ap.add_argument("--python", help="interpreter that runs product workflows (the code environment)")
    ap.add_argument("--allow-input", action="append", default=[], help="directory callers may pass as input_dir")
    ap.add_argument("--input", action="append", default=[], metavar="PRODUCT_ID=DIR",
                    help="original input of a product, when its audit record has none")
    ap.add_argument("--product-python", action="append", default=[], metavar="PRODUCT_ID=PYTHON",
                    help="code environment of one product, when it differs from --python")
    ap.add_argument("--memory-gb", type=float, default=32.0,
                    help="address-space limit of workflow runs; 0 for none")
    ap.add_argument("--timeout", type=int, default=3600)
    a = ap.parse_args(argv)
    store = ProductStore(a.root, a.state, python=a.python, allowed_input_roots=a.allow_input,
                         input_overrides=dict(x.split("=", 1) for x in a.input),
                         python_overrides=dict(x.split("=", 1) for x in a.product_python), timeout=a.timeout,
                         memory_gb=a.memory_gb)
    build_server(store).run("stdio")


if __name__ == "__main__":
    main()
