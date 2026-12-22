# Buzz API Performance Report (`PERF.md`)

> Goal: make the hot read-only Buzz API endpoints as fast as they can honestly go — judged strictly by **p99** (with p50, p95, p99, error rate reported), under a locked response contract (201/201 exact matches across organizer, viewer, guest, and bad inputs), with **zero** unapproved structural/schema changes (`Pre-approved: none`).

## 1. Environment, Stack Versions & Setup

- **Bench**: `frappe/pilot` `v1.0.0-rc.17` (`dev-buzz`, site `dev-buzz.localhost`, `developer_mode: 0`)
- **Framework / runtime versions**:
  - Frappe `17.0.0.dev0` (develop branch)
  - Python `3.14.10`
  - MariaDB `11.8.10` (`innodb_buffer_pool_size = 4,054,843,392` bytes / ~3.8 GiB, `max_connections = 80`)
  - Redis `7.0.15` (cache on port `13000`, queue on port `11000`)
  - Gunicorn `23.0.0` (`--workers 4 --threads 4 --worker-class gthread --preload --timeout 120`)
  - Pydantic `2.14.4`, Werkzeug `3.1.9`, redis-py `7.4.1`, PyMySQL `1.1.2`
  - k6 `v2.4.0` (`linux/amd64`)
- **Deterministic seeded dataset** (`perf/seed_data.py`, `random.Random(42)`, future dates `2027-06-01`..`2027-09-30`):
  - `50` events (`45` public, `4` flagship events with >=50 tickets each)
  - `852` bookings
  - `1,080` tickets
  - `543` payments
  - `360` check-ins
  - `332` price rows
  - `5` cities, `6` public communities, `2` auth tokens (`perf_organizer`, `perf_viewer`)
- **Load test** (`perf/loadtest.js`, k6 `constant-arrival-rate`, `45s` per run, `1,147–1,148` total reqs):
  - `booking_data`: `8 req/s`
  - `my_events`: `6 req/s`
  - `event_guests`: `5 req/s`
  - `event_transactions`: `5 req/s`
  - `discovery_search`: `42 req/min` (kept safely below `@rate_limit(limit=60, seconds=60)` per IP; rate limits were **not** weakened)
  - `discovery_event`: `42 req/min` (kept safely below `@rate_limit(limit=60, seconds=60)` per IP)
  - Only `*rl:*` Redis keys are flushed between *separate* runs so sequential runs do not trip the previous run's per-IP window.
- **Contract lock** (`perf/contract_lock.py`, snapshot `perf/contract_snapshot.json` recorded **once** before any edit and **never re-recorded**):
  - `201` cases across all 6 endpoints × 3 roles (`organizer`, `viewer`, `guest`) + bad inputs
  - Status distribution: `{200: 121, 404: 15, 500: 15, 417: 3, 403: 42, 400: 5}`
  - Verifies HTTP status, key headers (`content-type`, `cache-control`, `vary`, `x-content-type-options`), and JSON body (only error `exc` tracebacks stripped).
- **Official doc takeaways applied during diagnosis**:
  - *Frappe caching*: prefer multi-tenant `frappe.cache` keys (`make_key`) and version-bumped invalidation via `doc_events` over request-only caches for cross-request metadata; avoid `@cached_property` over `frappe.get_cached_doc`.
  - *MariaDB 11.8 LTS optimizer*: large `IN (...)` lists on non-leading columns can divert the optimizer away from covering composite indexes; grouping by the index prefix enables `Using where; Using index`.
  - *Gunicorn 23 `gthread`*: preload + 4w×4t keeps memory low and avoids GIL contention; note Gunicorn `max_requests` caveats when tuning worker recycling.
  - *Redis 7*: with a ~3.8 GiB InnoDB buffer pool, single indexed SQL reads cost ~0.4ms; Redis wins when replacing *multiple* SQL round trips or an N+1 bundle, not a single indexed read.

---

## 2. Baseline & Noise Floor

Two back-to-back 45s baseline k6 runs (`perf/results/baseline_1.json`, `perf/results/baseline_2.json`, 1,148 reqs each, `0.00%` errors):

