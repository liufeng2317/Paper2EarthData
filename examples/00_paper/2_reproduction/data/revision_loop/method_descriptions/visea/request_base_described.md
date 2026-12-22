# VISEA Near-Real-Time Daily Evapotranspiration Product

## Objective

Construct one daily terrestrial evapotranspiration (ET) estimate for each of the 68 supplied global sites on 2014-09-15. This is a bounded, tower-sampled reconstruction of the VISEA two-source method, not a global gridded reconstruction.

## Source Data

Use only these two production inputs:

```text
<data>/geodatabench/todo_sort/0_final_cases/hydrology/visea_nrt_et_v03/input/visea_public_inputs.nc
<data>/geodatabench/todo_sort/0_final_cases/hydrology/visea_nrt_et_v03/input/site_metadata.csv
```

`visea_public_inputs.nc` contains 45 context days of MODIS Collection 6.1 state on a 10x10 native 0.05-degree neighbourhood around each site and 24 target-day ERA5-Land shortwave-radiation values.

`site_metadata.csv` defines the ordered 68 site identifiers, coordinates, and public IGBP labels.

Treat both inputs and their parent benchmark directory as read-only. Do not access the case's `reference/`, `expert_product/`, `results/`, evaluator files, hidden support data, or previous runs. Do not use the network or introduce another ET or meteorological product. The configured knowledge graph may support planning, but it is not a production-data source and cannot override this request's source boundary or scientific definition.

Do not use target-day MODIS observations. Update the carried MODIS state only from 2014-08-01 through 2014-09-14, then estimate ET for 2014-09-15.

## Scientific Construction

Implement the VISEA two-source method exactly as specified below, as one fixed configuration. The specification follows the authors' released VISEA implementation; where it differs from the published article text, this specification applies. Do not compare alternative configurations or select among them. Inspect source units and missingness before calculation. Keep temporal state and fallback operations independent by site; never transfer values between sites.

Notation: superscript `i` is the instantaneous value at the overpass, superscript `d` the daily value. Temperatures are in K. Constants: `sigma = 5.6704e-8 W m-2 K-4`, `Cp = 1013 J kg-1 K-1`, Priestley-Taylor `alpha = 1.26`, `C_G = 0.4`, psychrometric constant `gamma = 0.665e-3 * 101.3 * ((293 - 6.5) / 293)^5.26 kPa K-1` (about 0.0599), air density `rho(T) = 360.77819 * T^-1.00336 kg m-3`.

### 1. Site pixel and state

1. Compute ET only for the site pixel: row index 5, column index 5 (counting from 0) of the site's 10x10 patch.
2. Carry the latest finite value of every MODIS variable forward per pixel through the context days (2014-08-01 to 2014-09-14), each variable independently. View times are carried only when in `(0, 24)` hours.
3. Patch LST fill: daytime LST that is missing or outside `(223.15, 353.15) K` is replaced by the mean of the patch's daytime LST inside that range (293.15 K if there is none); nighttime LST missing or outside `(193.15, 323.15) K` likewise by the patch's nighttime mean (283.15 K if none).
4. Vegetation index `VI`, per pixel: the carried 16-day NDVI (`ndvi_16day`, values in `[-0.2, 1]`) if it is at least 0. Otherwise the largest daily NDVI `(NIR - red) / (NIR + red)` over the last 7 context days (2014-09-08 to 2014-09-14), computed each day from the red and near-infrared reflectance carried together (both bands finite and in `[-0.01, 1.6]` on the same day); a negative value becomes 0 and a value above 1 counts as missing. If neither exists, `VI = 0`.
5. `fveg = clip(VI / 0.9, 0, 1)^2`.
6. Surface emissivity `eps_s`: the mean of bands 31 and 32 where both exceed 0.49; the one band that exceeds 0.49; otherwise 0.98.
7. Albedo: the black-sky shortwave albedo if it is in `(0.01, 0.99)`; otherwise the white-sky albedo if in that range; otherwise 0.2.
8. Land-cover group from the site pixel's `land_cover_igbp`: water 0 and 11; forest 1-5; grass 6-10; crop 12 and 14; other (13, 15, 16, missing).

### 2. VI-Ts temperatures

