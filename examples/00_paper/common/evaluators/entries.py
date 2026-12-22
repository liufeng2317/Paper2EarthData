"""Evaluator entries of the cases whose evaluator needs more than the default call (merged into
evaluators.CASES).

Same form as the entries in evaluators/__init__.py ("dir", "py", "files", "primary", "tolerance", "extract"), with
three optional keys:

  "argv"    evaluator arguments after "evaluation/evaluate.py", with "{cand}" replaced by the staged candidate
            directory (default: ["--output-dir", "{cand}", "--reference-dir", "evaluation/reference"])
  "unwrap"  key of the sub-dict of the evaluator's JSON that carries "status" and "score" (oxygen QC nests them
            under "result"; default: top level)
  "prepare" callable(product_dir, cand_dir, case_dir) that adds evaluator-interface files the delivered product
            does not contain (packaging files only, no scientific values)
"""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
import struct
import zlib
from pathlib import Path

def _get(d, *keys):
    """Nested .get that tolerates missing levels (extract never raises on a lower-level result)."""
    for k in keys:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


# ------------------------------------------------------------------ adapters (prepare hooks)

def _lakes_prepare(product: Path, cand: Path, case_dir: Path) -> None:
    """The Greenland evaluator reads method_validation.json, which the task does not ask for. A fixed
    contract-metadata file is supplied (evaluation/candidates/codex/method_validation.json, from the data
    archive); it holds no product-specific score-bearing value except the public abundance count, so the
    abundance check of stage score_0_4 always passes."""
    shutil.copy2(case_dir / "evaluation" / "candidates" / "codex" / "method_validation.json",
                 cand / "method_validation.json")


def _blank_png(width: int = 1800, height: int = 900) -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"\xff" * width for _ in range(height))  # 8-bit grayscale, white
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def _frednet_prepare(product: Path, cand: Path, case_dir: Path) -> None:
    """The evaluator reads per-station fit diagnostics from method.json["station_diagnostics"], a key
    neither the request nor the input contracts name ("dynamic diagnostics for every released
    station"). A method.json that holds the same per-station mapping under "stations" is given the
    evaluator's key in the candidate copy; the product is not changed."""
    import json
    f = cand / "method.json"
    if not f.is_file():
        return
    m = json.loads(f.read_text())
    s = m.get("stations")
    if "station_diagnostics" not in m and isinstance(s, dict) and s and all(
            isinstance(v, dict) and "n_input" in v and "final_wrms_mm" in v for v in s.values()):
        m["station_diagnostics"] = s
        f.write_text(json.dumps(m))


# The task lists the eight crop groups (cereals, corn, ...) and asks for a class "from the same eight semantic
# labels"; the evaluator knows the crop-sequence type names of the article's Table 3. One-to-one mapping, applied
# only when every label is a group name.
LUCAS_GROUP_TO_TYPE = {"cereals": "cereals", "corn": "corn and cereals", "rapeseed": "rapeseed and cereals",
                       "sunflower": "sunflower and cereals", "pulses": "pulses and cereals",
                       "root_crops": "root crops and cereals", "forage_legumes": "forage legumes and cereals",
                       "temporary_grasslands": "temporary grasslands"}


def _lucas_prepare(product: Path, cand: Path, case_dir: Path) -> None:
    import pandas as pd
    f = cand / "crop_sequence_product.csv"
    if not f.is_file():
        return
    d = pd.read_csv(f, dtype=str, keep_default_na=False, na_filter=False)
    labels = set(d.get("crop_sequence_type", pd.Series(dtype=str)))
    if labels and labels <= set(LUCAS_GROUP_TO_TYPE) and not labels <= set(LUCAS_GROUP_TO_TYPE.values()):
        d["crop_sequence_type"] = d["crop_sequence_type"].map(LUCAS_GROUP_TO_TYPE)
        d.to_csv(f, index=False)


