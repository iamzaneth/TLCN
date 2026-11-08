# Live monitoring and published history

`/user` and `/admin` now default to **Live Monitoring**. Use `?mode=historical`
for the original Gold dashboard. Existing URLs containing Gold selectors (source,
timeline, compatibility, dates, resolution, method or series) still open history
unless `mode=live` is explicit. Mode changes preserve those selectors, independent
`live_*` filters, browser history, and mounted dashboard state. Province detail
routes retain their existing behavior. Hidden maps keep their Leaflet instances;
`ResizeObserver` ignores zero-sized containers and invalidates them when visible.

Public UI copy stays concise: it presents source, measurements, freshness and
user-relevant interpretation. Filtering rules, coordinate validation, polygon
checks, publication scope and pipeline details belong in this technical guide,
not in hover previews, popups, panels or loading messages. Province selection
passes the complete location list to the province history panel so it can find
the representative point even when the visible station list is filtered.

## Data paths and isolation

Live reads the existing Supabase `collection_runs`, `waqi_stations`,
`waqi_snapshots`, `api_ninjas_locations`, and `api_ninjas_snapshots` tables via
read-only PostgreSQL transactions. Connection and statement deadlines are separate
from Trino. Worker-local validated generations serve reads immediately while
revision checks and revalidation run in the background. There is no Gold/mock
fallback. See the cache lifecycle below.

The audited `latest_waqi_by_station` and `latest_api_ninjas_by_province` views
exist, but omit validation/provenance fields and order by collector schedule.
They are retained unchanged. The new lateral queries use the same base tables:

* Eligible runs: `succeeded`/`partial`, matching source, with manifest path and
  a 64-digit SHA-256. Eligible individual snapshots: `valid`/`partial` only.
* WAQI: actual observation time descending, NULL last; then collection time,
  scheduled time, attempt, run UUID and snapshot ID. Repeated observations take
  the latest correction. A newer collection of an older observation cannot move
  the displayed actual clock backwards. Latest collector snapshot/time remain
  separate fields, including an invalid latest collector record.
* API Ninjas: configured location identity; schedule, collection time, attempt,
  run and snapshot ID. This selects a city proxy, never a provincial average.

The operational tables do not retain immutable query coordinates on snapshots.
For correctness, the backend verifies the selected manifest against its SHA-256,
run/source/schedule, target identity, validation outcome, collection time, raw
path and payload digest. API Ninjas uses the query latitude/longitude captured in
that manifest. WAQI additionally verifies the stored raw payload's SHA-256,
`status`, requested UID vs `data.idx`, actual clock, and `data.city.geo`.
Private Storage reads use server credentials only. Responses include allowlisted
fields, never raw objects, private object paths/payload hashes, run errors or keys. Immutable
verified JSON is bounded in memory; failures have a short negative cache.
A cold map request therefore also requires authorized Supabase Storage access.

Historical CAMS APIs retain `GOLD_CHANNEL=air_quality`. The optional provider
history explorer calls explicit `/api/gold/provider/history*` routes using a
separate `provider_air_quality` repository. It uses the existing timeline
resolver, compatibility selection, source/series/method/profile filters, pinned
snapshots and cursor protocol. It never substitutes the latest release for a
timeline. Provider categories remain unset; no Gold unit, method, dataset or
publication policy changed. `supabase_daily_to_gold` remains scheduled at
`30 0 * * *` in `Asia/Ho_Chi_Minh`, processing the previous Vietnam calendar day.

## APIs

All Live response models are in `backend/app/schemas/live.py`.