The point list holds all 100 patch pixels as `(VI, filled daytime LST)`. Apply the procedure below twice, each time to a fresh copy of the point list: once with `Tg` = the site pixel's filled daytime LST, and once with `Tg` = its filled nighttime LST. `VIg` is the site pixel's VI.

1. Sort the points by VI in descending order (equal VI: higher LST first). `VImax` and `VImin` are the first and last VI.
2. Selection pass: walk the list in order and keep point `n` if point `n+1` has a lower VI and a higher LST than point `n`; the kept points, in order, form the new list. Fit an ordinary least-squares line `LST = slope * VI + intercept` to the kept points; adopt the fit only if more than 4 points were kept. Run this pass on the sorted list, then once more on the kept list if that list has at least 5 points.
3. Reset: if no fit was adopted, or `intercept < Tg + 1`, or `slope > -0.5`, set `slope = -0.5` and `intercept = Tg + 1`.
4. `Tlow = slope * VImax + intercept`, `Thigh = slope * VImin + intercept`; swap them if `Thigh < Tlow`; then `Thigh = max(Thigh, Tlow + 0.2)`.
5. `Tsurf = Tlow + (Tg - Tlow) * (VImax - VImin) / (VImax - VIg)` if `VImax > VIg`, otherwise `Thigh`; bound it to `[Tlow + 0.1, Thigh]`. After a reset, `Tsurf = Thigh`.
6. `Thigh = min(Thigh, 323.15)`.

From the daytime run: `Ta^i = Tlow` (instantaneous air temperature), `Tsoilmax = Thigh`, `Tsoil^i = Tsurf`. From the nighttime run: the night soil temperature `Tsoil_night = Tsurf`. The night air temperature is the site pixel's filled nighttime LST.

### 3. Times and temperature curves

