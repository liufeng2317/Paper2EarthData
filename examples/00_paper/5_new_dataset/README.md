# New dataset

A new station snow drought index for the Canadian Prairies built with the verified products (Supplementary Note 3). The numbers of the paper are in `results.json` (tables in `results.md`), computed by `scripts/numbers.py` (run with `python -m examples.00_paper.common.final_numbers`); the inputs are prepared and the runs graded with the other scripts in `scripts/`.

| Folder | Content |
| --- | --- |
| `data/regional_swe/` | The NH-SWE product extended through MCP to the Prairie stations (`nd_nh_swe_<k>`): the CanSWE–GHCN station pairs and the selected stations (`canswe_ghcn_matches.csv.gz`, `stations_prairies.csv`), the inputs (`inputs_manifest.json`), the product run on them as the reference (`reference_accuracy.json`), task texts and grades |
| `data/snow_drought/` | The station snow drought index built with the method guides (`sd_nh_swe_<k>`): inputs, task texts, grades and their summary (`summary.json`), the two baseline constructions (`baselines.json`), the comparison with the MERRA-2 index (`merra2_comparison.json`) and the index before documented droughts (`application.json`, `regional.csv`) |
| `data/without_guides/` | The same index built without the method guides (`ns_nh_swe_<k>`): task texts, grades, and all indices compared on the held-out values they share (`common_sample.json`) |
