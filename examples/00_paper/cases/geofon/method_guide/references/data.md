# The data we used and produced

## Inputs

| Name | Format | Variables | Description |
| --- | --- | --- | --- |
| event_subset_contract.json | JSON |  |  |
| processing_contract_v1.json | JSON |  |  |
| ak135q_propagation_lookup.json | JSON |  |  |
| raw | directory containing manifest, FDSN text and MiniSEED |  |  |
| gfz2021ykge.txt | FDSN event text |  |  |
| gfz2022atdz.txt | FDSN event text |  |  |
| gfz2022jsxr.txt | FDSN event text |  |  |
| gfz2022oogo.txt | FDSN event text |  |  |
| gfz2022shod.txt | FDSN event text |  |  |
| gfz2022skgc.txt | FDSN event text |  |  |
| gfz2022sovf.txt | FDSN event text |  |  |
| gfz2022uoko.txt | FDSN event text |  |  |
| gfz2022wcnj.txt | FDSN event text |  |  |
| gfz2022wpnl.txt | FDSN event text |  |  |
| gfz2023antj.txt | FDSN event text |  |  |
| gfz2023bfnq.txt | FDSN event text |  |  |
| gfz2023cnwr.txt | FDSN event text |  |  |

### event_subset_contract.json

_None recorded._

### processing_contract_v1.json

_None recorded._

### ak135q_propagation_lookup.json

_None recorded._

### raw

_None recorded._

### gfz2021ykge.txt

_None recorded._

### gfz2022atdz.txt

_None recorded._

### gfz2022jsxr.txt

_None recorded._

### gfz2022oogo.txt

_None recorded._

### gfz2022shod.txt

_None recorded._

### gfz2022skgc.txt

_None recorded._

### gfz2022sovf.txt

_None recorded._

### gfz2022uoko.txt

_None recorded._

### gfz2022wcnj.txt

_None recorded._

### gfz2022wpnl.txt

_None recorded._

### gfz2023antj.txt

_None recorded._

### gfz2023bfnq.txt

_None recorded._

### gfz2023cnwr.txt

_None recorded._

## Outputs

| Name | Role | Format | Variables | Description |
| --- | --- | --- | --- | --- |
| energy-magnitude.csv | data | UTF-8 CSV |  | Fixed-order event metadata and sensitivity-calibrated event Me statistics |
| station-energy-magnitude.csv | data | UTF-8 CSV |  | Valid selected station-level BHZ energy magnitude measurements |
| representative.png | figure | PNG |  | Event locations labeled by available Me |
| raw-integrity.json | auxiliary | JSON |  | Manifest byte and SHA-256 verification |
| traceability.json | auxiliary | JSON |  | Trace candidates, metadata correspondence, selection and exclusions |
| processing-summary.json | auxiliary | JSON |  | Event eligibility and method choices |
| validation-evidence.json | evidence | evidence/v1 JSON list |  | Independent structural and numerical checks |
