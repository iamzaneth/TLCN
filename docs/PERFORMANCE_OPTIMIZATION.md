# Dashboard performance and history scalability

## Reference environment

Baseline `bbc75c8` is the original `refactor/ui-redesign` head. Work was measured on the same host with the Intel Core i5-13500HX, 20 logical CPUs, 15 GiB RAM, Chrome, Python 3.12, React 19 production bundles, Trino 476, Spark 3.5.4, Iceberg 1.7.1, and a local MinIO and Nessie deployment. Trino used one node, a 2 GiB JVM heap, and a 1 GiB per-query node limit. Other local services shared the machine. Treat tail latency on this host as environment-specific.

Cold API runs cleared the application result caches. Cold SQL runs bypassed the result cache and still shared Trino and operating-system metadata and object caches. Warm runs used the existing process caches. A cold server restart, a cleared object-store cache, and production identities were outside these measurements. Percentiles use nearest rank. The report labels the sample counts for each workload. Payload sizes below are in decimal bytes.

## Bottlenecks and implementation

1. **Whole-history availability scans.** The default dashboard took 1,968 ms and returned 4,042,980 decoded bytes for 5,474 trend rows. Its hourly minimum/maximum query processed 1,193,032 rows and 49,644,805 bytes. Spark now attaches exact bounds for each province series and grain to publication validation metadata, keyed by fact and series snapshot IDs. The API reads that metadata from the same validated Gold fact and dimension snapshots and retains a SQL fallback for older publications. New publications also project source availability into the validation envelope, so the registry can skip transferring full ingestion inputs. A Spark read-only run reproduced the bounds for all 34 CAMS provinces in each of the four grains.
2. **National payload reused where the consumer needed one province.** A February national daily result contained 952 rows and 741,130 decoded bytes. The same period for Hà Nội contained 28 rows and 26,351 bytes. A one-metric reference query was 7,333 bytes in the same probe. Province changes now request a scoped detail result and use a separate national map snapshot. Metrics that drive multiple cards remain client-side switches over the scoped result. A comparison that needs a new location or period requests its selected metric. Existing national observation rows remain available in the dashboard.
3. **Time filtering mixed calendar and hourly files.** The native monthly API metric statement read 66,022,788 physical bytes for the fixed one-year window. Granularity is a pruning key on each serving fact. The schema now partitions the three verified serving facts by month and grain. The staging mart keeps its previous layout. The explicit migration rewrites files and manifests, validates exact multiset equality, and uses the existing publication fence. Monthly and yearly reads continue to use the canonical Gold aggregates.
4. **Repeated serialization and rendering.** Dashboard responses reuse immutable JSON, weak validators, and a cached gzip representation. A conditional hit skips body serialization and compression. The browser estimates retained size from the decoded text and reuses the previous estimate on 304. Closed observation tools defer table construction and prepare CSV rows only on export. Closed comparison tools suspend their network effects.
5. **Hidden workspaces.** The route URL history stores 32 lightweight entries. The renderer keeps at most five primary workspace trees and the latest other route. Previously, up to twelve arbitrary screens could stay mounted. Hidden Leaflet maps keep their viewport with global pointer, keyboard and resize effects paused where applicable. Live timestamp subscribers disconnect while inactive. Workspace root chunks may preload from a role-eligible navigation link on hover or focus, with reduced-data connections excluded.
6. **History browsing and export.** New cursors use the last timestamp and series ID and bind the publication and all filters. Timestamp lower bounds support partition pruning. Previously issued OFFSET cursors remain readable while every newly issued cursor uses the stable key. The existing provider table uses returned cursors, and component pages look up AQI only over the page's timestamp interval. The dashboard observation table reuses the bounded visualization result. The separate `GET /api/history/series/export` streams the exact public Gold series query with explicit dates, publication ID, and quality columns. It allows one concurrent export per API worker and closes the Trino statement on a disconnect or deadline.

| Existing data product | Active data files | Median file size | Fact records |
| --- | ---: | ---: | ---: |
| `fact_aqi_hourly` | 77 | 4,880,349 B | 596,496 |
| `fact_aqi_daily` | 227 | 7,538 B | 54,579 |
| `fact_aqi_period` | 15 | 6,746 B | 2,129 |
| `stg_metric_period` | 306 | 43,573 B | 13,865,506 |

These are Iceberg data-file metadata counts on the reference publication. Trino's processed-row counters can include more than fact records because joins and other operators contribute to the query totals. The benchmark separately records physical input bytes, planning, elapsed and CPU milliseconds, splits, and Trino peak memory.

## Cache and authorization

The API verifies the current Supabase identity and role before a protected response or 304. The browser shares concurrent protected reads and their parsed data when the server confirms the ETag. An identity, token, or role change invalidates its protected cache and aborts pending reads. The current project has no acknowledged permission-change feed, so time-based reuse of completed protected authorizations would add a revocation window. This optimization preserves per-request validation.

Published public reads use a five-second browser memory freshness window. The backend revalidates the registry on its existing five-second cadence and keys cached results to the resolved immutable publication. Live reads retain their separate freshness, reconciliation and polling behavior. Realtime withdrawal notification is outside the current registry contract. A change can take up to the registry freshness window to reach a backend reader, and an already fetched public result can remain fresh for its browser window. A protected server result always passes the per-request identity and role checks.

The existing caches already coalesce identical expensive work. Result caps, entry caps and byte budgets remain in place. The historical workloads use snapshot-pinned Iceberg with fewer bytes and round trips. The measured calendar-grain scan reduction and bounded Expert latency supported keeping Trino. A derived database would add synchronization, versioning, and operational work. No serving-database comparison was executed. Redis was unnecessary for the measured single-worker workload.