| GET endpoint | Contract |
| --- | --- |
| `/api/live/status` | Availability, hourly cadence, notification publication configured; 503 when unavailable |
| `/api/live/locations` | Compact records, total/limit/offset, generation time; source, province, bbox, freshness, representation filters |
| `/api/live/locations/{id}` | Identity, verified coordinates, AQI, pollutants, source metadata, weather where available, three clocks, validation, attribution |
| `/api/live/locations/{id}/insights` | Rule-based source-aware interpretation; health category only for fresh valid WAQI AQI |
| `/api/live/locations/{id}/observations?limit=24` | Bounded operational snapshot history (1–168 snapshots), retaining duplicate collector clocks; not a published Gold series |
| `/api/admin/live/summary` | Read-only provider counts, latest run coverage, latest eligible completion, geographic diagnostics |
| `/api/gold/provider/history/catalog` | Separate published provider timeline catalogue, with no raw snapshot manifest |
| `/api/gold/provider/history` | Existing Gold history contract with explicit provider channel and selectors |

IDs are `waqi:<source_uid>` and `api_ninjas:<location_key>`. Locations allow
1–1000 rows per page, up to 1000 configured targets per provider (overflow fails
closed). Bbox is `west,south,east,north`, EPSG:4326. Invalid coordinates and
mismatches stay diagnostic records; bbox and province layers exclude them.
Location snapshots use private conditional caching (`ETag`, `Cache-Control:
private, no-cache`); other Live routes use `no-store`. Missing locations return
404, invalid filters 422, source failures sanitized 503. `/admin` has no new
identity or privileged capabilities: its diagnostics contain only public-read
measurement metadata/counts, and no mutation endpoints.

User detail panels explain the six common pollutants from local Vietnamese
content with WHO references. Insights use the published WAQI/US EPA scale only
for fresh, valid WAQI readings; API Ninjas retains the provider AQI without a
health category until its scale metadata is verified. Provider-dominant pollutant
is used only when the provider supplies it. WAQI station bulletins query the
published provider timeline for 7/30 calendar days; province CAMS bulletins are
kept separate and label the latest 7/30 observation-days scope explicitly.
Climate TRACE Public endpoints are documented in [emissions](emissions.md) and
read only source-point observations with their own coordinates from 2026 onward.

## Validated snapshot cache and latency

`backend/app/services/live/cache.py` owns two independent provider entries. A
published entry contains validated public detail models, in-memory operational
row references for lazy history, source revision fingerprint, generation hash,
and indexes by identity, province and representation. A short lock protects
publication/index replacement; PostgreSQL, Storage, verification and geometry
work run outside it. There is one refresh flight per provider, with up to six
bounded projection workers. Warm User, Admin, map, detail and filter reads reuse
these generations. No Redis or additional database is involved.

States are `cold`, `loading`, `ready`, `refreshing`, `degraded`, `unavailable`.
A cold request waits at most `LIVE_CACHE_LOAD_TIMEOUT_SECONDS` (30 by default);
individual SQL/connect/Storage operations also have the existing 8-second
limits. Projection work stops scheduling new verifications after that refresh
budget. If either provider is already available, its generation remains usable.
Ready or refreshing generations are served immediately. Database errors retain
the previous generation; a transient new-object verification failure retains
only the previously verified reading for that identity, with explicit provenance.
Integrity failures still suppress invalid data. Failed checks back off 5, 10,
20… seconds, capped at 300; locks release on every error.

Cache retention is not a TTL: a last-known-good generation remains until replaced
or the worker exits. `LIVE_CACHE_SECONDS=300` is the fallback **revision-check**
interval. A lifespan task checks due entries every five seconds. Browser polling
still reconciles every 60 seconds. Public `refresh=true` requests only a lightweight
revision check, rate-limited per provider by `LIVE_REVISION_MIN_SECONDS=2`; they
cannot force a Storage scan. A deferred check is retained, rather than dropped
inside that rate limit. Without the optional notification table, full catalog
fallback is bounded to the 300-second interval, even under repeated public hints.

