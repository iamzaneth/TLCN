# Supabase Live integration

The five operational tables and original latest views already exist in the
cloud. This directory extends them; it does not replace collector storage.

* `migrations/202611040001_live_notifications.sql`: reviewed deployment unit for
  transactional, RLS-protected notification hints and indexes. Applied to the configured project during the repair; idempotent.
* `operations/restore_collector_http.sql`: separate optional repair for the
  observed missing `pg_net` dependency. Applying it can resume existing Cron
  collection. Applied after project verification and a private backup. Collector authentication and HTTP outcomes were checked separately.
* `tests/operational_fixture.sql`: synthetic local test schema, **never deploy**
  over the existing cloud schema.

[Architecture, APIs, setup and tests](../docs/dashboard/live-monitoring.md) ·
[Verification commands and artifact retention](../docs/dashboard/live-verification.md).