## End-to-end measurements

| Matched Chromium workload | Baseline p95 (ms) | Optimized p95 (ms) |
| --- | ---: | ---: |
| Cold historical workspace | 810.5 | 834.3 |
| Cold Expert workspace | 820.8 | 827.9 |
| Cold Admin workspace | 829.8 | 829.6 |
| Warm historical workspace | 148.6 | 92.5 |
| Warm Expert workspace | 78.9 | 56.0 |
| Warm Admin workspace | 106.8 | 85.6 |
| Warm User workspace | 138.5 | 102.1 |
| Cached province change | 153.6 | 138.8 |
| Cached metric change | 152.2 | 138.1 |

Cold navigation rows are individual first visits. Warm navigation has eleven visits per role. Cached filter rows have 24 actions per filter, timed from opening the selector through the correct chart paint. In the optimized build, p95 from the actual selection click to correct data was below 65 ms. The two cached filters made zero dashboard requests during the final run. Historical and Expert data were already visible when measurement finished. Protected workspace browser timing used the fixture profile and real conditional dashboard payloads. Supabase round trips are outside that browser measurement.

| HTTP workload | Baseline p50 / p95 / p99 (ms) | Optimized p50 / p95 / p99 (ms) |
| --- | ---: | ---: |
| Default gzip, warm HTTP 200 | 180.5 / 185.2 / 189.5 | 20.8 / 22.5 / 22.5 |
| Default conditional HTTP 304 | 11.8 / 12.5 / 12.8 | 10.1 / 13.0 / 126.9 |
| One day gzip, warm HTTP 200 | 37.4 / 38.3 / 293.8 | 11.9 / 12.4 / 12.5 |
| One day conditional HTTP 304 | 10.3 / 10.7 / 64.3 | 10.3 / 10.8 / 11.4 |

The warm HTTP runs used 24 requests per case. The unchanged full compatibility response was 4,042,980 decoded bytes. The first optimized gzip body used 1,183,535 wire bytes versus 1,105,402 before. This is a 7.1% larger legacy wire payload at the selected gzip level, with substantially lower repeated compression CPU. The optimized national snapshot was about 37 KB decoded and 11 KB transferred. The scoped daily detail was 26 KB decoded and 9 KB transferred. For equal calendar scopes, reuse of the already displayed small national result also avoids the scope request.

The same default URL ran cold at 1,103/1,172/1,237 ms p50/p95/p99 on the two-year grain fixture and 1,139/1,241/1,436 ms on the 20-year fixture. The earlier cold baseline was one 1,968 ms observation on the canonical publication, so it is a point of comparison rather than a baseline percentile. Fixed default queries scanned 5.66 MB at both scales. The default URL still returns about 4.04 MB decoded for compatibility. Warm p95 was 20 and 19 ms at 2 and 20 years, respectively.

On the 20-year fixture, 40 Chromium parsing samples per payload gave 8.3 ms p95 for a 4.04 MB compatibility response and 0.1 ms p95 each for the 35.3 KB map snapshot and 26.2 KB province payload. A single measurement of reading and decoding the body took 21.8, 0.3 and 0.5 ms respectively.

| Browser after repeated detail visits | Baseline | Optimized |
| --- | ---: | ---: |
| Maximum mounted route interiors | 12 | 5 |
| Peak sampled JS heap after forced GC | 69.3 MB | 68.8 MB |
| DOM nodes at final historical return | 2,599 | 7,545 |
| JS event listeners at final historical return | 688 | 1,400 |

The final historical return took 379.0 ms before and 84.8 ms after the churn. The optimized app retained the primary workspaces and their data. Its final sampled heap was 67.7 MB, compared with 34.3 MB after the baseline evicted those primary workspace trees. This is the retained-state tradeoff. The bounded mount count limits continued growth with additional detail routes.

The cached full repository probe registered 30 payload hits and 6 misses across six workloads. The legacy warmed 304 path was already cheap. Bounded API runs still perform the required publication and scope checks before conditional responses.

## Isolated scalability benchmark

The reference publication is `95bfcb42596de9e01ac686c33e974f50415a80f2580f7ab76062d0f9802275b3`. The benchmark keeps the original publication’s pinned Gold dimensions and substitutes private snapshots for each of the three AQI facts and three measurement facts. The production repository still builds its three-way union, checks verified units, joins the real dimensions, scopes by source, series, method, province and time, and applies the normal eligibility and aggregation rules. API traces record the referenced tables and Trino query IDs. Fixture authorization and the in-memory fixture publication lookup exclude remote authentication and registry latency.

The private data starts with exact 2024 and 2025 rows. Earlier years are shifted copies of 2025, preserving series, values, units, eligibility, and the year’s missing-data patterns. Synthetic leap years preserve the seed’s counts and can have one missing calendar day. Fixed-scope requests all read the same 2025 observations. The original AQI and verified-union checkpoints survived the restart. The benchmark added the native fact fixtures without rebuilding those checkpoints.

### Native facts with month-only partitions

Each cell is p50/p95/p99 in milliseconds. There were 20 cold and 20 warm samples per workload and scale, plus seven batches of three concurrent identical requests. Cold runs cleared the application caches. Warm CSV repeats still query Trino. Export admission remains one slot per process.