The revision token includes the ordered vector of each location UUID and version,
plus latest collection-run status/counts. It does **not** use only the maximum
sequence: different locations can commit in reverse allocation order. Unchanged
revisions skip the catalog and all private Storage/geometry work. Changed rows
are fingerprinted; identical validated rows reuse their projection. Coordinates,
declarations or immutable payload/manifest digests changing require validation
again. Boundary assets are immutable for a worker lifetime: restart the backend
when deploying a changed asset; its full hash invalidates saved generations.

The existing server relay calls cache invalidation before forwarding a validated
notification. Per-location versions deduplicate events; dirty counters and
single-flight serialization prevent an older refresh from racing a newer writer.
Bursts received during revision discovery share a load. A later event during
verification schedules another pass. After atomic publication (or cache health
change), SSE sends a `ready` reconciliation hint. It never fabricates an upstream
connection status. The browser follows `loading`/`refreshing`/deferred-check
metadata briefly (one second, at most 15 follow-ups) so direct mode and requests
that beat a refresh also converge; ordinary 60-second anti-entropy polling remains.
No Live event invalidates Gold.

`/api/live/locations` also includes safe pollutant/weather values, provider
coverage, geographic diagnostics and cache status for the same request snapshot.
Generation metadata, location rows and summary are captured under the same cache
read lock, preventing an ETag for a newer generation from labeling older rows.
Admin uses this shared result instead of a second summary fetch. The browser
shares one store and ETag, and sends `If-None-Match`; unchanged projections return
304. ETags include generation, cache health/pending state, filters and a 30-second
freshness bucket. The browser ages freshness independently on every refresh.
This is private revalidation, not public CDN caching. Expanded attribution and
bounded observation history remain lazy.

Optional `LIVE_CACHE_PATH` persists public detail fields and aggregate run
metadata only. The file has schema version 2, integrity checksum, database/schema
identity fingerprint and boundary hash. It is written through a unique 0600
temporary file, fsynced and atomically replaced; newly created directories are
0700. Corrupt, oversized, incompatible or invalid models are rejected. No raw
objects, operational rows, private paths or credentials are written. After restart
`persisted=true` identifies the restored generation while background revision
verification runs; original source clocks are preserved. Persistence is opt-in via `LIVE_CACHE_PATH`; choose a private worker-specific file. Do not share a cache file among workers. Each
worker otherwise checks authoritative revisions independently; multi-worker
load-balancer behavior has not been benchmarked here.

Safe cache diagnostics are included in `/api/live/status`, location snapshots and
Admin summary/UI: state, generation/revision fingerprint, counts, last attempt,
last successful verification, cache age, hit/miss/check/load/reuse counters,
refresh/query/verification durations and categorized errors. They contain no
raw exception text. Observation freshness is separate from verification/cache age.

Reproduce the read-only cloud benchmark (it makes no provider API requests):

```bash
PYTHONPATH=backend backend/.venv/bin/python scripts/benchmark_live_cache.py
```

It measures cold/warm/repeated/detail/check/outage/restart serving, counts actual
PostgreSQL connections/statements and Storage GETs, and saves ignored local
evidence. The outage branch injects a repository error around real cached data;
it does not disconnect the production database. Use `--output` to choose a report; the default overwrites
`reports/live/cache-benchmark.json` rather than accumulating per-run files.

## Map and source clocks

See [the current map contract](live-choropleth.md) for province proxies, independent
WAQI markers, Vietnam navigation limits, hover/touch panels and relative times.
The monochrome Natural Earth vector background is local; no terrain or street
provider is required. Historical continues to read published Gold.

## Geometry and scientific semantics

Both modes reuse `frontend/public/data/vietnam-provinces.geojson`. Its 36
features are 34 administrative parents plus two archipelago display features.
The backend groups by `parentProvinceCode` (otherwise `code`), retains names,
unions multipart coverage and uses Shapely `covers(Point(longitude, latitude))`.
Polygon holes remain holes; archipelagos inherit their parent province. Boundary
identity is the complete asset's SHA-256. Invalid geometries are made valid for
querying; the asset is not modified or simplified.

