# How we checked the result

Checks recorded with the original dataset: `validation_evidence__annual_land_cover_mask`, `validation_evidence__meaningful_variation`, `validation_evidence__no_post_2014_short_source_use`, `validation_evidence__physical_coherence`, `validation_evidence__quality_flag_consistency`, `validation_evidence__registration_and_metadata`, `validation_evidence__support_transition`.

# Data quality report

## Conclusion

All declared structural and scientific checks passed. The five GeoTIFFs reopen as 20-band, 400×200, EPSG:4326 rasters with the expected 0.05° north-up transform, explicit nodata values, units, and year descriptions. The completed product contains 706,835 valid pixel-years with identical SOS, EOS, uncertainty, and qflag masks.

## Scientific checks

- All valid SOS and EOS are within day 1–366 and SOS is earlier than EOS. SOS spans 1–307.83 and EOS spans 31–366.
- Both uncertainty fields are finite and non-negative wherever their estimate is valid. Mean SOS and EOS disagreement are 10.00 and 13.79 days, respectively.
- No valid output occurs in annual IGBP classes 12, 14, 15, 16, or 17.
- Qflag is 1–4 on valid cells and nodata elsewhere; its product-wide mean is 2.645 sources.
- Independent reconstruction of source-pair availability exactly matches qflag on every valid season. Across the full period, 203 otherwise source-supported pixel-years are consistently nodata in all five rasters because separately fused SOS was not earlier than separately fused EOS.
- VIPPHEN and GIMMS3g have zero contributing pixels after 2014.
- Valid fused pixels change from 35,659 in 2014 to 35,250 in 2015 (−1.15%). Mean source support changes from 2.952 to 1.604, which is expected from the two source endpoints and is explicitly visible in the diagnostic figure.
- Spatial standard deviations of multiyear mean SOS and EOS are 15.22 and 25.44 days. Standard deviations of annual spatial means are 4.60 and 9.42 days, confirming meaningful spatial and temporal variation.

## Reproducibility

The full workflow completed successfully and produced the delivered data. The shipped 20×10 sample rerun reproduced all five expected GeoTIFFs byte-for-byte. Contract JSON documents validate against the supplied schemas, and the contract runner and path helper are unchanged copies.

## Interpretation

Uncertainty quantifies disagreement among the sources actually used for a pixel-year. It excludes common sensor or algorithm biases and becomes zero for a single source. No ground observations are present in the bounded inputs, so this product has not been independently validated against plant-level phenology. Exact evidence records are stored in `evidence/`; input schemas, annual source counts, method details, and transition quantities are stored in `records/source_use_audit.json`.
