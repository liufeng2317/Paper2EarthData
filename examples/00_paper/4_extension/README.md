# Extension

Datasets extended to new data through their verified product over MCP (`a2_`, `a3_` runs) or from scratch from the data files (`c2_`, `c3_` runs), three runs each, for oxygen QC, GC-Net, NH-SWE and LUCAS (Supplementary Note 3). The numbers of the paper are in `results.json` (tables in `results.md`), computed by `scripts/numbers.py` (run with `python -m examples.00_paper.common.final_numbers`); the new data are prepared and the runs graded with the other scripts in `scripts/`.

| Folder | Content |
| --- | --- |
| `data/served_products/` | The products served for extension (`served.json`), the products whose scope was turned into parameters before extension (`grades.json`), and every contract product called through the MCP server (`mcp_coverage.json`) |
| `data/extensions/` | The extension runs: task texts (`task_texts.json`), grades per dataset (`grades/`: agreement between runs and with the verified workflow run on the new data, reruns), the size of the original subsets and of the new data (`extent.json`), the records that differ from the verified workflow (`run_differences.csv`) and their sources (`differences.json`), the accuracy against independent observations (`accuracy.json`) and the new data and references (`references/`) |
| `data/gcnet_qc_revision/` | The GC-Net quality-control rules revised once in the product to handle instrument faults in the new data: the revised product's changes (`revised_product/`) and the values it updated |
| `data/nh_swe_threshold/` | The NH-SWE new-snow threshold added to the product: the changes (`revised_product/`) and their effect on the extension, the original station and the held-out surveys (`analysis.json`) |
| `data/gcnet_network/` | The GC-Net product extended to every station of the network: the changes (`revised_product/`) and the stations, periods and hours covered (`network.csv`) |
