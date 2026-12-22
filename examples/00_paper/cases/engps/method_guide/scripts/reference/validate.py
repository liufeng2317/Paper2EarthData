"""Independent structural and traceability checks for the constructed IWV product."""
import csv
import gzip
import json
import tempfile
import zipfile

import pandas as pd

from edp_io import input_path, upstream_path, output_path, params

P = params({})

def rec(check, anchor_type, metric, value, threshold, passed, notes=""):
    return {"schema_version":"evidence/v1", "stage":"validate", "check":check,
            "anchor_type":anchor_type, "metric":metric, "value":value, "threshold":threshold,
            "status":"passed" if passed else "failed", "independent_of_construction":True,
            "inputs":["engps_iwv_public_a.zip", "engps_iwv_product.csv"], "notes":notes}

def main():
    p = pd.read_csv(upstream_path("construct", "engps_iwv_product.csv"), dtype={"station":"string"})
    expected = ["station","timestamp_utc","ztd_mm","ztd_sigma_mm","era5_zhd_mm","era5_tm_k","iwv_kg_m2","qc_flag"]
    records = []
    records.append(rec("exact_column_schema","internal","columns",list(p.columns),expected,list(p.columns)==expected))
    dupe = int(p.duplicated(["station","timestamp_utc"]).sum())
    records.append(rec("unique_station_timestamp","internal","duplicate rows",dupe,0,dupe==0))
    sorted_ok = p[["station","timestamp_utc"]].equals(p.sort_values(["station","timestamp_utc"],kind="stable")[["station","timestamp_utc"]])
    records.append(rec("sorted_keys","internal","sorted",bool(sorted_ok),True,sorted_ok))
    qc_ok = bool((p.qc_flag=="pass").all())
    records.append(rec("retained_qc_flags","internal","all pass",qc_ok,True,qc_ok))
    format_ok = bool(p.timestamp_utc.str.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z").all())
    records.append(rec("timestamp_format","internal","all canonical UTC",format_ok,True,format_ok))
    finite_ok = bool(p[["ztd_mm","ztd_sigma_mm","era5_zhd_mm","era5_tm_k","iwv_kg_m2"]].notna().all().all())
    physical_ok = bool(finite_ok and p.iwv_kg_m2.between(0,100).all() and p.era5_tm_k.between(150,350).all())
    records.append(rec("finite_physical_values","formula","all rows in declared ranges",physical_ok,True,physical_ok))
    with tempfile.TemporaryDirectory(prefix="engps_validate_") as td:
        with zipfile.ZipFile(input_path("engps_iwv_public_a.zip")) as z:
            z.extract("station_manifest.csv", td); z.extract("gps_ztd_sigma_igs14_2020.csv.gz", td)
        m = pd.read_csv(f"{td}/station_manifest.csv")
        station_ok = set(p.station)==set(m.station)
        records.append(rec("all_manifest_stations","observation","station set size",len(set(p.station)),len(set(m.station)),station_ok))
        wanted = {(str(r.station), r.timestamp_utc): (round(float(r.ztd_mm),6), round(float(r.ztd_sigma_mm),6))
                  for r in p.itertuples()}
        found = set()
        station_set = set(p.station)
        with gzip.open(f"{td}/gps_ztd_sigma_igs14_2020.csv.gz", "rt", newline="") as f:
            for row in csv.DictReader(f):
                key = (row["station"], row["timestamp_utc"])
                if row["station"] in station_set and key in wanted:
                    values = (round(float(row["ztd_mm"]),6), round(float(row["ztd_sigma_mm"]),6))
                    if values == wanted[key]: found.add(key)
        missing = len(wanted) - len(found)
        records.append(rec("ztd_row_traceability","observation","untraced output rows",int(missing),0,missing==0))
    output_path("validation_evidence.json").write_text(json.dumps(records,indent=2)+"\n")
    if any(r["status"]!="passed" for r in records):
        raise SystemExit("one or more validation checks failed")

if __name__ == "__main__": main()
