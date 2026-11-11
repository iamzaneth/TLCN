# AQ Lakehouse

The historical serving path is immutable source archives → ten Silver tables →
eight dimensions, nine analytical facts and one internal metric stage → a
publication pinning all 28 data-table snapshots → Trino → one HistoryRepository
→ original Dashboard, Expert and Admin APIs. Live continues to read operational
Supabase independently and retains WAQI and API Ninjas source identities.

The canonical Spark namespaces are `nessie.aq_silver` and `nessie.aq_gold`;
Trino uses `iceberg.aq_silver` and `iceberg.aq_gold`. Unqualified `silver` and
`gold` were already occupied and are retained as recoverable audit catalogs.
Canonical table data locations are `s3a://lakehouse/silver/<table>` and
`s3a://lakehouse/gold/<table>`. Future immutable source archives use
`s3a://lakehouse/bronze/`; previously recorded archive URIs remain immutable.

Scientific conversions, spatial weights and CAMS AQI engines remain in their
canonical scientific modules. `spark/jobs/lakehouse/run.py` coordinates source-aware
processing and publication. Two Airflow DAGs share `lakehouse_workflows.py`.

Full historical processing is bounded into explicit chunks. See [run from scratch](../RUN_FROM_SCRATCH.md) for reset, bootstrap, DAG configuration and API/dashboard startup.
