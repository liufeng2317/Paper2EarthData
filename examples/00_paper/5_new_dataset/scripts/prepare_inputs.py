"""Prepare the inputs of the new-dataset tasks.

    PYTHONPATH=. python -m examples.00_paper.5_new_dataset.scripts.prepare_inputs

Per station of data/stations_prairies.csv:
- overlapping snow years (1 September - 31 August): CanSWE has >= 3 valid SWE observations at the matched site and the
  station's GHCN-Daily file reports at least one SNWD value;
- calibration snow years: the five consecutive overlapping snow years with most valid CanSWE observations (ties: the
  earliest), the rule of the NIPAWIN A extension; all other overlapping snow years are held out;
- output period: 1 September of the first to 31 August after the last overlapping snow year;
- admissibility: a station whose prepared daily input has calibration SWE in fewer than two snow years is
  left out, since the unchanged NH-SWE construction (leave-one-snow-year-out selection) cannot run on it.

Writes
- the agent's inputs (outside the repository, read only afterwards): stations.csv, the unchanged GHCN-Daily .dly files,
  canswe_calibration_swe.csv (calibration years only);
- our references (data/references/, not in git): CanSWE held-out observations and, per station, the daily input
  table prepared with the conventions the task text states (as grade_nh_swe_lucas.nh_prepare in 4_extension/scripts), used for the M2 reference;
- data/inputs_manifest.json: years, counts and hashes.
"""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
import shutil
from pathlib import Path

import netCDF4
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parents[4] / "examples" / "00_paper" / "5_new_dataset" / "data" / "1_swe_from_product"
from ...common.paths import get as location  # noqa: E402  (PAPER2EARTHDATA_<KEY>)
RAW = location("regional_swe")
NC = RAW / "canswe" / "CanSWE-CanEEN_1928-2025_v8.nc"
DLY = RAW / "ghcnd" / "dly"
AGENT = RAW / "agent_inputs"
REFS = HERE / "references"
AGENT_SD = RAW / "agent_inputs_drought"  # snow drought index: the same stations over their full snow-depth record
FULL_MIN_DAYS = 60  # a snow year belongs to the full record when it reports snow depth on at least this many days
README = """# Inputs: GHCN-Daily snow depth and CanSWE calibration SWE at {n} Prairie stations

- `stations.csv`: one row per station. `ghcn_id`, `station_name`, `province` (AB, SK, MB), `latitude`, `longitude`
  (of the matched snow survey site), `canswe_id` (the matched CanSWE snow survey site, within 10 km and 100 m of
  elevation of the station), `output_start` and `output_end` (the station's output period, 1 September to 31 August),
  `calibration_snow_years` (the five snow years, by the year of their 1 September, whose CanSWE observations are given).
- `ghcnd/<ghcn_id>.dly`: the original NOAA GHCN-Daily file of each station, unchanged. Fixed-width GHCN-Daily format;
  element `SNWD` is snow depth in millimetres; each daily value has measurement, quality and source flags. Missing
  values are -9999.
- `ghcnd/readme.txt`: the GHCN-Daily documentation of NOAA NCEI (format, elements and the meaning of every flag),
  unchanged (https://www.ncei.noaa.gov/pub/data/ghcn/daily/readme.txt).
- `canswe_calibration_swe.csv`: observed snow water equivalent (mm) from the Canadian historical Snow Water Equivalent
  dataset (CanSWE v8; Vionnet et al. 2021, https://doi.org/10.5194/essd-13-4603-2021) at each station's matched site,
  for its five calibration snow years only. Columns: `ghcn_id,canswe_id,date,swe_mm`. Observations are sparse (roughly
  weekly to monthly in winter); dates without a row are not observed, not zero.
"""
NH_COLS = ["date", "snow_year_start", "snow_depth_m", "f_snd", "calibration_swe_mm", "calibration_f_swe"]


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _src(v: float) -> str:
    """A CanSWE value as stored (float32), written as the shortest decimal that reads back to it (6.12, not 6.1 or
    6.1199999)."""
    return np.format_float_positional(np.float32(v), unique=True, trim="-")


def snwd(path: Path) -> pd.DataFrame:
    """All reported SNWD values of a .dly file: date, depth in m, f_snd (quality flag present)."""
    recs = []
    for line in path.open():
        if line[17:21] != "SNWD":
            continue
        y, m = int(line[11:15]), int(line[15:17])
        for d in range(31):
            v = int(line[21 + 8 * d: 26 + 8 * d])
            if v == -9999:
                continue
            recs.append((dt.date(y, m, d + 1), v / 1000.0, int(line[27 + 8 * d].strip() != "")))
    df = pd.DataFrame(recs, columns=["date", "snow_depth_m", "f_snd"]).sort_values("date").reset_index(drop=True)
    df["snow_year_start"] = [d.year - (d.month < 9) for d in df["date"]]
    return df


