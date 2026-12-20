import http from "k6/http";
import { check } from "k6";
import { Trend, Rate } from "k6/metrics";
import exec from "k6/execution";

const BASE_URL = __ENV.BASE_URL || "http://127.0.0.1:8000";
const SITE_HOST = __ENV.SITE_HOST || "dev-buzz.localhost";
const MANIFEST_PATH = __ENV.MANIFEST_PATH || "./manifest.json";
const DURATION = __ENV.DURATION || "45s";
const RESULT_PATH = __ENV.RESULT_PATH || "";

const manifest = JSON.parse(open(MANIFEST_PATH));

const ENDPOINTS = [
  "booking_data",
  "discovery_search",
  "discovery_event",
  "my_events",
  "event_guests",
  "event_transactions",
];

const trends = {};
const errors = {};
for (const ep of ENDPOINTS) {
  trends[ep] = new Trend(`ep_${ep}`, true);
  errors[ep] = new Rate(`err_${ep}`);
}

const SKIP_DISCOVERY = __ENV.SKIP_DISCOVERY === "1";

const scenarios = {
  booking_data: {
    executor: "constant-arrival-rate",
    rate: Number(__ENV.RATE_BOOKING || 8),
    timeUnit: "1s",
    duration: DURATION,
    preAllocatedVUs: 12,
    maxVUs: 48,
    exec: "hitBookingData",
  },
  my_events: {
    executor: "constant-arrival-rate",
    rate: Number(__ENV.RATE_MY_EVENTS || 6),
    timeUnit: "1s",
    duration: DURATION,
    preAllocatedVUs: 10,
    maxVUs: 40,
    exec: "hitMyEvents",
  },
  event_guests: {
    executor: "constant-arrival-rate",
    rate: Number(__ENV.RATE_GUESTS || 5),
    timeUnit: "1s",
    duration: DURATION,
    preAllocatedVUs: 10,
    maxVUs: 40,
    exec: "hitEventGuests",
  },
  event_transactions: {
    executor: "constant-arrival-rate",
    rate: Number(__ENV.RATE_TRANSACTIONS || 5),
    timeUnit: "1s",
    duration: DURATION,
    preAllocatedVUs: 10,
    maxVUs: 40,
    exec: "hitEventTransactions",
  },
};

if (!SKIP_DISCOVERY) {
  scenarios.discovery_search = {
    // Stays safely below @rate_limit(limit=60, seconds=60) per IP.
    executor: "constant-arrival-rate",
    rate: Number(__ENV.RATE_DISCOVERY_SEARCH || 42),
    timeUnit: "1m",
    duration: DURATION,
    preAllocatedVUs: 4,
    maxVUs: 16,
    exec: "hitDiscoverySearch",
  };
  scenarios.discovery_event = {
    // Stays safely below @rate_limit(limit=60, seconds=60) per IP.
    executor: "constant-arrival-rate",
    rate: Number(__ENV.RATE_DISCOVERY_EVENT || 42),
    timeUnit: "1m",
    duration: DURATION,
    preAllocatedVUs: 4,
    maxVUs: 16,
    exec: "hitDiscoveryEvent",
  };
}

export const options = {
  scenarios,
  summaryTrendStats: ["med", "p(95)", "p(99)", "max"],
};