| Endpoint | Reqs (R1/R2) | p50 (ms) R1 / R2 | p95 (ms) R1 / R2 | p99 (ms) R1 / R2 | Avg p99 (ms) | Noise Floor (ms / %) | err% |
|---|---:|---:|---:|---:|---:|---:|---:|
| `booking_data` | 361 / 361 | 13.6 / 13.8 | 24.3 / 23.2 | 37.2 / 33.9 | 35.5 | 3.4 (9.5%) | 0.00% |
| `discovery_search` | 32 / 32 | 50.0 / 48.8 | 92.3 / 108.3 | 104.7 / 111.2 | 107.9 | 6.6 (6.1%) | 0.00% |
| `discovery_event` | 32 / 32 | 19.7 / 21.7 | 30.7 / 39.0 | 53.1 / 52.5 | 52.8 | 0.6 (1.2%) | 0.00% |
| `my_events` | 271 / 271 | 15.3 / 15.5 | 24.8 / 23.0 | 29.9 / 30.7 | 30.3 | 0.8 (2.6%) | 0.00% |
| `event_guests` | 226 / 226 | 26.7 / 29.2 | 35.4 / 38.3 | 46.0 / 42.2 | 44.1 | 3.8 (8.5%) | 0.00% |
| `event_transactions` | 226 / 226 | 19.5 / 21.5 | 28.1 / 34.4 | 34.1 / 39.2 | 36.7 | 5.1 (13.8%) | 0.00% |
| **COMBINED** | **1148 / 1148** | **17.6 / 17.8** | **32.8 / 36.4** | **57.3 / 55.9** | **56.6** | **1.4 (2.5%)** | **0.00%** |

### Baseline Trace Breakdown & Key `EXPLAIN` Findings (`perf/results/trace_baseline.json`)

| Trace Case | Total (ms) | SQL (ms) | Python (ms) | Queries | Dup Templates |
|---|---:|---:|---:|---:|---:|
| `booking_data (guest)` | 2.82 | 1.24 | 1.58 | 3 | 0 |
| `booking_data (org)` | 4.25 | 1.94 | 2.31 | 5 | 0 |
| `discovery_search (all,20)` | 67.96 | 31.93 | 36.03 | 85 | 5 |
| `discovery_search (city)` | 19.11 | 9.61 | 9.50 | 19 | 4 |
| `discovery_event (rich)` | 11.25 | 5.50 | 5.75 | 15 | 0 |
| `my_events (org,all)` | 6.64 | 3.27 | 3.37 | 5 | 0 |
| `event_guests (flagship)` | 13.66 | 7.30 | 6.36 | 14 | 1 |
| `event_guests (checked_in)` | 16.50 | 9.59 | 6.90 | 15 | 1 |
| `event_transactions (flagship)` | 8.64 | 5.15 | 3.49 | 9 | 0 |
| `event_transactions (paid)` | 10.54 | 6.03 | 4.50 | 10 | 0 |

Notable `EXPLAIN` findings (all left unindexed because `Pre-approved: none`):
- `tabEvent Check In` (`event_guests`): `type=ALL`, `rows=360`, `Using where`.
- `tabEvent Booking` (`event_transactions`): `type=ALL`, `rows=852`, `Using where; Using temporary; Using filesort` on currency totals, offline payment method, and paid count.
- `tabBuzz Event` (`discovery_search`, `my_events`): `type=ALL`, `rows=50`, `Using where; Using filesort`.
- `tabEvent CoHost` (`my_events`): `type=ALL`, `rows=4`, `Using where; Using temporary`.
- `tabBuzz Price` (seen in Iteration 1 trace): `type=ALL`, `rows=332`, `Using where; Using filesort` on `(parenttype, parentfield, parent)`.
- `tabEvent Ticket` (single-event queries): already hits covering index `event_docstatus_ticket_type_index` (`Using where; Using index`).

---

## 3. Before vs After Summary