| API workload | 2y cold | 5y cold | 10y cold | 20y cold | Cold p95 change | 20y warm | 20y concurrent |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Latest national map | 292.7/347.8/425.1 | 298.2/352.9/357.0 | 323.4/379.2/380.2 | 312.0/417.3/866.1 | +20.0% | 6.6/7.6/7.9 | 335.6/379.4/379.7 |
| One day hourly | 373.4/440.4/456.5 | 427.8/459.6/474.4 | 464.4/523.5/524.6 | 473.8/502.1/553.3 | +14.0% | 7.9/8.4/8.4 | 474.3/522.2/523.2 |
| One month daily | 391.1/438.8/445.2 | 431.3/485.4/498.0 | 459.2/526.9/541.2 | 490.3/547.4/561.4 | +24.7% | 9.3/10.4/10.6 | 509.5/579.7/580.5 |
| One year monthly | 354.8/379.5/387.9 | 386.1/419.8/438.0 | 446.6/495.4/820.3 | 490.3/917.5/1032.4 | +141.7% | 7.9/9.2/9.2 | 511.1/892.1/892.7 |
| National yearly overview | 240.8/282.2/283.9 | 294.3/322.1/340.5 | 316.4/357.2/366.5 | 335.0/363.1/364.4 | +28.7% | 6.1/6.6/7.2 | 350.2/373.9/374.0 |
| Full-history yearly overview | 264.0/343.4/638.0 | 315.2/371.6/390.1 | 374.4/414.1/429.8 | 446.2/485.8/520.3 | Scope grows | 8.1/9.0/9.4 | 473.6/491.7/492.1 |
| Selected province | 254.0/294.3/295.8 | 297.8/342.3/352.3 | 322.1/362.7/366.8 | 357.0/380.1/387.8 | +29.1% | 6.9/7.9/8.0 | 373.1/395.8/396.2 |
| Selected metric | 244.3/271.5/276.9 | 286.3/322.5/326.8 | 322.2/347.8/368.8 | 347.6/371.2/375.5 | +36.7% | 7.5/8.1/8.3 | 357.7/420.3/420.6 |
| Exact Expert, fixed months | 270.2/308.9/311.2 | 315.2/374.7/375.3 | 389.3/419.4/427.3 | 357.8/439.0/983.4 | +42.1% | 3.3/3.8/3.9 | 360.0/416.2/416.3 |
| Exact Expert, full monthly history | 296.7/337.9/374.2 | 419.7/481.4/537.8 | 1421.9/1918.5/1978.6 | 3173.4/3760.0/4007.0 | Scope grows | 3.5/4.0/4.0 | 1853.5/2307.8/2307.9 |
| First page, 50 rows | 104.7/126.6/141.2 | 114.0/132.2/137.6 | 131.2/154.9/168.9 | 126.1/145.4/148.1 | +14.9% | 4.3/5.6/5.6 | 132.9/158.7/159.4 |
| Next keyset page | 111.6/143.1/156.4 | 122.9/150.5/151.1 | 133.2/162.0/170.3 | 128.3/142.8/145.6 | -0.2% | 6.3/7.9/8.4 | 141.4/158.4/158.9 |
| CSV, one year | 268.2/305.5/326.7 | 287.2/327.4/354.3 | 321.2/351.5/354.2 | 315.6/364.3/376.1 | +19.2% | 321.4/377.2/378.9 | — |

The native month-only run had zero failed API samples. Several fixed workloads missed the 20% p95 target. The 20-year monthly request had a 490 ms median and 917 ms p95. Its metric statement scanned the same 66,022,788 bytes at both scales. Median metric planning rose from about 68 to 140 ms in the representative median requests. The 20-year tail sample spent 719 ms in the metric statement while using 292 ms of Trino CPU. A startup overlap with the independent Spark rehearsal produced a 2-second two-year concurrent full-history overview outlier. The recorded percentiles include these samples.

| Native workload | Physical bytes at 2y / 20y | Processed rows at 20y | 20y decoded / transferred bytes | 20y Trino CPU p50 | Peak query memory |
| --- | ---: | ---: | ---: | ---: | ---: |
| Latest national map | 5,780,056 / 5,780,056 | 595,607 | 35,307 / 11,158 | 42 ms | 767,884 B |
| One day hourly | 5,319,949 / 5,319,949 | 566,248 | 632,060 / 190,111 | 102 ms | 7,525,041 B |
| One month daily | 11,617,361 / 11,617,361 | 1,122,178 | 739,244 / 223,196 | 144 ms | 7,482,003 B |
| One year monthly | 66,061,584 / 66,061,584 | 6,422,258 | 349,781 / 112,096 | 292 ms | 2,639,077 B |
| Selected province | 11,597,743 / 11,597,743 | 1,122,008 | 26,181 / 8,615 | 85 ms | 9,489,573 B |
| Selected metric | 6,687,635 / 6,687,635 | 605,820 | 7,163 / 1,835 | 50 ms | 2,627,062 B |
| Exact Expert, fixed months | 34,452,442 / 34,452,442 | 3,344,499 | 23,396 / 4,898 | 142 ms | 2,263,688 B |
| Exact Expert, full monthly history | 68,325,880 / 668,404,721 | 66,885,037 | 147,038 / 13,954 | 2478 ms | 10,412,376 B |
| First page, 50 rows | 776,514 / 776,514 | 2,280 | 43,101 / 3,431 | 11 ms | 1,005,427 B |
| Next keyset page | 776,514 / 776,514 | 2,224 | 43,083 / 3,428 | 11 ms | 833,680 B |

The statement protocol reports physical bytes and processed rows. The latter include joins and filter processing. Cold fixed scopes kept physical bytes constant across the 2- and 20-year fixtures. Full-history Expert reads on the month-only files grew from roughly 68 MB to 668 MB for the metric statement and reached 3.76 seconds at p95. This is an exact analytical workload whose requested scope grows.

### Superseded measurements

