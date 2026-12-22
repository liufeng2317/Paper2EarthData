# An enhanced integrated water vapour dataset from more than 10 000 global ground-based GPS stations in 2020

Abstract. We developed a high-quality global integrated water vapour (IWV) dataset from 12 552 ground-based global positioning system (GPS) stations in 2020. It consists of 5 min GPS IWV estimates with a total number of 1 093 591 492 data points. The completeness rates of the IWV estimates are higher than $9 5 \%$ at 7253 $(58 \% )$ stations. The dataset is an enhanced version of the existing operational GPS IWV dataset provided by the Nevada Geodetic Laboratory (NGL). The enhancement is reached by employing accurate meteorological information from the fifth generation of European ReAnalysis (ERA5) for the GPS IWV retrieval with a significantly higher spatiotemporal resolution. A dedicated data screening algorithm is also implemented. The GPS IWV dataset has a good agreement with in situ radiosonde observations at 182 collocated stations worldwide. The IWV biases are within $\pm 3 . 0 \mathrm { k g } \mathrm { m } ^ { - 2 }$ with a mean absolute bias (MAB) value of $0 . 6 9 \mathrm { k g } \mathrm { m } ^ { - 2 }$ . The standard deviations (SD) of IWV differences are no larger than $3 . 4 \mathrm { k g } \mathrm { m } ^ { - 2 }$ . In addition, the enhanced IWV product shows substantial improvements compared to NGL’s operational version, and it is thus recommended for high-accuracy applications, such as research of extreme weather events and diurnal variations of IWV and intercomparisons with other IWV retrieval techniques. Taking the radiosonde-derived IWV as reference, the MAB and SD of IWV differences are reduced by $1 9 . 5 \%$ and $6 . 2 \%$ on average, respectively. The number of unrealistic negative GPS IWV estimates is also substantially reduced by $9 2 . 4 \%$ owing to the accurate zenith hydrostatic delay (ZHD) derived by ERA5. The dataset is available at https://doi.org/10.5281/zenodo.6973528 (Yuan et al., 2022).

# 1 Introduction

Water vapour plays a significant role in various Earth system processes. As the medium of moisture and latent heat in the atmosphere, water vapour affects many meteorological, climatological, and hydrological phenomena in a range of spatial and temporal scales, such as extreme weather (e.g. Zhu and Newell, 1994), climate change (e.g. Karl and Trenberth, 2003), and water cycle (e.g. Worden et al., 2007). Global atmospheric water vapour has very likely been increasing due to global warming since the 1980s as reported by the IPCC’s Sixth Assessment Report (Masson-Delmotte et al., 2021). It thus tends to aggravate various extreme weather and climate events, such as floods (e.g. Turato et al., 2004) and droughts (e.g. Jiang et al., 2017). Therefore, analysis of atmospheric water vapour is essential for deepening our understanding of the Earth system.

Accurate water vapour measurement with a high spatiotemporal resolution remains a challenge due to its large variability in both space and time (Jin et al., 2008; Vogelmann et al., 2015). The atmospheric water vapour can be quantified as integrated water vapour (IWV), which is the integrated mass of water vapour in a vertical atmospheric column over a unit area (in units of $\mathbf { k g } \mathbf { m } ^ { - 2 }$ ). Several global IWV datasets have recently been developed with various techniques, such as satellite (Beirle et al., 2018), reanalyses (Schröder et al., 2018), and radiosonde (Ferreira et al., 2019) measurements. However, these instruments have their respective strengths and shortcomings. For instance, radiosondes can provide vertical distribution of water vapour, but their spatial densities and temporal resolutions are low.

Ground-based global positioning system (GPS) has become a unique IWV retrieval technique with outstanding features like high accuracy, high temporal resolution, and all-weather capability (Jones et al., 2020). As the most prevalent global navigation satellite system (GNSS), GPS has been introduced for water vapour monitoring since the early 1990s (Bevis et al., 1992). GPS signals emitted from satellites to ground-based receivers are delayed when passing the Earth’s atmosphere. The slant satellite-to-receiver signal delays due to the nondispersive troposphere are mapped into zenith direction and estimated in GPS data processing, termed as zenith total delay (ZTD). The ZTD consists of hydrostatic and wet parts. The zenith hydrostatic delay (ZHD) can be estimated by using pressure observation or obtained from an a priori ZHD product. The zenith wet delay (ZWD) can then be converted into IWV exploiting auxiliary meteorological information. GPS IWV retrievals are not only useful in the analyses of related phenomena but also serve as a valuable data source for the assessments of other IWV products derived by various techniques (e.g. Van Malderen et al., 2014; Vaquero-Martínez et al., 2018; Yu et al., 2021; Yuan et al., 2021).

However, the insufficient spatial densities and coverages of current available GPS IWV datasets severely limit their capabilities in sensing Earth system processes over various spatial scales. Although approximately 10 000 continuous dual-frequency GPS stations are currently in operation around the world, most existing regional and global GPS IWV datasets only include several hundred continuous stations or campaign measurements spanning less than 1 year, such as IGS (Wang et al., 2007; Heise et al., 2009), EUREF (Pacione et al., 2017), HyMeX (Bock et al., 2016), EUREC4A (Bock et al., 2021), and GURN (Fersch et al., 2022). Combining their solutions for an integrated analysis is possible, but it could be impacted by systematic differences due to various software packages and strategies used in their GPS data processing, as well as approaches adopted for the conversion of IWV. The Nevada Geodetic Laboratory (NGL) has taken a big step forward by integrating global GPS observations at more than 10 000 stations and providing their tropospheric ZTD and IWV estimates, as well as other products (Blewitt et al., 2018). Although NGL processes the GPS observations uniformly by employing many state-of-the-art models and strategies, the accuracy of its operational IWV product is limited by the inaccurate auxiliary meteorological information used in IWV retrieval. An enhancement of NGL’s operational GPS IWV product will provide more accurate IWV estimates, and thus it can be more valuable for many applications, such as analysis of extreme weather and diurnal variations of IWV and assessment of other IWV retrieval techniques.

In this work, we aim to enhance NGL’s operational GPS IWV dataset by using high-quality auxiliary meteorological data from the newly released ERA5 atmospheric reanalysis (Hersbach et al., 2020) provided by the European Centre for Medium-Range Weather Forecasts (ECMWF) for the conversion of IWV. Section 2 describes the production details of the enhanced GPS IWV dataset. Section 3 analyses the characteristics of the global IWV time series. Sections 4 and 5 compare the enhanced GPS IWV dataset with respect to radiosonde data and NGL’s operational GPS IWV dataset, respectively. Section 6 summarises this work.

# 2 Data and methods

# 2.1 GPS data processing

The Nevada Geodetic Laboratory (NGL) collects and processes geodetic-quality GPS observations at more than 10 000 stations worldwide from many regional and commercial networks in addition to the commonly used International GNSS Service (IGS) network. NGL routinely processes the observations by using GipsyX version 1.0 software (Bertiger et al., 2020) released by the Jet Propulsion Laboratory (JPL) with precise point positioning (Zumberge et al., 1997). JPL’s Repro3 final GPS orbits and clocks are also used. The tropospheric delay is modelled with the Vienna mapping function 1 (VMF1) and associated gridded map products of a priori ZHD and ZWD. The VMF1 has separate mapping functions for the ZHD and ZWD. The products are provided by the Vienna University of Technology (TUW, Boehm et al., 2006) based on ECMWF operational analysis. In addition, the asymmetry of the tropospheric delay was modelled with horizontal gradient parameters in north–south and east–west. Biases in the ZWD and two horizontal gradient parameters are estimated as random walk processes with 5 min resolution with constraints of 3 and $\mathrm { 0 . 3 m m h ^ { - 1 / 2 } }$ , respectively. This estimation assumes that the ZHD is correct, and all the residual delay is in the ZWD. The final $\mathrm { Z T D = Z H D + Z W D }$ is not sensitive to small errors in a priori ZHD. The cut-off elevation angle is set to $7 ^ { \circ }$ and an elevation $( e )$ -dependent weighting function of sin e is adopted. The first order ionospheric effect is removed by linear combination of dual-frequency observables. The second order effect is corrected using JPL’s IONEX gridded map product and the International Geomagnetic Reference Field 12 (IGRF12; Thébault et al., 2015), which has been reported to be able to improve the tropospheric estimates (Zus et al., 2017). Absolute IGS antenna phase centre model is applied (Schmid et al., 2007). Solid Earth tides and oceanic and atmospheric tidal loadings are modelled as recommended by the International Earth Rotation and Reference Systems Service (IERS) 2010 conventions (Petit and Luzum, 2010), while the non-tidal oceanic and atmospheric tidal loadings are kept as uncorrected. Simultaneously estimated with the tropospheric parameters are daily three-dimensional station coordinates and a station clock bias every 5 min. Integer ambiguity resolution is applied to estimated carrier-phase biases. More details on the data processing strategy are given in http://geodesy.unr.edu/gps/ngl.acn.txt (last access: 6 June 2022).

We collected the global ZTD estimates at 12 612 GPS stations in 2020 provided by NGL. We checked the consistency between the actual position of each station and its long-term reference position provided in the station list file. The check is necessary, because their reference positions were used to calculate the auxiliary meteorological information, and incorrect IWV estimates could be obtained if the positions are inconsistent. We blacklisted 57 stations, as the changes of their positions over time were larger than $1 0 \mathrm { m }$ in vertical or $1 0 0 \mathrm { m }$ in horizontal. The position inconsistencies could be due to station migration (e.g. some of them are on flowing ice), local relocation of station antennas, or misidentification of duplicated station names.

Figure 1 shows the locations of the utilised 12 555 stations, which are most densely distributed in the USA, Europe, and Japan. We calculated the completeness rate for each station, which is the ratio between the number of a given station’s ZTD estimates and the full number of 5 min epochs in 2020. Results show that the average completeness rate of the 12 555 stations was $8 3 . 1 \%$ , and the rates were higher than $9 5 \%$ at 7414 stations (Fig. 2a). The total number of the 5 min GPS ZTD estimates is 1 100 442 802, which is equal to 87 650 data points per station and 10 440 data points every 5 min (Fig. 2b). It is noticeable from Fig. 2a that the number of data points reduces over time. This is because the data of several regional networks were missing in the second half of the year, such as the South Korean stations.

# 2.2 Screening of zenith total delay (ZTD)

Although quality control has been implemented in the GPS data pre-processing and processing, a small number of low-quality and erroneous estimates is unavoidable. Therefore, we screened the GPS ZTD estimates and their formal errors $( \sigma _ { \mathrm { Z T D } } )$ by employing a general range check and a station-specific outlier check (Bock et al., 2020). The range check is intended to exclude apparently unrealistic outliers. To determine a reasonable ZTD range, we calculated the global ZTD by using the 1-hourly $0 . 2 5 ^ { \circ } \times 0 . 2 5 ^ { \circ }$ ERA5 product and found that the ZTD at the Earth’s surface was between 1096.5 and $2 8 3 5 . 8 \mathrm { m m }$ in 2020 (see Appendix A). We therefore set the ZTD range from 1000 to $3 0 0 0 \mathrm { m m }$ , which is believed to be wide enough to preserve all the natural variations over the world. In addition, the formal errors of the ZTD $( \sigma _ { \mathrm { Z T D } } )$ are a good indicator of its quality. We rejected $\sigma _ { \mathrm { Z T D } }$ estimates larger than 6 mm. This threshold is appropriate for GPS ZTD solutions produced using GIPSY as reported by Bock et al. (2020). Three stations were discarded, as their $\sigma _ { Z \mathrm { T D } }$ values were completely out of range. On average, the range checks of the ZTD and $\sigma _ { \mathrm { Z T D } }$ rejected $0 . 1 \%$ of the data points.

The ZTD and $\sigma _ { \mathrm { Z T D } }$ outlier checks were conducted with station-specific thresholds. For the $\sigma _ { \mathrm { Z T D } }$ , an upper limit of $2 \times \mathrm { m e d i a n } ( \sigma _ { \mathrm { Z T D } } )$ was used as recommended by Bock et al. (2020), where median$( \sigma _ { \mathrm { Z T D } } )$ is the median value of a given station’s $\sigma _ { \mathrm { Z T D } }$ within the whole year. Unlike $\sigma _ { \mathrm { Z T D } }$ , the temporal variations of the ZTD can be very complicated. We therefore used a moving window outlier detection approach with the interquartile range (IQR) rule (Upton and Cook, 1996). For the 5 min ZTD series in each day, we determined the threshold as $[ Q _ { 1 } - 3 \times \mathrm { I Q R }$ , $Q _ { 3 } + 3 \times \mathrm { I Q R } ]$ , where $\mathrm { I Q R } = Q _ { 3 } - Q _ { 1 }$ . The $Q _ { 1 }$ and $Q _ { 3 }$ are the 25th and 75th percentiles of all the 5 min ZTD data in a 15 d window centred on this day, respectively. This approach is more robust compared to the traditional approach based on standard deviations of the ZTD residuals from a curve fitting. As an example, Fig. 3 illustrates the data screening method at station HCRL. Outliers in the $\sigma _ { \mathrm { Z T D } }$ and the ZTD of HCRL were successfully excluded. Overall, the outlier checks took four iterations on average for all the stations and removed $0 . 3 3 \%$ of the data points.

# 2.3 Retrieval approach of integrated water vapour (IWV)

The screened GPS ZTD estimates were then converted into IWV by using the equations of (Bevis et al., 1992)

$$
\mathrm {I W V} = \Pi \cdot \mathrm {Z W D}, \tag {1}
$$

$$
\Pi = \frac {1 0 ^ {6}}{R _ {\mathrm {V}} \cdot \left[ k _ {2} ^ {\prime} + k _ {3} / T _ {\mathrm {m}} \right]}, \tag {2}
$$

$$
\mathrm {Z W D} = \mathrm {Z T D} - \mathrm {Z H D}, \tag {3}
$$