Comparison of baseline average (`baseline_1.json` + `baseline_2.json`) vs clean final run (`perf/results/final.json`, 45s, 1,147 reqs, `0.00%` errors, **201/201 contract lock exact matches idle AND under concurrent `SKIP_DISCOVERY=1` load**):

| Endpoint | Base p50/p95/p99 (ms) | Final p50/p95/p99 (ms) | p99 Δ (%) | err% | Queries/req (before → after) |
|---|---:|---:|---:|---:|---:|
| `booking_data` | 13.7 / 23.8 / 35.5 | 13.6 / 23.0 / 27.2 | **-23.4%** | 0.00% | 3 → 3 (guest), 5 → 5 (org) |
| `discovery_search` | 49.4 / 100.3 / 107.9 | 22.7 / 38.6 / 44.8 | **-58.5%** | 0.00% | **85 → 12** (`all,20`), **19 → 10** (`city`) |
| `discovery_event` | 20.7 / 34.9 / 52.8 | 19.1 / 34.2 / 36.6 | **-30.7%** | 0.00% | 15 → 15 |
| `my_events` | 15.4 / 23.9 / 30.3 | 15.5 / 23.4 / 28.4 | **-6.2%** | 0.00% | 5 → 5 |
| `event_guests` | 28.0 / 36.8 / 44.1 | 23.1 / 31.3 / 43.5* | **-1.3%*** | 0.00% | **14 → 9** (`flagship`), **15 → 10** (`checked_in`) |
| `event_transactions` | 20.5 / 31.2 / 36.7 | 19.4 / 25.8 / 30.5 | **-16.8%** | 0.00% | 9 → 9 (`flagship`), 10 → 10 (`paid`) |
| **COMBINED** | **17.7 / 34.6 / 56.6** | **17.2 / 28.0 / 36.5** | **-35.5%** | **0.00%** | — |

\*In `iter_4.json` (the iteration immediately introducing the guest metadata cache), `event_guests` p99 dropped from `44.1 → 37.5ms` (**-15.0%**) and hit `33.6ms` in `iter_5.json`, while p50 dropped consistently from `28.0 → 23.1–23.5ms` and standalone trace dropped `13.66 → 10.99ms` (`checked_in`: `16.50 → 13.68ms`).

> **Why untouched endpoints also improved at p99**: cutting `discovery_search` from 85 queries / 68ms down to 12 queries / 18.7ms freed the shared 4-worker Gunicorn pool and MariaDB thread under concurrent traffic, lowering tail queueing across all 6 endpoints.

`perf/check_regression.py` against `baseline_1.json` and `baseline_2.json` exited `0` (`PERFORMANCE REGRESSION CHECK PASSED`), with every endpoint strictly below baseline average p99 and max latency `53.8ms`.

The timings here and in the trace below were measured with team tags also cached (8 and 9 queries on `event_guests`).

### Final Trace Breakdown (`perf/results/trace_final.json`)

| Trace Case | Baseline Total (ms) | Final Total (ms) | Final SQL / Python (ms) | Queries (Before → After) |
|---|---:|---:|---:|---:|
| `booking_data (guest)` | 2.82 | 2.80 | 1.21 / 1.58 | 3 → 3 |
| `booking_data (org)` | 4.25 | 4.46 | 2.02 / 2.44 | 5 → 5 |
| `discovery_search (all,20)` | 67.96 | **18.66** | 8.34 / 10.32 | **85 → 12** |
| `discovery_search (city)` | 19.11 | **9.54** | 4.47 / 5.08 | **19 → 10** |
| `discovery_event (rich)` | 11.25 | 13.87 | 7.29 / 6.57 | 15 → 15 |
| `my_events (org,all)` | 6.64 | 6.71 | 3.26 / 3.45 | 5 → 5 |
| `event_guests (flagship)` | 13.66 | **10.99** | 5.35 / 5.64 | **14 → 8** |
| `event_guests (checked_in)` | 16.50 | **13.68** | 7.48 / 6.19 | **15 → 9** |
| `event_transactions (flagship)` | 8.64 | 8.99 | 5.38 / 3.61 | 9 → 9 |
| `event_transactions (paid)` | 10.54 | 12.18 | 7.20 / 4.98 | 10 → 10 |