The earlier 56.7 MB to 0.33 MB layout experiment queried the staging metric mart. The earlier 392 ms map, 349 ms province trend, and 147 ms first page came from the earlier fixture run. These measurements are retained as development history. The native tables and traces above replace that evidence for the production serving query.

### Native facts with month-and-grain partitions

The same production endpoint and native fact joins were rerun after rewriting all three private metric facts. The four scales held 13.72, 34.26, 68.50 and 136.98 million measurement rows, respectively. Each table and scale retained its exact pre-rewrite row count. Each fixed query used the same 2025 observations and read identical physical bytes at all four scales. All samples completed successfully.

Each cell is p50/p95/p99 in milliseconds. This first pass ran 20 cold and 20 warm requests per workload and seven batches of three identical requests. It ran the scales sequentially. The separate alternating run below controls for time-varying Trino load.

| API workload | 2y cold | 5y cold | 10y cold | 20y cold | 20y warm | 20y concurrent |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Latest national map | 258.1/324.6/404.7 | 275.2/338.7/399.7 | 280.7/332.3/361.7 | 323.4/452.7/879.2 | 6.1/7.2/7.2 | 335.0/366.1/366.5 |
| One day hourly | 333.2/372.7/402.9 | 392.9/434.6/441.4 | 399.1/449.9/457.7 | 451.1/475.0/476.4 | 8.9/10.0/10.1 | 489.4/515.3/516.9 |
| One month daily | 354.4/397.0/404.0 | 413.2/459.9/462.9 | 430.5/505.4/532.5 | 495.3/514.2/523.6 | 9.9/10.6/11.4 | 504.7/531.6/531.7 |
| One year monthly | 276.6/304.2/334.6 | 322.4/361.4/367.2 | 335.1/367.7/395.0 | 389.4/438.0/462.3 | 7.7/9.4/10.3 | 405.7/459.2/459.6 |
| National yearly overview | 232.9/309.2/652.5 | 273.5/315.2/328.2 | 277.3/312.8/319.7 | 336.5/359.3/394.8 | 7.6/8.5/9.8 | 368.1/417.2/417.6 |
| Full-history yearly overview | 228.8/256.4/287.2 | 296.4/331.9/336.8 | 338.2/398.7/399.7 | 457.5/478.4/479.0 | 8.3/9.1/10.0 | 466.3/494.2/494.6 |
| Selected province | 225.0/269.8/281.2 | 289.2/341.9/348.2 | 305.8/350.3/354.8 | 348.4/391.1/905.4 | 6.4/7.5/7.9 | 355.3/382.2/382.6 |
| Selected metric | 230.4/267.0/271.7 | 283.3/344.3/353.9 | 302.2/341.9/354.4 | 350.6/364.7/374.3 | 7.6/8.6/9.5 | 360.5/394.3/394.8 |
| Exact Expert, fixed months | 225.5/274.8/279.7 | 265.8/329.0/336.1 | 301.7/334.4/340.9 | 331.0/376.8/379.5 | 3.2/3.9/4.0 | 338.6/353.6/353.9 |
| Exact Expert, full monthly history | 225.1/259.6/264.9 | 285.5/327.7/338.2 | 350.1/404.2/409.2 | 439.9/592.6/1074.2 | 3.4/4.1/4.5 | 455.4/476.8/477.4 |

The one-year monthly dashboard’s p95 went from 917.5 ms on the month-only files to 438.0 ms after partitioning by grain. The 20-year full-history exact Expert input fell from a 668.4 MB physical scan and 3,760 ms p95 to a 6.53 MB scan and 593 ms p95. Missing periods and exact monthly input semantics were preserved. The bounded request CPU and peak query memory are Trino diagnostic counters.

| Workload | 2y physical bytes | 20y physical bytes | 20y processed rows | 20y planning / elapsed p50 | 20y CPU p50 | 20y peak query memory | 20y decoded / wire |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Latest national map | 5,657,934 | 5,657,934 | 577,400 | 169 / 304 ms | 42 ms | 767,884 B | 35,307 / 11,159 B |
| One day hourly | 5,180,645 | 5,180,645 | 544,556 | 168 / 352 ms | 102 ms | 3,936,701 B | 632,060 / 190,130 B |
| One month daily | 2,622,297 | 2,622,297 | 69,706 | 190 / 380 ms | 100 ms | 4,721,440 B | 739,244 / 219,002 B |
| One year monthly | 660,976 | 660,976 | 19,269 | 184 / 334 ms | 72 ms | 3,097,303 B | 349,781 / 110,001 B |
| National yearly overview | 116,714 | 116,714 | 2,367 | 189 / 315 ms | 29 ms | 767,828 B | 60,057 / 13,606 B |
| Full-history yearly overview | 176,654 | 1,253,268 | 41,988 | 194 / 372 ms | 120 ms | 4,654,671 B | 570,375 / 40,560 B |
| Selected province | 2,602,679 | 2,602,679 | 69,536 | 197 / 328 ms | 35 ms | 4,715,761 B | 26,181 / 8,626 B |
| Selected metric | 1,765,754 | 1,765,754 | 27,276 | 198 / 330 ms | 26 ms | 902,193 B | 7,163 / 1,835 B |
| Exact Expert, fixed months | 380,236 | 380,236 | 6,523 | 187 / 311 ms | 39 ms | 858,972 B | 23,396 / 4,897 B |
| Exact Expert, full monthly history | 703,880 | 6,525,208 | 127,014 | 201 / 386 ms | 256 ms | 3,205,353 B | 147,038 / 13,955 B |

The alternating SQL A/B used year 2025 data from the three native tables and compared exact calendar rows in both directions using `EXCEPT ALL`. It isolates the physical layout from frontend and HTTP changes.

