"""Independently reopen and validate the constructed GC-Net product."""
from __future__ import annotations

import csv
import io
import json
import math
import zipfile
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import numpy as np

from edp_io import input_path, upstream_path, output_path, params


P = params({
    "scope_archive_members": [
        "EGRIP/2015_TOA5_24.Table046.dat", "EGRIP/2016_TOA5_24.Table046.dat",
        "EGRIP/2017_TOA5_24.Table046.dat", "EGRIP/2018_TOA5_24.Table046.dat",
        "EGRIP/2019_TOA5_24.Table046.dat", "SWISS_CAMP/transmission_v1.0.csv",
        "DYE2/transmission_v1.2.csv", "DYE2_2016/2017_TOA5_8.Table046.dat",
        "GITS/2019_TOA5_4.Table046.dat", "GITS/2019_TOA5_4.Table048.dat",
    ],
    "scope_windows": [
        {"station_id":"EGRIP", "label":"EGRIP", "profile":"egrip_toa5", "start":"2014-05-17T20:00:00Z", "end":"2019-05-21T18:00:00Z", "sources":{"primary":"EGRIP/2019_TOA5_24.Table046.dat"}},
        {"station_id":"SWISS_CAMP", "label":"Swiss Camp", "profile":"swiss_nead", "start":"2021-05-27T00:00:00Z", "end":"2021-08-05T14:00:00Z", "sources":{"primary":"SWISS_CAMP/transmission_v1.0.csv"}},
        {"station_id":"DYE2", "label":"DYE2 2016", "profile":"dye2_2016_toa5", "start":"2016-04-28T03:00:00Z", "end":"2016-10-15T13:00:00Z", "sources":{"primary":"DYE2_2016/2017_TOA5_8.Table046.dat"}},
        {"station_id":"DYE2", "label":"DYE2 2022", "profile":"dye2_2022_nead", "start":"2022-06-16T00:00:00Z", "end":"2022-10-07T05:00:00Z", "sources":{"primary":"DYE2/transmission_v1.2.csv"}},
        {"station_id":"GITS", "label":"GITS 2018", "profile":"gits_toa5", "start":"2018-05-25T18:00:00Z", "end":"2018-10-07T11:00:00Z", "sources":{"table046":"GITS/2019_TOA5_4.Table046.dat", "table048":"GITS/2019_TOA5_4.Table048.dat"}},
    ],
    "marker_low": 23.15,
    "marker_high": 23.65,
    "packet_temperature_low": -50.0,
    "packet_temperature_high": 10.0,
    "sustained_hours": 24,
    "pressure_min_hpa": 600.0,
    "daily_support_fraction": 0.75,
    "gits_temperature_factor": 1.00018,
    "gits_wind_factor": 1.0302,
})

VARS = ["TA2", "P", "RH1", "VW2", "DW2"]


