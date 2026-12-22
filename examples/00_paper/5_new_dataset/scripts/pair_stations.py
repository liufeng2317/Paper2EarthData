"""Pair CanSWE snow-survey sites with GHCN-Daily stations that report snow depth (SNWD): distance <= 10 km, |dz| <= 100 m.
Counts, per pair, the snow years (Sep-Aug) in which CanSWE has >= 3 SWE observations (qc flag 0) and GHCN reports SNWD.

    python pair_stations.py <CanSWE netCDF> <ghcnd-stations.txt> <ghcnd-inventory.txt> ../data/1_swe_from_product/canswe_ghcn_matches.csv.gz
"""
import sys, json, math
import numpy as np, netCDF4, pandas as pd
nc, stations, inventory, out = sys.argv[1:5]
d = netCDF4.Dataset(nc)
sid = [str(x) for x in d["station_id"][:]]
lat, lon, z = d["lat"][:].filled(np.nan), d["lon"][:].filled(np.nan), d["elevation"][:].filled(np.nan)
typ = [str(x) for x in d["type_mes"][:]]
t = pd.to_datetime(d["time"][:], unit="D", origin="1928-01-01")
sy = np.where(t.month >= 9, t.year, t.year - 1)
valid = ~np.ma.getmaskarray(d["snw"][:, :])   # flagged values are already set to missing (qc flag masked = valid)
years = {}
for i in range(len(sid)):
    ok = valid[i]
    if ok.sum() == 0: continue
    s = pd.Series(sy[ok]).value_counts()
    years[i] = set(s[s >= 3].index.tolist())
# GHCN stations with SNWD
inv = pd.read_fwf(inventory, colspecs=[(0,11),(12,20),(21,30),(31,35),(36,40),(41,45)], names=["id","lat","lon","el","first","last"])
inv = inv[(inv.el == "SNWD") & inv.id.str.startswith("CA")]
st = pd.read_fwf(stations, colspecs=[(0,11),(12,20),(21,30),(31,37),(38,40),(41,71)], names=["id","lat","lon","elev","state","name"])
g = inv.merge(st[["id","elev","state","name"]], on="id")
def km(a1,o1,a2,o2):
    p=math.pi/180; dl=(a2-a1)*p; do=(o2-o1)*p
    h=math.sin(dl/2)**2+math.cos(a1*p)*math.cos(a2*p)*math.sin(do/2)**2
    return 6371*2*math.asin(math.sqrt(h))
rows=[]

for i, ys in years.items():
    if not ys: continue
    near = g[(abs(g.lat-lat[i])<0.12) & (abs(g.lon-lon[i])<0.2)]
    for _, r in near.iterrows():
        dk = km(lat[i],lon[i],r.lat,r.lon)
        if dk > 10 or (not np.isnan(z[i]) and abs(r.elev - z[i]) > 100): continue
        ov = [y for y in ys if r["first"] <= y and y + 1 <= r["last"]]
        rows.append(dict(canswe=sid[i], type_mes=typ[i], ghcn=r.id, ghcn_name=r["name"].strip(), state=r.state, km=round(dk,1),
                         dz=round(float(r.elev - z[i]),0) if not np.isnan(z[i]) else None, lat=round(float(lat[i]),3), lon=round(float(lon[i]),3),
                         snwd_first=int(r["first"]), snwd_last=int(r["last"]), overlap_snow_years=len(ov)))
m = pd.DataFrame(rows).sort_values("overlap_snow_years", ascending=False)
m.to_csv(out, index=False)
best = m.sort_values("overlap_snow_years", ascending=False).drop_duplicates("ghcn").drop_duplicates("canswe")
print("CanSWE sites with >=1 valid snow year:", sum(1 for v in years.values() if v))
print("GHCN CA stations with SNWD:", len(g))
print("matched pairs (unique GHCN and CanSWE):", len(best))
for k in (5, 10, 15, 20):
    b = best[best.overlap_snow_years >= k]
    prairie = b[(b.lat.between(49, 60)) & (b.lon.between(-120, -95))]
    print(f"pairs with >= {k} overlapping snow years: {len(b)}; Prairies (49-60N, 95-120W): {len(prairie)}")