The monthly PM2.5 replay read 34,331,216 bytes and 94.9 ms p95 with month-only files and 274,791 bytes and 41.5 ms p95 with month-and-grain files in 20 alternated trials per layout.

### Cold requests with alternating scale order

This pass alternated scale order after every round of the same workload, with 24 cold samples per scale. It recorded zero failures. Each latency cell reports p50/p95/p99 in milliseconds. Warm and concurrent results are shown above.

| API workload | 2y | 5y | 10y | 20y | 2y to 20y p95 change |
| --- | ---: | ---: | ---: | ---: | ---: |
| Latest national map | 225.8/263.9/280.9 | 268.2/296.1/310.9 | 273.7/313.9/320.6 | 270.2/302.3/306.7 | +14.5% |
| One day hourly | 341.0/386.5/386.5 | 391.9/423.4/439.2 | 394.1/432.5/444.2 | 389.3/450.5/458.2 | +16.6% |
| One month daily | 352.8/406.5/407.3 | 416.4/459.1/472.9 | 413.9/445.9/494.4 | 421.6/449.3/492.9 | +10.5% |
| One year monthly | 295.7/330.8/335.7 | 337.5/373.9/375.9 | 332.3/368.2/371.2 | 335.1/367.1/385.8 | +11.0% |
| National yearly overview | 237.3/279.2/279.5 | 272.6/318.1/320.1 | 272.6/311.8/317.9 | 273.4/339.2/344.3 | +21.5% |
| Selected province | 245.2/289.3/293.5 | 286.6/306.8/326.8 | 288.7/333.5/335.0 | 310.5/354.0/362.8 | +22.4% |
| Selected metric | 226.3/282.6/314.7 | 292.6/349.4/371.9 | 293.7/347.2/370.0 | 297.2/323.3/349.4 | +14.4% |
| Exact Expert, fixed months | 244.6/306.4/319.8 | 289.4/325.5/336.3 | 285.4/344.1/345.4 | 278.8/351.9/357.1 | +14.8% |
| First history page | 115.7/149.3/157.2 | 127.0/158.9/161.9 | 124.1/167.7/185.3 | 126.4/144.1/161.3 | -3.5% |
| Next history page | 120.2/154.6/156.3 | 138.5/176.1/176.3 | 132.6/165.6/170.5 | 133.0/158.2/180.2 | +2.3% |

Eight of ten bounded requests met the 20% p95 growth target. The selected-province request grew by 22.4% to 354 ms and the fixed national yearly overview by 21.5% to 339 ms. All ten were within their absolute API latency budgets. The fixed requests kept the same input bytes and processed rows. The sequential run remains useful for displaying cold tails under changing service conditions.

At 20 years each warm workload served 20 of 20 responses with no fact statement. Each three-client cold batch ran one set of fact queries. Across the eight dashboard workloads, that was 160 warm payload hits, 216 payload misses and 112 coalesced requests. The Expert cache also suppressed fact statements in 40 warm and 28 duplicate concurrent requests. These counts cover the fixture application caches and exclude the publication and identity lookups.

A follow-up reorganized only Iceberg manifests on the six private 20-year tables. Data-file count, byte size and record count stayed identical. In 30 randomized rounds per workload and layout, the national yearly p95 was 321 ms at 2 years, 409 ms at 20 years before manifest reorganization, and 365 ms after. The selected-province p95 was 315, 383 and 388 ms respectively. The follow-up reached the 20% target for the national yearly overview and continued to miss it for the province workload. Median total planning across its queries was 155 ms at 2 years and 188–195 ms at 20 years. This test supported reorganizing manifests as part of the existing metric-file migration. It did not support adding frequent compaction of all AQI tables or a second serving database.

A separate fixed request pinned CAMS, a Hà Nội series, the publication, method, applicability profile, compatibility, grain, dates, PM2.5 and temperature. It scanned 2,565,867 physical bytes and processed 45,395 rows at every scale, returning about 8.1 KB decoded. Its cold p50/p95/p99 was 308.8/355.8/391.3 ms at 2 years, 313.5/398.3/423.1 ms at 5, 309.4/416.6/469.0 ms at 10, and 313.7/366.2/442.6 ms at 20. Warm and concurrent p95 at 20 years were 7.7 and 377.8 ms. This series workload ran 20 cold and 20 warm samples and seven three-client batches per scale with no failures.

### Browser profiling against the native serving API

Chromium used a production React profiling build and fixture identity with real application queries over the grain-partitioned facts. Each scale included 20 cached province changes, 20 metric changes, 20 Expert tab changes, one explicit Expert analysis, one observation table open, and one direct province load. The test kept the complete province catalog and loaded the national snapshot independently of the selected-province data. Cached metric and province changes made zero backend requests. Expert analysis made one request with no duplicate. A direct provincial load read roughly 26 KB for detail and 36 KB for the national snapshot.

| Data ready (ms) or resource metric | 2y | 5y | 10y | 20y |
| --- | ---: | ---: | ---: | ---: |
| Province p95, selector open through paint | 155.1 | 154.8 | 152.7 | 156.0 |
| Metric p95, selector open through paint | 154.8 | 153.7 | 152.4 | 152.1 |
| Province p95, option click through paint | 64.9 | 65.2 | 65.1 | 64.6 |
| Metric p95, option click through paint | 64.8 | 64.7 | 64.5 | 64.7 |
| Warm Expert tab p95 | 85.7 | 88.0 | 86.6 | 86.1 |
| Expert analysis, one run | 834.3 | 844.6 | 835.4 | 821.2 |
| Direct province, one run | 892.4 | 898.0 | 894.9 | 880.2 |
| Peak sampled JS heap after GC (MB) | 28.4 | 28.4 | 28.4 | 28.4 |
| Longest warm React commit | 7.1 | 6.3 | 6.3 | 5.7 |
| Longest click-to-two-frames sample | 32.2 | 37.9 | 36.3 | 31.8 |
| Longest observed Event Timing interaction | 40.0 | 48.0 | 40.0 | 40.0 |

