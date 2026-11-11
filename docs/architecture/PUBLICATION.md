# Publication contract

A complete publication pins ten Silver and eighteen Gold data tables.
`publication` is append-only metadata; `current` has one `history` pointer.
Backend readers resolve that pointer against the matching registry entry and
query every physical table with `FOR VERSION AS OF`. Missing, foreign,
unactivated or failed manifests fail closed. There is no historical fallback.

Whole-build Airflow coordination and the Spark writer lock serialize mutations.
Staged scopes accumulate a required/completed inventory; activation requires
exact agreement and full key/relationship checks. Failed working heads remain
invisible to pinned readers. Recovery restores published snapshots. Retention
protects every retained registry entry, including rollback targets.

[Recovery](../operations/RECOVERY_AND_ROLLBACK.md) describes the operational
boundary. Catalog migration is implemented in `spark/jobs/lakehouse/migrate.py`:
prepare, full content/schema gate, explicit canonical reader test, then activate.
Neither source namespace nor source snapshots are dropped.

Fresh infrastructure, empty-registry behavior and the controlled reset sequence are documented in [CLEAN_REBUILD.md](../operations/CLEAN_REBUILD.md). The [run guide](../RUN_FROM_SCRATCH.md) contains the publication verification commands.