where $\Pi$ is the conversion factor (in $\mathrm { k g } \mathrm { m } ^ { - 2 } \mathrm { m m } ^ { - 1 }$ ), and $R _ { \mathrm { V } } = 4 6 1 . 5 2 2 \mathbf { J } \mathbf { k g } ^ { - 1 } \mathbf { K } ^ { - 1 }$ (Kestin et al., 1984) is the specific gas constant for water vapour. The parameters $k _ { 2 } ^ { \prime } =$ $2 2 . 1 \mathrm { K h P a ^ { - 1 } }$ and $k _ { 3 } = 3 7 3 9 0 0 \mathrm { K } ^ { 2 } \mathrm { h P a } ^ { - 1 }$ are atmospheric refractivity constants (Bevis et al., 1994). $T _ { \mathrm { m } }$ denotes weighted mean temperature (in K). In the development of the enhanced GPS (enGPS) IWV product, we calculated $T _ { \mathrm { m } }$ at a given GPS station based on ERA5 pressure level product (1-hourly, $0 . 2 5 ^ { \circ } \times 0 . 2 5 ^ { \circ }$ , and 37 vertical pressure levels) and the equation as follows:

Figure 1. (a) Geographical distribution of the 12 555 GPS stations and 182 radiosonde stations. (b–d) Zoomed-in figures for the USA, Europe, and Japan, respectively. There are 3745 GPS stations located within $2 0 \mathrm { k m }$ of the coastline, and they are labelled as coastal GPS (blue dots), whereas the other 8810 stations are labelled as inland GPS (red dots). The different radiosonde types are labelled in various colours.

Figure 2. (a) The number of raw GPS ZTD estimates of the 12 555 stations at each 5 min epoch. (b) Statistics of completeness rates of the stations. The completeness rate of a given GPS station was calculated as the ratio between the number of its ZTD estimates and the full number of 5 min epochs in 2020 (i.e. 105 408).

Figure 3. An example of the ZTD data screening at station HCRL. (a) Range check (purple line) and station-specific robust outlier check (orange line) of $\sigma _ { \mathrm { Z T D } }$ . (b) Robust outlier check (orange line) of the ZTD with a 15 d moving window. The range check of the ZTD was not shown, because all the raw ZTD estimates are within the range (1000–3000 mm).

$$
T _ {\mathrm {m}} = \frac {\sum_ {H _ {\mathrm {s}}} ^ {H _ {\mathrm {t o p}}} \frac {e _ {j}}{T _ {j}} \Delta H _ {j}}{\sum_ {H _ {\mathrm {s}}} ^ {H _ {\mathrm {t o p}}} \frac {e _ {j}}{T _ {j} ^ {2}} \Delta H _ {j}}, \tag {4}
$$

where $e$ and $T$ are water vapour pressure (in hPa) and temperature (in K) profiles from the geopotential altitude (i.e. geopotential height, $H _ { \mathrm { { g p } } }$ ) of the GPS station $( H _ { \mathrm { s } } )$ to the top pressure level of ERA5 $( H _ { \mathrm { t o p } } )$ . Note that all the altitudes in this paper refer to $H _ { \mathrm { g p } }$ with a unit of geopotential metre (gpm) unless expressly specified. The $H _ { \mathrm { g p } }$ is the altitude of a station above mean sea level (MSL) by considering the variation of gravity. It is different from ellipsoidal and orthometric heights which are commonly used in GPS and geodesy. The conversions of the height systems are provided in Appendix B. Moreover, in order to obtain the $T _ { \mathrm { m } }$ at the location of the GPS station, vertical adjustment (interpolation or extrapolation) and horizontal interpolation of associated meteorological variables from the gridded ERA5 product were carried out (see Appendix C).

The ZHD used in the enGPS IWV was calculated as follows (Saastamoinen, 1972; Davis et al., 1985):

$$
\mathrm {Z H D} = 2. 2 7 6 8 \frac {P _ {\mathrm {s}}}{1 - 2 . 6 6 \times 1 0 ^ {- 3} \cdot \cos (2 \varphi_ {\mathrm {s}}) - 2 . 8 \times 1 0 ^ {- 7} H _ {\mathrm {s}}}, \tag {5}
$$

where $P _ { \mathrm { { s } } }$ is GPS station pressure (in hPa) which is also estimated by vertical adjustment and horizontal interpolation of the ERA5 pressure level product (see Appendix C). $\varphi _ { \mathrm { s } }$ and $H _ { \mathrm { s } }$ are latitude (in rad) and orthometric height (in m) of the GPS station. The ERA5-derived 1-hourly ZHD and $T _ { \mathrm { m } }$ were then linearly interpolated into 5 min time series and used for the retrieval of the enGPS IWV product together with NGL’s ZTD.

Equations (1)–(4) indicate that $T _ { \mathrm { m } }$ and the ZHD (or $P _ { \mathrm { { s } } }$ ) are essential for the calculation of GPS IWV. The relative error of IWV due to an error of $\Delta T _ { \mathrm { m } }$ in $T _ { \mathrm { m } }$ can be estimated as follows:

$$
\frac {\Delta \mathrm {I W V}}{\mathrm {I W V}} = \frac {\Delta \Pi}{\Pi} = \frac {\left(T _ {\mathrm {m}} + \Delta T _ {\mathrm {m}}\right)}{1 + r \left(T _ {\mathrm {m}} + \Delta T _ {\mathrm {m}}\right)} \cdot \frac {1 + r T _ {\mathrm {m}}}{T _ {\mathrm {m}}} - 1 \approx \frac {\Delta T _ {\mathrm {m}}}{T _ {\mathrm {m}}}, (6)
$$

where $r = k _ { 2 } ^ { \prime } / k _ { 3 } = 5 . 9 \times 1 0 ^ { - 5 } \mathrm { K } ^ { - 1 }$ is close to zero, and hence the relative error of IWV and $T _ { \mathrm { m } }$ are approximately identical (Wang et al., 2005). Accordingly, 1 K of $T _ { \mathrm { m } }$ error can result in a relative error of $0 . 3 3 \% { - 0 . 4 8 \% }$ in IWV, given that the ERA5-derived global surface $T _ { \mathrm { m } }$ ranges between 208.9 and $3 0 4 . 9 \mathrm { K }$ in 2020 (see Appendix A). The ZHD error is proportional to the associated IWV error with the factor of $- \Pi$ , which can be calculated from $T _ { \mathrm { m } }$ . For the range of global $T _ { \mathrm { m } }$ in 2020, the value of 5 ranges between 0.12 and $0 . 1 7 \mathrm { k g } \mathrm { m } ^ { - 2 } \mathrm { m } \mathrm { m } ^ { - 1 }$ .

# 2.4 Screening of IWV

The 5 min enGPS IWV data were screened with a range check and a moving window outlier check. We first determined the IWV range by inspecting global IWV at the Earth’s surface derived by ERA5 (see Appendix A). Results showed that the global IWV in 2020 ranges from 0.0 to $9 4 . 9 \mathrm { k g } \mathrm { m } ^ { - 2 }$ (Fig. A1a and b). We therefore set the range of the check as $0 { - } 1 0 0 \mathrm { k g } \mathrm { m } ^ { - 2 }$ . The range check showed that no data point in the enGPS IWV product has a value larger than $1 0 0 \mathrm { k g } \mathrm { m } ^ { - 2 }$ . However, $0 . 0 3 \%$ (292 143) data points showed values less than zero, which could be due to inaccurate ZTD or ZHD estimates. The physically unrealistic estimates were mostly found at high-latitude stations with complex terrains, such as Antarctica and Greenland. These sites have low humidities and might have large spatial interpolation errors in the ZHD. Moreover, the moving window outlier check rejected $0 . 1 6 \%$ of the IWV data points.

Figure 4. Comparison of NGL’s operational GPS (opGPS) IWV product and the enhanced GPS (enGPS) IWV product developed in this work.

In the end, we obtained 1 093 591 492 5 min enGPS IWV estimates at 12 552 stations in 2020, which is equal to 87 125 data points per station and 10 375 data points every 5 min. The average completeness rate was $8 2 . 7 \%$ , and the rates were higher than $9 5 \%$ at 7253 stations.

# 2.5 Enhancements compared to NGL’s operational IWV product

Figure 4 compares the development processes of NGL’s operational GPS (opGPS) IWV product and the enhanced GPS (enGPS) IWV product developed in this work. The enhancements are mainly in the auxiliary meteorological data for GPS IWV retrieval and the data screening.