Chrome recorded no long tasks in the warmed interaction samples. At 20 years the median scripting and layout costs were 13.8/1.8 ms for the province change and 11.0/1.1 ms for a metric change. The two-frame measure proxies immediate feedback. Event Timing covers lab interactions. A field INP measurement requires real traffic. The direct navigation and analysis rows are single observations per scale.

### Large export and isolation

The ordered full daily AQI CSV for the 20-year fixture streamed 248,234 distinct rows in chronological and series-ID order. It returned the first decoded block in 232 ms and finished in 6.64 s in a run that deliberately paused briefly to overlap an interactive request. Compression reduced the transfer from 53.46 MB decoded to 3.00 MB. A concurrent dashboard query finished in 417 ms. Another export received HTTP 429 while the first held its slot. After disconnecting a second long export, a complete retry of a shorter export returned in 337 ms. A separate Trino client unit test verified DELETE of the unconsumed statement.

## Correctness and regressions

- Baseline and optimized legacy endpoints returned identical parsed responses for the default, one-day hourly and three-hourly, one-month daily, one-year monthly and yearly, and selected-province queries. All four native fixture scales matched eight real Gold API queries, including selected province with PM2.5 and temperature and the 34-province snapshots.
- Fourteen 73-row pages returned the same 952 ordered observations as a single bounded query. Integration probes covered invalid cursors, filter changes and publication mismatch. Unit cases covered timestamp ties, precise UTC, legacy cursor compatibility and provider fallback pagination.
- A complete one-year export contained 12,410 unique rows and 3,318,241 decoded CSV bytes. Every key, value, quality status and publication matched the paginated Gold series. A second 952-row check matched history keys, units, quality and values under identity and gzip encoding. Empty exports returned the CSV header. Missing and zero values were also covered by unit tests.
- All 68 verified yearly AQI rows agreed with eligible daily sum divided by valid days. The same Gold table, materialized sufficient statistics, date semantics, exact Expert quantiles and coverage policies remain in use. Changing visualization granularity does not change Expert methods. Regulatory facts, units and policies were left intact.
- Backend tests covered permission enforcement before conditional 304, model and regulatory behavior, pagination, export, map availability and response caches. Frontend tests covered route bounds, request coalescing, cancellation, a late aborted flight, and account and role changes.
- The final production build, type check, lint, 15 frontend cases, 34 backend cases, and both Chromium suites passed. The browser suites exercised all three workspaces across eight viewport sizes with aligned table headers and no page errors.
- The fixture-builder smoke test ran in the deployed Spark image against tiny private copies. Resume produced all 12 original checkpoint IDs. The checkpoint importer reproduced the full-scale manifest after comparing Iceberg record counts.

## Deployment, migration and rollback

Deploy the API and frontend using the regular services. Existing publications keep their current results through the compatibility fallback. The next successful activation writes the bounds index. No data table has to be republished immediately for the API to start.

New pollutant measurement, environmental measurement and pollutant IAQI facts use the month-and-grain partition spec. On an existing installation, first rehearse under a disposable catalog. Check available object storage headroom for a second set of data files alongside the active and rollback snapshots. Run the following through the existing CLI writer lease in a maintenance window.

```sh
python3 scripts/migrate_gold_layout.py --check
python3 scripts/migrate_gold_layout.py --apply
```

Record the previous publication ID. The job recovers the active working heads, evolves each serving fact partition spec, rewrites its data files and manifests, compares both ways with the old snapshot using `EXCEPT ALL`, and activates a new publication only on success. A failed or interrupted rewrite leaves the previous pointer readable. The regular writer recovery returns to the active pinned heads before another write. Keep files required by retained publications.

For rollback use the existing fenced restore command with the preceding ID. Older files are readable under Iceberg partition evolution.

```sh
python3 scripts/lakehouse_ops.py process -- --restore PRIOR_PUBLICATION_ID
```

The production partition spec, persisted facts and active publication were unchanged during benchmarks. The Spark availability audit was read-only. The grain layout experiment wrote only private benchmark tables. The private Spark publication rehearsal rewrote 6,000 pollutant, 6,000 environmental, and 48 IAQI rows with exact multiset equality. It verified an idempotent second invocation, the parent-pointer rollback, unchanged dashboard bounds and availability metadata, and recovery after an injected failure before pointer activation. A separate process test against a private writer-lock directory rejected competing claim, revoke and acquire operations and refused the stale owner after handover. The subsequent running-system migration is recorded below.

### Running Lakehouse deployment on 2026-12-11

The active publication moved from `95bfcb42596de9e01ac686c33e974f50415a80f2580f7ab76062d0f9802275b3` to `26430b7b75ac0c7c006a079b3aa8e3045b2c61dfd958e8a30ec74afe5b63d911`. The recorded preflight and baseline window started at 2026-12-11T11:34:22Z. The fenced migration started at 2026-12-11T11:41:59Z and completed at 2026-12-11T11:48:35Z, taking **6 minutes 36 seconds**. Preflight and baseline took 7 minutes 37 seconds from their recorded start.

Preflight confirmed that all 28 registered pins matched their working heads. The Airflow writer pool had one slot, no lease was active, and there were no pending writer runs or running Spark writers. The landing DAG was enabled and had no schedule. The daily Supabase DAG was already paused. Both settings were unchanged after deployment, and the CLI released its lease.

