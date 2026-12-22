from __future__ import annotations

import json
import tarfile
import tempfile
from pathlib import Path

import netCDF4
import numpy as np

from edp_io import input_path, output_path, upstream_path, params

P = params({"fraction_tolerance": 1e-6, "coordinate_tolerance_m": 0.0})

def rec(check, anchor, metric, value, threshold, passed, independent=True, notes=None):
    d = {"schema_version":"evidence/v1", "stage":"validate", "check":check,
         "anchor_type":anchor, "metric":metric, "value":value, "threshold":threshold,
         "status":"passed" if passed else "failed", "independent_of_construction":independent}
    if notes: d["notes"] = notes
    return d

records=[]
nc = upstream_path("construct", "sea_ice_age_2020-10-01.nc")
with tempfile.TemporaryDirectory(prefix="sea_ice_validate_") as td:
    root=Path(td)
    with tarfile.open(input_path("public_a_open.tar.gz"), "r:gz") as tf: tf.extractall(root, filter="data")
    mesh=np.load(root/"mesh"/"arctic_ease2_25km_grid.npz")
    intervals=[]
    for p in sorted((root/"sid").glob("*.nc")):
        with netCDF4.Dataset(p) as d:
            b=d.variables["time_bnds"]
            z=netCDF4.num2date(b[0],b.units,"standard",only_use_cftime_datetimes=False)
            intervals.append((np.datetime64(z[0]),np.datetime64(z[1])))
    ini=np.datetime64("2020-09-15T12:00:00"); tar=np.datetime64("2020-10-01T12:00:00")
    use=sorted([z for z in intervals if z[0]>=ini and z[1]<=tar])
    contiguous=(len(use)==16 and use[0][0]==ini and use[-1][1]==tar and all(a[1]==b[0] for a,b in zip(use[:-1],use[1:])))
    records.append(rec("decoded_chronology","observation","contiguous decoded SID interval count",len(use),16,contiguous))

    final_sic_path=None
    for p in (root/"sic").glob("*.nc"):
        with netCDF4.Dataset(p) as d:
            t=d.variables["time"]
            z=netCDF4.num2date(t[0],t.units,t.calendar,only_use_cftime_datetimes=False)
            if np.datetime64(z)==tar: final_sic_path=p; break
    with netCDF4.Dataset(final_sic_path) as d:
        v=d.variables["ice_conc"]; v.set_auto_maskandscale(True)
        obs=np.ma.filled(v[0],np.nan).astype(float)/100.0
        sf=d.variables["status_flag"]; sf.set_auto_maskandscale(False); raw=np.asarray(sf[0],dtype=np.int16)
        land=((raw&1)!=0)|((raw&2)!=0); valid=np.isfinite(obs)&~land
        sx=np.asarray(d.variables["xc"][:])*1000; sy=np.asarray(d.variables["yc"][:])*1000
        ix=np.abs(sx[:,None]-mesh["x"][None,:]).argmin(0); iy=np.abs(sy[:,None]-mesh["y"][None,:]).argmin(0)
        obs=obs[np.ix_(iy,ix)]; valid=valid[np.ix_(iy,ix)]; land=land[np.ix_(iy,ix)]

    with netCDF4.Dataset(nc) as d:
        dims={k:len(v) for k,v in d.dimensions.items()}
        d.set_auto_mask(False); d.set_auto_scale(False)
        x=np.asarray(d.variables["x"][:]); y=np.asarray(d.variables["y"][:])
        age=np.asarray(d.variables["sea_ice_age"][0],float); c1=np.asarray(d.variables["conc_1yi"][0],float)
        c2=np.asarray(d.variables["conc_2yi"][0],float); status=np.asarray(d.variables["status_flag"][0])
        crs=d.variables["Lambert_Azimuthal_Equal_Area"]
        time=d.variables["time"]; decoded_time=netCDF4.num2date(time[0],time.units,time.calendar,only_use_cftime_datetimes=False)
        projection_ok=(crs.grid_mapping_name==str(mesh["grid_mapping_name"]) and
                       crs.latitude_of_projection_origin==float(mesh["latitude_of_projection_origin"]) and
                       crs.longitude_of_projection_origin==float(mesh["longitude_of_projection_origin"]))

    records.append(rec("dimensions_and_time","author_artefact","dimensions and decoded target time",
                       {"dimensions":dims,"time":decoded_time.isoformat()}, {"time":1,"y":432,"x":432,"date":"2020-10-01"},
                       dims=={"time":1,"y":432,"x":432} and decoded_time.date().isoformat()=="2020-10-01"))
    cdiff=max(float(np.max(np.abs(x-mesh["x"]))),float(np.max(np.abs(y-mesh["y"]))))
    records.append(rec("mesh_and_projection","observation","maximum coordinate difference in metres",cdiff,P["coordinate_tolerance_m"],cdiff<=P["coordinate_tolerance_m"] and projection_ok))
    err=float(np.max(np.abs((c1[valid]+c2[valid])-obs[valid])))
    bounded=bool(np.all((c1[valid]>=0)&(c1[valid]<=1)&(c2[valid]>=0)&(c2[valid]<=1)))
    records.append(rec("fraction_closure","observation","maximum absolute fraction closure error",err,P["fraction_tolerance"],err<=P["fraction_tolerance"] and bounded))
    mask_ok=(np.all(np.isfinite(age[valid])) and np.all(np.isfinite(c1[valid])) and np.all(np.isfinite(c2[valid])) and
             np.all(np.isnan(age[~valid])) and np.all(np.isnan(c1[~valid])) and np.all(np.isnan(c2[~valid])) and
             np.all(status[land]==2) and np.all(status[valid]==1) and np.all(status[~valid&~land]==3))
    openw=valid&(obs==0)
    mask_ok=mask_ok and np.all(age[openw]==0) and np.all(c1[openw]==0) and np.all(c2[openw]==0)
    records.append(rec("status_missingness_open_water","formula","cells satisfying status, NaN, and open-water rules",int(mask_ok),1,mask_ok))
    finite_sentinel=bool(np.any((age[~valid]!=age[~valid])==False) or np.any((c1[~valid]!=c1[~valid])==False))
    records.append(rec("raw_reopen_nan","author_artefact","finite unavailable numeric values with auto masking disabled",int(finite_sentinel),0,not finite_sentinel))

output_path("validation_evidence.json").write_text(json.dumps(records,indent=2)+"\n")
if any(r["status"]=="failed" for r in records): raise SystemExit("one or more validation checks failed")