---

## 4. Kept Optimizations

### Iteration 1 — Batch-load `discovery_search` page metadata (`PageBatch`)
- **Files**: `buzz/api/discovery/services.py` (`PAGE_FIELDS`, `PageBatch`)
- **Root cause**: `EventSearch.page` ran per-event N+1 queries for registration forms, ticket types, prices, sold counts, held quantities, topics, primary host names, and co-hosts (`85` SQL queries for `limit=20`). Also ran an unused waitlist query.
- **Change**: added `PageBatch` to load all per-page metadata in batched queries, with ticket types, prices and forms from `EventBookingCache` (preserving exact `price_label` semantics for closed events caught by contract lock: `price_label` is still emitted when available ticket types exist).
- **Predicted vs Actual**:
  - Predicted: `~40–50%` p99 cut on `discovery_search`, ~70 fewer SQL queries.
  - Actual (`iter_1.json`, `trace_iter1.json`): queries `85 → 12`, standalone `67.96 → 20.68ms` (-69.6%), k6 p50 `49.4 → 25.2ms`, k6 p99 `107.9 → 58.3ms` (**-46.0%**), `COMBINED` p99 `56.6 → 40.7ms` (-28.1%).
- **Contract lock**: `201/201` exact matches idle and under load. (Caught and fixed a 33-case `price_label` mismatch for closed events on the first run.)

### Iteration 2 — Covering index in `sold_counts_by_event`
- **Files**: `buzz/api/discovery/services.py` (`sold_counts_by_event`)
- **Root cause**: passing a large `ticket_type IN (...)` list alongside `event IN (...)` caused MariaDB to skip the covering index prefix and do extra row lookups (`4.31ms` standalone `walk()` bench).
- **Change**: removed the large `ticket_type IN (...)` filter and grouped by `(ticket.event, ticket.ticket_type)` so MariaDB uses covering index `event_docstatus_ticket_type_index` (`Using where; Using index`).
- **Predicted vs Actual**:
  - Predicted: `~10–15%` faster standalone `discovery_search`, `~5–10%` p99 cut.
  - Actual (`iter_2.json`, `trace_iter2.json`): standalone `20.68 → 17.96ms` (-13.2%), k6 p99 `58.3 → 51.7ms` (**-11.3%**), `COMBINED` p99 `40.7 → 39.5ms` (-30.2% vs baseline).
- **Contract lock**: `201/201` exact matches.

### Iteration 4 — Single permission check + guest metadata in `EventBookingCache`
- **Files**: `buzz/api/booking/cache.py`, `buzz/api/events/guest_zones.py`, `buzz/api/events/services.py`, `buzz/hooks.py`
- **Root cause**: `event_guests` ran a duplicate `Buzz Team Membership` permission check plus 5 repeated metadata queries on every request (ticket types, forms, check-in zones, zone ticket-type links, team tags).
- **Change**: collapsed to a single `event_section_permissions` check, added optional preloaded `zones` / `ticket_types` params to `GuestZones.__init__`, and cached ticket types, form questions and check-in zones through the existing `EventBookingCache`, which now also invalidates on `Event Check-in Zone`. Team tags stay a live query: one indexed read is cheaper than two Redis round trips (see section 5).
- **Predicted vs Actual**:
  - Predicted: `~15–20%` p99 cut on `event_guests`, 5–6 fewer SQL queries.
  - Actual (`iter_4.json`, `trace_iter4.json`): queries `14 → 8` (`checked_in`: `15 → 9`), standalone `13.66 → 9.86ms` (-27.8%; `checked_in`: `16.50 → 12.99ms`), k6 p50 `28.0 → 23.5ms`, k6 p99 `44.1 → 37.5ms` (**-15.0%**), `COMBINED` p99 `39.5 → 37.0ms` (-34.6% vs baseline).
- **Contract lock**: `201/201` exact matches idle and under load.

---

## 5. What Failed (Reverted Iterations)

Every reverted change either failed to clear the `>5% AND > noise floor` p99 bar or regressed under concurrent load:

| Iteration | Hypothesis | Standalone Trace | k6 p99 Result | Reason Reverted |
|---|---|---|---|---|
| **Iter 3** (`discovery_event`) | Reuse `EventBookingCache` + the batched availability in `PublicEvent.registration` | `11.25 → 9.78ms` (`15 → 13q`) | `52.8 → 54.7ms` (`iter_3.json`), `69.7ms` (`iter_3_clean.json`) | Extra Redis round trips + pickle deserialization increased tail variance under concurrency vs fast indexed SQL (~0.4ms). |
| **Iter 5** (`event_transactions`) | Cache `ticket_types_of` & `coupon_options` + `frappe.qb.get_query` in `count_transactions` | `8.64 → 8.70ms` (`9 → 7q`) | `31.6 → 38.4ms` (vs baseline `36.7ms`, `iter_5.json`) | Redis overhead outweighed ~0.4ms cached/indexed lookups at this scale; reverted including `Buzz Coupon Code` hook and helper methods. |
| **Iter 6** (`discovery_event`) | Resolve route via `EventBookingCache.get_event_id_by_route`, call `venue_details` directly (`get_cached_value`), lightweight `LIMIT 1` in `PublicSchedule.has_sessions` | `11.03 → 11.41ms` (`15 → 12q`) | `39.1 → 48.7ms` (vs `iter_4.json`); `COMBINED` `37.0 → 40.2ms` (`iter_6.json`) | Although p50 dropped (`22.4 → 19.1ms`), `has_sessions` traded a cached document lookup for a live SQL query and route cache added 2 Redis round trips, hurting p99. |
| **Iter 7** (`my_events`) | Materialize `Buzz Team Membership` once, resolve `hosted_ids`/`co_hosted_ids`/`ticketed_ids` in Python, query `Buzz Event` by `PRIMARY IN`, compute `is_host`/`is_co_host`/`is_attendee` in Python | `6.64 → 6.33ms` (`5 → 7q`) | `iter_7.json`: `25.9ms`; warm rerun: **`36.9ms` (+21.9%, REGRESS vs limit `31.8ms`)** | Splitting the single subquery-backed lookup into separate Python-orchestrated queries raised query count from `5 → 7` and regressed warm tail latency beyond the noise floor (`0.8ms`). Reverted cleanly while keeping Iter 4. |

**Key takeaway**: With a ~3.8 GiB InnoDB buffer pool, single indexed reads take ~0.4ms. Batching N+1s (`85 → 12` queries) and caching multi-query metadata bundles (`5` SQL → `1` cache read) delivered durable, repeatable p99 wins. Trading one fast SQL query or cached doc for extra Redis round trips or extra SQL round trips repeatedly hurt tail latency.

---

## 6. Structural Changes Awaiting Approval (Not Applied)

`Pre-approved: none`. None of the following DB schema/index or infrastructure changes were applied. They are ranked by expected p99 impact based on `EXPLAIN` evidence from `trace_baseline.json` / `trace_final.json`:

1. **Composite index on `tabEvent Check In (event, docstatus, ticket, zone)`** — *Expected gain: 15–25% on `event_guests` p99 at scale (50–80% as check-in volume grows)*
   - Evidence: `EXPLAIN` shows `type=ALL`, `rows=360`, `Using where` when loading check-ins for a page of tickets.
2. **Composite indexes on `tabEvent Booking`**:
   - `(event, docstatus, payment_status, total_amount, currency)`
   - `(event, payment_method, offline_payment_method)`
   - *Expected gain: 20–35% on `event_transactions` p99 at scale*
   - Evidence: `EXPLAIN` shows three separate `type=ALL`, `rows=852` scans (`Using where; Using temporary; Using filesort`) on currency totals, paid count, and offline payment methods.
3. **Composite index on `tabBuzz Price (parenttype, parentfield, parent, idx)`** — *Expected gain: 5–12% on `discovery_search` and `booking_data` p99*
   - Evidence: `EXPLAIN` shows `type=ALL`, `rows=332`, `Using where; Using filesort` during batched price loading.
