<!-- API capture intentionally removed -->
Current source scope: `data/landing/providers` was removed at the user's explicit request. Retained static Landing sources remain checksum-verified. Future API acquisition uses the ordinary `supabase_daily_to_gold` source-acquisition path; no frozen replay is selected by default. Older frozen-source examples and results below are historical and require a retained raw fixture to reproduce. The active checkpoint is `reports/acceptance/landing-source-checkpoint-no-api.json`.

# Data lineage

`input_file` identifies archived bytes by SHA-256 and records the Bronze URI.
Silver observations/cubes/emissions point to file IDs and source records. Series
identities include dataset, location, method and applicability. Facts retain
lineage JSON or source file/record references. Publication manifests retain
exact snapshot pins, policy definitions, input inventory hashes and executable
definition hashes. Catalog-copy manifests retain the original publication pins.

A frozen identity hash domain in `sources.series_row` preserves existing series
keys. It is an immutable identity contract, not an alternate implementation.
Scientific method, source, regulatory and policy versions must remain explicit.

Clean rebuild evidence distinguishes immutable Landing bytes, a sealed SHA256 source checkpoint, reconstructed Silver/Gold and publication pins. `reports/clean-rebuild/source-inventory.json` records available source coverage; `grib-coverage-verified.json` records the full twenty-field timestamp audit. Neither implies that all available CAMS history has been materialized. Initial and frozen-provider processing were bounded; original raw files and remote Supabase records remained untouched.

## Provider request-point identity and history

API Ninjas administrative target (`source_key`, e.g. `khanh-hoa`) is distinct from a sampling/request point. The upstream collector location UUID is a mutable query-target identifier: the actual frozen history uses that same UUID with two different coordinate configurations. It cannot identify an immutable point by itself.

`provider_locations.point` derives the source-backed request-point key from the identity contract, source dataset, original source key and exact canonical request latitude/longitude. Manifests are parsed with Decimal for these coordinates. Canonicalization validates finite latitude/longitude ranges, removes trailing decimal zeros and normalizes signed zero; it performs no rounding, distance tolerance or proximity merging. Exact canonical decimal strings remain in `location.metadata_json` even though the convenience numeric columns are doubles. Collector UUIDs remain provenance, not observation precedence.

Province codes remain canonical administrative identities. `location.province_id` is populated only when the source declaration agrees with the canonical boundary mapping. The original declared province name is always retained in point metadata. A valid native request outside its declared provincial polygon remains a separate point with unverified province association; it is not assigned a replacement point's coordinates. It remains accessible through the source/point catalog and explicit series selection.

For API Ninjas, the series incorporates the request-point location ID and the unchanged provider method/applicability contract. Logical observations incorporate series, metric and scheduled UTC slot. Actual observation time remains NULL because the frozen responses provide none. WAQI retains its actual observation-clock contract. Retrieval run IDs and payload hashes identify revision evidence, not independent sampling or automatic replacement. Same-slot requests at two points create two source observations; identical retries at one point collapse, while differing same-point values/components require explicit verified supersession or identity quarantine. Cross-point supersession is rejected.

The documented collector change in `supabase/config/proxy-query-points-v2.json` applies only to future requests. It does not retroactively correct old observation coordinates or authorize atmospheric-observation supersession. `series.active_from/active_until` describe observed requested-day support, not inferred installation/retirement times. Location validity columns remain NULL where authoritative effective validity is absent. Exact overlap is retained in hourly observations and raw manifests.

The dependency path is raw requests/manifests → immutable Bronze → Silver request-point location/series/observations → hourly AQI and component stage → daily coverage → monthly/yearly sufficient statistics → dimensions and analytical/quality/regulatory facts → validated publication. CAMS geography/weights and source identities are separate. The schema remains ten Silver tables and eighteen Gold data tables, with eight dimensions and nine analytical facts.

Legacy migration requires frozen evidence for every retained source-file/run/slot/metric identity, including quarantined predecessor evidence and empty reporting days. Reusing an identical payload at another hour does not satisfy that proof. Missing inventory rejects before Silver replacement. The migration removes old materialized identities across all dependent facts/stages, recomputes complete retained history and periods, and replaces dimensional identities before atomic publication. Immutable raw files, change-event history and old pinned publications are retained. Readers never observe intermediate working heads.

<!-- location-final-verification -->

Provider native component revisions use `identity(overall_revision_id, metric)`. Their logical observation/point identities are unchanged and independent of execution batch. Retained Spark UTC clocks are normalized before component matching, including quarantine template replacement. Current readiness uses both source-specific availability scopes when present; superseded combined acquisition metadata remains in the immutable publication inputs. See the source identity contract above.

## Current source retention

The active checksum checkpoint is `reports/acceptance/landing-source-checkpoint-no-api.json`.
Landing retains CAMS, WAQI historical CSV, emissions and geography. API captures
were deliberately removed from Landing; new finalized API runs are acquired from
Supabase by the daily DAG. Do not claim the old API history is locally retained
or guaranteed to be recoverable. This does not alter sampling-point identities,
scientific methods or the Bronze → Silver → Gold → Publication contract.
