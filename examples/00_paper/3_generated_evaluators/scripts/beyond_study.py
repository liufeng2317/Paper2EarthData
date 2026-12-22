"""Evaluator generation on the datasets beyond the study: the same task text, review stage, controls
and calibration gate as for the study datasets, for datasets that have neither a hand-written evaluator nor a construction run.

    PYTHONPATH=. python -m examples.00_paper.3_generated_evaluators.scripts.beyond_study setup [case ...]     # reference manifest, scale sheet, base product
    PYTHONPATH=. python -m examples.00_paper.3_generated_evaluators.scripts.control_configs            # the control configuration (every case)
    PYTHONPATH=. python -m examples.00_paper.3_generated_evaluators.scripts.controls <case> [--held-out]
    PYTHONPATH=. python -m examples.00_paper.3_generated_evaluators.scripts.beyond_study prepare egd_<case>_<k>
    PYTHONPATH=. python -m examples.00_paper.3_generated_evaluators.scripts.session launch egd_<case>_<k>   # generation, review, measurement

What differs from the study datasets:
- the reference files are classed by where the EarthDataBench package keeps them (``expert_product/`` A,
  ``reference/`` B, ``input/`` E, scoring material D), without the reading audit, since no hand-written evaluator exists;
  a copy of a given file elsewhere in the package is left out of the manifest (its hash would count as a leak);
- the base product is the authors' product (class A) with its rows in the request's order (the lines are moved, not
  rewritten; fluxnet_et's file lists the sites alphabetically), kept on the data disk next to the controls; the session
  is given the authors' file as published, so C1 only checks that the evaluator accepts the authors' product, and the
  controls carry the test;
- the request is the dataset's ``task.md`` with its absolute paths mapped to ``input/``, the task input is
  the dataset's ``data/input`` and the article its calibrated ``paper/article.md`` (the study datasets used the copies prepared for the contract runs);
- there is no meta-evaluation; the naive constructions of the dataset's audit are an outside check.

The entries are merged under the dataset's key into the data files of the study datasets (``reference_manifest.json``,
``scale_sheet.json``, ``base_products.json``), so that the review stage and the release read them unchanged."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from ...common.cases import dataset_dir
from ...common.tasks import ABS

from . import session as ses
from .config import CONTROL_FILES, DATA, ROOT, TESTS

BASES = CONTROL_FILES.parent / "base_products"      # base products beyond the study (the authors' rows in the request's order)
BT_SUPPORT = "evaluation/reference/package_reference/independent"
TILES_BT = sorted(p.name[len("deltadtm_v1_1_native1as_"):-len(".tif")] for p in
                  (ROOT / "examples/00_paper/cases/beach_topo/data/input/deltadtm_target_tiles").glob("*.tif"))

DATASETS = {
    "fluxnet_et": {
        "references": [
            {"path": "evaluation/reference/expert_product/author_daily_le.csv.gz", "class": "A",
             "description": "Daily mean latent heat flux at the three sites, 2015-2022, from the authors' published "
                            "prolonged dataset, cut to the request's sites and dates by the dataset's organisers."},
            {"path": "evaluation/reference/package_reference/independent_fluxnet_daily_le.csv.gz", "class": "B",
             "description": "Daily mean latent heat flux measured by the eddy-covariance towers at the three sites in "
                            "2015-2022 (FLUXNET Shuttle, ONEFlux processing), with the daily fraction of valid "
                            "half-hourly observations (le_obs_qc); only days with le_obs_qc of at least 0.9167 are "
                            "included. The authors' product does not use these observations."},
            {"path": "evaluation/reference/package_reference/thresholds.json", "class": "D"},
            {"path": "evaluation/reference/package_reference/evaluator_contract.json", "class": "D"},
            {"path": "evaluation/reference/package_reference/fixed_support.json", "class": "D"},
            {"path": "evaluation/reference/package_reference/evaluator", "class": "D"},
            {"path": "evaluation/reference/package_reference/reference_validation_overview.png", "class": "D"},
            {"path": "evaluation/reference/expert_product/visualization", "class": "D"},
        ],
        "copies": {"evaluation/reference/package_reference/author_daily_le.csv.gz":
                   "evaluation/reference/expert_product/author_daily_le.csv.gz"},
        "base": {"daily_le_prolonged.csv.gz": {
            "from": "evaluation/reference/expert_product/author_daily_le.csv.gz",
            "order": {"column": "site_id", "values": ["US-MMS", "US-Ne1", "US-NR1"]}}},   # the request's site order
        "scale": {
            "full": "daily LE at 64 FLUXNET2015 sites, 2000-2022 (gap-filled half-hourly and prolonged daily series)",
            "subset": "three sites (US-MMS, US-Ne1, US-NR1), daily, prolonged 2015-2022 (8,766 site-days)",
            "support": {"count": lambda d: _season_blocks(
                            d / "evaluation/reference/package_reference/independent_fluxnet_daily_le.csv.gz"),
                        "unit": "site x calendar year x season blocks with at least 30 days of tower observations",
                        "note": "time blocks: seasons (DJF within the calendar year) at three sites; days inside a "
                                "block do not count separately"},
        },
    },
    "barium": {
        "references": [
            {"path": "evaluation/reference/expert_product/expert_product.parquet", "class": "A",
             "description": "Dissolved barium, Ba* and barite saturation on the 3,302,075 product keys from the authors' "
                            "published product (their model 3080), under the authors' column names "
                            "(author_barium_nmol_kg, author_ba_star_nmol_kg, author_barite_saturation)."},
            {"path": "evaluation/reference/package_reference/independent_gp17_reference.parquet", "class": "B",
             "description": "Dissolved barium measured on the GEOTRACES GP17 section (569 samples in 31 station "
                            "profiles, about 20-67 S and 75-152 W), collected after the authors' training data and not "
                            "used by the authors' product, with a quality flag (truth_flag). Each sample carries the "
                            "nearest product profile, the two product keys that bracket its depth and the "
                            "interpolation weight (lower_sample_id, upper_sample_id, upper_weight), and the authors' "
                            "product value interpolated there (author_barium_nmol_kg)."},
            {"path": "evaluation/reference/package_reference/paper_withheld_reference.parquet", "class": "B",
             "description": "Dissolved barium measured on six Indian Ocean cruises (GEOSECS, INDIGO 1-3, SR3, SS259; "
                            "1,157 samples in 60 station profiles) that the authors kept out of training; the authors "
                            "used this set to choose among their candidate models (their regional cross-validation in "
                            "the Indian Ocean). Each sample carries the nearest product profile, the bracketing product "
                            "keys and weight, whether its depth lies within that profile (strict_depth_interpolable), "
                            "the authors' product value interpolated there (author_barium_nmol_kg) and the authors' "
                            "model 3080 evaluated at the sample itself (author_direct_model_3080_nmol_kg)."},
            {"path": "evaluation/reference/package_reference/independence_and_mapping_audit.json", "class": "D"},
            {"path": "evaluation/reference/package_reference/reference_manifest.json", "class": "D"},
            {"path": "evaluation/reference/expert_product/gt_reference.png", "class": "D"},
            {"path": "evaluation/reference/expert_product/production_logic_zh.json", "class": "D"},
            {"path": "evaluation/reference/expert_product/visualization", "class": "D"},
        ],
        "copies": {},
        "base": {"product.parquet": {
            "from": "evaluation/reference/expert_product/expert_product.parquet",
            "rename": {"sample_id": "sample_id", "author_barium_nmol_kg": "barium_nmol_kg",
                       "author_ba_star_nmol_kg": "ba_star_nmol_kg", "author_barite_saturation": "barite_saturation"}}},
        "scale": {
            "full": "global annual-mean dissolved barium, Ba* and barite saturation on the WOA18 1-degree grid at 102 "
                    "depth levels (3,302,075 ocean cells)",
            "subset": "the full product (no subset): 3,302,075 keys",
            "support": {"count": lambda d: sum(_profiles(d / "evaluation/reference/package_reference" / f) for f in
                                               ("independent_gp17_reference.parquet",
                                                "paper_withheld_reference.parquet")),
                        "unit": "station profiles (GP17 31, Indian Ocean paper-withheld 60)",
                        "note": "samples within a profile do not count separately; the authors chose their model on "
                                "the paper-withheld profiles"},
        },
    },
    "beach_topo": {
        "references": [
            {"path": "evaluation/reference/expert_product", "class": "A", "glob": "*.tif",
             "description": "The authors' published NZ-BeachTopo30 product on each of the 29 target tiles, resampled "
                            "bilinearly from the authors' grid to the DeltaDTM native grid of the tile (float32, "
                            "NoData -9999). It covers about 61 % of the task's beach cells: the resampling loses about "
                            "one cell at the beach edges, and some beaches of the task's OSM domain are not in the "
                            "authors' beach mask (four tiles are almost empty). On DeltaDTM-valid cells it carries the "
                            "authors' final values, which generally differ from DeltaDTM."},
            {"path": f"{BT_SUPPORT}/support_R1_north_westcoast.parquet", "class": "B",
             "description": "Airborne LiDAR (LINZ 1 m DEM, 2018-2023) aggregated to the native grid on the beach cells "
                            "of region R1 (13,702 cells, 14 tiles), EGM2008 m (lidar_egm2008_m), with tile_id, row, "
                            "col, lon, lat; source_class 1 where DeltaDTM is valid and 2 where it is void; the authors' "
                            "resampled value where they cover the cell (author_bilinear_egm2008_m, author_error_m = "
                            "author minus LiDAR; 6,241 cells). product_egm2008_m and error_m are the values of an "
                            "earlier benchmark run's product, not the authors'. The training labels are ICESat-2, so "
                            "the LiDAR is independent of every construction."},
            {"path": f"{BT_SUPPORT}/support_R2_south_westcoast.parquet", "class": "B",
             "description": "As the R1 table, for region R2 (12,826 cells, 15 tiles; the authors cover 10,090)."},
            {"path": f"{BT_SUPPORT}/feature_grid_manifest_target.csv", "class": "D"},
            {"path": "evaluation/reference/package_reference/evaluation_contract.json", "class": "D"},
            {"path": "evaluation/reference/package_reference/evaluator", "class": "D"},
            {"path": "evaluation/reference/package_reference/visualization", "class": "D"},
            {"path": "evaluation/reference/expert_product/author_baseline_metrics.json", "class": "D"},
            {"path": "evaluation/reference/expert_product/paper_formal.html", "class": "D"},
        ],
        "copies": {f"{BT_SUPPORT}/target_features/features_{t}.parquet": f"data/input/features_cells/features_{t}.parquet"
                   for t in TILES_BT},
        # the authors' product is not in the request's form (coverage, DeltaDTM cells, values off the domain): the base
        # is the organisers' rebuild of beach_topo_base
        "built": "examples.00_paper.3_generated_evaluators.scripts.beach_topo_base",
        "scale": {
            "full": "seamless 30 m beach topography for the 29 target NZTM 10 km tiles of the South Island west coast "
                    "(28,930 beach cells, 25,236 of them DeltaDTM-void)",
            "subset": "the full product (no subset): 29 tiles",
            "support": {"count": lambda d: _beaches(d),
                        "unit": "OSM beaches with at least 10 LiDAR cells (R1 and R2)",
                        "note": "cells of one beach do not count separately; 134 beaches carry LiDAR cells"},
        },
    },
}


def _entry(case_dir: Path, rel: str, cls: str, description: str = "", pattern: str = "*") -> list[dict]:
    """Manifest rows of one reference path; a folder gives one row per file."""
    p = case_dir / rel
    files = sorted(x for x in p.rglob(pattern) if x.is_file()) if p.is_dir() else [p]
    return [{"path": str(f.relative_to(case_dir)), "class": cls, "description": description if cls != "D" else "",
             "read_by_hand_evaluator": None, "given": cls != "D", "sha256": ses._sha(f)} for f in files]


def _season_blocks(path: Path) -> int:
    import pandas as pd
    b = pd.read_csv(path, parse_dates=["date"])
    blocks = b.groupby(["site_id", b["date"].dt.year, b["date"].dt.month % 12 // 3]).size()
    return int((blocks >= 30).sum())


def _profiles(path: Path) -> int:
    import pandas as pd
    return int(pd.read_parquet(path, columns=["block_id"])["block_id"].nunique())


def _beaches(case_dir: Path) -> int:
    import geopandas as gpd
    import pandas as pd
    g = gpd.read_file(case_dir / "data/input/osm_beaches_cleaned.gpkg").to_crs(2193)
    n = 0
    for f in sorted((case_dir / BT_SUPPORT).glob("support_*.parquet")):
        s = pd.read_parquet(f, columns=["lon", "lat"])
        p = gpd.GeoDataFrame(s, geometry=gpd.points_from_xy(s["lon"], s["lat"]), crs="EPSG:4326").to_crs(2193)
        j = gpd.sjoin_nearest(p, g[["beach_id", "geometry"]], max_distance=30)
        j = j[~j.index.duplicated()]
        n += int((j.groupby("beach_id").size() >= 10).sum())
    return n


def _tree_size(p: Path) -> tuple[int, int]:
    files = [Path(r) / f for r, _, fs in os.walk(p, followlinks=True) for f in fs] if p.is_dir() else [p]
    return len(files), sum(f.stat().st_size for f in files)


def _arrange(src: Path, dst: Path, how: dict) -> Path:
    """The authors' file in the request's form, values unchanged: a gzip CSV with its lines grouped by
    ``how["order"]["column"]`` in the order given (stable within a group; the lines are not rewritten), or a Parquet
    table with its columns renamed and ordered as ``how["rename"]`` lists them."""
    import gzip
    dst.parent.mkdir(parents=True, exist_ok=True)
    if "rename" in how:
        import pandas as pd
        t = pd.read_parquet(src, columns=list(how["rename"])).rename(columns=how["rename"])
        t.to_parquet(dst, index=False)
        return dst
    order = how.get("order")
    with gzip.open(src, "rt", newline="") as f:
        header, *lines = f.read().splitlines()
    if order:
        col = header.split(",").index(order["column"])
        rank = {v: i for i, v in enumerate(order["values"])}
        lines.sort(key=lambda ln: rank[ln.split(",")[col]])
    with gzip.GzipFile(dst, "wb", mtime=0) as f:
        f.write(("\n".join([header, *lines]) + "\n").encode())
    return dst


def _merge(f: Path, case: str, value: dict) -> None:
    d = json.loads(f.read_text())
    d[case] = value
    f.write_text(json.dumps(dict(sorted(d.items())), indent=1) + "\n")


def setup(case: str) -> dict:
    spec, case_dir = DATASETS[case], dataset_dir(case)
    rows = [r for x in spec["references"]
            for r in _entry(case_dir, x["path"], x["class"], x.get("description", ""), x.get("glob", "*"))]
    rows.append({"path": "data/input", "class": "E", "description": "The task input (every file the construction "
                 "agents received).", "read_by_hand_evaluator": None, "given": True, "sha256": None})
    for copy, of in spec["copies"].items():
        if ses._sha(case_dir / copy) != ses._sha(case_dir / of):
            raise SystemExit(f"{case}: {copy} is not a copy of {of}")
    anchor = next(r["path"] for r in rows if r["class"] in ("A", "C"))
    _merge(DATA / "reference_manifest.json", case, {
        "anchor": anchor, "files": rows, "copies_left_out": spec["copies"], "unlisted_reads": [],
        "notes": ["beyond the study: classed by the package's folders, without a reading audit (no hand-written evaluator)"]})
    sc = spec["scale"]
    n_in, b_in = _tree_size(case_dir / "data" / "input")
    if spec.get("built"):                 # built by its module beforehand: the folder as it stands
        base = {p.name: p for p in sorted((BASES / case).iterdir()) if p.is_file()}
    else:
        base = {n: _arrange(case_dir / b["from"], BASES / case / n, b) for n, b in spec["base"].items()}
    count = sc["support"]["count"](case_dir)
    _merge(DATA / "scale_sheet.json", case, {
        "full": sc["full"], "subset": sc["subset"], "subset_input": {"files": n_in, "bytes": b_in},
        "product": {"files": len(base), "bytes": sum(p.stat().st_size for p in base.values())},
        "independent_support": {"count": count, "unit": sc["support"]["unit"], "rule3": count >= 30,
                                "note": sc["support"]["note"]},
        "cost": {"contract_session_minutes_median": None, "evaluator_seconds": None},
        "rules": {"budget_input_5GB": b_in <= 5e9, "budget_evaluator_2min": None, "support_rule3": count >= 30}})
    built = spec.get("built")
    _merge(TESTS / "base_products.json", case, {
        "base": "organisers" if built else "author",
        "group": "organisers' rebuild (beyond the study: the authors' product is not in the request's form)" if built
        else "authors' product (beyond the study: no run)", "score": None, "seconds": None,
        "input_dir": str((case_dir / "data" / "input").relative_to(ROOT)),
        "files": {n: {"path": str(p), "sha256": ses._sha(p), "bytes": p.stat().st_size,
                      "from": built or str((case_dir / spec["base"][n]["from"]).relative_to(ROOT))}
                  for n, p in base.items()},
        "excluded_from_meta": [], "tried": []})
    return {"references": len(rows), "independent_support": count, "input_bytes": b_in}


def request(case: str) -> str:
    """task.md with its absolute paths mapped to input/ (the article to input/article.md)."""
    text = (dataset_dir(case) / "task.md").read_text(encoding="utf-8")
    marker, left = f"/cases/{case}/", []

    def repl(m: re.Match) -> str:
        raw = m.group(0).rstrip(".,;:")
        tail = m.group(0)[len(raw):]
        rel = raw.split(marker, 1)[1] if marker in raw else None
        if rel == "paper/article.md":
            return "input/article.md" + tail
        if rel is not None and (rel == "data/input" or rel.startswith("data/input/")):
            return "input" + rel[len("data/input"):] + tail
        left.append(raw)
        return m.group(0)
    text = ABS.sub(repl, text)
    if left:
        raise SystemExit(f"{case}: unmapped absolute paths in the request: {left}")
    return text.rstrip() + "\n"


def prepare(label: str) -> Path:
    """As session.prepare, with the request of a dataset beyond the study, task input and article."""
    case, _ = ses.split(label)
    if case not in DATASETS:
        raise SystemExit(f"{case}: not a dataset beyond the study")
    d, case_dir = ses.run_dir(label), dataset_dir(case)
    if (d / "started").exists():
        raise SystemExit(f"{label}: already started, not prepared again")
    if d.exists():
        subprocess.run(["chmod", "-R", "u+w", str(d)], capture_output=True)
        shutil.rmtree(d)
    work = d / "work"
    ref = work / "input" / "reference"
    ref.mkdir(parents=True)
    (work / "output").mkdir()
    (d / "tmp").mkdir()
    manifest = json.loads((DATA / "reference_manifest.json").read_text())[case]
    lines = ["# Reference data\n\nEach file: its kind, what it is, and its structure.\n"]
    given, linked = [], []
    for r in manifest["files"]:
        if not r["given"] or r["class"] == "E":
            continue
        src = case_dir / r["path"]
        if (ref / src.name).exists():
            raise SystemExit(f"{case}: two reference files named {src.name}")
        shutil.copy2(src, ref / src.name)
        given.append(src.name)
        lines.append(f"## {src.name}\n\n- Kind: {r['class']}, {ses.CLASS[r['class']]}.\n- What it is: "
                     f"{r['description']}\n- Structure: {ses._summary(case, ref / src.name)}\n")
    ti = ref / "task_input"
    ti.mkdir()
    lines.append("## task_input/\n\n- Kind: E, task input: every input the construction agents received, under the names "
                 "the request uses (`input/<name>` in the request is `task_input/<name>` here).\n")
    for p in sorted((case_dir / "data" / "input").iterdir()):
        loc = Path(os.path.realpath(p))
        if ses._size(loc) > ses.LINK_ABOVE:
            (ti / p.name).symlink_to(loc)
            linked.append(str(loc))
        else:
            shutil.copytree(loc, ti / p.name) if loc.is_dir() else shutil.copy2(loc, ti / p.name)
        given.append(f"task_input/{p.name}")
        lines.append(f"- `task_input/{p.name}`: {ses._summary(case, ti / p.name)}")
    (ref / "README.md").write_text("\n".join(lines))
    shutil.copy2(case_dir / "paper" / "article.md", work / "input" / "article.md")
    (work / "input" / "request.md").write_text(request(case))
    scale = json.loads((DATA / "scale_sheet.json").read_text())[case]
    (work / "input" / "scale.json").write_text(json.dumps(
        {k: scale[k] for k in ("full", "subset", "subset_input", "product", "independent_support")}, indent=1) + "\n")
    (work / "input" / "ENVIRONMENT.md").write_text(ses._environment(case))
    subprocess.run(["chmod", "-R", "a-w", str(work / "input")], check=True)
    recorded = json.loads(ses.PROMPT_FILE.read_text())["text"] if ses.PROMPT_FILE.is_file() else None
    if recorded != ses.TASK:
        raise SystemExit(f"the task text differs from the recorded one in {ses.PROMPT_FILE}")
    (d / "prompt.txt").write_text(ses.TASK, encoding="utf-8")
    leak = ses.leaks(case, work / "input")
    if leak:
        raise SystemExit(f"{label}: prepared input holds forbidden files: {leak}")
    (d / "prepared.json").write_text(json.dumps({
        "label": label, "case": case, "batch": 2, "prompt_sha256": ses._sha(d / "prompt.txt"),
        "article_sha256": ses._sha(work / "input" / "article.md"), "reference_files": given,
        "input_sha256": ses._tree_hashes(work / "input"), "linked_inputs": linked, "python": ses.python_of(case),
        "model": ses.MODEL, "effort": ses.EFFORT}, indent=1) + "\n")
    return d


def main() -> None:
    what, args = sys.argv[1], sys.argv[2:]
    if what == "setup":
        res = {c: setup(c) for c in (args or DATASETS)}
    elif what == "prepare":
        res = {lb: str(prepare(lb)) for lb in args}
    else:
        raise SystemExit(__doc__)
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