function encodeQuery(params) {
  return Object.entries(params)
    .filter(([, v]) => v !== undefined && v !== null && v !== "")
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`)
    .join("&");
}

function record(ep, url, authHeader) {
  const headers = { Host: SITE_HOST, Accept: "application/json" };
  if (authHeader) {
    headers.Authorization = authHeader;
  }
  const res = http.get(url, { headers, tags: { endpoint: ep } });
  trends[ep].add(res.timings.duration);
  const ok = check(res, {
    "status is 200": (r) => r.status === 200,
  });
  errors[ep].add(!ok);
}

const discoverySearchQueries = (() => {
  const list = [];
  for (const city of manifest.cities) {
    list.push({ city, limit: 15, offset: 0 });
  }
  for (const topic of manifest.topics) {
    list.push({ topic, limit: 15, offset: 0 });
  }
  for (const community of manifest.communities) {
    list.push({ community, limit: 15, offset: 0 });
  }
  for (const query of manifest.search_terms.slice(0, 6)) {
    list.push({ query, limit: 15, offset: 0 });
  }
  list.push({ medium: "Online", limit: 20, offset: 0 });
  list.push({ medium: "In Person", limit: 20, offset: 0 });
  list.push({ free_only: 1, limit: 20, offset: 0 });
  list.push({ limit: 20, offset: 0 });
  list.push({ limit: 10, offset: 10 });
  return list;
})();

const myEventsFilters = [
  {},
  { role: ["hosting"] },
  { role: ["attending"] },
  { medium: ["Online"] },
  { medium: ["In Person"] },
  { team: [manifest.organizer_teams[0]] },
  { search: "Summit" },
  { search: "Workshop" },
  { include_archived: true },
  { role: ["hosting"], medium: ["In Person"] },
];

const guestPresets = (() => {
  const list = [];
  for (const ev of manifest.flagship_events) {
    list.push({ event: ev.id, start: 0, limit: 20, order: "desc" });
    list.push({ event: ev.id, start: 20, limit: 20, order: "desc" });
    list.push({ event: ev.id, start: 40, limit: 20, order: "asc" });
    list.push({ event: ev.id, start: 0, limit: 20, search: "Attendee" });
    if (ev.zones.length > 0) {
      list.push({ event: ev.id, start: 0, limit: 20, zone: ev.zones[0] });
    }
    list.push({
      event: ev.id,
      start: 0,
      limit: 20,
      filters: JSON.stringify([["checked_in", "in", ["1"]]]),
    });
  }
  return list;
})();

const txPresets = (() => {
  const list = [];
  for (const ev of manifest.flagship_events) {
    list.push({ event: ev.id, start: 0, limit: 20, order: "desc" });
    list.push({ event: ev.id, start: 20, limit: 20, order: "desc" });
    list.push({ event: ev.id, start: 0, limit: 20, status: "paid" });
    list.push({ event: ev.id, start: 0, limit: 20, status: "pending" });
    list.push({ event: ev.id, start: 0, limit: 20, status: "refunded" });
    list.push({ event: ev.id, start: 0, limit: 20, order: "asc" });
    list.push({ event: ev.id, start: 0, limit: 20, search: "Stripe" });
  }
  return list;
})();

export function hitBookingData() {
  const i = exec.scenario.iterationInTest;
  const route = manifest.public_event_routes[i % manifest.public_event_routes.length];
  const auth = i % 3 === 0 ? manifest.organizer.auth_header : i % 3 === 1 ? manifest.viewer.auth_header : null;
  record("booking_data", `${BASE_URL}/api/v2/method/buzz.api.booking.get_event_booking_data?${encodeQuery({ event_route: route })}`, auth);
}

export function hitDiscoverySearch() {
  const i = exec.scenario.iterationInTest;
  const q = discoverySearchQueries[i % discoverySearchQueries.length];
  const auth = i % 4 === 0 ? manifest.organizer.auth_header : null;
  record("discovery_search", `${BASE_URL}/api/v2/method/buzz.api.discovery.search_events?${encodeQuery(q)}`, auth);
}

export function hitDiscoveryEvent() {
  const i = exec.scenario.iterationInTest;
  const route = manifest.public_event_routes[i % manifest.public_event_routes.length];
  const auth = i % 4 === 0 ? manifest.viewer.auth_header : null;
  record("discovery_event", `${BASE_URL}/api/v2/method/buzz.api.discovery.get_event?${encodeQuery({ route })}`, auth);
}

export function hitMyEvents() {
  const i = exec.scenario.iterationInTest;
  const f = myEventsFilters[i % myEventsFilters.length];
  const auth = i % 3 === 0 ? manifest.viewer.auth_header : manifest.organizer.auth_header;
  const params = Object.keys(f).length > 0 ? { filters: JSON.stringify(f) } : {};
  const qs = encodeQuery(params);
  record("my_events", `${BASE_URL}/api/v2/method/buzz.api.events.get_my_events${qs ? `?${qs}` : ""}`, auth);
}

export function hitEventGuests() {
  const i = exec.scenario.iterationInTest;
  const p = guestPresets[i % guestPresets.length];
  record("event_guests", `${BASE_URL}/api/v2/method/buzz.api.events.get_event_guests?${encodeQuery(p)}`, manifest.organizer.auth_header);
}

export function hitEventTransactions() {
  const i = exec.scenario.iterationInTest;
  const p = txPresets[i % txPresets.length];
  record("event_transactions", `${BASE_URL}/api/v2/method/buzz.api.transactions.get_event_transactions?${encodeQuery(p)}`, manifest.organizer.auth_header);
}

function statsFor(data, metricName, errMetricName) {
  const m = data.metrics[metricName]?.values || {};
  const e = data.metrics[errMetricName]?.values || {};
  return {
    count: m.count ?? data.metrics[errMetricName]?.values?.passes + data.metrics[errMetricName]?.values?.fails ?? 0,
    p50: Number((m.med || 0).toFixed(2)),
    p95: Number((m["p(95)"] || 0).toFixed(2)),
    p99: Number((m["p(99)"] || 0).toFixed(2)),
    max: Number((m.max || 0).toFixed(2)),
    error_rate: Number((e.rate || 0).toFixed(5)),
  };
}

export function handleSummary(data) {
  const summary = { endpoints: {}, combined: statsFor(data, "http_req_duration", "http_req_failed") };
  summary.combined.count = data.metrics.http_reqs?.values?.count || 0;
  const lines = [
    "",
    "Endpoint                Reqs   p50 (ms)   p95 (ms)   p99 (ms)   max (ms)   err%",
    "----------------------  -----  ---------  ---------  ---------  ---------  ------",
  ];
  for (const ep of ENDPOINTS) {
    const s = statsFor(data, `ep_${ep}`, `err_${ep}`);
    summary.endpoints[ep] = s;
    lines.push(
      `${ep.padEnd(22)}  ${String(s.count).padStart(5)}  ${s.p50.toFixed(1).padStart(9)}  ${s.p95.toFixed(1).padStart(9)}  ${s.p99.toFixed(1).padStart(9)}  ${s.max.toFixed(1).padStart(9)}  ${(s.error_rate * 100).toFixed(2).padStart(5)}%`
    );
  }
  const c = summary.combined;
  lines.push("----------------------  -----  ---------  ---------  ---------  ---------  ------");
  lines.push(
    `${"COMBINED".padEnd(22)}  ${String(c.count).padStart(5)}  ${c.p50.toFixed(1).padStart(9)}  ${c.p95.toFixed(1).padStart(9)}  ${c.p99.toFixed(1).padStart(9)}  ${c.max.toFixed(1).padStart(9)}  ${(c.error_rate * 100).toFixed(2).padStart(5)}%`
  );
  lines.push("");

  const out = { stdout: lines.join("\n") + "\n" };
  if (RESULT_PATH) {
    out[RESULT_PATH] = JSON.stringify(summary, null, 2) + "\n";
  }
  return out;
}
