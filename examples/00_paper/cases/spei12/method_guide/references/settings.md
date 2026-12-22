# Settings we used

Values of the original dataset. For a new dataset, keep them where the reasons still hold and change them where the new data call for it.

| Setting | Value | Step | Origin | Meaning |
| --- | --- | --- | --- | --- |
| accumulation_months | 12 | construct_spei12 | human | Length of the trailing climatic water-balance accumulation. |
| minimum_fit_sample | 20 | construct_spei12 | agent | Minimum finite observations for a calendar-month distribution fit. |
| probability_clip | 1e-10 | construct_spei12 | agent | Symmetric CDF tail safeguard before inverse-normal transformation. |
| target_date | 2015-12 | construct_spei12 | human | Month displayed and marked in the representative figure. |
| figure_color_limit | 2.5 | construct_spei12 | agent | Symmetric map colour limit in SPEI units. |
| figure_dpi | 160 | construct_spei12 | agent | Representative PNG resolution. |
