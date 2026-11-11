# Regulatory evidence

AQI category counts, WHO guideline diagnostics and regulatory concentration
windows are separate products. `fact_regulatory_exceedance` currently preserves
unavailable evidence because native instantaneous samples do not establish the
required interval means and reference volume. Unknown values/thresholds and
exceedance remain NULL, never false compliance or zero duration.

The existing QCVN engine requires validated complete hourly intervals, verified
reference volume, effective threshold dates, source identity and publication
pins. Modeled results are indicative, never certified measured compliance.
One-hour, rolling eight-hour, local-day and annual windows have distinct
completeness rules. Overlapping eight-hour windows are not summed as durations.

The registry's cited government PDF was inspected during this task and contains
unfilled promulgation fields. Its threshold table agrees with existing code,
but that alone does not establish final legal authority or current validity.
Final authoritative-standard verification remains a blocker before onboarding
new compliance products. [Inspected reference](https://datafiles.chinhphu.vn/cpp/files/vbpq/2023/3/01-btnmt-qc05.pdf).
