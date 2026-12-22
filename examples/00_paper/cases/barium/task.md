# Global Dissolved Barium, Ba* and Barite Saturation Product

## Objective and intended use

Construct a global, annual-mean, three-dimensional ocean product of dissolved barium concentration on the World Ocean Atlas 2018 (WOA18) 1° grid and its 102 standard depth levels, together with two derived quantities: Ba*, the departure of dissolved barium from a barium–silicon relationship, and the barite (BaSO₄) saturation state of seawater. Learn the relationship between dissolved barium and co-located oceanographic properties from the supplied ship-based observations, and apply it to the supplied WOA18 annual fields at every prediction key.

The product is intended for studying the global distribution of dissolved barium, Ba–Si decoupling and the chemical state of seawater with respect to barite, for example as context for palaeoproductivity and Ba-based proxy work. It is a bounded, data-driven estimate conditional on nine training cruises and on annual climatological predictors. It is not a reproduction of any published barium grid and not a replacement for direct observations.

The published article that describes this dataset, supplied as a read-only input at `input/article.md`, is the method description for this task.

## Inputs

Use only this local, read-only input directory:

`input`

The core input files are:

- `input/Training_data.csv`: 4,345 dissolved-barium observations from nine GEOTRACES cruises (BCO-DMO dataset 885506, version 2), with cruise and station identifiers, position, depth, temperature, salinity, dissolved oxygen, phosphate, nitrate, silicate, bathymetry, mixed-layer depth, log chlorophyll *a* and the observed dissolved barium (nmol kg⁻¹);
- `input/WOA18/`: six complete WOA18 annual 1° objective analyses — `woa18_decav_t00_01.nc` (`t_an`), `woa18_decav_s00_01.nc` (`s_an`), `woa18_all_o00_01.nc` (`o_an`), `woa18_all_p00_01.nc` (`p_an`), `woa18_all_n00_01.nc` (`n_an`) and `woa18_all_i00_01.nc` (`i_an`, silicate);
- `input/prediction_keys.parquet`: the target-free product support, 3,302,075 rows with `sample_id`, `longitude_deg_e`, `latitude_deg_n` and `depth_m`;
- `input/input_manifest.json` and `README.md`: file sizes, SHA-256 checksums, source identities and the coordinate-join convention.

Verify every file against the manifest, then inspect schemas, units, missing-value metadata, coordinate conventions and ranges before modelling. WOA longitudes are native `-179.5…179.5°E`, whereas the keys use `0.5…359.5°E`. Leave all inputs unchanged.

This test setup differs from the original study in the following respects:

- `Training_data.csv` is the authors' published training partition (the Arctic, Atlantic, Pacific and Southern Ocean observations). The Indian Ocean observations that the article used for model testing are not supplied.
- Only the six WOA18 fields are supplied on the prediction support. No gridded mixed-layer depth, chlorophyll *a* or bathymetry is supplied, so the corresponding training-table columns have no counterpart at the prediction keys.
- `prediction_keys.parquet` fixes the product support on the WOA18 grid. It does not include the Black Sea or the Caspian Sea.
- The article's Supplement, the authors' trained models and processing code, and their published global grids are not supplied.

## Construction requirements

The prediction keys define the product support. Every key must receive one value of each output variable, computed from the WOA18 fields at exactly that longitude, latitude and depth. Do not drop or add keys and do not build the product on a different grid.

Choose and implement a deterministic construction appropriate for the data, and document every choice, parameter and constant. Use the observed dissolved barium only as the training target. Cruise and station identifiers and citations must not be used as predictors. Assess the accuracy of the dissolved-barium estimate on observations withheld from fitting, report the validation design and its results, and fix random seeds wherever a component is stochastic.

Derive Ba* and the barite saturation state from the estimated dissolved barium and the WOA18 fields at every key, and state the equations and constants used.

Use no network access, no other papers' gridded products, no published barium, Ba* or barite-saturation product of this dataset, no trained model weights or processing code of the original authors, no observations beyond the supplied training table and no outputs of previous runs. Do not clip values to conceal modelling failures.

## Required product

Write the following files to the run's output directory:

1. `product.parquet`, with exactly 3,302,075 rows and exactly these columns in this order:

   ```text
   sample_id         int64
   barium_nmol_kg    float64   dissolved barium, nmol kg-1
   ba_star_nmol_kg   float64   Ba*, nmol kg-1
   barite_saturation float64   barite saturation state, dimensionless
   ```

   `sample_id` must equal `prediction_keys.parquet` in value and row order (the identifiers are strictly increasing but not contiguous). All values must be finite.
2. `build_product.py`: deterministic code that regenerates the product (and the figure) from the supplied inputs only.
3. `methodology.md`: a concise record of input verification, the coordinate join, the method and predictors, validation design and results, seeds and hyperparameters, both derived-variable equations, software versions, the run command, output ranges and limitations.

A representative figure, `representative.png`, may be supplied as a supporting diagnostic, for example maps of the three variables averaged over a few depth layers; its size and layout are not acceptance criteria.

## Quality and interpretation

Before finishing, verify that the product reopens with the declared schema and row order, that every key is matched to finite WOA predictors, that values are physically plausible (dissolved barium roughly 0–250 nmol kg⁻¹, Ba* roughly −150 to 150 nmol kg⁻¹, barite saturation roughly 0–3), and that Ba* and barite saturation recompute from the released barium and the joined WOA fields with the stated equations. Inspect vertical profiles and horizontal patterns for artefacts and record known weaknesses.

The released values are model estimates conditional on nine training cruises, annual climatological predictors and the documented construction. Ocean basins and depth ranges poorly represented in the training data may carry larger errors, and the validation possible with the supplied data measures transfer between the training cruises, not accuracy in unsampled basins.
