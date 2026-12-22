# How we checked the result

Checks recorded with the original dataset: `validation_evidence__decoded_chronology`, `validation_evidence__dimensions_and_time`, `validation_evidence__fraction_closure`, `validation_evidence__mesh_and_projection`, `validation_evidence__raw_reopen_nan`, `validation_evidence__status_missingness_open_water`.

# Data quality report

The released product passed checks for 16 contiguous decoded displacement intervals, exact target dimensions and date, exact supplied mesh coordinates and projection parameters, fraction bounds and closure against independently decoded final SIC, status/missingness/open-water consistency, and raw IEEE NaN preservation with automatic masking disabled.

Validation is internal or anchored to the supplied observations and mesh. No independent buoy, ice-chart, or historical age state was supplied, so physical age accuracy cannot be independently assessed. The construction is a bounded deterministic method design, not the full multi-year triangular-mesh CDR algorithm described in the article.

Important limitations are nearest-neighbour filling of missing drift, bilinear remapping diffusion, possible mass exit at the finite grid boundary, and daily loss from SIC conditioning. The initial ice is only identified as surviving (second-year-or-older), and its reported age is a one-year lower-bound representative value.