def canswe(sites: list[str]) -> dict[str, pd.DataFrame]:
    d = netCDF4.Dataset(NC)
    sid = [str(x) for x in d["station_id"][:]]
    t = pd.to_datetime(d["time"][:], unit="D", origin="1928-01-01")
    out = {}
    for s in sites:
        v = d["snw"][sid.index(s), :]
        ok = ~np.ma.getmaskarray(v)  # flagged values are missing in v8; unmasked = valid
        c = pd.DataFrame({"date": t[ok].date, "swe_mm": np.asarray(v[ok], dtype=float)})
        c["snow_year"] = [x.year - (x.month < 9) for x in c["date"]]
        out[s] = c
    return out


def prepare(depth: pd.DataFrame, cal: pd.DataFrame, start: dt.date, end: dt.date) -> pd.DataFrame:
    """The daily input table with the task text's conventions (grade_nh_swe_lucas.nh_prepare, output period instead of the
    NIPAWIN window)."""
    df = depth[(depth["date"] >= start) & (depth["date"] <= end)].copy()
    df = df.merge(cal[["date", "swe_mm"]], on="date", how="left").rename(columns={"swe_mm": "calibration_swe_mm"})
    df["calibration_f_swe"] = 0
    df["date"] = [d.isoformat() for d in df["date"]]
    return df[NH_COLS].reset_index(drop=True)


def write_table(table: pd.DataFrame, path: Path) -> None:
    out = table.copy()
    out["snow_depth_m"] = out["snow_depth_m"].map(lambda v: f"{float(v):.3f}")
    out["calibration_swe_mm"] = out["calibration_swe_mm"].map(lambda v: "" if pd.isna(v) else f"{float(v):.3f}")
    with gzip.GzipFile(path, "wb", mtime=0) as g:  # fixed header time: the same table gives the same hash
        g.write(out.to_csv(index=False).encode("utf-8"))


def main() -> dict:
    st = pd.read_csv(HERE / "stations_prairies.csv")
    obs = canswe(st["canswe"].tolist())
    for d in (AGENT, REFS / "prepared"):
        if d.exists():
            for p in [d, *d.rglob("*")]:
                p.chmod(0o755 if p.is_dir() else 0o644)
            shutil.rmtree(d)
        d.mkdir(parents=True)
    (AGENT / "ghcnd").mkdir()
    rows, cal_all, held_all, man, excluded = [], [], [], {}, {}
    for _, r in st.iterrows():
        depth = snwd(DLY / f"{r.ghcn}.dly")
        c = obs[r.canswe]
        n = c.groupby("snow_year").size()
        overlap = sorted(set(n[n >= 3].index) & set(depth["snow_year_start"]))
        wins = {y: int(n.reindex(range(y, y + 5)).sum()) for y in overlap if all(y + k in overlap for k in range(5))}
        first = max(wins, key=lambda y: (wins[y], -y))  # most observations; earliest on ties
        cal_years = list(range(first, first + 5))
        held_years = [y for y in overlap if y not in cal_years]
        start, end = dt.date(overlap[0], 9, 1), dt.date(overlap[-1] + 1, 8, 31)
        cal = c[c["snow_year"].isin(cal_years)]
        held = c[c["snow_year"].isin(held_years)]
        table = prepare(depth, cal, start, end)
        cal_years_on_depth = sorted(table.loc[table["calibration_swe_mm"].notna(), "snow_year_start"].unique().tolist())
        if len(cal_years_on_depth) < 2:
            excluded[r.ghcn] = {"station_name": r.ghcn_name, "calibration_snow_years": cal_years,
                                "calibration_obs": len(cal),
                                "calibration_obs_on_depth_dates": int(table["calibration_swe_mm"].notna().sum()),
                                "snow_years_with_calibration_on_depth_dates": cal_years_on_depth,
                                "reason": "calibration SWE in fewer than two snow years of the prepared input"}
            continue
        shutil.copyfile(DLY / f"{r.ghcn}.dly", AGENT / "ghcnd" / f"{r.ghcn}.dly")
        cal_all.append(cal.assign(ghcn_id=r.ghcn, canswe_id=r.canswe))
        held_all.append(held.assign(ghcn_id=r.ghcn, canswe_id=r.canswe))
        write_table(table, REFS / "prepared" / f"{r.ghcn}.csv.gz")
        rows.append({"ghcn_id": r.ghcn, "station_name": r.ghcn_name, "province": r.state, "latitude": r.lat,
                     "longitude": r.lon, "canswe_id": r.canswe, "output_start": start.isoformat(),
                     "output_end": end.isoformat(), "calibration_snow_years": " ".join(map(str, cal_years))})
        man[r.ghcn] = {"overlap_snow_years": len(overlap), "first": overlap[0], "last": overlap[-1],
                       "calibration_snow_years": cal_years, "calibration_obs": len(cal),
                       "calibration_obs_on_depth_dates": int(table["calibration_swe_mm"].notna().sum()),
                       "heldout_snow_years": len(held_years), "heldout_obs": len(held), "input_days": len(table)}
    pd.DataFrame(rows).to_csv(AGENT / "stations.csv", index=False)
    shutil.copyfile(RAW / "ghcnd" / "readme.txt", AGENT / "ghcnd" / "readme.txt")
    (AGENT / "README.md").write_text(README.format(n=len(rows)))
    cols = ["ghcn_id", "canswe_id", "date", "swe_mm"]
    cal = pd.concat(cal_all)
    cal["date"] = [d.isoformat() for d in cal["date"]]
    cal["swe_mm"] = cal["swe_mm"].map(_src)
    cal[cols].to_csv(AGENT / "canswe_calibration_swe.csv", index=False)
    held = pd.concat(held_all)
    held["date"] = [d.isoformat() for d in held["date"]]
    held["swe_mm"] = held["swe_mm"].map(_src)
    held[cols + ["snow_year"]].to_csv(REFS / "canswe_heldout.csv.gz", index=False)
    for p in AGENT.rglob("*"):
        p.chmod(0o555 if p.is_dir() else 0o444)
    AGENT.chmod(0o555)
    rec = {"sources": {"canswe_v8_nc": _sha(NC), "ghcnd_dly": {p.stem: _sha(p) for p in sorted(DLY.glob("*.dly"))},
                       "ghcnd_readme": _sha(RAW / "ghcnd" / "readme.txt")},
           "agent_inputs": {"dir": str(AGENT), "files": {str(p.relative_to(AGENT)): _sha(p)
                                                          for p in sorted(AGENT.rglob("*")) if p.is_file()}},
           "references": {str(p.relative_to(REFS)): _sha(p) for p in sorted(REFS.rglob("*")) if p.is_file()},
           "stations": man, "excluded": excluded,
           "totals": {"stations": len(man), "calibration_obs": len(cal), "heldout_obs": len(held),
                      "heldout_snow_years": sum(v["heldout_snow_years"] for v in man.values())}}
    (HERE / "inputs_manifest.json").write_text(json.dumps(rec, indent=1) + "\n")
    return rec