A single administrative hit is assigned; a matching declared code/name is valid.
A disagreement is flagged with both the declaration and spatial candidate,
without reassignment. Multiple parent hits are ambiguous and excluded. Invalid
coordinates and out-of-coverage points are excluded. There is **zero snapping or
coastal tolerance**: no arbitrary distance or degree-based remapping. Provider
coordinates remain intact. Leaflet receives `[latitude,longitude]`; GeoJSON and
Shapely receive longitude first.

WAQI `data.aqi` and pollutant IAQI remain provider indices. No concentrations are
inferred. `dominentpol` is interpreted as supplied by the provider. Source
validation errors suppress the corresponding values. Weather stays native and
is labeled accordingly; no unverified weather unit is invented.

API Ninjas' [unit contract](https://api-ninjas.com/api/airquality), checked during
implementation, specifies µg/m³ for all six concentrations including CO. Live
preserves the numeric values, exposes native and standard units explicitly,
and performs no conversion. Historical Silver/Gold concentration standardization
remains unchanged. Missing values are NULL/“—”, never zero.

Schemes remain `waqi-provider-reported-v1` / `api-ninjas-provider-reported-v1`,
with `station_reference` / `proxy_estimate`. WAQI markers use the source's
[display palette](https://aqicn.org/scale/). API Ninjas province proxies reuse the
same numeric display bands, preserving their own values and methodology with no
asserted equivalent health categories; there is no
API Ninjas station-marker layer. Clusters are neutral counts of WAQI stations.
See [the map contract](live-choropleth.md) for the exact color mapping. Historical
retains its Gold AQI method/color selection. Provider indices are not relabeled
VN_AQI. Admin sorting groups providers first; no province/national mean AQI is
calculated from Live records.

All API clocks are UTC-aware. UI clocks use `Asia/Ho_Chi_Minh`. WAQI freshness
uses observation time when present (default threshold 3 hours); its missing
actual clock is explicit. API Ninjas has no fabricated actual observation time:
freshness uses collection time (default threshold 2 hours). Future clocks beyond
5 minutes are invalid. Validation, unavailable, partial, fresh and stale states
remain distinct. Freshness also ages in the browser during an outage. An active
Realtime connection does not imply a fresh observation.

## Transactional notifications and browser recovery

Review `supabase/migrations/202611040001_live_notifications.sql` before applying.
It adds one physical `live_location_events` row per provider/target, with only
source, location UUID, text revision and change time. This is an invalidation
signal, not another latest-observation store. Transactional triggers:

1. Suppress snapshot notifications while a run is running/failed or lacks a
   completed manifest.
2. Notify affected identities when a run becomes eligible, including partial
   runs whose valid records were inserted earlier.
3. Notify late snapshot changes/deletions in eligible runs, run eligibility
   revocations, and configured target metadata changes.
4. Allocate per-entity monotonic revisions under conflict row locks; lock target
   sets in stable order when finalizing a run. Rollbacks publish no committed
   event. Unchanged finalization produces no new revision.

Only this minimal table is added to `supabase_realtime`. RLS permits anonymous
and authenticated SELECT, with no client writes or helper-function execution.
Existing operational table and view grants are preserved. Only the newly created
notification table is hardened. A separate permission audit is required before
changing existing consumers; this migration does not revoke their access.
Service-role collectors retain their grants. No raw table needs public Realtime
publication. The migration is idempotent, including trigger replacement and
publication membership checks.

The frontend has one `LiveStore` across dashboard consumers. In the currently
configured **relay** mode, FastAPI owns one authenticated Supabase WebSocket per
worker and forwards only `{source, location_id, version}` over same-origin
`GET /api/live/events` SSE. Authentication stays server-side. The browser never
receives a service-role key. The relay subscribes only to the fixed physical
notification table and filters/allowlists every forwarded record. No private
channel identity or administrator role is invented. A public publishable/anon key
is unnecessary for this selected delivery path.

The existing **direct** mode remains available when a legitimate browser-safe
key is supplied. Both transports feed the same shared store and authoritative
API reconciliation. The selected relay has been verified against actual
Supabase WAL, with no intercepted browser API responses.

The shared lifecycle
It starts the initial API request and subscription, then reconciles on
`SUBSCRIBED` to close the setup race. Notifications are validated and deduplicated
using per-identity BigInt revisions, coalesced over 500 ms, and followed by
an authoritative Live read. Events never directly supply UI measurements.
Requests serialize with trailing reconciliation, cancellation and version-aware
selected-detail requests. Gold requests are not invalidated.

Upstream socket/channel recovery uses capped exponential backoff up to 60 seconds;
reconnection always reconciles. A visible 60-second polling/anti-entropy interval
covers missing configuration, lost notifications, and freshness aging. Hidden
browser tabs suspend the channel; returning reconciles immediately. Browser
`online` events explicitly reconnect and refresh even if the old stream never
reported a close. An offline event preserves the snapshot and marks the connection
reconnecting. Native SSE uses a 5-second reconnect delay; the authenticated upstream
socket has exponential backoff. Leaving Live
unsubscribes; pending requests, observers, timers and listeners are cleaned up.
Maps remain mounted through record changes and mode switching. Clustering keeps
every identity, anchors to actual member coordinates, zooms on click and offers
a location list for points that remain coincident.

## Configuration and deployment

Examples: `backend/.env.live.example`, `frontend/.env.example`. FastAPI now
loads the repository-root `.env` as server defaults, without interpolating
credential values. Existing process environment always wins. `TLCN_ENV_FILE`
selects another trusted file; an explicitly empty value disables file loading.
No server secrets are exported to Vite or injected into its bundle.

Start the API with a bounded graceful shutdown for long-lived streams. The port
and cache path below are examples, not a description of an already running process:

```bash
LIVE_CACHE_PATH="$PWD/.local/live-cache.json" \
  backend/.venv/bin/python scripts/serve_api.py --port 8000
```

Use explicit `LIVE_DATABASE_URL` and a dedicated read-only DB role in production.
It needs SELECT on the five operational tables; PostgreSQL publication metadata
must be inspectable. Existing `AWS_CONNECTION_STRING` (including JDBC form) and
`AWS_SECRET_KEY` are server-only compatibility aliases. `LIVE_SUPABASE_URL`
can be derived from the existing pooler username if not explicit. For a packaged
backend without the frontend tree, deploy an identical copy of the boundary
asset and configure `LIVE_BOUNDARY_PATH`. A mismatched/absent asset must not be
replaced with another boundary version.

Deploy the reviewed migration with a privileged migration connection; do not
run it with the read-only application role:

```bash
psql "$SUPABASE_MIGRATION_DATABASE_URL" -v ON_ERROR_STOP=1 \
  -f supabase/migrations/202611040001_live_notifications.sql
```

The reviewed migration **has been applied to the configured cloud project**.
This command is for another deployment after project/permission review. It makes
additive schema changes, not synthetic provider writes. An owner-only backup was
saved under `.local/supabase-backups/`; keep it private and durable. The SQL is
idempotent and was successfully reapplied. Keep a schema/grant backup;
rollback requires restoring prior grants and removing the added triggers,
functions, publication membership, table and sequence through a reviewed change.

For the selected transport, set these **actual** frontend values in
`frontend/.env.local` (not merely the example file):

```dotenv
API_PROXY_TARGET=http://127.0.0.1:8000
VITE_LIVE_REALTIME_TRANSPORT=relay
VITE_SUPABASE_URL=https://YOUR_PROJECT.supabase.co
```

Set the actual project URL for your deployment. No public key is required
for relay mode. To choose direct mode instead, set
`VITE_LIVE_REALTIME_TRANSPORT=direct`, the matching project URL, and a legitimate
`VITE_SUPABASE_PUBLISHABLE_KEY`. Server/service-role
keys must never appear in Vite variables. Restart/rebuild Vite after changing
build-time configuration. SSE and API requests use the same origin, avoiding
cross-origin credentials or CORS dependencies. For production proxies, honor
`X-Accel-Buffering: no` and allow streaming responses.

SSE streams have a bounded five-minute lease and clients reconnect/reconcile.
Use `scripts/serve_api.py` (or Uvicorn `--timeout-graceful-shutdown 5`) when
reloading/restarting: an unbounded development shutdown can otherwise wait on
open notification streams. Ordinary data updates do not require a server reload or page reload.

```bash
npm --prefix frontend ci
npm --prefix frontend run build
PYTHONPATH=backend backend/.venv/bin/python scripts/audit_live_supabase.py --env-file .env
```

Test with a dedicated Supabase project before rollout: open Live, insert a valid
snapshot into a **test** running run, confirm no measurement update before
finalization, finalize with a valid manifest, verify the delivered notification
and matching UI coordinates/indices/clocks; repeat for Ninjas, mismatches,
retries, reconnect and mode switching. Do not write synthetic data to production.

## Verification and collector maintenance

Use [the verification guide](live-verification.md) for unit/E2E/operational suites,
isolated PostgreSQL checks and artifact retention. Routine runs print terminal
results and retain only failures; successful visual captures are opt-in.

Collector Edge source/deployment remains outside this repository. Review
`docs/supabase/README.md` before operational changes. Guarded audit/repair scripts
are listed in `scripts/README.md`; they default to read-only. Preserve private
backup, collection receipts and isolated-schema context. Do not invoke collectors
or change production data just to regenerate reports. Versioned query-point maintenance is described in
[the Supabase guide](../supabase/README.md#bảo-trì-điểm-đại-diện-api-ninjas).

## Reproducible real infrastructure/browser verification

`npm --prefix frontend run test:operational` tests the actual running User/Admin
and failure recovery without API interception. `--grep historical` checks real
Gold routes and province calendars. This is separate from the existing synthetic
regression suite.

For the real WAL/marker test, the guarded harness creates an isolated
`tlcn_live_test_*` schema in the same Supabase infrastructure. It copies real
provider snapshots and references their original verified private objects; it
writes no synthetic public measurements or new provider requests. Its server
setting cannot select arbitrary SQL schemas. Run three terminals:

```bash
# 1: prepare, then serve the isolated copy
PYTHONPATH=backend backend/.venv/bin/python scripts/live_cloud_integration.py prepare
PYTHONPATH=backend backend/.venv/bin/python scripts/live_cloud_integration.py serve
```

```bash
# 2: isolated frontend, independent of the actual :5173 dashboard
API_PROXY_TARGET=http://127.0.0.1:8013 VITE_LIVE_REALTIME_TRANSPORT=relay \
  npm --prefix frontend run dev -- --host 127.0.0.1 --port 5183 --strictPort
```

```bash
# 3: real API + SSE + Supabase WAL; no mocked responses
TLCN_RUN_CLOUD_ISOLATED_TEST=1 npm --prefix frontend run test:operational
# Before repeating the isolated update case, reset only its test copies:
PYTHONPATH=backend backend/.venv/bin/python scripts/live_cloud_integration.py reset
# After stopping isolated servers, remove only the guarded test schema:
PYTHONPATH=backend backend/.venv/bin/python scripts/live_cloud_integration.py cleanup
```

The isolated case proves no update from a running run, then receives actual WAL
notifications after finalization and verifies the selected marker's real newer
snapshot, stable map/marker containers and one page navigation. CDP records actual
EventSource messages. Optional attachments use the operational test output
directory; see the verification guide. Private context/receipts stay in `.local/`.
