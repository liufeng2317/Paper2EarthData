# Settings we used

Values of the original dataset. For a new dataset, keep them where the reasons still hold and change them where the new data call for it.

| Setting | Value | Step | Origin | Meaning |
| --- | --- | --- | --- | --- |
| land_fraction_threshold | 0.5 | construct | literal | Strict lower bound for majority-land output cells |
| compression_level | 4 | construct | agent | NetCDF deflate level |
| latitude_chunk_size | 30 | construct | agent | Latitude rows processed per memory chunk |
| max_wells_per_region | 12 | validate | agent | Bounded deterministic metadata-selected wells inspected per country |
| minimum_matched_months | 24 | validate | agent | Minimum matched months for a usable well |
| minimum_region_matched_months | 24 | validate | agent | Minimum matched months for a reported regional in-situ correlation |
