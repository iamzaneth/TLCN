# Model AQI integration

The province calendar offers explicit reference and CAMS six-pollutant v2 selection. The retired PM-only option is removed.
Model data comes from published Gold daily facts through FastAPI; the browser
performs no concentration derivation or AQI computation. Method/origin are in
calendar tooltips, and the model selection displays its scientific label.
Reference is the initial selection. Missing daily values remain missing.

Calendar caching requires an explicit timeline ID. Requests are abortable and
responses from an earlier province/method selection cannot replace current data.
The existing shared detail/calendar components serve both dashboard roles.

Model map overlays, default-model selection and admin KPI integration require
live Gold validation and remain unfinished. The existing dashboards continue to
read their reference/concentration contracts; do not substitute one method into
those fields without preserving origin, profile and interval semantics.

The v2 calendar explicitly labels all six pollutants and retains the level-60 gas caveat. Its requests pin the selected method version; retired method requests are rejected rather than used as a fallback.