| Affected fact | Prior pin | Active pin | Rows before and after | Active files before → after | Active file bytes before → after |
| --- | ---: | ---: | ---: | ---: | ---: |
| `fact_pollutant_measurement` | 7600413704762275652 | 5298129886728793003 | 7,466,808 | 77 → 76 | 302,857,948 → 302,110,202 |
| `fact_environmental_measurement` | 5084083934087829232 | 1273819369287893096 | 6,222,340 | 77 → 76 | 253,232,489 → 252,440,516 |
| `fact_pollutant_iaqi` | 7137617682724937845 | 7226100079086122985 | 176,358 | 154 → 154 | 2,715,033 → 2,715,033 |

All 306 active files use spec 1, `months(period_start_utc), granularity`. Prior files used spec 0, `months(period_start_utc)`. The old-spec manifests in the active snapshots contain only deletion entries. Each fact has one live manifest under spec 1. Available storage on the MinIO backing filesystem was approximately 53.58 GB before and 52.99 GB immediately after. The previous snapshots and their files were retained.

| Phase (seconds) | Pollutant measurement | Environmental measurement | Pollutant IAQI |
| --- | ---: | ---: | ---: |
| Partition evolution | 0.120 | 0.027 | 0.022 |
| Data-file rewrite | 37.051 | 28.513 | 3.242 |
| Manifest rewrite | 0.042 | 0.015 | 0.015 |
| Bidirectional exact row comparison | 158.465 | 137.163 | 5.732 |

Publication metadata generation and activation took 5.885 seconds together. Iceberg recorded the registry commit at 11:48:29.575 UTC and the active-pointer commit at 11:48:30.199 UTC, 0.624 seconds later. The remaining command time includes lease acquisition and release, Spark startup, schema and ownership checks, and recovery checks. Sampled HTTP readiness, public dashboard requests and Trino remained available during the migration.

Spark verified both directions of `EXCEPT ALL` for each fact before activation. Post-deployment checks confirmed unchanged columns and types, row counts and 25 unaffected pins, including all Silver and AQI fact pins. No Bronze processing ran. Trino independently matched the bounds for all 34 CAMS province series at hourly, daily, monthly and yearly resolution. The new source availability key contains the same empty list as the legacy resolution of this publication. Old and new pins returned equal observation and national map values for the four tested scopes. Keyset paging matched across the pins, and 59 gzip-streamed CSV rows matched the paginated values, units, quality and chronological order.

### Running-system performance

The live HTTP check ran 13 requests per operation, using the first observation separately and the next 12 for warm p95. An already-cached baseline map responded in 13 ms on that first observation. The controlled cold check ran ten paired rounds against the retained and active canonical pins using the same current FastAPI code, with result caches cleared for each pair. Trino and storage caches remained warm. Cold p95 is the maximum in ten samples. The live HTTP path additionally includes the loopback network and running worker.

| Workload | Controlled cold p95 before → after (ms) | Live first hit before → after (ms) | Live warm p95 before → after (ms) | Decoded bytes before → after |
| --- | ---: | ---: | ---: | ---: |
| National snapshot | 1166.3 → 367.8 | 13.0 → 459.9 | 12.4 → 3.1 | 37,193 → 37,193 |
| Selected province | 584.7 → 354.6 | 523.1 → 315.2 | 11.2 → 3.1 | 26,351 → 26,351 |
| Selected PM2.5 | 542.4 → 357.6 | 172.9 → 181.7 | 15.3 → 1.6 | 7,333 → 7,333 |
| One-year monthly | 551.4 → 398.4 | 475.4 → 396.1 | 12.7 → 3.3 | 351,667 → 351,667 |
| National yearly | 508.0 → 329.7 | 373.2 → 271.5 | 13.3 → 2.3 | 61,943 → 61,943 |
| First history page | 244.5 → 197.1 | 159.0 → 131.5 | 15.5 → 6.8 | 45,822 → 45,822 |
| Next history page | — | 209.6 → 195.2 | 21.4 → 4.3 | 45,804 → 45,804 |

For one-year monthly data, wire size was 110,237 → 110,026 bytes with gzip. Dashboard validators returned an empty 304, and gzip refusal returned identity. In the controlled map test the exact bounds index removed a statement that had read 39.60 MB and processed 1,193,032 rows on the prior publication. The current map still issues its pinned observation queries.

Direct SQL ran ten times per scope per publication through Trino with the canonical verified metric union and dimension joins. The processed rows below are Trino operator counters. They can exceed fact records. The two-year Expert input is a read-only metric input query. Authenticated Expert end-to-end timings require a real authorized session.

| SQL workload | Physical bytes before → after | Processed rows before → after | Planning p50 before → after (ms) | Trino elapsed p50 before → after (ms) |
| --- | ---: | ---: | ---: | ---: |
| Selected province | 16,266,747 → 1,831,858 | 647,789 → 67,341 | 88 → 109 | 158 → 182 |
| Selected PM2.5 | 7,421,280 → 997,669 | 341,689 → 25,081 | 89 → 98 | 149 → 167 |
| One-year monthly | 39,534,626 → 618,227 | 1,511,850 → 18,094 | 88 → 86 | 175 → 167 |
| National yearly | 1,868,306 → 77,536 | 45,770 → 1,638 | 86 → 86 | 147 → 144 |
| Two-year Expert PM2.5 input SQL | 41,102,023 → 640,573 | 1,639,400 → 10,665 | 120 → 88 | 237 → 149 |

