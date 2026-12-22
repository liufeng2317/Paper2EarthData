"""The class of every file a hand-written evaluator reads, the neutral description given with it, and
the anchor of each dataset.

    PYTHONPATH=. python -m examples.00_paper.3_generated_evaluators.scripts.reference_manifest
        -> examples/00_paper/3_generated_evaluators/data/generation/reference_manifest.json

Classes: A author product; B independent observation or product; C anchor built by the dataset's organisers (the
author's method applied to the task's subset); D evaluator setting (contracts, thresholds, scoring policies, support
selections, manifests, figures, environment locks) — never given; E task input (the construction sessions had it).
The class follows where EarthDataBench keeps the file (``expert_product/`` A or C, ``reference/`` B, ``input/`` E,
``task/`` only D), matched by hash (``data/generation/reference_reads.json`` and the EarthDataBench task packages), and the
dataset's evaluator README where EarthDataBench has no copy. Files not read by the hand evaluator but needed as an
anchor are added from the EarthDataBench package (``extra``). ``notes`` explains a class where the folder does not decide it."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ...common.paths import get as location
from .config import DATA, ROOT

GDB = location("earthdatabench")   # the EarthDataBench task packages (PAPER2EARTHDATA_EARTHDATABENCH)

# case -> {path relative to the case folder: (class, description)}; inputs read by the evaluator are listed as E
FILES = {
    "bec": {
        "evaluation/reference/author_product_reference.parquet": ("A", "The authors' corrected SMOS sea surface salinity at the task's query points (published product)."),
        "evaluation/reference/independent_tsg_reference.parquet": ("B", "Ship thermosalinograph (TSG) salinity at the task's query points, independent of the satellite product."),
        "evaluation/reference/prediction_support.parquet": ("E", "The task's query points (time, grid cell, coordinates) with the uncorrected author SSS and its uncertainty; also an input of the construction."),
        "evaluation/reference/evaluation_contract.json": ("D", ""),
    },
    "engps": {
        "evaluation/reference/author_product.csv.gz": ("A", "The authors' integrated water vapour (IWV) at the 72 GNSS stations, 5-min values in the task's windows (published product)."),
        "evaluation/reference/author_baseline.csv.gz": ("A", "The authors' processing chain at the same stations and times: ZTD, ERA5 zenith hydrostatic delay, weighted mean temperature Tm, IWV and quality flag."),
        "evaluation/reference/independent_igra_iwv.csv.gz": ("B", "IWV from radiosonde profiles (IGRA) at stations near GNSS sites, independent of GNSS."),
        "evaluation/reference/independent_isd_zhd.csv.gz": ("B", "Zenith hydrostatic delay from surface pressure observations (ISD), independent of ERA5."),
        "evaluation/reference/public_support.csv.gz": ("E", "GNSS zenith total delay (ZTD) with uncertainty at the task's stations and times; also an input of the construction."),
        "evaluation/reference/raw_window_support.csv.gz": ("E", "GNSS ZTD records inside the task's time windows; also an input of the construction."),
        "evaluation/reference/evaluation_contract.json": ("D", ""),
        "evaluation/reference/calibration_fixture_contract.json": ("D", ""),
        "evaluation/reference/environment_lock.json": ("D", ""),
        "evaluation/reference/reference_visualization_manifest.json": ("D", ""),
        "evaluation/reference/visualization_reference_iwv_72_station_four_season.png": ("D", ""),
    },
    "frednet": {
        "evaluation/reference/author_velocity.csv": ("A", "The authors' published station velocities (east, north, up, mm/yr) for the task's stations, IGb14."),
        "evaluation/reference/external_velocity.csv": ("B", "Station velocities from an independent GNSS solution (Nevada Geodetic Laboratory, IGS14) for the same stations."),
        "data/reproduction_igb14_2002_2022/station_manifest.csv": ("E", "The task's station list; also an input of the construction."),
        "data/reproduction_igb14_2002_2022/method_contract.json": ("E", "The task's method settings supplied with the inputs; also an input of the construction."),
        "evaluation/reference/comparison_manifest.json": ("D", ""),
        "evaluation/reference/scoring_policy.json": ("D", ""),
    },
    "g3p": {
        "data/input/G3P_v1.12/GWSA/gwsa_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc": ("A", "The official G3P groundwater storage anomaly product (monthly, 0.5 degree)."),
        "data/input/G3P_v1.12/TWS/tws_g3p_200204_202309_monthly_05_degree_costg_gravis.nc": ("E", "G3P terrestrial water storage component; also an input of the construction."),
        "data/input/G3P_v1.12/SWS/sws_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc": ("E", "G3P surface water storage component; also an input of the construction."),
        "data/input/G3P_v1.12/SWE/swe_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc": ("E", "G3P snow water equivalent component; also an input of the construction."),
        "data/input/G3P_v1.12/RZSM/rzsm_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc": ("E", "G3P root-zone soil moisture component; also an input of the construction."),
        "data/input/G3P_v1.12/Glacier/glacier_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc": ("E", "G3P glacier mass component; also an input of the construction."),
    },
    "gcnet": {
        "evaluation/reference/expert_reference_product/gcnet_hourly.csv": ("A", "The authors' processed hourly GC-Net meteorology for the task's stations and time windows (published product)."),
        "evaluation/reference/independent/independent_hourly.csv": ("B", "Hourly observations for the same stations and windows from an independent source."),
        "evaluation/reference/evaluation_contract.json": ("D", ""),
    },
    "geofon": {
        "evaluation/reference/expert.json": ("A", "The authors' energy magnitudes for the task's events (published catalogue values)."),
        "evaluation/reference/independent.json": ("B", "Energy magnitudes of the same events from an independent determination, broadband (bb) and high-frequency (hf)."),
        "evaluation/reference/event_metadata.json": ("E", "The task's events: origin time, location, depth and moment magnitude Mw."),
        "evaluation/reference/contract.json": ("D", ""),
        "evaluation/reference/reference_manifest.json": ("D", ""),
    },
    "lakes": {
        "evaluation/reference/data/griml_v1_0_3_first_last_replay.csv.gz": ("A", "The authors' inventory processing (GrIML v1.0.3) replayed: first and last year of each lake in the task's period."),
        "evaluation/reference/data/CURATED-ESA-GRIML-IML-fv3.gpkg": ("A", "The authors' published ice-marginal lake inventory (polygons)."),
        "evaluation/reference/data/author_first_last_normalized.csv.gz": ("A", "The authors' first and last year per lake, normalised identifiers."),
        "evaluation/reference/data/direct_year_lake_geometry.gpkg": ("A", "The authors' lake polygons per year for the task's period."),
        "evaluation/reference/data/paper_truth_year_lake.csv.gz": ("B", "Lake counts and areas per year as stated in the article's tables."),
        "evaluation/reference/data/paper_ols_area_change.csv.gz": ("B", "Area-change regressions as stated in the article."),
        "evaluation/reference/data/paper_ols_canonical.csv.gz": ("B", "The article's area-change regressions in a canonical form."),
        "evaluation/reference/data/paper_validation_statistics.json": ("B", "Validation statistics stated in the article."),
        "evaluation/reference/evaluation_contract.json": ("D", ""),
        "evaluation/reference/environment_lock.json": ("D", ""),
        "evaluation/reference/reference_inventory_2018.png": ("D", ""),
    },
    "lucas": {
        "evaluation/reference/expert_reference_product/crop_sequence_product.csv": ("A", "The authors' crop sequences per LUCAS point (published product)."),
        "evaluation/reference/independent/lpis_targets.json": ("B", "Crop shares from Land Parcel Identification System (LPIS) declarations, independent of LUCAS."),
        "evaluation/reference/independent/eurostat_support.json": ("B", "Crop area statistics from Eurostat, independent of LUCAS."),
        "evaluation/reference/evaluation_contract.json": ("D", ""),
    },
    "nh_swe": {
        "evaluation/reference/data/private_c.csv.gz": ("C", "Daily SWE at Kuehtai from the authors' method (DeltaSNOW with the article's regional parameters) rebuilt on the task's input by the dataset's organisers."),
        "evaluation/reference/data/private_b.csv.gz": ("B", "Snow-pillow SWE measured at Kuehtai in the held-out snow years, independent of the model."),
        "evaluation/reference/data/public_a.csv.gz": ("E", "The task's daily snow depth input at Kuehtai; also an input of the construction."),
        "evaluation/reference/data/original_alpine_parameters.csv.gz": ("D", ""),
        "evaluation/reference/evaluation_contract.json": ("D", ""),
    },
    "oxygen_qc": {
        "evaluation/reference/truth_public.csv": ("A", "The published dataset's quality flag per profile level (bad or good) for the task's profiles."),
    },
    "rea": {
        "evaluation/reference/bounded_reference/rea_sos_2001_2020.tif": ("C", "Start of season 2001-2020 from the authors' REA method applied to the task's bounded inputs by the dataset's organisers."),
        "evaluation/reference/bounded_reference/rea_eos_2001_2020.tif": ("C", "End of season 2001-2020 from the authors' REA method applied to the task's bounded inputs by the dataset's organisers."),
        "evaluation/reference/author/rea_sos_2001_2020.tif": ("A", "The authors' published start of season 2001-2020 for the task's region."),
        "evaluation/reference/author/rea_eos_2001_2020.tif": ("A", "The authors' published end of season 2001-2020 for the task's region."),
        "evaluation/reference/support/phenocam_v3_fixed_support.csv": ("B", "Start and end of season from PhenoCam ground cameras at sites in the region, independent of satellite products."),
        "evaluation/reference/land_cover.npz": ("D", ""),
        "data/input/public_a": ("E", "The task's four source phenology products; also inputs of the construction."),
    },
    "sea_ice": {
        "evaluation/reference/private_c.nc": ("A", "The authors' sea ice age field on 1 October 2020 (published product)."),
        "data/input/public_a.tar.gz": ("E", "The task's input archive; also an input of the construction."),
    },
    "spei12": {
        "evaluation/reference/expert_product.nc": ("A", "The authors' SPEI-12 for the task's grid and period (published product)."),
        "evaluation/reference/public_a_reconstruction.nc": ("C", "SPEI-12 rebuilt by the dataset's organisers on the task's input with the article's formula."),
        "evaluation/reference/independent_speibase_v28_spei12.nc": ("B", "SPEI-12 from SPEIbase v2.8, an independent product."),
        "evaluation/reference/fixed_support.json": ("D", ""),
    },
    "twstore": {
        "evaluation/reference/author_trend_map.nc": ("A", "The authors' terrestrial water storage trend map (published product)."),
        "evaluation/reference/author_global_diagnostics.csv.gz": ("A", "The authors' global mean storage series and diagnostics."),
        "evaluation/reference/author_regional_diagnostics.csv.gz": ("A", "The authors' regional storage series and diagnostics."),
        "evaluation/reference/independent_esa_lws.csv.gz": ("B", "Land water storage from the ESA climate change initiative, independent of the product."),
        "evaluation/reference/target_grid.nc": ("E", "The task's target grid; also an input of the construction."),
        "evaluation/reference/thresholds.json": ("D", ""),
    },
    "visea": {
        "evaluation/reference/independent_observations.nc": ("B", "Daily evapotranspiration from FLUXNET eddy-covariance towers at the task's 68 sites, independent of the satellite product."),
        "evaluation/reference/fixed_support.json": ("D", ""),
        "evaluation/reference/thresholds.json": ("D", ""),
    },
}
# files the hand evaluator does not read but the generation needs: the anchor where only thresholds carry it
EXTRA = {
    "visea": {"hydrology/visea_nrt_et_v03/expert_product/author_visea_et.nc":
              ("A", "The authors' VISEA daily evapotranspiration at the task's sites (published product).")},
}
ANCHOR = {
    "bec": "evaluation/reference/author_product_reference.parquet",
    "engps": "evaluation/reference/author_product.csv.gz",
    "frednet": "evaluation/reference/author_velocity.csv",
    "g3p": "data/input/G3P_v1.12/GWSA/gwsa_g3p_200204_202309_monthly_05_degree_250km_gauss_filtered_gravis.nc",
    "gcnet": "evaluation/reference/expert_reference_product/gcnet_hourly.csv",
    "geofon": "evaluation/reference/expert.json",
    "lakes": "evaluation/reference/data/griml_v1_0_3_first_last_replay.csv.gz",
    "lucas": "evaluation/reference/expert_reference_product/crop_sequence_product.csv",
    "nh_swe": "evaluation/reference/data/private_c.csv.gz",
    "oxygen_qc": "evaluation/reference/truth_public.csv",
    "rea": "evaluation/reference/bounded_reference/",
    "sea_ice": "evaluation/reference/private_c.nc",
    "spei12": "evaluation/reference/expert_product.nc",
    "twstore": "evaluation/reference/author_trend_map.nc",
    "visea": "gdb:hydrology/visea_nrt_et_v03/expert_product/author_visea_et.nc",
}
NOTES = {
    "nh_swe": "private_c: EarthDataBench keeps it under expert_product/ (author_regionalized_swe): the article's method rebuilt on the task's input. Classed C.",
    "nh_swe ": "original_alpine_parameters (the article's parameters of the original Alpine calibration, only under task/): classed D.",
    "rea": "anchor: the organisers' rebuild (bounded_reference, C) as the evaluator uses it, not the published author product (A, kept as a diagnostic).",
    "visea": "anchor added from EarthDataBench (author_visea_et.nc); the hand evaluator reads only thresholds derived from it.",
    "lakes": "no independent observation: the article's tables (paper_*) are classed B, as the hand evaluator treats them as truth.",
    "oxygen_qc": "truth_public (the published flags) classed A and used as anchor; the public data cannot test detection (0.6 is the ceiling).",
    "g3p": "the official GWSA product is classed A and is the anchor; the components are the construction's inputs (E).",
    "geofon": "independent.json (bb and hf energy magnitudes with a partition field) classed B, and event_metadata.json classed E.",
}


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main() -> dict:
    reads = json.loads((DATA / "reference_reads.json").read_text())
    out = {}
    for case, files in FILES.items():
        case_dir = Path(reads[case]["case_dir"])
        read_paths = {r["path"] for r in reads[case]["reads"]}
        rows = []
        for rel, (cls, desc) in files.items():
            p = case_dir / rel
            read = rel in read_paths or any(x.startswith(rel.rstrip("/") + "/") for x in read_paths)
            rows.append({"path": rel, "class": cls, "description": desc, "read_by_hand_evaluator": read,
                         "given": cls != "D", "sha256": _sha(p) if p.is_file() else None})
        for rel, (cls, desc) in EXTRA.get(case, {}).items():
            p = GDB / rel
            rows.append({"path": f"gdb:{rel}", "class": cls, "description": desc, "read_by_hand_evaluator": False,
                         "given": True, "sha256": _sha(p)})
        unlisted = sorted(x for x in read_paths if not any(x == r["path"] or x.startswith(r["path"].rstrip("/") + "/")
                                                         for r in rows))
        out[case] = {"anchor": ANCHOR[case], "files": rows, "unlisted_reads": unlisted,
                     "notes": [v for k, v in NOTES.items() if k.strip() == case]}
    (DATA / "reference_manifest.json").write_text(json.dumps(out, indent=1) + "\n")
    return out


if __name__ == "__main__":
    m = main()
    for c, v in m.items():
        n = {k: sum(r["class"] == k for r in v["files"]) for k in "ABCDE"}
        print(c, n, "unlisted:", v["unlisted_reads"][:3])
