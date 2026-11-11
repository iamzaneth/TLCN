# Pollutants and units

CAMS supports PM1, PM2.5, PM10, CO, NO2, SO2, O3 and the supplied column fields
and optical depth. WAQI supplies pollutant IAQI; API Ninjas supplies IAQI and
native concentrations whose unit contract remains unapproved.

Verified CAMS conversions live in `spark/jobs/lakehouse/physics.py`: aerosol
kg/m³ → µg/m³; gas kg/kg → µg/m³ using moist density at the verified L60 pressure,
temperature and humidity; column kg/m² → mg/m². Temperature K → °C, pressure Pa →
hPa. Native units are checked before conversion. No ppm/ppb conversion is added
without molecular mass and compatible temperature/pressure support.

Unknown native values retain native_value/native_unit and unverified quality;
`dim_metric.canonical_unit` stays NULL. Native evidence is not eligible for
standardized concentration aggregation or regulatory comparison.

For provider values with unapproved native units, `native_value` and `native_unit` preserve the raw report. Standardized `value`, `sum_value`, `minimum` and `maximum` must remain NULL; `valid_samples` is zero. A non-NULL raw number is not proof of a verified concentration. Candidate publication validation must reject populated standardized values in this state. Physical measurement facts remain separate from provider IAQI and overall AQI.
