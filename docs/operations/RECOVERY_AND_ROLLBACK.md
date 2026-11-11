# Recovery and rollback

Readers remain pinned while candidate table heads change. Under the whole-build
lease and writer lock, runner recovery restores all working table snapshots to
the current manifest. `run.py --restore <eligible-publication-id>` validates every
retained pin before restoring a current pointer; failed or unactivated stages
are ineligible rollback targets.

The catalog-copy operation retains original tables, original current pointer,
registry and snapshots. Recovering the original catalog is a deliberate reader
configuration/code rollback, not a fabricated canonical publication using source
snapshot IDs. Canonical copies always use destination snapshots.

Do not issue ad-hoc writes while either DAG owns the build lease. An active lease
with no running owner must be investigated before recovery, not automatically
ignored. No source archive or operational Supabase record is a recovery target.

Before the first publication, recovery has no rollback target: an injected pre-pointer failure leaves `current` empty and historical APIs return `history_not_initialized`. Retry from immutable sources. The failed registry record remains ineligible for explicit readers or rollback. This state was exercised in the isolated rebuild; see [the run guide](../RUN_FROM_SCRATCH.md).