README_SD = """# Inputs: GHCN-Daily snow depth at {n} Prairie stations, CanSWE calibration SWE at {m} of them

- `stations.csv`: one row per station. `ghcn_id`, `station_name`, `province` (AB, SK, MB), `latitude`, `longitude`,
  `elevation_m` (of the GHCN station), `output_start` and `output_end` (the station's output period, 1 September to
  31 August: its full snow-depth record, from the first to the last snow year with snow depth reported on at least 60
  days). For the {m} stations with a matched CanSWE snow survey site (within 10 km and 100 m of elevation),
  `canswe_id` names the site and `calibration_snow_years` the five snow years, by the year of their 1 September, whose
  CanSWE observations are given; both are blank for the other stations, which have no survey data here.
- `ghcnd/<ghcn_id>.dly`: the original NOAA GHCN-Daily file of each station, unchanged. Fixed-width GHCN-Daily format;
  element `SNWD` is snow depth in millimetres; each daily value has measurement, quality and source flags. Missing
  values are -9999.
- `ghcnd/readme.txt`: the GHCN-Daily documentation of NOAA NCEI (format, elements and the meaning of every flag),
  unchanged (https://www.ncei.noaa.gov/pub/data/ghcn/daily/readme.txt).
- `canswe_calibration_swe.csv`: observed snow water equivalent (mm) from the Canadian historical Snow Water Equivalent
  dataset (CanSWE v8; Vionnet et al. 2021, https://doi.org/10.5194/essd-13-4603-2021) at the matched sites of the {m}
  stations, for their five calibration snow years only. Columns: `ghcn_id,canswe_id,date,swe_mm`. Observations are
  sparse (roughly weekly to monthly in winter); dates without a row are not observed, not zero.
"""
SD_MIN_YEARS = 30  # Prairie GHCN stations with at least 30 snow years of FULL_MIN_DAYS reported depths


def _ghcn_meta() -> pd.DataFrame:
    sta = pd.read_fwf(RAW / "ghcnd" / "ghcnd-stations.txt", colspecs=[(0, 11), (12, 20), (21, 30), (31, 37), (38, 40), (41, 71)],
                      names=["id", "lat", "lon", "elev", "state", "name"])
    inv = pd.read_fwf(RAW / "ghcnd" / "ghcnd-inventory.txt", colspecs=[(0, 11), (31, 35), (36, 40), (41, 45)],
                      names=["id", "el", "first", "last"])
    inv = inv[(inv["el"] == "SNWD") & ((inv["last"] - inv["first"]) >= SD_MIN_YEARS)]
    return sta[sta["state"].isin(["AB", "SK", "MB"]) & sta["id"].isin(inv["id"])].set_index("id")