def _geofon_prepare(product: Path, cand: Path, case_dir: Path) -> None:
    """The GEOFON evaluator requires the exact five-file replay set
    {energy-magnitude.csv, station-energy-magnitude.csv, representative.png, methodology.md,
    provenance.json}; the task delivers only the two CSVs (+ a figure, outside data/).
    Packaging-only adapter (evaluation/README.md, 'compatibility adapter'): synthesize methodology.md, provenance.json
    (event_ids from the delivered event CSV, input_manifest_sha256 = sha256 of the public input
    manifest the agent was given) and a blank 1800x900 PNG. The two CSVs are scored unchanged."""
    events = cand / "energy-magnitude.csv"
    ids = []
    if events.is_file():
        with events.open(newline="", encoding="utf-8") as f:
            ids = [row.get("id") for row in csv.DictReader(f)]
    manifest = case_dir / "data" / "input" / "raw" / "public_source_manifest.json"
    (cand / "provenance.json").write_text(json.dumps({
        "code_version": "evaluation adapter; product code not inspected",
        "command": "examples.00_paper.common.evaluators geofon adapter",
        "sources": ["delivered energy-magnitude.csv", "delivered station-energy-magnitude.csv"],
        "input_manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
        "event_ids": ids,
        "software_versions": {"adapter": "examples.00_paper.common.evaluators.entries"},
        "evaluation_interface_adapted": True,
    }, indent=2), encoding="utf-8")
    (cand / "methodology.md").write_text(
        "# Evaluation adapter placeholder\n\n"
        "This file was written by the evaluation adapter, not by the agent run. The GEOFON "
        "evaluator requires methodology.md, provenance.json and representative.png as part of its "
        "exact replay file set. These packaging files are not part of the task, "
        "so the adapter supplies placeholders; only the delivered event and station CSV "
        "files carry scientific content and they are copied byte for byte.\n", encoding="utf-8")
    (cand / "representative.png").write_bytes(_blank_png())


def _gcnet_extract(r: dict) -> dict:
    """Stage flags plus candidate-vs-independent-AWS RMSE of TA2 (degC) and DW2 (deg, circular)
    per station window; primary = unweighted mean TA2 RMSE over the windows."""
    iv = _get(r, "metrics", "independent_validation") or {}
    ta2 = {s: _get(v, "TA2", "candidate", "rmse") for s, v in iv.items()}
    dw2 = {s: _get(v, "DW2", "candidate", "circular_rmse") for s, v in iv.items()}
    vals = [x for x in ta2.values() if isinstance(x, (int, float))]
    return {"level": r.get("score_level"), "reason": r.get("reason_codes") or r.get("detail"),
            "stages_passed": {k: v.get("passed") for k, v in (_get(r, "stage_evaluation", "stages") or {}).items()},
            "ta2_rmse_vs_independent_mean": sum(vals) / len(vals) if vals else None,
            "ta2_rmse_vs_independent": ta2, "dw2_circular_rmse_vs_independent": dw2}


# ------------------------------------------------------------------ entries