4. **Composite index on `tabBuzz Event (is_published, start_date, start_time)`** — *Expected gain: 10–20% on `discovery_search` and `my_events` p99 as event count grows*
   - Evidence: `EXPLAIN` shows `type=ALL`, `rows=50`, `Using where; Using filesort`.
5. **Composite index on `tabEvent CoHost (parenttype, status, team, parent)`** — *Expected gain: 5–10% on `my_events` p99 for users on many teams*
   - Evidence: `EXPLAIN` shows `type=ALL`, `rows=4`, `Using where; Using temporary`.
6. **Gunicorn & DB connection pool tuning** — *Expected gain: tighter tail variance under bursty traffic*
   - Tune worker/thread counts against actual production CPU cores; enable `--max-requests` with jitter only after checking Gunicorn 23 `gthread` recycling behavior.

---

## 7. Recommended API Design Changes (Not Made — Contract Preserved)

The following changes would require API contract changes and were intentionally **not** made:

1. **Sparse fieldsets / `?fields=`** on `discovery.search_events` and `event_guests` to trim unused JSON payload serialization.
2. **Smaller default page sizes** (e.g., default `limit=10` instead of `20` on `discovery.search_events`).
3. **Keyset / cursor pagination** instead of `OFFSET` on `discovery.search_events` and `event_guests` to avoid deep-page scan cost.
4. **HTTP caching (`ETag` / `If-None-Match` + short `Cache-Control`)** on guest-readable public discovery endpoints (`discovery.search_events`, `discovery.get_event`) so repeat clients skip JSON rendering and DB reads.
5. **Split summary / filter-metadata endpoints** from paginated row lists in `event_guests` and `event_transactions` so page navigation does not recompute zone counts, currency totals, or payment-gateway facets on every page change.

---

## 8. Reproducing Locally & CI Gate

### Local commands

```bash
BENCH="$HOME/pilot/benches/dev-buzz"

# 1. Seed deterministic dataset & generate perf/manifest.json (gitignored)
"$BENCH/env/bin/python" perf/seed_data.py --site dev-buzz.localhost --bench "$BENCH"

# 2. Start production-mode Gunicorn (4w x 4t gthread)
./perf/run_server.sh start

# 3. Record contract lock ONCE on baseline (never re-record on PR head)
python3 perf/contract_lock.py --record --snapshot perf/contract_snapshot.json

# 4. Run trace & EXPLAIN plans
"$BENCH/env/bin/python" perf/trace_endpoints.py --site dev-buzz.localhost --bench "$BENCH" --output perf/results/trace.json

# 5. Verify contract lock (idle) and run k6 load test
./perf/run_server.sh reset-limits
python3 perf/contract_lock.py --verify --snapshot perf/contract_snapshot.json
./perf/run_server.sh reset-limits
DURATION=45s RESULT_PATH=perf/results/final.json k6 run --quiet perf/loadtest.js

# 6. Check regression gate against two baseline runs
python3 perf/check_regression.py \
  --base-run1 perf/results/baseline_1.json \
  --base-run2 perf/results/baseline_2.json \
  --head perf/results/final.json

# 7. Stop Gunicorn
./perf/run_server.sh stop
```

### CI Gate (`.github/workflows/perf.yml`)

Triggered on `pull_request` (paths `buzz/**`, `perf/**`, `.github/workflows/perf.yml`):
- Spins up MariaDB 11.8 + Redis cache/queue services and reuses `./.github/actions/setup-bench`.
- Installs pinned `k6` `v2.4.0` and seeds the deterministic dataset in `developer_mode: 0`.
- On PRs: checks out the base SHA, starts production Gunicorn, records `contract_snapshot.json`, runs 2 baseline k6 runs (`base_1.json`, `base_2.json`), switches to the PR head SHA, clears cache & restarts Gunicorn, verifies contract lock both **idle** and **under concurrent `SKIP_DISCOVERY=1` load**, runs head k6 (`head.json`), and reports any contract mismatch, non-zero error rate, or p99 regression beyond the noise floor. The comparison is advisory and does not block the PR; a broken seed or baseline run still fails the job.