def dt(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


def num(s):
    try: return float(s)
    except (TypeError, ValueError): return math.nan


def rec(check, passed, metric, value, threshold, anchor="internal", notes=""):
    return {"schema_version":"evidence/v1", "stage":"validate", "check":check,
            "anchor_type":anchor, "metric":metric, "value":value, "threshold":threshold,
            "status":"passed" if passed else "failed", "independent_of_construction":True,
            "inputs":["gcnet_multistation_hourly.csv"], "notes":notes}


def read_toa_keys(zf, name):
    reader = csv.reader(io.TextIOWrapper(zf.open(name), encoding="utf-8-sig", newline=""))
    for _ in range(4): next(reader)
    return [(r[0], r[1]) for r in reader]


def read_toa(zf, name):
    reader=csv.reader(io.TextIOWrapper(zf.open(name),encoding="utf-8-sig",newline=""))
    next(reader); header=next(reader); next(reader); next(reader)
    return [dict(zip(header,row)) for row in reader]


def read_nead(zf, name):
    lines=zf.read(name).decode("utf-8-sig").splitlines(); fields=None; out=[]
    for line in lines:
        if line.startswith("# fields = "): fields=next(csv.reader([line[11:]]))
        elif line and not line.startswith("#"): out.append(dict(zip(fields,next(csv.reader([line])))))
    return out


def source_num(value):
    try: x=float(value)
    except (TypeError,ValueError): return math.nan
    return math.nan if not math.isfinite(x) or x in (-999.0,-7999.0) else x


def toa_iso(value):
    return datetime.strptime(value,"%Y-%m-%d %H:%M:%S").strftime("%Y-%m-%dT%H:%M:%SZ")


def nead_iso(value):
    return datetime.fromisoformat(value).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def daily(rows, start, end, var, circular):
    by = defaultdict(list)
    for r in rows:
        x = num(r[var])
        if math.isfinite(x): by[dt(r["timestamp"]).date()].append(x)
    out=[]; day=start.date()
    while day <= end.date():
        d0=datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc)
        expected=int((min(end,d0+timedelta(hours=23))-max(start,d0)).total_seconds()//3600)+1
        vals=by.get(day,[]); required=math.ceil(P["daily_support_fraction"]*expected); value=None
        if len(vals)>=required:
            if circular:
                a=np.deg2rad(vals); value=float(np.rad2deg(np.arctan2(np.mean(np.sin(a)),np.mean(np.cos(a))))%360)
            else: value=float(np.mean(vals))
        out.append((day.isoformat(),expected,len(vals),required,value)); day+=timedelta(days=1)
    return out


def main():
    windows = P["scope_windows"]
    members = P["scope_archive_members"]
    evidence=[]
    sources = {}
    gits_checks = []
    with zipfile.ZipFile(input_path("gcnet_l0_inputs.zip")) as zf:
        inventory=zf.namelist()
        evidence.append(rec("source_inventory", inventory==members, "ordered_member_names", inventory, members, "observation"))
        for w in windows:
            profile = w["profile"]
            names = list(w["sources"].values())
            for name in names:
                if name not in sources:
                    sources[name] = read_nead(zf,name) if profile.endswith("_nead") else read_toa(zf,name)
            if profile == "gits_toa5":
                n46, n48 = w["sources"]["table046"], w["sources"]["table048"]
                a=read_toa_keys(zf,n46); b=read_toa_keys(zf,n48)
                gits_checks.append({"window":w["label"], "passed":a==b, "matching":sum(x==y for x,y in zip(a,b)), "rows":len(a)})
    evidence.append(rec("gits_exact_key_alignment", all(x["passed"] for x in gits_checks), "per_window", gits_checks, "all configured GITS windows exactly aligned", "observation"))

    csv_path=upstream_path("construct","gcnet_multistation_hourly.csv")
    with csv_path.open(encoding="utf-8",newline="") as f:
        reader=csv.DictReader(f); columns=reader.fieldnames; rows=list(reader)
    expected_cols=["station_id","timestamp",*VARS]
    evidence.append(rec("column_contract", columns==expected_cols, "ordered_columns", columns, expected_cols))
    expected_total=sum(int((dt(w["end"])-dt(w["start"])).total_seconds()//3600)+1 for w in windows)
    evidence.append(rec("total_row_count", len(rows)==expected_total, "rows", len(rows), expected_total))
    keys=[(r["station_id"],r["timestamp"]) for r in rows]
    evidence.append(rec("unique_keys", len(keys)==len(set(keys)), "duplicate_keys", len(keys)-len(set(keys)), 0))

    offset=0; slices={}; window_ok=True; details=[]
    for w in windows:
        station,label,start_s,end_s=w["station_id"],w["label"],w["start"],w["end"]
        n=int((dt(end_s)-dt(start_s)).total_seconds()//3600)+1
        part=rows[offset:offset+n]; slices[label]=part; expected=[]; t=dt(start_s); end=dt(end_s)
        while t<=end: expected.append((station,t.strftime("%Y-%m-%dT%H:%M:%SZ"))); t+=timedelta(hours=1)
        got=[(r["station_id"],r["timestamp"]) for r in part]
        ok=(len(part)==n and got==expected); window_ok &= ok
        details.append({"window":label,"rows":len(part),"start":part[0]["timestamp"] if part else None,"end":part[-1]["timestamp"] if part else None,"continuous":ok})
        offset+=n
    window_ok &= offset==len(rows)
    evidence.append(rec("fixed_window_support_and_order", window_ok, "window_details", details, "all declared bounds/counts/hourly keys"))

    # Independently verify every released finite value against its declared source channel/formula.
    expected={}
    def norm(x): return x%360.0 if math.isfinite(x) else x
    for spec in windows:
        label,profile=spec["label"],spec["profile"]
        if profile == "gits_toa5":
            left=sources[spec["sources"]["table046"]]; right=sources[spec["sources"]["table048"]]
            for a,b in zip(left,right):
                p=source_num(b["pressure_Avg"]); t=source_num(a["tc_air_Avg(2)"]); wind=source_num(a["U_Avg(2)"])
                expected[(label,toa_iso(a["TIMESTAMP"]))]={"TA2":t*P["gits_temperature_factor"] if math.isfinite(t) else t,"P":p+400 if math.isfinite(p) else p,"RH1":source_num(a["rh_Avg(1)"]),"VW2":wind*P["gits_wind_factor"] if math.isfinite(wind) else wind,"DW2":norm(source_num(b["Dir_Avg(2)"]))}
            continue
        data=sources[spec["sources"]["primary"]]
        for r in data:
            if profile == "egrip_toa5":
                p=source_num(r["pressure_Avg"]); vals={"TA2":source_num(r["tc_air_Avg(2)"]),"P":p+300 if math.isfinite(p) else p,"RH1":source_num(r["rh_Avg(1)"]),"VW2":source_num(r["U_Avg(2)"]),"DW2":norm(source_num(r["Dir_Avg(2)"]))}; stamp=toa_iso(r["TIMESTAMP"])
            elif profile in ("swiss_nead","dye2_2022_nead"):
                rhf="RH2" if profile=="swiss_nead" else "RH1"
                vals={"TA2":source_num(r["TA2"]),"P":source_num(r["P"]),"RH1":source_num(r[rhf]),"VW2":source_num(r["VW2"]),"DW2":norm(source_num(r["DW2"]))}; stamp=nead_iso(r["timestamp"])
            elif profile == "dye2_2016_toa5":
                p=source_num(r["pressure_Avg"]); vals={"TA2":source_num(r["tc_air_Avg(2)"]),"P":p+400 if math.isfinite(p) else p,"RH1":source_num(r["rh_Avg(1)"]),"VW2":math.nan,"DW2":norm(source_num(r["Dir_Avg(2)"]))}; stamp=toa_iso(r["TIMESTAMP"])
            else:
                raise ValueError(f"Unsupported scope profile {profile!r}")
            expected[(label,stamp)]=vals
    compared=0; mismatches=0; max_mapping_diff=0.0
    for label,part in slices.items():
        for row in part:
            src=expected.get((label,row["timestamp"]))
            for var in VARS:
                got=num(row[var])
                if math.isfinite(got):
                    compared+=1
                    if src is None or not math.isfinite(src[var]): mismatches+=1
                    else:
                        diff=abs(got-src[var]); max_mapping_diff=max(max_mapping_diff,diff)
                        if diff>1e-12: mismatches+=1
    evidence.append(rec("declared_source_channels_and_formulas",mismatches==0,"finite_values_compared",compared,"zero mismatches; atol 1e-12","formula",f"mismatches={mismatches}; maximum absolute difference={max_mapping_diff}"))

    directions=[num(r["DW2"]) for r in rows]; finite_dw=[x for x in directions if math.isfinite(x)]
    evidence.append(rec("direction_domain", all(0<=x<360 for x in finite_dw), "out_of_range", sum(not(0<=x<360) for x in finite_dw), 0, "formula"))
    unsupported=[num(r["VW2"]) for w in windows if w["profile"]=="dye2_2016_toa5" for r in slices[w["label"]]]
    evidence.append(rec("dye2_2016_wind_unsupported", not any(math.isfinite(x) for x in unsupported), "finite_VW2", sum(math.isfinite(x) for x in unsupported), 0))

    variation=[]; variation_ok=True
    profile_by_label={w["label"]:w["profile"] for w in windows}
    for label,part in slices.items():
        for v in VARS:
            vals=[num(r[v]) for r in part]; unique=len(set(x for x in vals if math.isfinite(x)))
            expected_variable=not(profile_by_label[label]=="dye2_2016_toa5" and v=="VW2")
            # A one-hour parameterized window cannot demonstrate temporal variation.
            ok=(unique==0) if not expected_variable else (len(part)<=1 or unique>1); variation_ok &= ok
            variation.append({"window":label,"variable":v,"finite":sum(math.isfinite(x) for x in vals),"unique_finite":unique})
    evidence.append(rec("finite_temporal_variation", variation_ok, "per_window_variable", variation, "more than one unique finite value for multi-hour windows except unsupported VW2"))

    qc=json.loads(upstream_path("construct","qc_counts.json").read_text(encoding="utf-8"))
    missing_ok=True; missing_details=[]
    for item in qc["final_missingness"]:
        part=slices[item["window"]]; got=sum(not math.isfinite(num(r[item["variable"]])) for r in part)
        ok=got==item["missing"]; missing_ok &= ok
        missing_details.append({"window":item["window"],"variable":item["variable"],"csv_missing":got,"audit_missing":item["missing"]})
    evidence.append(rec("qc_missingness_audit", missing_ok, "comparisons", missing_details, "all equal"))

    daily_ok=True; compared=0; maxdiff=0.0
    for w in windows:
        label,start_s,end_s=w["label"],w["start"],w["end"]
        for var,circular in (("TA2",False),("DW2",True)):
            computed=daily(slices[label],dt(start_s),dt(end_s),var,circular)
            saved=qc["daily_support"][label][var]
            if len(computed)!=len(saved): daily_ok=False; continue
            for got,want in zip(computed,saved):
                base=(got[0]==want["date"] and got[1]==want["expected"] and got[2]==want["finite"] and got[3]==want["required"])
                if got[4] is None or want["value"] is None: same=got[4] is None and want["value"] is None
                else:
                    diff=abs(got[4]-want["value"]); maxdiff=max(maxdiff,diff); same=diff<=1e-12
                daily_ok &= base and same; compared+=1
    evidence.append(rec("overview_daily_statistics", daily_ok, "daily_cells_compared", compared, "all support/value cells equal; atol 1e-12", "formula", f"maximum absolute difference {maxdiff}"))

    # Round-trip parsing must preserve serialized keys, values, and blank missingness.
    with csv_path.open(encoding="utf-8",newline="") as f: second=list(csv.DictReader(f))
    evidence.append(rec("csv_reopen_roundtrip", second==rows, "identical_rows", sum(a==b for a,b in zip(rows,second)), len(rows)))
    output_path("validation_evidence.json").write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8")
    if any(r["status"]=="failed" for r in evidence):
        raise SystemExit("one or more validation checks failed")


if __name__=="__main__":
    main()
