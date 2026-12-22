"""New data of the a3_/c3_ extensions (NH-SWE and LUCAS) in their original form, and held-out references.

    <earthagent python> -m examples.00_paper.4_extension.scripts.new_data_nh_swe_lucas      # writes 4_extension/data/extensions/new_data/<case>/ and .../references/

NH-SWE: a new station, GHCN-Daily CA004075518 (NIPAWIN A, Saskatchewan), whose CanSWE match is SCD-SK108. The new
data are the station's raw GHCN-Daily file (snow depth in mm, with GHCN flags) and, as in the original task (five
public calibration snow years at Kuhtai), CanSWE SWE for five calibration snow years: the five consecutive snow years
with most CanSWE observations among the snow years 1973-1998 that both sources cover. The other CanSWE years are kept
as the held-out reference (layer 1). CanSWE (Vionnet et al. 2021) is public; the local copy is the benchmark's
reference file.

LUCAS: no new files; the harmonised archive of the original task already holds the 2006 and 2009 surveys.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import zipfile
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
from ...common.paths import EXPERIMENTS, get as location  # noqa: E402  (PAPER2EARTHDATA_<KEY>)
G = location("benchmark") / "cryosphere"
ZIP = G / "nh_swe_kuhtai_v07" / "input" / "nh_swe_public_input_v0.1.zip"
CANSWE = G / "nh_swe_kuhtai_v05" / "reference" / "canswe_swe_validation.csv.gz"
GHCN_ID, CANSWE_ID = "CA004075518", "SCD-SK108"
NEW = EXPERIMENTS / "4_extension" / "data" / "extensions" / "new_data"
REF = NEW.parent / "references"

README_NH = """# New station for the NH-SWE extension

- `raw_ghcnd/CA004075518.dly`: the original NOAA GHCN-Daily file of station CA004075518 (NIPAWIN A, 53.3333 N,
  104.0 W, 372 m), unchanged. Fixed-width GHCN-Daily format; element `SNWD` is snow depth in millimetres; each daily
  value has measurement, quality and source flags (see the GHCN-Daily documentation, `readme.txt` of
  https://www.ncei.noaa.gov/pub/data/ghcn/daily/). Missing values are -9999.
- `canswe_calibration_swe.csv`: observed snow water equivalent (mm) from the Canadian historical Snow Water
  Equivalent dataset (CanSWE, Vionnet et al. 2021, https://doi.org/10.5194/essd-13-4603-2021) at the matched snow
  survey site SCD-SK108, for the five calibration snow years {years}. Columns: `station_id,date,swe_mm`. Observations
  are sparse (roughly weekly to monthly in winter); dates without a row are not observed, not zero.
"""


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def nh_swe() -> dict:
    out = NEW / "nh_swe"
    if out.exists():
        shutil.rmtree(out)
    (out / "raw_ghcnd").mkdir(parents=True)
    with zipfile.ZipFile(ZIP) as z:
        (out / "raw_ghcnd" / f"{GHCN_ID}.dly").write_bytes(z.read(f"raw_ghcnd/{GHCN_ID}.dly"))
    c = pd.read_csv(CANSWE)
    c = c[c["station_id"] == CANSWE_ID].copy()
    c["date"] = pd.to_datetime(c["date"])
    c["snow_year"] = c["date"].dt.year - (c["date"].dt.month < 9).astype(int)
    counts = c[(c.snow_year >= 1973) & (c.snow_year <= 1998)].groupby("snow_year").size()
    windows = {y: int(counts.reindex(range(y, y + 5)).fillna(0).sum()) for y in range(1973, 1998 - 3)}
    first = max(windows, key=lambda y: (windows[y], -y))  # most observations; earliest on ties
    cal_years = list(range(first, first + 5))
    cal = c[c.snow_year.isin(cal_years)].rename(columns={"observed_swe_mm": "swe_mm"})
    cal["date"] = cal["date"].dt.strftime("%Y-%m-%d")
    cal[["station_id", "date", "swe_mm"]].to_csv(out / "canswe_calibration_swe.csv", index=False)
    (out / "README.md").write_text(README_NH.format(years=", ".join(f"{y}/{y + 1}" for y in cal_years)))
    REF.mkdir(parents=True, exist_ok=True)
    held = c[~c.snow_year.isin(cal_years)].rename(columns={"observed_swe_mm": "swe_mm"})
    held["date"] = held["date"].dt.strftime("%Y-%m-%d")
    held[["station_id", "date", "swe_mm", "snow_year"]].to_csv(REF / "nh_swe_canswe_heldout.csv", index=False)
    return {"calibration_snow_years": cal_years, "calibration_rows": len(cal), "heldout_rows": len(held),
            "window_counts": windows,
            "files": {str(p.relative_to(NEW)): _sha(p)[:16] for p in sorted(out.rglob("*")) if p.is_file()},
            "heldout_sha256": _sha(REF / "nh_swe_canswe_heldout.csv")[:16]}


if __name__ == "__main__":
    rec = {"nh_swe": nh_swe(), "lucas": "no new files: the original archive (2006-2018 surveys)"}
    (REF / "new_data.json").write_text(json.dumps(rec, indent=1) + "\n")
    print(json.dumps(rec, indent=1))
