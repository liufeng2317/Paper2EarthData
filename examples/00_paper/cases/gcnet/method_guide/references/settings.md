# Settings we used

Values of the original dataset. For a new dataset, keep them where the reasons still hold and change them where the new data call for it.

| Setting | Value | Step | Origin | Meaning |
| --- | --- | --- | --- | --- |
| scope_archive_members | ["EGRIP/2015_TOA5_24.Table046.dat", "EGRIP/2016_TOA5_24.Table046.dat", "EGRIP/2017_TOA5_24.Table046.dat", "EGRIP/2018_TOA5_24.Table046.dat", "EGRIP/2019_TOA5_24.Table046.dat", "SWISS_CAMP/transmission_v1.0.csv", "DYE2/transmission_v1.2.csv", "DYE2_2016/2017_TOA5_8.Table046.dat", "GITS/2019_TOA5_4.Table046.dat", "GITS/2019_TOA5_4.Table048.dat"] | construct | human | Exact ordered ZIP member inventory expected for the selected input archive; change with the input files. |
| scope_windows | [{"station_id": "EGRIP", "label": "EGRIP", "profile": "egrip_toa5", "start": "2014-05-17T20:00:00Z", "end": "2019-05-21T18:00:00Z", "sources": {"primary": "EGRIP/2019_TOA5_24.Table046.dat"}}, {"station_id": "SWISS_CAMP", "label": "Swiss Camp", "profile": "swiss_nead", "start": "2021-05-27T00:00:00Z", "end": "2021-08-05T14:00:00Z", "sources": {"primary": "SWISS_CAMP/transmission_v1.0.csv"}}, {"s... | construct | human | Ordered output scope. Each item declares station ID, unique display label, supported parsing/QC profile, inclusive UTC bounds, and archive member bindings. |
| marker_low | 23.15 | construct | human | Lower closed corrupted-packet marker bound. |
| marker_high | 23.65 | construct | human | Upper closed corrupted-packet marker bound. |
| packet_temperature_low | -50.0 | construct | human | Packet-associated TA2 lower bound in degrees C. |
| packet_temperature_high | 10.0 | construct | human | Packet-associated TA2 upper bound in degrees C. |
| sustained_hours | 24 | construct | human | Minimum consecutive hourly run for sustained-state QC. |
| pressure_min_hpa | 600.0 | construct | human | Minimum accepted corrected EGRIP pressure. |
| daily_support_fraction | 0.75 | construct | human | Required finite fraction for daily figure statistics. |
| gits_temperature_factor | 1.00018 | construct | human | GITS TA2 multiplicative calibration. |
| gits_wind_factor | 1.0302 | construct | human | GITS VW2 multiplicative calibration. |