ENTRIES = {
    "oxygen_qc": {
        "dir": "global_ocean_oxygen_profile_qc_dataset", "py": "earth",
        "files": {"qc_flags.csv": "qc_flags.csv", "qc_summary.csv": "qc_summary.csv"},
        # evaluate.py takes the candidate dir positionally (default --mode public).
        "argv": ["{cand}", "--reference-dir", "evaluation/reference"],
        "unwrap": "result",
        "primary": "exact_flag_rate", "tolerance": 0.01,
        "extract": lambda r, p: {"level": None,
                                 "exact_flag_rate": _get(r, "result", "exact_flag_rate"),
                                 "positive_profile_recall": _get(r, "result", "positive_profile_recall"),
                                 "clean_false_positive": _get(r, "result", "clean_false_positive"),
                                 "detail": _get(r, "result", "detail")}},
    "gcnet": {
        "dir": "gcnet_multistation_hourly_product", "py": "earth",
        "files": {"gcnet_multistation_hourly.csv": "gcnet_multistation_hourly.csv"},
        "primary": "ta2_rmse_vs_independent_mean", "tolerance": 0.05,
        "extract": lambda r, p: _gcnet_extract(r)},
    "lakes": {
        "dir": "greenland_ice_marginal_lake_inventory_product", "py": "earth",
        "files": {"greenland_lake_annual_inventory.gpkg": "annual_inventory.gpkg",
                  "greenland_lake_area_change.csv": "lake_area_change.csv"},
        "argv": ["--output-dir", "{cand}", "--reference-dir", "evaluation/reference"],
        "prepare": _lakes_prepare,
        "primary": "candidate_slope_mae", "tolerance": 1e-6,
        "extract": lambda r, p: {"level": r.get("score_level"),
                                 **{k: v for s in r.get("stages", []) for k, v in (s.get("metrics") or {}).items()
                                    if k in ("annual_rows", "geometry_difference_fraction", "candidate_slope_mae",
                                             "candidate_class_errors", "trend_rows", "class_counts")},
                                 "failed_reasons": [x for s in r.get("stages", []) for x in s.get("reasons", [])]}},
    "frednet": {
        "dir": "frednet_gnss_velocity_product", "py": "earth",
        "files": {"velocity_estimates.csv": "velocity_estimates.csv", "method.json": "method.json"},
        # evaluate.py uses --candidate-dir; --input-dir defaults to the case's input snapshot.
        "argv": ["--candidate-dir", "{cand}", "--reference-dir", "evaluation/reference"],
        "prepare": _frednet_prepare,
        "primary": "horizontal_mae_vs_external", "tolerance": 0.05,
        "extract": lambda r, p: {"level": None, "reason": r.get("reason"),
                                 "horizontal_mae_vs_external": _get(r, "candidate_vs_external", "horizontal_vector", "mae"),
                                 "up_mae_vs_external": _get(r, "candidate_vs_external", "up", "mae"),
                                 "author_horizontal_mae_vs_external": _get(r, "author_vs_external", "horizontal_vector", "mae"),
                                 "author_up_mae_vs_external": _get(r, "author_vs_external", "up", "mae")}},
    "g3p": {
        "dir": "g3p_groundwater_product", "py": "seismo",
        "files": {"reconstructed_gwsa_g3p_200204_202309_monthly_05_degree.nc":
                  "reconstructed_gwsa_g3p_200204_202309_monthly_05_degree.nc"},
        # evaluate.py takes a candidate FILE (--candidate); its reference is the official G3P GWSA file
        # under data/input (default). --output must be redirected: its default is the tracked
        # evaluation/evaluation_results/results.json.
        "argv": ["--candidate", "{cand}/reconstructed_gwsa_g3p_200204_202309_monthly_05_degree.nc",
                 "--output", "{cand}/_g3p_evaluation.json"],
        "primary": "rmse_vs_official_mm", "tolerance": 1.0,
        "extract": lambda r, p: {"level": r.get("score_level"),
                                 "reason": r.get("reason_codes"), "detail": r.get("detail"),
                                 "rmse_vs_official_mm": _get(r, "official_product_comparison", "rmse_mm"),
                                 "bias_vs_official_mm": _get(r, "official_product_comparison", "bias_mm"),
                                 "mae_vs_official_mm": _get(r, "official_product_comparison", "mae_mm"),
                                 "common_time_fraction": _get(r, "official_product_comparison", "common_time_fraction_of_expected"),
                                 "structural_checks": _get(r, "structural_check", "checks")}},
    "twstore": {
        "dir": "twstore_multidecadal_twsa_product", "py": "seismo",
        "files": {"twstore_monthly_1984_2020.nc": "twstore_monthly_1984_2020.nc"},
        "primary": "global_centered_rmse_mm", "tolerance": 1.0,
        "extract": lambda r, p: {"level": r.get("level"), "reason": r.get("reason_codes"),
                                 "global_correlation": _get(r, "metrics", "author_product", "global_correlation"),
                                 "global_centered_rmse_mm": _get(r, "metrics", "author_product", "global_centered_rmse_mm"),
                                 "regional_correlation_median": _get(r, "metrics", "author_product", "regional_correlation_median"),
                                 "trend_map_correlation": _get(r, "metrics", "author_product", "trend_map_correlation"),
                                 "esa_correlation_1993_2016": _get(r, "metrics", "independent_validation", "full_1993_2016", "correlation"),
                                 "esa_centered_rmse_1993_2016": _get(r, "metrics", "independent_validation", "full_1993_2016", "centered_rmse_mm")}},
    "lucas": {
        "dir": "lucas_crop_sequence_product", "py": "earth",
        "files": {"lucas_crop_sequence_2012_2018.csv": "crop_sequence_product.csv"},
        "prepare": _lucas_prepare,
        "primary": "accuracy", "tolerance": 0.005,
        "extract": lambda r, p: {"level": r.get("score_level"), "reason": r.get("reason_codes") or r.get("detail"),
                                 "accuracy": _get(r, "metrics", "author_product_agreement", "accuracy"),
                                 "macro_f1": _get(r, "metrics", "author_product_agreement", "macro_f1"),
                                 "minimum_class_recall": _get(r, "metrics", "author_product_agreement", "minimum_class_recall")}},
    "geofon": {
        "dir": "geofon_energy_magnitude_catalog", "py": "earth",
        "files": {"energy-magnitude.csv": "energy-magnitude.csv",
                  "station-energy-magnitude.csv": "station-energy-magnitude.csv"},
        # evaluate.py takes the candidate dir positionally.
        "argv": ["{cand}", "--reference-dir", "evaluation/reference"],
        "prepare": _geofon_prepare,
        "primary": "me_mae_vs_independent", "tolerance": 0.02,
        "extract": lambda r, p: {"level": r.get("level"), "reason": r.get("reason_codes"),
                                 "me_mae_vs_independent": _get(r, "metrics", "all", "candidate_mae"),
                                 "expert_mae_vs_independent": _get(r, "metrics", "all", "expert_mae"),
                                 "me_mae_vs_expert": _get(r, "metrics", "agent_expert_mae"),
                                 "pearson_r": _get(r, "metrics", "all", "pearson_r")}},
}
