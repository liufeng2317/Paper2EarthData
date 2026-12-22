# Datasets

All datasets are published in *Earth System Science Data*. Each folder `examples/00_paper/cases/<key>/` holds its settings (`case.yaml`: conda environments and where its article and inputs are in the data archive), the task text given to the agent (`task.md`), the hand-written evaluator (`evaluation/`, study datasets only), the generated evaluator with its criteria (`generated_evaluator/`) and, for the study datasets, the method guide compiled from the product (`method_guide/`); GC-Net and oxygen QC also hold their extension material (`extension/`).

## Study datasets

| Key | Dataset | Sphere | Article |
| --- | --- | --- | --- |
| `engps` | E-NGPS water vapor | Atmosphere | [10.5194/essd-15-723-2023](https://doi.org/10.5194/essd-15-723-2023) |
| `gcnet` | GC-Net hourly meteorology | Atmosphere | [10.5194/essd-15-5467-2023](https://doi.org/10.5194/essd-15-5467-2023) |
| `bec` | BEC Southern Ocean salinity | Ocean | [10.5194/essd-17-5089-2025](https://doi.org/10.5194/essd-17-5089-2025) |
| `oxygen_qc` | Ocean oxygen quality control | Ocean | [10.5194/essd-16-5503-2024](https://doi.org/10.5194/essd-16-5503-2024) |
| `sea_ice` | Arctic sea-ice age | Cryosphere | [10.5194/essd-18-721-2026](https://doi.org/10.5194/essd-18-721-2026) |
| `lakes` | Greenland ice-marginal lakes | Cryosphere | [10.5194/essd-17-6331-2025](https://doi.org/10.5194/essd-17-6331-2025) |
| `nh_swe` | NH-SWE snow water equivalent | Cryosphere | [10.5194/essd-15-2577-2023](https://doi.org/10.5194/essd-15-2577-2023) |
| `spei12` | SPEI-12 drought index | Land water | [10.5194/essd-15-5449-2023](https://doi.org/10.5194/essd-15-5449-2023) |
| `twstore` | TWStore water storage | Land water | [10.5194/essd-18-1747-2026](https://doi.org/10.5194/essd-18-1747-2026) |
| `g3p` | G3P groundwater storage | Land water | [10.5194/essd-2025-797](https://doi.org/10.5194/essd-2025-797) |
| `visea` | VISEA evapotranspiration | Land water | [10.5194/essd-16-3993-2024](https://doi.org/10.5194/essd-16-3993-2024) |
| `rea` | REA vegetation phenology | Biosphere, land use | [10.5194/essd-17-4005-2025](https://doi.org/10.5194/essd-17-4005-2025) |
| `lucas` | LUCAS crop sequences | Biosphere, land use | [10.5194/essd-15-5651-2023](https://doi.org/10.5194/essd-15-5651-2023) |
| `frednet` | FReDNet GNSS velocities | Solid Earth | [10.5194/essd-16-1083-2024](https://doi.org/10.5194/essd-16-1083-2024) |
| `geofon` | GEOFON energy magnitudes | Solid Earth | [10.5194/essd-16-1733-2024](https://doi.org/10.5194/essd-16-1733-2024) |

## Datasets outside the study

Built with generated evaluators only.

| Key | Dataset | Article |
| --- | --- | --- |
| `fluxnet_et` | Daily latent heat flux at FLUXNET sites | [10.5194/essd-17-3835-2025](https://doi.org/10.5194/essd-17-3835-2025) |
| `barium` | Global dissolved barium | [10.5194/essd-15-4023-2023](https://doi.org/10.5194/essd-15-4023-2023) |
| `beach_topo` | New Zealand beach topography | [10.5194/essd-18-4563-2026](https://doi.org/10.5194/essd-18-4563-2026) |