The monthly and yearly scans dropped substantially on the active tables. Isolated Trino execution for the province and metric requests was slower in this sample despite fewer bytes. The controlled HTTP requests were faster because both those requests also avoided a historical date-bounds query.

### Application cutover and remaining verification

The backend was restarted on port 8000 with its previous command and environment and reached historical readiness after 0.81 seconds. The documented Vite service on port 5173 was already serving current workspace code. Its proxy, live frontend and current production build were verified. MinIO, Nessie, PostgreSQL, Airflow, Trino and Spark stayed running.

Chromium through the live frontend verified the national map and selection of Hà Nội in 42.6 ms, an initial scoped province chart in 886.3 ms, and cached province resolution changes in 49.9–66.7 ms. These cached changes made no additional province data requests after the initial hourly and daily loads. Both anonymous Expert and Admin routes redirected to sign-in. Chromium reported no page errors.

The post-deployment run passed 34 backend tests, 15 frontend tests, type checking, ESLint, and the production build. No authorized Expert or Admin session was available for this run. Authenticated role switching, comparison screens, analytical tabs and regulatory screens on the live deployment remain unverified. The earlier isolated UI and scalability results remain separate evidence.

To roll back through the existing fenced operation, use `python3 scripts/lakehouse_ops.py process -- --restore 95bfcb42596de9e01ac686c33e974f50415a80f2580f7ab76062d0f9802275b3`. The previous publication is still independently readable. Deployment logs, exact pins, HTTP and SQL samples, and the execution checkpoint are under `reports/gold-layout-deployment/`.

### Reproduce

```sh
backend/.venv/bin/python scripts/benchmark_dashboard.py --schema perf_dashboard_reference \
  --build --checkpoints reports/dashboard-performance/source-pins.json

docker compose cp scripts/benchmark_dashboard_layout.py spark-master:/tmp/dashboard-layout.py
docker compose exec -T -e LAKEHOUSE_WRITER_LOCK_DIR= spark-master \
  /opt/spark/bin/spark-submit --master 'local[2]' \
  --driver-memory 3g /tmp/dashboard-layout.py --schema perf_dashboard_reference \
  --source-snapshots POLLUTANT_PIN ENVIRONMENTAL_PIN IAQI_PIN \
  > reports/dashboard-performance/layout-build.log 2>&1

backend/.venv/bin/python scripts/benchmark_dashboard.py --schema perf_dashboard_reference \
  --checkpoints reports/dashboard-performance/source-pins.json \
  --grain-build-log reports/dashboard-performance/layout-build.log \
  --grain-checkpoints reports/dashboard-performance/grain-pins.json

backend/.venv/bin/python scripts/benchmark_dashboard_api.py \
  --checkpoints reports/dashboard-performance/grain-pins.json \
  --output reports/dashboard-performance/grain-api.json --samples 20 --resume

backend/.venv/bin/python scripts/benchmark_dashboard_api.py \
  --checkpoints reports/dashboard-performance/grain-pins.json \
  --output reports/dashboard-performance/grain-paired.json --samples 24 --paired-cold --resume
```

Create the report directory first. Replace the pin arguments with the three 20-year snapshots from `source-pins.json` in pollutant measurement, environmental measurement and pollutant IAQI order. Both fixture builders support `--resume`. Preserve the previous checkpoint files. The fixture command clears the shared writer lock setting only inside this private process. The layout script requires a `perf_dashboard_` namespace. The SQL CLI also supports `--output` for direct SQL diagnostics and `--layout-output` for the small calendar A/B.

For browser scale profiling, build with `DASHBOARD_REACT_PROFILE=1`, serve the bundle using `benchmark_dashboard_api.py --serve 8027 --frontend PATH_TO_BUILD`, and run `frontend/tests/dashboard_performance.py --url http://127.0.0.1:8027 --fixture 20 --rounds 10 --output PATH_TO_JSON`. Repeat at 2, 5 and 10 years. The benchmark server uses fixture authorization and binds only to loopback.

References for the layout and retention design. [Trino Iceberg connector](https://trino.io/docs/current/connector/iceberg.html) · [Iceberg 1.7 Spark procedures](https://iceberg.apache.org/docs/1.7.2/spark-procedures/)

## Remaining limits

- The selected-province request continued to exceed the 20% relative p95 growth target in controlled runs, even though its absolute latency stayed under the 800 ms target and its physical scans stayed constant. The national yearly overview crossed the relative target depending on the manifest layout and test run. The fixed-scope target was therefore not uniformly achieved.
- Legacy publications without bounds still take the original availability path. The selected full national response remains a compatibility payload of about 4.04 MB decoded. Province details and snapshot maps are available without that full payload.
- Cold workspace paint includes lazy module loading and is around 0.8 seconds on this host. Warm role budgets were exercised with fixture authorization and the actual historical payloads. Production Supabase latency has yet to be measured.
- Visualization keeps explicit calendar resolution controls and existing hourly and daily request limits. Monthly and yearly views support long scopes. Automatic resolution and display downsampling were deferred to preserve the existing resolution, peak and missing-data behavior. The full exact CSV is an API workflow and the existing dashboard CSV action continues to export the displayed data.

## Durable checkpoint

The saved checkpoints are `reports/dashboard-performance/checkpoints.json` and `grain-checkpoints.json`. Native and grain API samples, paired runs, exact-row verification, Spark private publication rehearsal, full export measurements and browser logs live beside them. The native data can be reused with `--checkpoints` and API cases with `--resume`. The grain copy emits each committed snapshot to `grain-build.log`. Records from an interrupted run are separate from a completed result. The final read-only registry check of the isolated benchmark matched the original canonical publication ID. The later running-system deployment uses a new publication, recorded in the deployment section.