- Local overpass times: `t0 = (day view time + longitude / 15) mod 24` and `tn = (night view time + longitude / 15) mod 24`; without a view time use 10.5 and 22.5 local.
- Curve through a day anchor `(t0, Td)` and a night anchor `(tn, Tn)`: if `t0` is outside `[6, 14]` use 10.5; add 24 to `tn` if it is below 14, and use 22.5 if the result exceeds 30. With `A = sin((t0 - 6) / 8 * pi/2)` and `B = cos((tn - 30) / 16 * pi/2)`, `Tx = ((1 - A) Tn - B Td) / (1 - A - B)` and `To = ((1 - B) Td - A Tn) / (1 - A - B)`; if `To < 193.15`, `Tx > 343.15` or `To > Tx`, use `Tx = Td` and `To = Tn`. For a local time `h` (add 24 if `h < 6`): `T(h) = To + sin((h - 6) / 8 * pi/2) (Tx - To)` for `h <= 14`, otherwise `T(h) = Tx + cos((h - 30) / 16 * pi/2) (To - Tx)`.
- Air curve: `(t0, Ta^i)` and `(tn, night air temperature)`. Soil curve: `(t0, Tsoil^i)` and `(tn, Tsoil_night)`.
- Hourly values (the authors' pairing, keep it): for `h = 0..23`, the hour uses the `ssrd_hourly` value with index `h`, the air and soil curves evaluated at local time `h + 0.5`, and the extraterrestrial radiation and albedo evaluated at local solar time `h`.
- `Ta^d` is the mean of the 24 hourly air temperatures and `Tmin` their minimum. Dew point `Tdew = max(Tmin - k, 273.15)` with `k = 0` for water, forest and crop and `k = 2` otherwise.
- Actual vapour pressure (the authors' form): `ea = 0.6108 exp(17.27 (Tdew - 273.15) / Tdew)` kPa.

### 4. Radiation and available energy

- Extraterrestrial irradiance at local solar time `h`: `R0(h) = max(0, 1353 * E0 * sin(elevation))`, with `E0 = 1.00011 + 0.034221 cos g + 0.00128 sin g + 0.000719 cos 2g + 0.000077 sin 2g`, `g = 2 pi (258 - 1) / 365`, `sin(elevation) = sin(lat) sin(dec) + cos(lat) cos(dec) cos(15 (h - 12) degrees)`, `dec = 0.409 sin(2 pi 258 / 365 - 1.39)`.
- Instantaneous shortwave: with `I = floor(day view time)` (UTC hour), `Ra = (R0(t0) + R0(t0 + 1)) / 2`, `Kt = ssrd[I] / Ra` if `Ra > ssrd[I]`, otherwise 1, bounded to `[0, 1]`; `Rd^i = Kt * R0(t0)`; `PAR = 2.05 * Rd^i`.
- Instantaneous atmospheric emissivity `eps_a^i = 1.24 (ea / Ta^i)^(1/7)` (`ea` in kPa, no bound). With `L^i = (2 - Kt) sigma eps_a^i eps_s Ta^i^4`:
  - `Rn0 = (1 - albedo) Rd^i + L^i - sigma eps_s Ta^i^4`; `Q_veg^i = Rn0`;
  - `Q_soil^i = (1 - C_G) [(1 - albedo) Rd^i + L^i - sigma eps_s Tsoil^i^4]`, at least 0.001;
  - `Q_soil0^i = (1 - C_G) Rn0`, at least 0.001.
- Hourly, `h = 0..23`: `kt_h = ssrd[h] / R0(h)` if `R0(h) > ssrd[h]`, otherwise 1, bounded to `[0, 1]`; hourly albedo `a_h = albedo (1 + 0.48 max(s(t0), 0)) / (1 + s(h))` bounded to `[albedo, 1]` (1 if `1 + s(h) <= 0`), where `s(x)` is `sin(elevation)` at local time `x`; `eps_h = clip(1.24 (ea / Ta_h)^(1/7), 0, 1)` with `Ta_h` the hour's air temperature and `Tsoil_h` its soil temperature; `D_h = (2 - kt_h) eps_h eps_s sigma Ta_h^4`.
  - `Qv_h = max((1 - a_h) ssrd[h] + D_h - eps_s sigma Ta_h^4, 0)`; `Qs_h = max((1 - a_h) ssrd[h] + D_h - eps_s sigma Tsoil_h^4, 0)`.
  - `Q_veg^d` and `Q_soil^d` are the means of the 24 values (no `C_G` on the daily values). `PAR^d = 2.05 * mean(R0(h)) * mean(kt_h)`.

### 5. Resistances (as conductances, m s-1)

- `Delta(T) = 2504 exp(17.27 Tc / (Tc + 237.3)) / (Tc + 237.3)^2` kPa K-1 with `Tc = T - 273.15`; `Delta^i = Delta(Ta^i)`, `Delta^d = Delta(Ta^d)`.
- Bare-soil aerodynamic conductance: `g_soil^i = (Q_soil0^i / (Tsoilmax - Ta^i) - 4 sigma eps_s Ta^i^3 (1 - C_G)) / (rho(Ta^i) Cp)`; `g_soil^d = (Q_veg^d / (Tsoilmax - Ta^d) - 4 sigma eps_s Ta^d^3) / (rho(Ta^d) Cp)` (0 if `Tsoilmax = Ta^d`). No bound.
- Wind, separately from `g_soil^i` and `g_soil^d`: `U1soil = clip(g_soil / 0.015, 0.2, 25)`, `Ushear = U1soil * 0.4 / ln(1 / 0.005)`, `U1 = clip(Ushear ln(1 / 0.01) / 0.4, 0.2, 25)`, `U50 = clip(Ushear ln(50) / 0.4, 0.2, 50)`.
- Canopy aerodynamic conductance: `g_veg = 0.003 U1` for grass and crop, `0.008 U50` for all other groups (instantaneous and daily winds respectively).
- Canopy surface conductance: `g_c = f1(T) f2(PAR) / rc_min + 1e-5`, with `f1(T) = ((T - 275.85)/(304.25 - 275.85)) ((318.45 - T)/(318.45 - 304.25))^((318.45 - 304.25)/(304.25 - 275.85))` inside `(275.85, 318.45) K` and `1e-15` outside, `f2(PAR) = PAR / (PAR + 152)`, `rc_min = 33 s m-1` for crop and 50 otherwise; instantaneous with `Ta^i`, `PAR`; daily with `Ta^d`, `PAR^d`.
- Bare-soil surface resistance: `rc_soil = 107 / (T / 293.15)^1.75 - 1 / g_soil` (s m-1; may be negative), with `Ta^i`, `g_soil^i` and `Ta^d`, `g_soil^d`.

### 6. Evaporative fraction and daily ET

- `EF_soil^i = (Tsoilmax - Tsoil^i) / (Tsoilmax - Ta^i) * Q_soil0^i / Q_soil^i`; negative or undefined gives 0.
- `Omega(D, x) = 1 / (1 + gamma / (D + gamma) * x)`; negative or undefined gives 0. `Omega_soil^i = Omega(Delta^i, rc_soil^i g_soil^i)`, `Omega_soil^d = Omega(Delta^d, rc_soil^d g_soil^d)`, `Omega_veg^i = Omega(Delta^i, g_veg^i / g_c^i)`, `Omega_veg^d = Omega(Delta^d, g_veg^d / g_c^d)`.
- `S = (Delta^d / (Delta^d + gamma)) ((Delta^i + gamma) / Delta^i)`.
- `EF_veg = alpha Delta^i / (Delta^i + gamma (1 + 0.5 g_veg^i / g_c^i)) * S * Omega_veg^d / Omega_veg^i`; `EF_soil^d = EF_soil^i * S * Omega_soil^d / Omega_soil^i`. A component whose `Omega^i` is 0 is unbounded; negative or undefined gives 0.
- `Q^i = fveg Q_veg^i + (1 - fveg) Q_soil^i`, `Q^d = fveg Q_veg^d + (1 - fveg) Q_soil^d`, `EF = (fveg Q_veg^i EF_veg + (1 - fveg) Q_soil^i EF_soil^d) / Q^i`.
- Water: `Q^d = 0.75 Q_veg^d` and `EF = alpha Delta^i / (Delta^i + gamma)`.
- Bound `EF` to `[0, 1]` (undefined gives 0, unbounded gives 1). `ET = EF * Q^d * 24 * 3600 / 1e6 * 0.40` mm d-1; negative or undefined gives 0.

## Selection and Quality Rules

- Preserve the exact site order from `site_metadata.csv` (68 sites in the supplied input).
- Produce one finite ET value in `[0,15] mm d-1` for every site.
- Keep MODIS temporal state and pixel fallbacks isolated by site.
- Confirm non-degenerate variation across sites and physically plausible differences among public IGBP groups.
- Record source-variable coverage, fallback counts, constants, and final range/mean/standard deviation in validation evidence.
- Validate the completed NetCDF product and source lineage, rather than relying only on declarations in generated code.

## Expected Outputs

Produce these scientific artifacts:

1. `visea_et.nc`
2. `representative_et.png`

DataAgent manages generated code, runtime provenance, validation evidence, reports, and release packaging separately; do not create duplicate scientific stages solely to produce those framework records.

### Daily ET Product

`visea_et.nc` must be NetCDF4 and contain:

- dimensions `time=1` and `site` equal to the number of sites in `site_metadata.csv` (68 for the supplied input);
- `et(time,site)` as floating point with units `mm d-1`;
- time value `2014-09-15`;
- `site_id(site)`, `igbp(site)`, `latitude(site)`, and `longitude(site)` copied in exact source order;
- latitude units `degrees_north` and longitude units `degrees_east`;
- global attributes `task_id="hydrology/visea_nrt_et_v03"`, `target_date="2014-09-15"`, a concise non-empty `method`, and `validation_fidelity="reconstructed"`.

### Representative Figure

Create one decodable, clearly readable PNG for human scientific plausibility review. Use a reasonable canvas size and DPI; fixed pixel dimensions and pixel-level similarity are not scientific requirements.

The main panel should show the 68 sites positioned by longitude and latitude, with markers coloured by predicted ET on a fixed linear 0-15 `viridis` scale. Include geographic context, a labelled colour bar, the target date, and site count. Include a compact secondary view comparing ET distributions among public IGBP groups.

## Interpretation Boundary

These are model-derived one-day site estimates conditional on the supplied
MODIS history, ERA5-Land forcing, land-cover classes, and documented fallback
rules. Physical range, energy closure, and spatial variation are construction
diagnostics rather than independent flux validation. Do not interpret the 68
sites as a continuous field or generalize performance beyond the target date.
