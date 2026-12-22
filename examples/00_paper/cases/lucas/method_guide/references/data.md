# The data we used and produced

## Inputs

| Name | Format | Variables | Description |
| --- | --- | --- | --- |
| lucas_harmo_uf.zip | ZIP containing CSV |  | Default harmonised LUCAS archive. The input_archive and archive_member parameters may select another compatible local archive and CSV member. |

### lucas_harmo_uf.zip

_None recorded._

## Outputs

| Name | Role | Format | Variables | Description |
| --- | --- | --- | --- | --- |
| lucas_crop_sequence_2012_2018.csv | data | CSV |  | Sparse LUCAS point product with three LC1 observations, eight temporal frequencies, and one semantic class. |
| lucas_crop_sequence_map.png | figure | PNG |  | Point-only map of all released observations, coloured by semantic crop-sequence class. |
| construction_provenance.json | evidence | JSON |  | Source diagnostics, support decisions, code mapping, centroids, semantic assignment, and class counts. |
| validation_evidence.json | evidence | JSON |  | Machine-readable evidence/v1 validation records. |