The ZHD and $T _ { \mathrm { m } }$ used in NGL’s operational IWV product were obtained from the Vienna University of Technology (TUW, https://vmf.geo.tuwien.ac.at/, last access: 27 January 2023) during the GPS data processing. TUW calculates the ZHD and $T _ { \mathrm { m } }$ every $6 \mathrm { h }$ at the Earth’s surface with a $2 ^ { \circ } \times 2 . 5 ^ { \circ }$ grid based on an operational ECMWF product (Boehm et al., 2006). Although vertical adjustments of both ZHD and $T _ { \mathrm { m } }$ from the ECMWF surface level to the altitude of the GPS station are essential for the accurate calculation of GPS IWV, only the ZHD was vertically adjusted in NGL’s opGPS IWV product with an empirical formular as described in Appendix D. The vertical change of $T _ { \mathrm { m } }$ has not been considered in the opGPS IWV product, because an accurate lapse rate of $T _ { \mathrm { m } }$ is hard to obtain from the surface level product. In comparison, the enGPS IWV product was developed by using the meteorological data from the state-of-the-art ERA5 reanalysis with 1-hourly estimates at $0 . 2 5 ^ { \circ } \times 0 . 2 5 ^ { \circ }$ horizontal grids and 37 vertical pressure levels, with more advanced vertical adjustment correction algorithms as described in Sect. 2.3 and Appendix C. Moreover, despite non-real time, the atmospheric reanalysis products are generally considered to be superior to the operational analysis products due to improvements in input data and assimilation algorithms (Dee, 2009). Therefore, the meteorological data obtained from ERA5 are expected to be more accurate than those from TUW.

As for the quality control of the product, we carried out dedicated data screening (range check and outlier check) on the GPS ZTD and enGPS IWV time series as described in Sect. 2.2 and 2.4, respectively. However, these data screening steps were not included in the opGPS IWV product provided by NGL.

For a fair comparison to the enGPS IWV product in this work, we also screened the opGPS IWV product with the same algorithm in Sect. 2.4. The range check excludes $0 . 3 5 \%$ (3 849 630) of the data points with unrealistic negative IWV estimates, which is 13 times larger than that of enGPS. In particular, the IWV at four stations (CON2, MCG2, NAU2, and PHIG) on the high mountains $( > 3 0 0 0 { \mathrm { g p m } } )$ of Ross Island, Antarctica, were entirely smaller than zero in opGPS but rarely negative in enGPS. As an example, Fig. 5 compares their IWV estimates at station PHIG $( 7 7 . 5 3 ^ { \circ } \mathrm { S }$ , $1 6 7 . 0 5 ^ { \circ } \mathrm { E }$ ; $3 1 8 5 . 9 \mathrm { g p m }$ ). All the opGPS IWV estimates are unrealistically below zero, with values ranging from $- 1 3 . 0$ to $- 1 . 7 \mathrm { k g } \mathrm { m } ^ { - 2 }$ . In contrast, the enGPS IWV estimates are between $- 0 . 3$ and $2 . 5 \mathrm { k g } \mathrm { m } ^ { - 2 }$ with negative values at only $0 . 3 2 \%$ (335 out of 105 389) of the data points. The negative opGPS IWV estimates at station PHIG are likely caused by the inaccurate ZHD provided by TUW with low spatial resolution and an unrealistic approximation of the barometric formula (Eq. D1) used to adjust pressure from the TUW model surface to an extremely high altitude. The results indicate that the enGPS IWV product is much superior to the opGPS IWV product in avoiding unrealistic negative IWV estimates, especially at the stations with high altitudes. Therefore, the enGPS IWV product is recommended for those regions.

Figure 5. Comparison of the unscreened enGPS (blue) and opGPS (red) IWV at station PHIG $( 7 7 . 5 3 ^ { \circ } \ : \mathrm { S }$ , $1 6 7 . 0 5 ^ { \circ } \mathrm { E }$ ; $3 1 8 5 . 9 \mathrm { g p m } )$ . $H _ { \mathrm { { g p } } }$ is geopotential altitude in geopotential metre (gpm; see Appendix B).

# 2.6 In situ meteorological observations

Intercomparison of IWV products derived by different techniques is crucial for the evaluations of their consistency and quality. In this work, we aggregated the 5 min GPS IWV and associated $T _ { \mathrm { m } }$ and ZHD data into 1-hourly time series with a threshold of at least four 5 min data points in each moving 1 h time window centred at a full hour. We then compared the 1-hourly enGPS and opGPS IWV products and their $T _ { \mathrm { m } }$ values with those of in situ radiosonde (RS) observations collected by the Integrated Global Radiosonde Archive (IGRA) version 2 (Durre et al., 2018). RS measurements have traditionally been used as validation sources for other humidity measurements (e.g. Lindstrot et al., 2014). IGRA is one of the most comprehensive RS datasets consisting of over 2800 stations worldwide, of which 770 were operational with regular daily observations at 00:00 and 12:00 UTC in the year of 2020. We used temperature and relative humidity profiles from the IGRA dataset and carried out quality control with the following criteria: (1) the profiles reach the surface and a pressure level of at least $3 0 0 \mathrm { h P a }$ on top (Wang and Zhang, 2008), (2) data are available at no less than five (four) standard pressure levels for stations below (above) the $1 0 0 0 \mathrm { { h P a } }$ pressure level (Wang et al., 2005), and (3) pressure gaps should be less than $2 0 0 \mathrm { h P a }$ .

In addition to $T _ { \mathrm { m } }$ , the quality of the ZHD also has an influence on GPS IWV retrievals. We employed the ZHD calculated by using synoptic (SYN) observations from the Integrated Surface Database (ISD; Smith et al., 2011) as references to evaluate the ZHD values estimated from ERA5 and TUW. ISD has more than 20 000 SYN stations worldwide and provides high-quality observations (e.g. pressure) with internal quality control procedures. In the year of 2020, the pressure observations were available at 11 637 ISD stations worldwide.

# 3 Characterisations of the GPS IWV product

We analysed the statistical characteristics of each 5 min enGPS IWV time series by calculating the minimum, maximum, and mean value, as well as the coefficient of variation (CV), which is the ratio of the SD to the mean. To avoid impacts of missing data on the estimates, we selected 9418 out of the 12 552 stations with a criterion that their completeness rates were higher than $50 \%$ , and their data gaps were shorter than 30 d. The IWV time series of the selected stations range from 0 to $8 2 . 7 \mathrm { k g } \mathrm { m } ^ { - 2 }$ (Fig. 6a and b). The geographical patterns of the minima and maxima of the GPS IWV are consistent with those from ERA5 (Fig. A1a and b). The minima of the GPS IWV generally increase towards the Equator with values close to zero at the poles $( 6 6 . 5 \mathrm { - } 9 0 ^ { \circ } \mathrm { N }$ or $6 6 . 5 \mathrm { - } 9 0 ^ { \circ } \mathrm { S }$ ) and median values of 1.5 and $9 . 1 \mathrm { k g } \mathrm { m } ^ { - 2 }$ in mid-latitude ( $2 3 . 5 { - } 6 6 . 5 ^ { \circ } \mathrm { N }$ or $2 3 . 5 { - } 6 6 . 5 ^ { \circ } \mathrm { S } )$ and tropical $( 2 3 . 5 ^ { \circ } \mathrm { N } { - 2 3 . 5 ^ { \circ } \mathrm { S } } )$ zones, respectively. However, the geographical characteristics of the maxima IWV are more complicated, as they depend on climate type and altitude in addition to latitude. The lower maxima were observed at the polar climate zones or high-altitude regions with the lowest value of $2 . 2 \mathrm { k g } \mathrm { m } ^ { - 2 }$ at station NAU2 $( 7 7 . 5 2 ^ { \circ } \mathrm { S }$ , $1 6 7 . 1 5 ^ { \circ } \mathrm { E }$ ; $3 6 3 2 \mathrm { g p m } )$ on Ross Island, Antarctica (Fig. 6e). Moreover, the maxima of most of the stations in Antarctica are generally lower than $1 0 \mathrm { k g } \mathrm { m } ^ { - 2 }$ except for the Antarctic Peninsula. This is not surprising, because Antarctica is known as the coldest, driest, and highest continent on Earth. In contrast, the monsoon zones or low-altitude regions are characterised with larger maxima by the largest value of $8 2 . 7 \mathrm { k g } \mathrm { m } ^ { - 2 }$ at station J731 $( 2 8 . 3 7 ^ { \circ } \mathrm { N }$ , $1 3 0 . 0 3 ^ { \circ } \mathrm { E }$ ; 11 gpm) on the Ryukyu Islands, Japan, during Typhoon Haishen on 6 September 2020.

The mean values of the stations’ IWV estimates generally increase towards the Equator, with the lowest and highest values of 0.6 and $5 5 . 5 \mathrm { k g } \mathrm { m } ^ { - 2 }$ found at station NAU2 in Antarctica and ANMG $( 2 . 8 ^ { \circ } \mathrm { N }$ , $1 0 1 . 5 1 ^ { \circ } \mathrm { E }$ ; 18 gpm) in Malaysia, respectively. As can be seen in Fig. 6e, the variation of IWV at station ANMG is rather small compared to its mean value, and hence, it has one of the lowest CVs with a value of $9 . 1 \%$ (Fig. 6d). In contrast, the largest CV with a value of $100 \%$ is observed at station REPL $( 6 6 . 5 2 ^ { \circ } \mathrm { N }$ , 86.23◦ W; 21 gpm) at Repulse Bay, Canada, where both the mean and SD of IWV are equal to $6 . 9 \mathrm { k g } \mathrm { m } ^ { - 2 }$ (Fig. 6e).

# 4 Evaluation with in situ observations

As described in Sect. 2.6, there were 770 RS and 11 637 ISD stations available in 2020. In order to evaluate the opGPS and enGPS IWV products, we carried out a spatial and temporal matching of the GPS, RS, and ISD stations with the following criteria: (1) the distances of the RS and SYN stations with respect to their paired GPS stations are within $5 0 \mathrm { k m }$ in horizontal and $1 0 0 \mathrm { m }$ in vertical (Wang and Zhang, 2008), and (2) the time-matched GPS, RS, and SYN observations are available at more than $50 \%$ of the 00:00 and 12:00 UTC epochs in 2020, and all the gaps in time are shorter than $3 0 \mathrm { d }$ . The second criterion on data availability is necessary, because the IWV differences from opGPS or enGPS with respect to RS can be seasonal dependent as discussed later in Sect. 5 (Fig. 13). The seasonal patterns can also be seen in the differences in $T _ { \mathrm { m } }$ and ZHD. Therefore, the second criterion was applied to avoid incorrect explanations. It is noteworthy that 328 out of the 770 radiosonde stations had been discarded before the matching, because their observations are only available at less than $50 \%$ of the 00:00 and 12:00 UTC epochs in 2020, or their gaps in time are longer than $3 0 \mathrm { d }$ . With those criteria, we obtained 182 GPS–RS–SYN station clusters worldwide. The locations of the station clusters are listed in Table S1 in the Supplement.

Figure 6. Minima (a), maxima (b), mean values (c), and coefficients of variations (d) of the 5 min enhanced GPS IWV time series in 2020 at 9418 stations. (e) IWV time series of four exemplary stations.

We conducted vertical adjustments of humidity, temperature, and pressure observed at the RS to the altitude of their paired GPS station and then calculated the associated IWV and $T _ { \mathrm { m } }$ . We also adjusted the SYN pressure measurements vertically to the altitude of their paired GPS station for the calculation of referenced ZHD. Details of the vertical adjustments of RS and SYN observations are provided in Appendix C. After that, we screened the IWV differences by employing a 3-fold IQR rule with a 90 d moving window. Similarly, the $T _ { \mathrm { m } }$ differences and ZHD differences were also screened.

Figure 7a shows the mean RS–enGPS IWV differences at the 182 station clusters. The values are within $\pm 3 \mathrm { k g } \mathrm { m } ^ { - 2 }$ . North America is characterised by a general negative mean IWV difference, indicating a dry bias of RS with respect to enGPS or a wet bias of enGPS with respect to RS. In contrast, the differences are positive at a part of European stations, indicating a wet bias of RS or a dry bias of enGPS. The IWV biases could be due to systematic errors and technique-related differences in RS and GPS, as well as inaccurate meteorological information. We expand a little further on this.

As humidity biases in specific RS types are well known (e.g. Wang and Zhang, 2008), they are investigated first. We classified the RS stations into seven subsets (namely Graw, LMS6, M10, Meisei, RS41, RS92, and “others”) according to their manufacturers and sensor types in 2020 (Fig. 1). The subset of others includes stations with unknown types or type changes. Figure 8 shows the IWV difference between RS and enGPS for each subset. Good agreements are observed in the subsets of Meisei, RS41, and RS92 with mean IWV differences of $- 0 . 4 , 0 . 3$ , and $0 . 5 \mathrm { k g } \mathrm { m } ^ { - 2 }$ , respectively. However, the Graw and LMS6 stations, mostly located in North America and the Pacific, are generally characterised by noticeable negative mean RS–enGPS IWV differences down to $- 3 . 0$ with averages of $- 0 . 9$ and $- 1 . 1 \mathrm { k g } \mathrm { m } ^ { - 2 }$ , respectively. In contrast, the M10 stations, all located in Europe, obtain positive mean RS–enGPS IWV differences ranging from 0.5 to 1.3 with an average of $1 . 0 \mathrm { k g } \mathrm { m } ^ { - 2 }$ .

Figure 7. Comparisons of IWV from radiosonde observations and those from enGPS (a, c, e) or opGPS (b, d, f) IWV retrievals at 182 station clusters in mean value (a, b) and standard deviation $( \mathbf { c } , \mathbf { d } )$ of their differences (radiosonde minus GPS) and Pearson correlation coefficient (e, f). The enGPS and opGPS indicate the enhanced GPS IWV product developed in this work and the operational GPS IWV product provided by NGL, respectively. The significant (squares) and insignificant (circles) mean values and correlation coefficients are derived from tests at $9 5 \%$ confidence level.

As the RS humidity measurements could be impacted by solar radiation bias, we further evaluated and compared the IWV biases of RS with respect to GPS at daytime and nighttime. The daytime and nighttime of a RS station were determined as its time of 08:00–18:00 and 20:00–06:00 LT (local time), respectively. Stations with their observations available at the time of 06:00–08:00 LT (dawn) or 18:00–20:00 LT (twilight) were excluded. Stations in polar regions $( 6 6 . 5 \mathrm { - } 9 0 ^ { \circ } \mathrm { ~ S ~ }$ or $6 6 . 5 { - } 9 0 ^ { \circ } \mathrm { N } )$ were also removed. In the end, there are 131 out of the 182 RS–enGPS station clusters selected for the daytime and nighttime comparison. Table 1 lists the mean RS–enGPS IWV difference at daytime, nighttime, and in the whole day for each RS type. Both mean RS41–enGPS IWV differences at daytime and nighttime are identical to a small value of $0 . 3 \mathrm { k g } \mathrm { m } ^ { - 2 }$ , indicating a good agreement between RS41 and GPS in both scenarios. However, although the mean Meisei–enGPS IWV difference is small in the whole day $( - 0 . 4 \mathrm { k g } \mathrm { m } ^ { - 2 } )$ , it is an average of the significant negative value at daytime $( - 1 . 4 \mathrm { k g } \mathrm { m } ^ { - 2 } )$ and the moderate positive value at nighttime $( 0 . 5 \mathrm { k g } \mathrm { m } ^ { - 2 } )$ , respectively. Likewise, the mean RS92–enGPS IWV differences are −0.1, 0.7, and $0 . 3 \mathrm { k g } \mathrm { m } ^ { - 2 }$ at daytime, at nighttime, and in the whole day, respectively. The results suggest that it is important to evaluate the mean RS–enGPS IWV difference at daytime and nighttime separately, even though the mean difference in the whole day is small. Moreover, both the mean LMS6–enGPS IWV differences at daytime and nighttime are negative with values of $- 1 . 5$ and $- 0 . 7 \mathrm { k g } \mathrm { m } ^ { - 2 }$ , respectively. The results indicate a stronger dry bias of LMS6 with respect to enGPS at daytime than nighttime. Similar results are seen in Graw. The mean Graw–enGPS IWV differences are $- 1 . 1$ and $- 0 . 9 \mathrm { k g } \mathrm { m } ^ { - 2 }$ at daytime and nighttime, respectively. By contrast, the mean M10–enGPS IWV differences are positive at daytime and nighttime with values of 0.8 and $1 . 1 \mathrm { k g } \mathrm { m } ^ { - 2 }$ , respectively. In addition, we also investigated the GPS receiver and antenna types of these station clusters, but we did not find obvious relationships with the IWV differences. The results suggest that the mean RS–enGPS IWV differences might be more related to the RS types rather than the GPS types, but other factors like inaccurate meteorological information cannot be excluded.

Figure 8. Mean values and standard deviations of the IWV differences (radiosonde minus enGPS) at the 182 station clusters. The colours of the bars indicate different radiosonde types.

Inaccurate meteorological information could deteriorate GPS IWV retrievals. Section 2.3 has indicated that the relative error of $T _ { \mathrm { m } }$ and the associated relative error of IWV are approximately equal, while 1 mm ZHD bias can result in an IWV bias ranging from 0.12 to $0 . 1 7 \mathrm { k g } \mathrm { m } ^ { - 2 }$ . In order to find out why the mean RS–enGPS IWV difference for the Graw, LMS6, and M10 is more significant than the other types, we compared the ERA5-derived $T _ { \mathrm { m } }$ and ZHD with reference values from the in situ RS and SYN observations, respectively. The mean RS–ERA5 $T _ { \mathrm { m } }$ differences are $0 . 2 { - } 2 . 3 \mathrm { K }$ for the 55 Graw and LMS6 station clusters (Fig. 9a), equivalent to relative $T _ { \mathrm { m } }$ differences of $0 . 1 \% { - } 0 . 8 \%$ , whereas the associated relative RS–enGPS IWV differences are $- 1 7 . 2 \%$ to $0 . 3 \%$ with an average of $- 6 . 5 \%$ . Likewise, the relative RS–ERA5 $T _ { \mathrm { m } }$ differences for the five M10 station clusters are $0 \% { - } 0 . 2 \%$ , whereas the associated relative RS–enGPS IWV differences are $2 . 6 \% - 6 . 3 \%$ with an average of $4 . 7 \%$ . Regarding the ZHD, the mean SYN–ERA5 difference is $- 0 . 7 \mathrm { m m }$ for the Graw and LMS6 station clusters (Fig. 10a), which would only result in an average IWV bias of $0 . 1 \mathrm { k g } \mathrm { m } ^ { - 2 }$ , but the actual value is $- 1 . 0 \mathrm { k g } \mathrm { m } ^ { - 2 }$ . As for the M10 station clusters, their mean SYN–ERA5 ZHD difference is $- 0 . 6 \mathrm { m m }$ , suggesting a mean RS–enGPS IWV difference inferior to $0 . 1 \mathrm { k g } \mathrm { m } ^ { - 2 }$ , which is an order of magnitude lower than the actual value of $1 . 0 \mathrm { k g } \mathrm { m } ^ { - 2 }$ . The results indicate that the errors of the ERA5-derived $T _ { \mathrm { m } }$ and ZHD are very unlikely to be the primary reason for the significant RS–enGPS IWV for these three RS types. Although it seems that the systematic differences in RS–enGPS IWV are related to the specific RS types, we cannot exclude other factors, such as GPS data processing models and strategies. Intercomparisons with other water vapour retrieval techniques will contribute to a more comprehensive understanding of the disagreements, but it is beyond the scope of this work and will be addressed in the future.

Table 1. Mean IWV differences between RS and enGPS at daytime, nighttime, and in the whole day. The daytime and nighttime were determined as observations of stations within $6 6 . 5 ^ { \circ } \mathrm { S } \mathrm { - } 6 6 . 5 ^ { \circ } \mathrm { N }$ at 08:00–18:00 and 20:00–06:00 LT, respectively. Accordingly, stations at $9 0 { - } 1 2 0 ^ { \circ } \mathrm { E }$ and $6 0 { - } 9 0 ^ { \circ } \mathrm { W }$ were excluded, because their time is 06:00–08:00 LT (dawn) or 18:00–20:00 LT (twilight) at 00:00 and 12:00 UTC, at which the RS observations are available. In the end, 131 out of the 182 RS–enGPS station clusters were selected for the daytime and nighttime comparison.

| RS type | Number of station clusters | Mean RS-enGPS IWV difference (kg m-2) Daytime | Mean RS-enGPS IWV difference (kg m-2) Nighttime | Mean RS-enGPS IWV difference (kg m-2) Whole day |
|---|---|---|---|---|
| Graw | 5 | -1.1 | -0.9 | -1.0 |
| LMS6 | 26 | -1.5 | -0.7 | -1.1 |
| M10 | 5 | 0.8 | 1.1 | 1.0 |
| Meisei | 5 | -1.4 | 0.5 | -0.4 |
| RS41 | 42 | 0.3 | 0.3 | 0.3 |
| RS92 | 9 | -0.1 | 0.7 | 0.3 |
| Others | 39 | -0.2 | 0.1 | 0.0 |

# 5 Evaluation of enGPS versus opGPS

The enGPS IWV product is different from opGPS in the fact that the conversion of IWV from the ZTD was carried out by using the high spatiotemporal resolution reanalysis ERA5 instead of TUW, and thus a quality improvement is expected. We assess the quality of both GPS IWV datasets by taking the IWV from RS as reference. We are aware that the IWV measured by specific RS types could be biased, and thus we will interpret the results with caution by considering differences in the meteorological data for GPS IWV retrieval and the topographical complexity of terrains around the stations.

Figure 11 compares the IWV consistency in mean value and SD of RS–GPS differences, as well as linear Pearson correlation coefficient, at each station cluster. The majority of the mean RS–GPS IWV differences are within $\pm 3 \mathrm { k g } \mathrm { m } ^ { - 2 }$ for both enGPS and opGPS (Fig. 11a). However, the mean absolute bias (MAB) decreases from 0.86 to $0 . 6 9 \mathrm { k g } \mathrm { m } ^ { - 2 }$ by the development of enGPS, equal to a reduction of $1 9 . 5 \%$ In particular, the mean IWV differences in RS–opGPS turn out to be negligible in RS–enGPS at several stations, e.g. stations NAVI, PAVI, and J500 with values from 8.0, 2.5, and $- 2 . 8$ to 0.3, 0.3, and $0 . 2 \mathrm { k g } \mathrm { m } ^ { - 2 }$ , respectively. Their improvements will be carefully analysed in the latter part of this section. In addition, enGPS IWV has a better agreement with RS in variability. Compared to opGPS, the average SD of IWV differences decreases from 1.58 to $1 . 4 8 \mathrm { k g } \mathrm { m } ^ { - 2 }$ , indicating a reduction of $6 . 2 \%$ (Fig. 11b). The most significant SD reduction can be found at station PAVI, with its SD decreasing from 2.5 to $1 . 4 \mathrm { k g } \mathrm { m } ^ { - 2 }$ . Also, enGPS IWV achieves a slightly stronger correlation with respect to RS than that between opGPS and RS, with average correlation coefficients of 0.986 and 0.983, respectively. The correlation improvement is more significant at specific stations (Fig. 11c). For example, the correlation coefficient is increased from 0.89 to 0.94 at station NAVI. Inspecting the maps of IWV comparisons shown in Fig. 7, we find that the improvements in the IWV agreements are most significant in regions with a considerable topographical complexity of terrains, such as the Alps, Rocky Mountains, Andes, and Antarctic coast. The results indicate that enGPS IWV is superior to opGPS.

To explain the improvements in IWV agreements, we evaluated the meteorological information from ERA5 and TUW by taking the RS-derived $T _ { \mathrm { m } }$ and SYN-derived ZHD as references, respectively. Figures 9 and 10 show that the ERA5-derived $T _ { \mathrm { m } }$ and ZHD outperform those from TUW with the most striking improvements also in regions with complex topographical terrains. The results indicate that the enhancements of ERA5 in spatial resolution $( 0 . 2 5 ^ { \circ } \times 0 . 2 5 ^ { \circ }$ , 37 levels) might enable us to resolve local variations of the meteorological variables in the complex topographical areas. To evaluate the impacts of complex terrains on the performance of the TUW product, we calculated the mean absolute altitude difference $( { \overline { { \Delta H } } } )$ for each GPS station:

$$
\overline {{\Delta H}} = \operatorname {m e a n} \left(\left| H _ {i} - H _ {\mathrm {s}} \right|\right), \tag {7}
$$

where $H _ { \mathrm { s } }$ and $H _ { i }$ $( i = 1 , 2 , 3 , 4 )$ are the altitudes of the GPS station and its four adjacent TUW grid nodes, respectively. The $\overline { { \Delta H } }$ is considered a topographical complexity index as displayed in Fig. 12a. When the $\overline { { \Delta H } }$ is larger, the spatial representativeness differences between the in situ meteorological observations and the gridded TUW products tend to be more significant. It is seen from Fig. 12a that the $\overline { { \Delta H } }$ values are larger in the Alps and Rocky Mountains. In addition, extreme values of $\overline { { \Delta H } }$ can also be observed at the Andes and Antarctic coast, despite the fact that there are only a few stations there. Figure 12b illustrates the altitudes of nine stations whose $\overline { { \Delta H } }$ are larger than $1 0 0 0 { \mathrm { g p m } }$ . The largest value of $\overline { { \Delta H } }$ is found at station NAVI with a value of $2 1 6 0 \mathrm { g p m }$ .

Station NAVI $( 3 4 . 0 ^ { \circ } \mathrm { S }$ , $7 1 . 8 ^ { \circ } \mathrm { W }$ ; $1 2 4 . 4 \mathrm { g p m }$ ) is located at a coastal area of Chile between the Pacific and the rugged Andes. Two of its four adjacent grid nodes are close to mean sea level, while the other two are higher than $4 2 0 0 \mathrm { g p m }$ . We analysed the impacts of spatial representativeness difference due to the strong variations of topographical relief on the estimates of its IWV, as well as associated $T _ { \mathrm { m } }$ and ZHD (Fig. 13a–c). The mean IWV difference reaches $8 . 0 \mathrm { k g } \mathrm { m } ^ { - 2 }$ at NAVI for RS–opGPS but reduced to $0 . 3 \mathrm { k g } \mathrm { m } ^ { - 2 }$ for RS–enGPS. The results indicate relative mean IWV differences of $58 \%$ and $2 \%$ , respectively, by referring to its RS-derived IWV with a mean value of $1 3 . 8 \mathrm { k g } \mathrm { m } ^ { - 2 }$ . As for the associated $T _ { \mathrm { m } }$ , the mean differences in RS–ERA5 and RS–TUW are 0.6 and $6 . 5 \mathrm { K }$ (i.e. $0 . 2 \%$ and $2 . 3 \%$ ), respectively. Moreover, the mean ZHD differences in SYN–ERA5 and SYN–TUW are 1.3 and $- 4 6 . 4 \mathrm { m m }$ , respectively. As we know that the relative bias of $T _ { \mathrm { m } }$ results in nearly the same amount of relative bias of IWV, the IWV biases due to $T _ { \mathrm { m } }$ should be only 0.0 and $0 . 3 \mathrm { k g } \mathrm { m } ^ { - 2 }$ for RS–enGPS and RS–opGPS, respectively. In contrast, the IWV biases due to the ZHD are $- 0 . 2$ and $7 . 4 \mathrm { k g } \mathrm { m } ^ { - 2 }$ in RS–enGPS and RS–opGPS, respectively, by assuming $\Pi = 0 . 1 7$ in Eq. (1). Therefore, the considerable mean SYN–TUW ZHD difference at station NAVI is likely to be the primary reason for its large mean RS–opGPS IWV difference. Similar results are also observed at many other stations situated in regions with complex topography, such as the Alps, Rocky Mountains, and Antarctic coast (see e.g. Figs. 7–9). The results indicate that the improvement of ERA5 in spatial representativeness with respect to TUW enables a significant mitigation of mean IWV difference in RS–enGPS with respect to RS–opGPS.

The RS–opGPS IWV difference can also be dependent on season. For example, it can be as large as $1 0 . 5 \mathrm { k g } \mathrm { m } ^ { - 2 }$ in summer whereas mostly within $\pm 2 \mathrm { k g } \mathrm { m } ^ { - 2 }$ in winter at station PAVI $( 4 5 . 2 ^ { \circ } \mathrm { N }$ , $9 . 1 ^ { \circ } \mathrm { E }$ ; $1 0 2 . 1 \mathrm { g p m }$ ; Fig. 13d), which is in northern Italy at the foothills of the Alps. Similarly, its SYN–TUW ZHD difference time series is also characterised with a strong seasonal pattern with a SD of $9 . 4 \mathrm { m m }$ (Fig. 13f). As the $\overline { { \Delta H } }$ of station PAVI is quite large $( 1 4 1 8 \mathrm { g p m } )$ , its seasonal-dependent RS–opGPS IWV difference can be attributed to the strong spatial representativeness difference of the gridded TUW-derived ZHD with respect to that from the in situ SYN. By contrast, the seasonal variation of the SYN–ERA5 ZHD difference is quite weak, with an SD of only $0 . 8 \mathrm { m m }$ . As a result, the SD of the IWV difference is reduced from 2.5 in RS–TUW to $1 . 4 \mathrm { k g } \mathrm { m } ^ { - 2 }$ in RS–ERA5 for this station. The results indicate that ERA5 has a better spatial representativeness of seasonal variations of ZHD than TUW at station PAVI and thus contributes to more accurate GPS IWV retrievals over time.

Figure 9. Comparisons of $T _ { \mathrm { m } }$ from radiosonde observations and those from ERA5 (a, c, e) or TUW at 182 station clusters in mean value $( \mathbf { a } , \mathbf { b } )$ and standard deviation $( \mathbf { c } , \mathbf { d } )$ of their differences (radiosonde minus ERA5 or TUW) and Pearson correlation coefficient (e, f). The $T _ { \mathrm { m } }$ obtained from ERA5 and TUW were used in the retrievals of enGPS and opGPS IWV products, respectively.

In addition, the benefit of the enhanced spatial representativeness of ERA5 with respect to TUW is also significant for stations on islands and in coastal regions. For instance, the mean ZHD difference is reduced from $2 1 . 4 \mathrm { m m }$ in SYN–TUW to $3 . 3 \mathrm { m m }$ in SYN–ERA5 at station J500 $( 2 4 . 4 ^ { \circ } \mathrm { N }$ , $1 2 3 . 8 ^ { \circ } \mathrm { E }$ ; $1 5 . 4 \mathrm { g p m }$ ) on an island of Okinawa, Japan (Fig. 13i). Consequently, the mean IWV difference has been substantially reduced from $- 2 . 8 \mathrm { k g } \mathrm { m } ^ { - 2 }$ in RS–opGPS to $0 . 2 \mathrm { k g } \mathrm { m } ^ { - 2 }$ in RS–enGPS (Fig. 13g). The more significant mean IWV difference in RS–opGPS could be due to the noticeable SYN–TUW ZHD differences with an average of $2 1 . 4 \mathrm { m m }$ (Fig. 13i), which could result in an IWV bias in the range from $- 3 . 6$ to $- 2 . 6 \mathrm { k g } \mathrm { m } ^ { - 2 }$ .

There are also stations at which the IWV differences cannot be properly explained by the spatial representativeness differences of $T _ { \mathrm { m } }$ and ZHD. For example, at station ASPA $( 2 4 . 4 ^ { \circ } \mathrm { S }$ , $1 2 3 . 8 ^ { \circ } \mathrm { W }$ ; $1 5 . 4 \mathrm { g p m }$ ) on an island of Samoa, the mean IWV differences in RS–enGPS and RS–opGPS reach $- 3 . 0$ and $- 3 . 4 \mathrm { k g } \mathrm { m } ^ { - 2 }$ , respectively. Since the average IWV from RS is $4 7 . 9 \mathrm { k g } \mathrm { m } ^ { - 2 }$ at this station, the mean $T _ { \mathrm { m } }$ differences in RS–ERA5 and RS–TUW, with values of 0.7 and $0 . 4 \mathrm { K }$ (i.e. $0 . 2 \%$ and $0 . 1 \%$ ), would only lead to mean IWV differences inferior to $0 . 1 \mathrm { k g } \mathrm { m } ^ { - 2 }$ in both RS–enGPS and RS–opGPS. As for the mean ZHD differences in SYN–ERA5 and SYN–TUW with values of $- 1 . 0$ and $0 . 9 \mathrm { m m }$ , the corresponding absolute mean IWV differences in RS–enGPS and RS–opGPS should be less than $0 . 2 \mathrm { k g } \mathrm { m } ^ { - 2 }$ . Hence, the spatial representativeness differences in $T _ { \mathrm { m } }$ and ZHD are very unlikely to result in such significant IWV differences. Moreover, the distance between the station cluster of 91765-ASPA is only $1 . 1 \mathrm { k m }$ in horizontal and $1 7 \mathrm { g p m }$ in vertical, indicating a weak representativeness difference between the GPS- and RS-derived IWV. A more likely reason could be the systematic dry bias of the LMS6 sensor as analysed in Sect. 4. Furthermore, the SD values of the RS–enGPS and RS–opGPS IWV differences are identical at station ASPA, with a value of $3 . 4 \mathrm { k g } \mathrm { m } ^ { - 2 }$ (Fig. 13j). This is the maxima SD value over all the 182 station clusters in both enGPS and opGPS IWV datasets (Fig. 11b), indicating that the poor agreement could also be due to station-specific errors in the GPS ZTD and RS IWV measurements. Further comparisons with other GPS ZTD solutions and independent IWV measurements derived by other techniques will be helpful to explain the poor agreement, and it will be addressed in future studies.

Figure 10. Comparisons of the ZHD from synoptic (SYN) pressure observations and those from ERA5 (a, c, e) or TUW at 182 station clusters in mean value (a, b) and standard deviation $( \mathbf { c } , \mathbf { d } )$ of their differences (SYN minus ERA5 or TUW) and Pearson correlation coefficient (e, f). The ZHD obtained from ERA5 and TUW were used in the retrievals of enGPS and opGPS IWV products, respectively.

Figure 11. Comparisons of the mean values (a) and standard deviations (b) of the IWV differences between radiosonde and opGPS or enGPS and correlations (c) between IWV from radiosonde and opGPS or enGPS. The colours of the circles indicate different radiosonde types.

Figure 12. (a) Mean absolute altitude difference $( \overline { { \Delta H } } )$ between the altitudes of each GPS station and its four surrounding TUW grid nodes indicated by the sizes of circles. The colours of the circles indicate the radiosonde types as shown in Fig. 1. The grey-scale grids are the geopotential altitudes of the TUW model surface converted from ellipsoid heights (see Appendix B). (b) Altitudes of the nine GPS stations with their $\overline { { \Delta H } }$ larger than $1 0 0 0 { \mathrm { g p m } }$ . The orange and blue bars indicate the altitudes of GPS stations and their specific four surrounding TUW grid nodes, respectively.

Figure 13. (a) IWV differences between radiosonde (RS) observations and enGPS (green) or opGPS (purple) at station cluster 85586-NAVI. (b) $T _ { \mathrm { m } }$ differences between radiosonde and ERA5 for enGPS (green) or TUW for opGPS (purple). (c) ZHD differences between synoptic (SYN) observations and ERA5 (green) or TUW (purple). Panels (d, g, j), (e, h, k), and (f, i, l) are the same as (a), (b), and (c) but for the other three station clusters, respectively. Note that the ranges of $y$ axes in (k) and (l) are different from the others.

# 6 Data availability

The GPS ZTD data were provided by NGL (http://geodesy.unr.edu; NGL, 2023). The auxiliary meteorological data for the retrieval of enGPS and opGPS IWV were derived by ERA5 from the Climate Data Store (CDS, https://cds.climate.copernicus.eu; ECMWF, 2023) and the GRID map product of Vienna University of Technology (TUW, https://vmf.geo.tuwien.ac.at/; TUW, 2023), respectively. The radiosonde data and synoptic data were provided by the National Centers for Environmental Information (NCEI) in the datasets of IGRA (https://www.ncei.noaa.gov/access/metadata/landing-page/bin/iso?id=gov.noaa.ncdc:C00975; NCEI, 2023a) and ISD (https://www.ncei.noaa.gov/products/land-based-station/integrated-surface-database; NCEI, 2023b), respectively. The enhanced GPS IWV dataset described in this paper is available at https://doi.org/10.5281/zenodo.6973528 (Yuan et al., 2022).

# 7 Summary and outlook

A global dataset of high-quality ground-based GPS integrated water vapour (IWV) has been developed in this work. It consists of 1 093 591 492 IWV estimates at 12 552 GPS stations worldwide in 2020 with a temporal resolution of 5 min, which is equal to 87 125 data points per station or 10 375 data points every 5 min. The dataset is derived by using precise GPS tropospheric zenith total delays (ZTD) provided by the Nevada Geodetic Laboratory (NGL), as well as zenith hydrostatic delays (ZHD) and weighted mean temperatures $( T _ { \mathrm { m } } )$ , obtained from the newly released ERA5 atmospheric reanalysis with a very high spatiotemporal resolution $( 0 . 2 5 ^ { \circ } \times 0 . 2 5 ^ { \circ }$ , 37 vertical levels, 1-hourly). A dedicated robust data screening approach is also implemented in order to avoid the impacts of outliers. The dataset can be considered an enhanced version of NGL’s IWV product compared to its operational version, which is produced routinely by using the meteorological information from TU Wien (TUW) with a much coarser resolution $( 2 ^ { \circ } \times 2 . 5 ^ { \circ }$ , surface level, 6-hourly).

The global GPS IWV values ranged between 0.0 and $8 2 . 7 \mathrm { k g } \mathrm { m } ^ { - 2 }$ in 2020. Its stochastic characteristics can be related to many factors, such as latitude, altitude, topography, and climate type. For instance, the maxima of IWV are mostly lower than $1 0 \mathrm { k g } \mathrm { m } ^ { - 2 }$ in Antarctica with high altitude, as well as cold and dry climate condition. The average IWV of the stations generally increase from the poles towards the Equator with values from 0.6 to $5 5 . 5 \mathrm { k g } \mathrm { m } ^ { - 2 }$ .

The enhanced GPS (enGPS) IWV product has a good agreement with global radiosonde observations. The mean absolute bias (MAB) at 182 collocated station clusters is only $0 . 6 9 \mathrm { k g } \mathrm { m } ^ { - 2 }$ . However, systematic effects related to specific radiosonde types are noticed. Although the mean RS–enGPS IWV differences are within $\pm 0 . 5 \mathrm { k g } \mathrm { m } ^ { - 2 }$ for types of Meisei, RS41, and RS92, they are more significant for Graw, LMS6, and M10, with values of −1.0, −1.1, and $1 . 0 \mathrm { k g } \mathrm { m } ^ { - 2 }$ , respectively. In addition, the mean RS–enGPS differences at daytime and nighttime can be significantly different in specific RS types, although they are identical to $0 . 3 \mathrm { k g } \mathrm { m } ^ { - 2 }$ in RS41–enGPS IWV. For example, the mean Meisei–enGPS IWV difference at daytime and nighttime is −1.4 and $0 . 5 \mathrm { k g } \mathrm { m } ^ { - 2 }$ , respectively. The values for RS92–enGPS IWV difference are $- 0 . 1$ and $0 . 7 \mathrm { k g } \mathrm { m } ^ { - 2 }$ , respectively. Both the mean LMS6–enGPS IWV differences at daytime and nighttime are negative with values of $- 1 . 5$ and $- 0 . 7 \mathrm { k g } \mathrm { m } ^ { - 2 }$ , respectively. Similarly, the values for Graw–enGPS IWV difference are $- 1 . 1$ and $- 0 . 9 \mathrm { k g } \mathrm { m } ^ { - 2 }$ , respectively. By contrast, both the mean M10–enGPS IWV differences at daytime and nighttime are positive with values of 0.8 and $1 . 1 \mathrm { k g } \mathrm { m } ^ { - 2 }$ , respectively. The significant IWV differences in these three radiosonde types are more likely to be related to their own systematic effects (e.g. solar radiation effect) rather than GPS device types or meteorological data, but other factors cannot be excluded.

The enGPS IWV is generally superior to NGL’s operational GPS (opGPS) IWV product. With the development of enGPS IWV, the mean absolute biases and standard deviations of differences with respect to radiosonde-derived IWV are reduced by $1 9 . 5 \%$ and $6 . 2 \%$ on average, respectively. The improvements are more obvious in regions with complex topographical terrains like the Alps, Rocky Mountains, Andes, and Antarctic coast. In addition, the number of unrealistic negative IWV estimates (3 849 630) in NGL’s opGPS product has also been heavily reduced by $9 2 . 4 \%$ . These improvements are achieved because the high-resolution ERA5 can capture small-scale variations of the meteorological variables in the complex topographical areas, which cannot be resolved by the TUW products due to its limited resolution. The results highlight the importance of using the enGPS IWV product instead of opGPS for high-accuracy applications.

The enGPS IWV product has broad potential applications. For instance, it has been employed in this study to evaluate the IWV measurements from specific radiosonde types. It can serve as ground-truth data for the validation of satellite water vapour retrievals. Moreover, the enGPS IWV product can be used for retrospective analysis of extreme weather events, although it is not available in real-time due to the time lags of related high-quality products for GPS data processing and high-resolution ERA5 for the conversion of IWV. Owing to the high temporal resolution, the enGPS IWV can contribute to the characterisation of diurnal variation of IWV and analysis of related hydrometeorological phenomena. With more than one billion high-quality GPS IWV estimates and associated meteorological parameters provided, the dataset is also valuable for the development of related machine learning algorithms, such as predicting IWV in real-time from GPS ZTD.

Although the enhanced GPS IWV product already has more than 10 000 stations, it includes at this stage only the data available for 2020 and has just sparse stations in regions like Africa, China, and India. The reason for the only 1-year time coverage is that the global 1 h ERA5 pressure level product is huge (about $2 \mathrm { T B } \mathrm { y r } ^ { - 1 }$ ) and time-consuming for downloading and processing. The sparse spatial distribution of the GPS stations in specific regions is partly due to limitations in data sharing policies. Nevertheless, we plan to update this dataset regularly and extend it back to 1994. We will also include more GPS stations to achieve a better spatial coverage over the world’s continents.

Finally, it is noted that the implementation of the ERA5 meteorological variables in this work to enhance NGL’s GPS IWV product was carried out after the GPS data processing, and hence it does not affect the operational GPS position product currently provided by NGL. If higher-resolution numerical models, such as ERA5 and the models based on the Weather Research and Forecasting (WRF) model, were implemented at the GPS data processing stage, then that should result in better position estimates together with the simultaneously estimated ZTD. The GPS data processing strategy can also be further improved. For example, station-specific optimal constrains on the tropospheric delays and horizontal gradients can be applied to accommodate various weather conditions in different regions. Hence there will be a second-order enhancement of the IWV product. To do this goes beyond the scope of this work, but we suggest it as a promising extension of our investigation.

# Appendix A: Ranges of meteorological variables in 2020 from ERA5

We determined the thresholds for the range checks of GPS IWV and ZTD by analysing their global variations in 2020 obtained from ERA5 atmospheric reanalysis. To reduce computational workload, here we used ERA5’s surface level product instead of its pressure level product, which was used in the development of the enGPS IWV product. ERA5’s surface level product provides temperature, pressure, IWV, and many other meteorological variables at the Earth’s surface with a very high spatiotemporal resolution $( 0 . 2 5 ^ { \circ } \times 0 . 2 5 ^ { \circ }$ , 1-hourly). For example, Fig. A1a and b show the minima and maxima of the 1-hourly IWV estimates at the ERA5 grids. Results show that the ERA5 IWV ranges from 0 to $9 4 . 9 \mathrm { k g } \mathrm { m } ^ { - 2 }$ . Hence, we set the lower and upper thresholds for the IWV range check as 0 and $1 0 0 \mathrm { k g } \mathrm { m } ^ { - 2 }$ , respectively.

Although the ZTD is not directly provided by ERA5, it can be calculated by using other meteorological variables included in ERA5. As we can know from Eq. (3), the ZTD is comprised of the ZHD and ZWD, and thus the ZTD can be estimated if the two components are known. We calculated the ZHD at the grid nodes by using pressure from ERA5 and Eq. (5). The ZWD can be calculated by converting Eq. (1) to the form as follows:

$$
\mathrm {Z W D} = \mathrm {I W V} \cdot R _ {\mathrm {V}} \cdot \left[ k _ {2} ^ {\prime} + k _ {3} / T _ {\mathrm {m}} \right], \tag {A1}
$$

where the IWV is already available in ERA5, and $T _ { \mathrm { m } }$ can be calculated by using the surface air temperature $( T _ { \mathrm { s } } )$ from ERA5 and the following equation (Bevis et al., 1992):

$$
T _ {\mathrm {m}} = 7 0. 2 + 0. 7 2 \cdot T _ {\mathrm {s}}. \tag {A2}
$$

The minima and maxima of the 1-hourly $T _ { \mathrm { m } }$ are shown in Fig. A1c and d. Results show that the global $T _ { \mathrm { m } }$ at the Earth’s surface are between 208.9 and $3 0 4 . 9 \mathrm { K }$ .

With the ZHD and ZWD obtained, the global ZTD estimates at the Earth’s surface in 2020 were also calculated. The minimum and maximum of the ZTD at each grid node are shown in Fig. A1e and f. The range of the ZTD is $1 0 9 6 . 5 { - } 2 8 3 5 . 8 \mathrm { m m }$ . We therefore set the ZTD range as $1 0 0 0 { - } 3 0 0 0 \mathrm { m m }$ , which is wide enough to preserve the natural variations of the ZTD at all the GPS stations.

Figure A1. Minima (a, c, e) and maxima $( \mathbf { b } , \mathbf { d } , \mathbf { f } )$ of IWV, $T _ { \mathrm { m } }$ , and ZTD in 2020 obtained from the 1-hourly $0 . 2 5 ^ { \circ } \times 0 . 2 5 ^ { \circ }$ ERA5 surface level product.

# Appendix B: Geopotential altitude from ellipsoidal height

The vertical coordinate of a GPS station estimated by GPS data processing is usually ellipsoidal height $( H _ { \mathrm { e l } }$ , in metre), which is the height above reference ellipsoid. By contrast, the geopotential altitude (i.e. geopotential height; $H _ { \mathrm { g p } }$ ) in units of geopotential metre (gpm) is referenced to mean sea level (MSL) and adjusted according to gravity variations. As $H _ { \mathrm { g p } }$ is commonly used in meteorology (e.g. ERA5 and radiosonde), we converted $H _ { \mathrm { e l } }$ into $H _ { \mathrm { g p } }$ for the GPS stations.

We first converted the reference of the GPS station’s altitude from ellipsoid to MSL by using geoid model EGM2008 (Earth Gravitational Model 2008; Pavlis et al., 2012):

$$
H _ {\mathrm {o r}} = H _ {\mathrm {e l}} - N, \tag {B1}
$$

where the $H _ { \mathrm { o r } }$ and $N$ are the orthometric and geoid heights in metre, respectively.

We then adjusted the altitude of the GPS station (with a latitude of $\varphi$ ) by considering gravity variations (World Meteorological Organization, 2018):

$$
H _ {\mathrm {g p}} = \frac {\gamma_ {\mathrm {s}} (\varphi)}{9 . 8 0 6 6 5} \cdot \frac {R (\varphi) \cdot H _ {\mathrm {o r}}}{R (\varphi) + H _ {\mathrm {o r}}}, \tag {B2}
$$

$$
\gamma_ {\mathrm {s}} (\varphi) = 9. 7 8 0 3 2 5 \frac {1 + 1 . 9 3 1 8 5 \times 1 0 ^ {- 3} \cdot \sin^ {2} (\varphi)}{\left(1 - 6 . 6 9 4 3 5 \times 1 0 ^ {- 3} \cdot \sin^ {2} (\varphi)\right) ^ {0 . 5}}, \tag {B3}
$$

$$
R (\varphi) = \frac {6 . 3 7 8 1 3 7 \times 1 0 ^ {6}}{1 . 0 0 6 8 0 3 - 6 . 7 0 6 \times 1 0 ^ {- 3} \cdot \sin (\varphi) ^ {2}}. \tag {B4}
$$

# Appendix C: Estimation of meteorological variables at GPS station

In the development of the enhanced GPS (enGPS) IWV product, the required GPS station pressure $( P _ { \mathrm { { s } } } )$ and weighted mean temperature $( T _ { \mathrm { m } } )$ were calculated from the temperature $( T )$ , relative humidity (RH), and geopotential height $( H )$ from the ERA5 pressure level product.

Therefore, we first selected the four horizontally adjacent ERA5 grid nodes $( i , i = 1 , 2 , 3 , 4 )$ from the GPS station’s location and then carried out vertical adjustments and horizontal interpolations. For each horizontally adjacent grid node, the vertical adjustment was conducted as follows. If the station altitude $( H _ { \mathrm { s } } )$ is lower than the bottom ERA5 pressure level at the ith node, then the station pressure was estimated with the International Civil Aviation Organization’s (ICAO) barometric correction formula:

$$
P _ {\mathrm {s}} = P _ {0} \cdot \left(1 - \frac {\gamma}{T _ {0}} \left(H _ {\mathrm {s}} - H _ {0}\right)\right) ^ {\frac {g _ {0}}{\gamma \cdot R _ {\mathrm {d}}}}, \tag {C1}
$$

where $H _ { 0 }$ , $P _ { 0 }$ , and $T _ { 0 }$ are the altitude, pressure, and temperature of the bottom ERA5 level at the ith node, and $\gamma = 0 . 0 0 6 5 \mathrm { K m ^ { - 1 } }$ , $g _ { 0 } = 9 . 8 0 6 6 5 \mathrm { m } \mathrm { s } ^ { - 2 }$ , and $R _ { \mathrm { d } } =$ $2 8 7 . 0 3 3 \mathrm { J } \mathbf { k g } ^ { - 1 } \mathbf { K } ^ { - 1 }$ .

If $H _ { \mathrm { s } }$ is between the $j$ th and $( j + 1 )$ th ERA5 levels, we first estimated the station pressure from both levels with Eq. (C1) separately with values of $P _ { \mathrm { s } } ^ { j }$ and $P _ { \mathrm { s } } ^ { j + 1 }$ . We then obtained the final adjusted station pressure by weighting of the two values (Schueler, 2001):

$$
P _ {\mathrm {s}} = \frac {w _ {j}}{w _ {j} + w _ {j + 1}} P _ {\mathrm {s}} ^ {j} + \frac {w _ {j + 1}}{w _ {j} + w _ {j + 1}} P _ {\mathrm {s}} ^ {j + 1}, \tag {C2}
$$

where $w _ { j } = ( H _ { j } - H _ { \mathrm { s } } ) ^ { - 2 }$ and $w _ { j + 1 } = ( H _ { j + 1 } - H _ { \mathrm { s } } ) ^ { - 2 }$ .

As shown in Eq. (4) in Sect. 2.3, $T _ { \mathrm { m } }$ is dependent on the $T$ and water vapour pressure $( e )$ profiles from the station to the top. The $e$ was estimated by using $T$ and RH from ERA5:

$$
e = e _ {\text {s a t}} (T) \cdot \mathrm {R H}, \tag {C3}
$$

where $e _ { \mathrm { s a t } }$ is saturation vapour pressure determined by Tetens’ formula provided by the ECMWF’s IFS Documentation CY45R1 (2018):

$$
e _ {\text {s a t}} (T) = a _ {1} \cdot \exp \left(a _ {3} \left(\frac {T - T _ {0}}{T - a _ {4}}\right)\right), \tag {C4}
$$

where $a _ { 1 } = 6 . 1 1 2 \mathrm { h P a }$ and $T _ { 0 } = 2 7 3 . 1 6 \mathrm { K }$ . If $T \geq T _ { 0 }$ (over water), $a _ { 3 } = 1 7 . 5 0 2$ and $a _ { 4 } = 3 2 . 1 9 \mathrm { K }$ . If $T \leq T _ { \mathrm { i c e } }$ (250.16 K, over ice), $a _ { 3 } = 2 2 . 5 8 7$ and $a _ { 4 } = - 0 . 7 \ : \mathrm { K }$ . If $T _ { \mathrm { i c e } } < T < T _ { 0 }$ (mixed phase), the $e _ { \mathrm { s a t } }$ was estimated as a mix of those estimated over water and ice (esat(water) and $e _ { \mathrm { s a t ( i c e ) } }$ ):

$$
e _ {\text {s a t}} = e _ {\text {s a t (i c e)}} + \left(e _ {\text {s a t (w a t e r)}} - e _ {\text {s a t (i c e)}}\right) \left(\frac {T - T _ {\text {i c e}}}{T _ {0} - T _ {\text {i c e}}}\right) ^ {2}. \tag {C5}
$$

In the end, we calculated the $P _ { \mathrm { { s } } }$ and $T _ { \mathrm { m } }$ by using a horizontal inverse distance weighted (IDW) interpolation of the estimates at the four grid nodes (Jade and Vijayan, 2008).

In situ meteorological observations were used to calculate $P _ { \mathrm { { s } } }$ , $T _ { \mathrm { m } }$ , and IWV at the GPS station in Sect. 4. For example, the $P _ { \mathrm { { s } } }$ was estimated by using synoptic observations from the ISD dataset with Eq. (C1). The $T _ { \mathrm { m } }$ was estimated with radiosonde observations from the IGRA dataset with Eq. (4) and Eqs. (C3)–(C5). The IGRA-derived IWV was calculated as follows:

$$
\mathrm {I W V} = \frac {\sum_ {H _ {\mathrm {s}}} ^ {H _ {\mathrm {t o p}}} q _ {j} \Delta H _ {j}}{\sum_ {H _ {\mathrm {s}}} ^ {H _ {\mathrm {t o p}}} \frac {q _ {j}}{g _ {j}} \Delta H _ {j}}, \tag {C6}
$$

where $q _ { j }$ (in $\mathrm { k g } \mathrm { k g } ^ { - 1 }$ ) and $g _ { j }$ (in $\mathrm { m } \mathrm { s } ^ { - 2 }$ ) are the average specific humidity and local gravitational acceleration between the $j$ th and $( j + 1 ) \mathrm { t h }$ levels from the station altitude to the top of the radiosonde profile. $\Delta H _ { j }$ is the altitude difference between the two adjacent levels. The specific humidity was calculated as below:

$$
q = \frac {0 . 6 2 2 e}{P - 0 . 3 7 8 e}. \tag {C7}
$$

The local gravitational acceleration was calculated as a function of latitude ( $\varphi$ in rad) and orthometric altitude ( $H _ { \mathrm { o r } }$ in m) given by (World Meteorological Organization, 2018)

$$
\begin{array}{l} g (\varphi , H _ {\mathrm {o r}}) = 9. 8 0 6 2 \left(1 - 2. 6 4 4 2 \times 1 0 ^ {- 3} \cos 2 \varphi \right. \\ \left. + 5. 8 \times 1 0 ^ {- 6} \cos^ {2} 2 \varphi\right) - 3. 0 8 6 \times 1 0 ^ {- 6} H _ {\mathrm {o r}}. \tag {C8} \\ \end{array}
$$

# Appendix D: Vertical adjustment of the ZHD in NGL’s opGPS IWV product

NGL employs the gridded ZHD product provided by TUW at a single level and calculates the ZHD at GPS stations by using vertical adjustment as follows (Boehm et al., 2007; Kouba, 2008): (1) find the horizontally adjacent four grid nodes of a particular GPS station and extract their ZHD values at the Earth’s surface from the TUW product, (2) convert the ZHD into pressure $( P _ { 0 } )$ according to Eq. (4) at each node, (3) adjust the pressure from the altitudes of the surface $( H _ { 0 } )$ to the GPS station $( H _ { \mathrm { s } } )$ by using the barometric formula as follows:

$$
P _ {\mathrm {s}} = P _ {0} \left(1 - 2. 2 6 \times 1 0 ^ {- 5} \left(H _ {\mathrm {s}} - H _ {0}\right)\right) ^ {5. 2 2 5}, \tag {D1}
$$

(4) convert the pressure at the altitude of the station $( P _ { \mathrm { { s } } } )$ over each grid node into the ZHD with Eq. (5) in Sect. 2.3, and (5) estimate the ZHD at the location of the GPS station with a horizontal interpolation.

Supplement. The supplement related to this article is available online at: https://doi.org/10.5194/essd-15-723-2023-supplement.Author contributions. PY: conceptualisation, methodology, formal analysis, investigation, writing – original draft, and visualisation. GB, CK, WCH, and DA: GPS ZTD product generation. XY and PY: IGRA and ISD data processing. RVM, MM, WJ, and JA: investigation and reviewing. HK: investigation, reviewing, supervision, project administration, and funding acquisition. All: manuscript editing.

# Supplement

## An enhanced integrated water vapour dataset from more than 10 000 global ground-based GPS stations in 2020

Peng Yuan et al.

Correspondence to: Peng Yuan (peng.yuan@kit.edu)

The copyright of individual parts of the supplement might differ from the article licence.

### Supplementary Material

Table S1. Locations of the 182 GPS, radiosonde, and synoptic station clusters. The $S _ { h o r }$ and $S _ { v e r }$ of the radiosonde and synoptic stations indicate their distances with respect to the collocated GPS stations in horizontal and vertical, respectively.

| Order | GPS stations Name | GPS stations Latitude (°) | GPS stations Longitude (°) | GPS stations Altitude (gpm) | Radiosonde stations Name | Radiosonde stations Type | Radiosonde stations $S_{hor}$ (km) | Radiosonde stations $S_{ver}$ (gpm) | Synoptic stations Name | Synoptic stations $S_{hor}$ (km) | Synoptic stations $S_{ver}$ (gpm) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | AC24 | 58.68 | -156.65 | 21.2 | 70326 | RS41 | 0.9 | -12.8 | 70326 | 0.2 | -1.2 |
| 2 | ALCE | 32.95 | -87.15 | 86.3 | 72230 | LMS6 | 43.0 | 87.5 | 72230 | 43.0 | 86.0 |
| 3 | AMUA | -3.09 | -60.02 | 39.2 | 82332 | Others | 7.5 | 44.6 | 82332 | 7.0 | 42.0 |
| 4 | ANMG | 2.79 | 101.51 | 18.0 | 48650 | Others | 22.8 | 3.0 | 48650 | 23.0 | 3.0 |
| 5 | APMA | 0.05 | -51.10 | 13.0 | 82099 | Others | 3.4 | 3.0 | 82098 | 2.8 | 4.1 |
| 6 | ARGI | 62.00 | -6.78 | 53.6 | 06011 | Others | 3.0 | 0.5 | 06011 | 2.3 | 7.5 |
| 7 | ARVA | 39.80 | -105.09 | 1642.1 | 72469 | LMS6 | 19.1 | -32.3 | 72565 | 37.2 | 3.9 |
| 8 | ASPA | -14.33 | -170.72 | 21.0 | 91765 | LMS6 | 1.4 | -15.5 | 91765 | 1.1 | -17.3 |
| 9 | AUCK | -36.60 | 174.83 | 97.7 | 93112 | RS41 | 28.4 | -67.7 | 93110 | 44.3 | -90.7 |
| 10 | AVLN | -41.20 | 174.93 | 26.3 | 93417 | RS41 | 32.8 | -20.3 | 93420 | 33.2 | -19.3 |
| 11 | AZFL | 35.18 | -111.66 | 2108.7 | 72376 | RS92 | 16.1 | 67.5 | 72375 | 3.8 | 21.9 |
| 12 | BAKE | 64.32 | -96.00 | 46.4 | 71926 | Others | 0.2 | 4.4 | 71356 | 0.1 | 4.6 |
| 13 | BCOV | 50.54 | -126.84 | 51.8 | 71109 | Graw | 40.7 | -34.4 | 71109 | 40.0 | -30.2 |
| 14 | BET1 | 60.79 | -161.84 | 40.1 | 70219 | RS41 | 0.3 | -7.0 | 70219 | 0.8 | -7.4 |
| 15 | BILS | 47.54 | -124.25 | 61.1 | 72797 | Others | 49.5 | -4.3 | 72797 | 49.8 | -4.7 |
| 16 | BLOM | 40.50 | -89.00 | 237.3 | 74560 | LMS6 | 47.8 | -58.2 | 74467 | 47.1 | -55.4 |
| 17 | BOGI | 52.48 | 21.04 | 109.2 | 12374 | Others | 9.2 | -14.9 | 12375 | 34.7 | 1.2 |
| 18 | BOR3 | 53.29 | 7.02 | 1.9 | 10113 | RS41 | 48.1 | 9.1 | 06280 | 34.7 | 3.3 |
| 19 | BRAZ | -15.95 | -47.88 | 1115.9 | 83378 | Others | 10.8 | -57.5 | 83378 | 10.1 | -58.1 |
| 20 | BRSG | 32.37 | -64.70 | 21.4 | 78016 | RS41 | 1.8 | -17.4 | 78016 | 1.3 | -15.9 |
| 21 | BRST | 48.38 | -4.50 | 14.3 | 07110 | M10 | 9.4 | 84.7 | 07100 | 42.4 | 53.7 |
| 22 | BUCU | 44.46 | 26.13 | 107.7 | 15420 | RS41 | 6.4 | -17.7 | 15419 | 47.7 | 52.3 |
| 23 | BUTE | 47.48 | 19.06 | 137.3 | 12843 | Others | 10.9 | 0.8 | 12843 | 10.9 | 1.8 |
| 24 | CAG1 | 39.23 | 9.11 | 88.6 | 16546 | RS41 | 18.0 | -59.7 | 16546 | 18.4 | -58.2 |
| 25 | CALC | 29.77 | -93.34 | 12.6 | 72240 | RS92 | 41.6 | -7.8 | 72240 | 41.3 | -10.6 |
| 26 | CAM1 | 50.22 | -5.33 | 86.2 | 03808 | RS41 | 0.0 | 0.9 | 03808 | 0.8 | 1.9 |
| 27 | CANT | 43.47 | -3.80 | 48.9 | 08023 | RS41 | 2.1 | 3.1 | 08023 | 1.2 | 10.1 |
| 28 | CDB8 | 55.19 | -162.71 | 32.5 | 70316 | RS41 | 1.2 | -7.2 | 70316 | 3.6 | -10.5 |
| 29 | CHUR | 58.76 | -94.09 | 28.9 | 71913 | Graw | 3.1 | -0.3 | 71618 | 2.6 | 0.5 |
| 30 | CJTR | 34.82 | -92.27 | 153.6 | 72340 | LMS6 | 1.9 | 19.5 | 72340 | 11.1 | -77.2 |
| 31 | CLGO | 64.87 | -147.86 | 185.2 | 70261 | RS41 | 6.5 | -51.3 | 70261 | 7.9 | -53.9 |
| 32 | CRAR | -77.85 | 166.67 | 32.7 | 89664 | RS41 | 0.2 | -8.7 | 89664 | 4.2 | -8.6 |
| 33 | CTNH | 41.30 | -72.91 | 67.2 | 72501 | RS92 | 48.3 | -47.6 | 72508 | 48.4 | 70.7 |
| 34 | CUTO | -32.00 | 115.90 | 56.5 | 94610 | RS41 | 11.5 | -36.2 | 94612 | 39.0 | -11.2 |
| 35 | DAV1 | -68.58 | 77.97 | 27.2 | 89571 | RS41 | 0.4 | -9.2 | 89571 | 0.7 | -4.1 |
| 36 | DCDC | 38.95 | -77.10 | 88.2 | 72403 | LMS6 | 33.7 | 0.1 | 72405 | 12.3 | -84.1 |
| 37 | DVPT | 47.66 | -118.15 | 746.1 | 72786 | LMS6 | 39.1 | -16.9 | 72785 | 46.6 | -28.3 |
| 38 | DWNI | -12.44 | 130.96 | 36.2 | 94120 | RS41 | 7.2 | -4.9 | 95121 | 41.2 | -21.2 |
| 39 | EUR2 | 79.99 | -85.94 | 22.4 | 71917 | Graw | 0.6 | -11.9 | 71917 | 0.7 | -12.3 |
| 40 | EXMT | -21.96 | 114.11 | 30.9 | 94302 | RS41 | 31.2 | -25.0 | 94302 | 30.7 | -25.2 |
| 41 | FALK | -51.69 | -57.87 | 38.7 | 88889 | RS41 | 41.9 | 35.3 | 88889 | 42.0 | 35.7 |
| 42 | FLF1 | 25.62 | -80.39 | 4.6 | 72202 | LMS6 | 15.5 | -0.4 | 72202 | 20.4 | -3.3 |
| 43 | FLKW | 24.55 | -81.75 | 11.6 | 72201 | RS92 | 3.5 | 1.8 | 72201 | 0.4 | -11.3 |
| 44 | FLVR | 28.25 | -80.74 | 19.4 | 74794 | Others | 30.6 | -16.4 | 72204 | 19.1 | -12.7 |
| 45 | FRRL | 43.46 | -8.34 | 56.8 | 08001 | RS41 | 12.6 | 1.2 | 08001 | 12.3 | 10.2 |
| 46 | FRUT | 27.34 | -82.44 | 15.1 | 72210 | LMS6 | 41.0 | -2.0 | 72211 | 13.7 | -9.8 |
| 47 | FS82 | 61.55 | -149.82 | 52.2 | 70273 | RS41 | 44.5 | 0.0 | 70272 | 41.9 | -27.1 |
| 48 | FSMC | 60.03 | -111.93 | 207.8 | 71934 | Others | 0.2 | -3.4 | 71362 | 1.3 | -4.5 |
| 49 | G015 | 35.51 | 133.50 | 36.1 | 47741 | RS41 | 39.3 | -19.3 | 47741 | 39.3 | -13.8 |
| 50 | G090 | 31.57 | 131.00 | 96.3 | 47827 | Others | 42.7 | -92.4 | 47827 | 42.5 | -64.6 |
| 51 | G193 | 33.75 | 135.38 | 42.9 | 47778 | RS41 | 48.5 | 24.5 | 47778 | 48.1 | 26.2 |
| 52 | G217 | 27.09 | 142.20 | 7.2 | 47971 | Meisei | 0.4 | -4.5 | 47971 | 1.7 | 0.7 |
| 53 | GAGN | 33.25 | -84.26 | 325.1 | 72215 | LMS6 | 30.7 | -80.5 | 72219 | 30.8 | -84.2 |
| 54 | GEOF | 51.87 | 5.13 | 12.5 | 06260 | RS41 | 26.2 | -10.6 | 06356 | 1.8 | -11.5 |
| 55 | GRAF | 28.45 | -16.27 | 94.0 | 60018 | RS41 | 18.8 | 10.9 | 60020 | 1.8 | -58.0 |
| 56 | GRDO | 45.68 | 13.38 | 4.5 | 16045 | RS41 | 41.6 | 45.5 | 16108 | 17.5 | 6.8 |
| 57 | GRFL | 47.06 | -67.75 | 180.0 | 72712 | RS92 | 29.4 | 11.0 | 72712 | 29.5 | 8.6 |
| 58 | GUAM | 13.59 | 144.87 | 146.0 | 91212 | RS92 | 14.9 | -70.8 | 91212 | 13.9 | -68.8 |
| 59 | HKFN | 22.50 | 114.14 | 43.9 | 45004 | RS41 | 18.9 | -19.9 | 45007 | 30.9 | -35.4 |
| 60 | HOB2 | -42.81 | 147.44 | 44.8 | 94975 | RS41 | 6.2 | -40.8 | 94975 | 6.8 | -40.8 |
| 61 | I003 | 36.20 | 139.81 | 28.4 | 47646 | Others | 32.6 | -3.3 | 47626 | 38.8 | 3.3 |
| 62 | I113 | 33.12 | 139.80 | 69.1 | 47678 | Meisei | 1.7 | 81.9 | 47678 | 1.4 | 83.3 |
| 63 | IAMK | 42.03 | -90.67 | 216.1 | 74455 | LMS6 | 47.2 | 14.3 | 74455 | 46.8 | 11.3 |
| 64 | IAMY | 41.55 | -95.91 | 310.8 | 72558 | LMS6 | 45.5 | 40.6 | 72552 | 32.5 | 1.1 |
| 65 | IDHD | 43.91 | -116.20 | 802.0 | 72681 | LMS6 | 38.0 | 70.8 | 72681 | 38.1 | 58.2 |
| 66 | IFL2 | 48.58 | -93.38 | 365.4 | 72747 | Others | 2.6 | -8.1 | 72747 | 3.1 | -12.8 |
| 67 | INGR | 41.83 | 12.52 | 56.1 | 16245 | RS41 | 18.4 | -24.1 | 16245 | 19.7 | -43.6 |
| 68 | INVK | 68.31 | -133.53 | 49.7 | 71957 | Graw | 1.2 | 53.7 | 71364 | 1.3 | 53.5 |
| 69 | IQAL | 63.76 | -68.51 | 102.3 | 71909 | Graw | 2.1 | -80.4 | 71321 | 2.1 | -68.2 |
| 70 | ISTA | 41.10 | 29.02 | 109.9 | 17064 | Others | 25.2 | -91.9 | 17064 | 25.2 | -91.9 |
| 71 | ITAI | -25.42 | -54.59 | 178.0 | 83827 | Others | 10.7 | 1.7 | 83827 | 22.0 | 61.5 |
| 72 | J450 | 33.54 | 130.25 | 45.8 | 47807 | Others | 12.7 | -43.3 | 47807 | 13.3 | -30.8 |
| 73 | J500 | 24.43 | 123.79 | 15.4 | 47918 | Meisei | 39.0 | -9.8 | 47918 | 41.0 | 12.8 |
| 74 | J746 | 25.95 | 131.29 | 37.3 | 47945 | Meisei | 15.2 | -22.0 | 47945 | 12.2 | 13.5 |
| 75 | JA01 | 34.37 | 109.22 | 501.6 | 57131 | Others | 24.5 | -91.0 | 57131 | 24.4 | -91.0 |
| 76 | KAEP | 19.28 | -155.12 | 21.9 | 91285 | LMS6 | 49.1 | -11.0 | 91285 | 49.3 | -13.1 |
| 77 | KEYW | 52.88 | -1.08 | 74.2 | 03354 | RS41 | 18.2 | 42.9 | 03354 | 17.7 | 42.9 |
| 78 | KNJA | 43.57 | 22.26 | 246.2 | 13388 | M10 | 38.7 | -43.2 | 13388 | 41.2 | -48.7 |
| 79 | KSBK | 37.55 | -99.64 | 742.6 | 72451 | LMS6 | 37.5 | 43.2 | 72451 | 38.2 | 42.4 |
| 80 | LDB2 | 52.21 | 14.12 | 119.7 | 10393 | RS41 | 0.9 | -7.7 | 12310 | 36.2 | -95.7 |
| 81 | LERI | 60.14 | -1.18 | 82.4 | 03005 | Others | 0.1 | -0.3 | 03005 | 0.6 | 1.7 |
| 82 | LIHR | 49.04 | 19.72 | 651.5 | 11952 | Others | 43.4 | 51.7 | 11934 | 38.1 | 66.8 |
| 83 | LOYU | 37.16 | -80.43 | 632.3 | 72318 | LMS6 | 5.0 | 6.6 | 72411 | 5.6 | 17.0 |
| 84 | MAC1 | -54.50 | 158.94 | 12.2 | 94998 | RS41 | 0.1 | -6.2 | 94998 | 0.1 | -3.9 |
| 85 | MAJB | 7.12 | 171.37 | 4.9 | 91376 | LMS6 | 9.6 | -1.1 | 91376 | 11.9 | -3.1 |
| 86 | MALL | 39.55 | 2.63 | 12.6 | 08302 | RS41 | 9.2 | 28.4 | 08306 | 9.3 | -4.6 |
| 87 | MAN4 | 41.27 | -70.08 | 12.9 | 74494 | LMS6 | 44.3 | 2.2 | 72506 | 47.1 | 5.6 |
| 88 | MARE | 41.53 | 2.43 | 37.0 | 08190 | M10 | 30.8 | 58.0 | 08181 | 39.3 | -33.3 |
| 89 | MC07 | 39.32 | -108.21 | 1503.6 | 72476 | LMS6 | 34.7 | -30.8 | 72476 | 34.9 | -34.4 |
| 90 | MCIL | 24.29 | 153.98 | 10.0 | 47991 | Meisei | 0.5 | -2.9 | 47991 | 0.0 | -3.3 |
| 91 | MDCF | 37.98 | -75.86 | 12.4 | 72402 | LMS6 | 33.2 | -0.2 | 72402 | 34.7 | -2.7 |
| 92 | MEEL | 43.59 | -70.23 | 32.8 | 74389 | RS92 | 33.3 | 91.7 | 72606 | 8.1 | -19.3 |
| 93 | MERI | 20.98 | -89.62 | 21.4 | 76644 | RS41 | 4.5 | -10.4 | 76644 | 6.2 | -9.8 |
| 94 | MIGD | 45.03 | -84.65 | 403.3 | 72634 | RS92 | 14.5 | 44.3 | 72540 | 3.6 | 2.5 |
| 95 | MIRO | 42.82 | -83.00 | 240.2 | 72632 | RS92 | 40.9 | 89.9 | 72537 | 45.6 | -50.5 |
| 96 | MNBP | 44.62 | -93.75 | 263.1 | 72649 | LMS6 | 28.9 | 27.1 | 72657 | 31.8 | 12.6 |
| 97 | MOBS | -37.83 | 144.98 | 36.0 | 94866 | RS41 | 22.1 | 96.2 | 94866 | 20.9 | 96.2 |
| 98 | MOMF | 37.35 | -92.95 | 444.7 | 72440 | RS92 | 41.8 | -53.9 | 72440 | 40.6 | -60.3 |
| 99 | MORI | 53.80 | -113.64 | 707.9 | 71119 | Others | 41.4 | 58.9 | 71121 | 18.6 | -19.5 |
| 100 | MRY2 | 30.02 | -89.91 | 3.2 | 72233 | RS92 | 35.9 | 6.7 | 72233 | 36.8 | 4.3 |
| 101 | MSJK | 32.33 | -90.18 | 114.5 | 72235 | LMS6 | 9.6 | -23.9 | 72235 | 3.9 | -13.0 |
| 102 | MTGW | 48.37 | -106.79 | 688.8 | 72768 | LMS6 | 22.0 | 4.3 | 72768 | 21.5 | 9.0 |
| 103 | MTP2 | 43.64 | 3.86 | 79.0 | 07645 | M10 | 49.9 | -19.1 | 07645 | 50.0 | -17.1 |
| 104 | NAVI | -33.95 | -71.83 | 124.4 | 85586 | RS41 | 38.4 | -51.5 | 85586 | 38.7 | -49.5 |
| 105 | NCAO | 35.72 | -79.77 | 242.3 | 72317 | LMS6 | 45.4 | 33.9 | 72317 | 45.3 | 32.4 |
| 106 | NCAS | 54.98 | -1.62 | 75.9 | 03238 | RS41 | 17.5 | 66.2 | 03238 | 16.5 | 70.2 |
| 107 | NCNR | 35.09 | -77.03 | 9.6 | 72305 | RS92 | 37.6 | 1.4 | 72309 | 2.6 | -6.4 |
| 108 | NENP | 41.14 | -100.77 | 857.7 | 72562 | LMS6 | 5.5 | -9.3 | 72562 | 8.2 | -16.2 |
| 109 | NMAB | 35.02 | -106.60 | 1573.8 | 72365 | LMS6 | 3.2 | 43.3 | 72365 | 3.1 | 42.7 |
| 110 | NRIL | 69.36 | 88.36 | 62.1 | 23078 | Others | 4.1 | -2.0 | 23078 | 5.4 | 2.0 |
| 111 | NTUS | 1.35 | 103.68 | 67.8 | 48698 | RS41 | 33.8 | -62.8 | 48698 | 34.9 | -61.1 |
| 112 | NVLV | 36.08 | -115.19 | 681.9 | 72388 | LMS6 | 3.7 | 14.6 | 72386 | 2.3 | -19.7 |
| 113 | NVSK | 54.84 | 83.24 | 159.8 | 29634 | Others | 23.0 | -16.7 | 29638 | 19.4 | -26.7 |
| 114 | NWEL | 65.30 | -126.71 | 187.1 | 71043 | Graw | 2.2 | -93.3 | 71480 | 2.4 | -92.9 |
| 115 | OHDT | 39.77 | -84.18 | 229.2 | 72426 | LMS6 | 49.0 | 93.3 | 72429 | 16.0 | 73.3 |
| 116 | OKCS | 35.05 | -97.94 | 339.5 | 72357 | LMS6 | 47.8 | 5.0 | 72353 | 48.4 | 50.0 |
| 117 | ORMF | 42.38 | -122.88 | 403.3 | 72597 | RS92 | 0.4 | -5.2 | 72597 | 0.8 | -3.1 |
| 118 | ORMO | 45.15 | -122.60 | 103.0 | 72694 | Others | 42.0 | -40.6 | 72688 | 42.0 | -54.8 |
| 119 | OSN4 | 37.08 | 127.03 | 40.9 | 47122 | Others | 0.1 | -29.1 | 47119 | 21.0 | -5.9 |
| 120 | OTZ1 | 66.89 | -162.61 | 7.0 | 70133 | RS41 | 0.1 | -1.9 | 70133 | 0.2 | -3.6 |
| 121 | P049 | 47.35 | -110.91 | 1198.9 | 72776 | RS92 | 38.1 | -66.9 | 72776 | 37.6 | -68.4 |
| 122 | P139 | 39.91 | -119.72 | 1545.0 | 72489 | LMS6 | 38.3 | -28.2 | 72083 | 29.9 | -6.0 |
| 123 | P262 | 38.03 | -122.10 | 23.2 | 72493 | Others | 33.2 | -20.7 | 72482 | 41.0 | 8.5 |
| 124 | P472 | 32.89 | -117.11 | 172.0 | 72293 | Others | 6.3 | -38.7 | 72290 | 36.3 | -13.3 |
| 125 | P514 | 35.01 | -120.41 | 175.8 | 72393 | Others | 32.3 | -54.9 | 72393 | 35.7 | -63.4 |
| 126 | P802 | 46.56 | -100.62 | 593.8 | 72764 | LMS6 | 26.0 | -87.6 | 72764 | 27.0 | -90.6 |
| 127 | PAAP | 40.45 | -79.96 | 346.9 | 72520 | LMS6 | 23.9 | 13.5 | 72520 | 22.0 | -6.0 |
| 128 | PAC2 | -29.71 | -57.09 | 83.1 | 83928 | Others | 9.2 | -9.2 | 87289 | 6.9 | -13.1 |
| 129 | PAVI | 45.20 | 9.14 | 102.1 | 16080 | RS41 | 30.9 | 1.9 | 16080 | 29.1 | 5.5 |
| 130 | PICL | 51.48 | -90.16 | 353.1 | 71845 | Others | 4.2 | 33.2 | 71845 | 4.2 | 33.2 |
| 131 | PLBB | -33.99 | 25.61 | 75.2 | 68842 | Others | 0.0 | -12.2 | 68842 | 0.6 | -6.3 |
| 132 | POLI | -23.56 | -46.73 | 732.5 | 83779 | Others | 11.7 | -11.9 | 83780 | 11.0 | 67.8 |
| 133 | PRFJ | 18.33 | -65.65 | 21.0 | 78526 | RS92 | 37.8 | -17.0 | 78526 | 39.8 | -18.0 |
| 134 | PRGO | 53.91 | -122.78 | 614.5 | 71908 | Graw | 0.7 | -13.6 | 71302 | 8.1 | 65.9 |
| 135 | QUB1 | 54.59 | -5.94 | 30.2 | 03918 | RS41 | 27.1 | -12.2 | 03915 | 45.4 | 34.9 |
| 136 | REDZ | 54.47 | 17.12 | 76.6 | 12120 | Others | 41.2 | -74.8 | 12115 | 20.3 | -65.6 |
| 137 | RJNI | -22.91 | -43.13 | 28.2 | 83746 | Others | 15.5 | -22.2 | 83746 | 15.6 | -19.7 |
| 138 | SAL7 | 37.84 | -0.78 | 17.0 | 08430 | M10 | 39.1 | 43.9 | 08430 | 38.7 | 44.9 |
| 139 | SALU | -2.59 | -44.21 | 44.2 | 82281 | Others | 2.4 | 8.7 | 82281 | 2.6 | 10.0 |
| 140 | SASO | 24.74 | 46.64 | 641.0 | 40437 | RS41 | 23.3 | -28.1 | 40437 | 25.4 | -17.7 |
| 141 | SCFJ | 32.75 | -79.90 | 12.9 | 72208 | LMS6 | 20.0 | 0.4 | 72208 | 21.1 | -1.1 |
| 142 | SCOR | 70.49 | -21.95 | 71.7 | 04339 | RS41 | 0.1 | -1.5 | 04341 | 39.1 | -61.6 |
| 143 | SDAB | 45.46 | -98.41 | 405.1 | 72659 | LMS6 | 0.3 | -6.7 | 72659 | 1.6 | -9.5 |
| 144 | SDRC | 44.08 | -103.23 | 997.9 | 72662 | LMS6 | 1.7 | 30.8 | 72662 | 14.3 | -34.4 |
| 145 | SEPT | 50.21 | -66.39 | 14.9 | 71811 | Graw | 9.8 | 38.2 | 71279 | 9.8 | 38.1 |
| 146 | SHAO | 31.10 | 121.20 | 11.2 | 58362 | Others | 42.5 | -2.3 | 58362 | 41.9 | -7.3 |
| 147 | SHRV | 32.43 | -93.71 | 63.6 | 72248 | Others | 13.1 | 21.4 | 72248 | 11.4 | 5.9 |
| 148 | SMAR | -29.72 | -53.72 | 103.4 | 83937 | Others | 1.6 | -18.6 | 83936 | 2.6 | -8.6 |
| 149 | STBN | -35.25 | 138.90 | 91.1 | 94672 | RS41 | 47.9 | -85.0 | 94672 | 47.8 | -85.0 |
| 150 | STJ3 | 47.60 | -52.68 | 144.8 | 71802 | Graw | 11.8 | -32.4 | 71801 | 6.1 | -4.3 |
| 151 | SUN6 | 62.23 | 17.66 | 7.8 | 02365 | RS41 | 35.2 | -3.9 | 02366 | 34.7 | -2.9 |
| 152 | TALH | 30.40 | -84.36 | 21.7 | 72214 | LMS6 | 7.7 | 31.0 | 72214 | 0.5 | -4.6 |
| 153 | TEHN | 35.70 | 51.33 | 1189.4 | 40754 | Others | 2.2 | 13.3 | 40754 | 2.1 | 16.9 |
| 154 | TIXG | 71.63 | 128.87 | 54.0 | 21824 | Others | 6.0 | -48.0 | 21824 | 7.2 | -44.9 |
| 155 | TN32 | 36.40 | -86.41 | 203.1 | 72327 | LMS6 | 21.8 | -23.1 | 72327 | 40.6 | -24.3 |
| 156 | TP01 | 50.13 | 14.45 | 323.8 | 11520 | RS41 | 13.7 | -21.7 | 11567 | 5.9 | -38.2 |
| 157 | TRAP | 38.01 | 12.54 | 18.0 | 16429 | RS41 | 11.8 | -10.7 | 16429 | 12.2 | -10.7 |
| 158 | TSKT | 43.87 | -65.96 | 21.1 | 71603 | Graw | 11.0 | -12.2 | 71603 | 11.1 | 21.9 |
| 159 | TTSF | 10.28 | -61.47 | 40.0 | 78970 | Graw | 39.9 | -28.1 | 78970 | 36.3 | -27.9 |
| 160 | TUBO | 49.21 | 16.59 | 279.6 | 11747 | RS41 | 47.9 | -64.8 | 11747 | 47.6 | -63.6 |
| 161 | TUCS | 32.21 | -110.94 | 749.2 | 72274 | RS92 | 1.9 | 1.2 | 72274 | 9.2 | 27.4 |
| 162 | TXCD | 35.10 | -101.36 | 1036.8 | 72363 | LMS6 | 34.7 | 57.0 | 72363 | 34.8 | 61.3 |
| 163 | TXDR | 29.36 | -100.90 | 303.5 | 72261 | Others | 2.1 | 10.0 | 72261 | 3.1 | 1.7 |
| 164 | TXFO | 32.70 | -97.37 | 215.5 | 72249 | LMS6 | 16.7 | -20.5 | 72259 | 39.1 | -50.0 |
| 165 | TXHG | 26.19 | -97.68 | 17.2 | 72250 | RS92 | 40.2 | -10.1 | 72250 | 40.1 | -11.5 |
| 166 | TXKG | 27.52 | -97.86 | 22.6 | 72251 | RS92 | 45.6 | -7.8 | 72251 | 44.7 | -10.1 |
| 167 | TXM5 | 31.95 | -102.14 | 869.2 | 72265 | LMS6 | 4.6 | 4.5 | 72264 | 23.4 | 38.9 |
| 168 | UFPR | -25.45 | -49.23 | 920.3 | 83840 | Others | 10.0 | -14.0 | 83840 | 10.4 | -11.3 |
| 169 | USAL | 40.34 | 18.11 | 29.0 | 16320 | RS41 | 38.5 | -14.5 | 16320 | 38.5 | -14.7 |
| 170 | UTWV | 40.71 | -111.98 | 1301.5 | 72572 | LMS6 | 7.2 | -13.3 | 72572 | 6.9 | -13.9 |
| 171 | VILL | 40.44 | -3.95 | 595.1 | 08221 | RS41 | 31.6 | 35.6 | 08221 | 33.0 | 14.2 |
| 172 | WEID | 49.67 | 12.19 | 441.3 | 10771 | RS41 | 33.4 | -24.2 | 11406 | 46.8 | 48.8 |
| 173 | WEIW | 51.10 | 0.01 | 70.3 | 03882 | RS41 | 31.2 | -18.3 | 03781 | 23.0 | 99.7 |
| 174 | WELL | 43.00 | -79.27 | 183.7 | 72528 | LMS6 | 45.3 | 34.6 | 72528 | 43.9 | 32.4 |
| 175 | WILI | -16.29 | 149.97 | 13.7 | 94299 | RS41 | 0.5 | -4.7 | 94299 | 0.1 | -4.7 |
| 176 | WIPI | 44.69 | -88.24 | 252.2 | 72645 | LMS6 | 23.4 | -42.9 | 72645 | 24.6 | -43.6 |
| 177 | WROC | 51.11 | 17.06 | 140.6 | 12425 | Others | 12.6 | -21.0 | 12424 | 12.3 | -17.5 |
| 178 | YAKT | 62.03 | 129.68 | 109.0 | 24959 | Others | 2.5 | -10.6 | 24959 | 2.5 | -7.9 |
| 179 | YSSK | 47.03 | 142.72 | 66.1 | 32150 | Others | 8.9 | -44.1 | 32150 | 15.6 | -48.1 |
| 180 | YYR1 | 53.31 | -60.42 | 47.5 | 71816 | Graw | 3.6 | -11.8 | 71816 | 0.9 | 1.3 |
| 181 | ZADA | 44.11 | 15.23 | 21.0 | 14430 | RS41 | 9.2 | 56.9 | 14431 | 9.6 | 67.0 |
| 182 | ZJX1 | 30.70 | -81.91 | 31.8 | 72206 | RS92 | 31.1 | -21.7 | 72206 | 30.6 | -24.6 |
