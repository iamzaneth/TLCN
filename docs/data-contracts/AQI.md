# AQI contract

Overall AQI, pollutant IAQI, concentration and model estimates are distinct.
CAMS uses the verified six-pollutant engine, interpolation halos and province
weights. Historical WAQI overall AQI exists only when actually present in source;
IAQI components never become physical concentrations or invented overall AQI.
WAQI Live uses actual observation clocks; API Ninjas uses scheduled slots.

Daily provider eligibility retains the configurable candidate 18/24-hour rule.
It is not an approved production monitoring requirement. Monthly and yearly AQI
are direct means of eligible daily values with sum/count and calendar coverage.
Yearly means do not average twelve monthly means. Missing values stay NULL;
observed zero remains zero. Incompatible methods never aggregate together.
