# Decisions and their reasons

Where the method left a choice: what we chose, what else was possible, why, and how much the result depends on it.

## common_pair_support (step construct; medium sensitivity)

- Choice: A source contributes only where it supplies a physically coherent SOS/EOS pair; the shared source count applies to both events.
- Alternatives: Fuse SOS and EOS with different contributor sets; Require all four sources
- Why: A single qflag is then unambiguous and both transition dates describe a coherent season without discarding pixels merely because another product is absent.

## robust_reliability (step construct; high sensitivity)

- Choice: Combine pixelwise temporal consistency with iteratively updated annual agreement weights using a 10-day robust tolerance.
- Alternatives: Unweighted arithmetic mean; Winner-take-all source selection; Exact reconstruction of unspecified upstream code
- Why: This implements the article's reliability, convergence, and voting concepts deterministically while the bounded task permits method design and supplies no external method code.

## vip_quality (step construct; medium sensitivity)

- Choice: Use VIP reliability codes as ordinal support, with factor (7-code)/7 for codes 0 through 6.
- Alternatives: Ignore VIP reliability; Reject every nonzero code
- Why: This retains all valid VIP estimates but gives progressively less influence to weaker reliability support; observed extreme boundary dates are concentrated in high codes.

## uncertainty (step construct; low sensitivity)

- Choice: Report the square root of the weighted mean squared departure from the fused estimate using exactly the contributing values and final weights.
- Alternatives: Unweighted standard deviation; Standard error; Fixed sensor error
- Why: It directly represents inter-product disagreement and follows Eq. 6 in the article; it is zero for a lone source and is not a complete observational-error estimate.

## land_cover (step construct; medium sensitivity)

- Choice: Apply annual MCD12Q1 exclusions for IGBP 12, 14, 15, 16, and 17.
- Alternatives: Static land-cover mask; Exclude only water and ice
- Why: The article explicitly removes cropland, cropland/natural mosaic, permanent snow/ice, barren, and water, and annual masks preserve land-cover change.

## no_temporal_imputation (step construct; low sensitivity)

- Choice: Do not smooth or fill across years; fuse only explicitly available source-year values.
- Alternatives: Temporal interpolation; Carry the 2014 short-source values forward
- Why: This preserves the mandated 2014 endpoint of VIPPHEN and GIMMS3g and makes the 2014-2015 support change auditable.