def drought_inputs() -> dict:
    """The snow drought index inputs: the 34 validation stations and every Prairie GHCN station with at least SD_MIN_YEARS
    snow years of FULL_MIN_DAYS reported snow depths, each over its full snow-depth record (first to last such snow
    year); CanSWE calibration for the 34 as in main(). Also writes our prepared daily inputs of the 34 over their full
    periods (data/references/prepared_full/) for the baselines."""
    base = pd.read_csv(AGENT / "stations.csv").set_index("ghcn_id")
    meta = _ghcn_meta()
    allmeta = pd.read_fwf(RAW / "ghcnd" / "ghcnd-stations.txt", colspecs=[(0, 11), (12, 20), (21, 30), (31, 37), (38, 40), (41, 71)],
                          names=["id", "lat", "lon", "elev", "state", "name"]).set_index("id")
    for d in (AGENT_SD, REFS / "prepared_full"):
        if d.exists():
            for q in [d, *d.rglob("*")]:
                q.chmod(0o755 if q.is_dir() else 0o644)
            shutil.rmtree(d)
        d.mkdir(parents=True)
    (AGENT_SD / "ghcnd").mkdir()
    cal = pd.read_csv(AGENT / "canswe_calibration_swe.csv")
    cal["date"] = [dt.date.fromisoformat(x) for x in cal["date"]]
    rows, periods, missing = [], {}, []
    for gid in sorted(set(meta.index) | set(base.index)):
        f = DLY / f"{gid}.dly"
        if not f.is_file():
            missing.append(gid)
            continue
        depth = snwd(f)
        n = depth.groupby("snow_year_start").size()
        years = sorted(n[n >= FULL_MIN_DAYS].index)
        if gid not in base.index and len(years) < SD_MIN_YEARS:
            continue
        start, end = dt.date(years[0], 9, 1), dt.date(years[-1] + 1, 8, 31)
        m = allmeta.loc[gid]
        b = base.loc[gid] if gid in base.index else None
        rows.append({"ghcn_id": gid, "station_name": str(m["name"]).strip(), "province": m["state"],
                     "latitude": m["lat"], "longitude": m["lon"], "elevation_m": m["elev"],
                     "output_start": start.isoformat(), "output_end": end.isoformat(),
                     "canswe_id": b["canswe_id"] if b is not None else "",
                     "calibration_snow_years": b["calibration_snow_years"] if b is not None else ""})
        shutil.copyfile(f, AGENT_SD / "ghcnd" / f.name)
        periods[gid] = [years[0], years[-1], len(years), b is not None]
        if b is not None:
            write_table(prepare(depth, cal[cal["ghcn_id"] == gid], start, end), REFS / "prepared_full" / f"{gid}.csv.gz")
    pd.DataFrame(rows).to_csv(AGENT_SD / "stations.csv", index=False)
    shutil.copyfile(RAW / "ghcnd" / "readme.txt", AGENT_SD / "ghcnd" / "readme.txt")
    shutil.copyfile(AGENT / "canswe_calibration_swe.csv", AGENT_SD / "canswe_calibration_swe.csv")
    (AGENT_SD / "README.md").write_text(README_SD.format(n=len(rows), m=len(base)))
    for q in AGENT_SD.rglob("*"):
        q.chmod(0o555 if q.is_dir() else 0o444)
    AGENT_SD.chmod(0o555)
    rec = {"dir": str(AGENT_SD), "stations": len(rows), "validation_stations": len(base), "missing_files": missing,
           "periods": periods,
           "files": {str(q.relative_to(AGENT_SD)): _sha(q) for q in sorted(AGENT_SD.rglob("*")) if q.is_file()},
           "prepared_full": {str(q.relative_to(REFS)): _sha(q) for q in sorted((REFS / "prepared_full").glob("*"))}}
    (HERE.parent / "2_drought_index_with_guides" / "inputs_manifest.json").write_text(json.dumps(rec, indent=1) + "\n")
    return rec


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["drought"]:
        rec = drought_inputs()
        v = rec["periods"].values()
        print(rec["stations"], "stations (", sum(x[3] for x in v), "with CanSWE );", sum(x[2] for x in v),
              "snow years; ending >= 2015:", sum(x[1] >= 2015 for x in v), "; missing files:", len(rec["missing_files"]))
        raise SystemExit
    r = main()
    print(json.dumps(r["totals"]))
    for k, v in r["stations"].items():
        print(k, v["calibration_snow_years"][0], v["calibration_obs"], v["calibration_obs_on_depth_dates"],
              v["heldout_obs"], v["input_days"])
