# New dataset

A new dataset built by reusing verified products and their method guides: a station snow drought index for the Canadian Prairies (Supplementary Note 3). The numbers of the paper are in `results.json` (tables in `results.md`), computed by `scripts/numbers.py` (run with `python -m examples.00_paper.common.final_numbers`).

## Steps and data

| Step | Folder in `data/` | What it holds |
| --- | --- | --- |
| 1. Snow water equivalent at the Prairie stations, computed with the verified NH-SWE product called through MCP | `1_swe_from_product/` | The pairs of CanSWE snow-survey sites and GHCN-Daily snow-depth stations (`canswe_ghcn_matches.csv.gz`), the stations selected (`stations_prairies.csv`), the inputs (`inputs_manifest.json`), the product run on them as the reference (`reference_accuracy.json`), the task texts and the grades |
| 2. Snow drought index built by the agent with the method guides | `2_drought_index_with_guides/` | The inputs, task texts and grades, their summary (`summary.json`), two baseline constructions (`baselines.json`), the comparison with the MERRA-2 index (`merra2_comparison.json`), the index before documented droughts (`documented_droughts.json`) and the share of stations in snow drought per year (`regional_share_by_year.csv`) |
| 3. The same index built without the method guides | `3_drought_index_without_guides/` | The task texts and grades, and all indices compared on the held-out values they share (`comparison_on_shared_values.json`) |

Each step has three runs, labelled in the task texts and grades as follows; the released products are in the data archive.

| Label | Step |
| --- | --- |
| `nd_nh_swe_1` … `_3` | 1. Snow water equivalent from the product |
| `sd_nh_swe_1` … `_3` | 2. Index with the method guides |
| `ns_nh_swe_1` … `_3` | 3. Index without the method guides |

## Scripts

| Script | What it does |
| --- | --- |
| `pair_stations.py` | Pairs CanSWE snow-survey sites with GHCN-Daily snow-depth stations (within 10 km and 100 m in height) |
| `select_stations.py` | Selects one pair per station in the Prairie provinces with at least 15 overlapping snow years |
| `prepare_inputs.py` | Prepares the inputs given to the agent in steps 1 to 3 |
| `swe_reference.py` | Runs the NH-SWE product on the prepared inputs as the reference of step 1 |
| `grade_swe.py` | Grades the runs of step 1 |
| `grade_drought_index.py` | Grades the runs of steps 2 and 3 and builds the baselines |
| `run_without_guides.sh` | Launches the three runs of step 3 |
| `numbers.py` | Computes the numbers of the paper from `data/` |
