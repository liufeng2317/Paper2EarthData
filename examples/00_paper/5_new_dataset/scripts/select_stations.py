"""Station selection: from the CanSWE x GHCN pairs, one pair per GHCN station and per
CanSWE site (most overlapping snow years first, then the shorter distance), in the Prairie provinces (GHCN province
code AB, SK or MB), with
>= 15 overlapping snow years.

    python select_stations.py ../data/1_swe_from_product/canswe_ghcn_matches.csv.gz ../data/1_swe_from_product/stations_prairies.csv
"""
import sys
import pandas as pd
m = pd.read_csv(sys.argv[1]).sort_values(["overlap_snow_years", "km"], ascending=[False, True])
b = m.drop_duplicates("ghcn").drop_duplicates("canswe")
s = b[b.state.isin(["AB", "SK", "MB"]) & (b.overlap_snow_years >= 15)].sort_values("ghcn")
s.to_csv(sys.argv[2], index=False)
print(len(s), "stations;", s.overlap_snow_years.describe()[["min", "50%", "max"]].to_dict(), "; km max", s.km.max())
