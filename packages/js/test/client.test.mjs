import { test } from "node:test";
import assert from "node:assert/strict";
import { Sigseek, PaymentRequiredError, mcpConfig } from "../dist/index.js";

function mockFetch(routes) {
  const calls = [];
  const fn = async (url, init = {}) => {
    const u = new URL(url);
    calls.push({ url: u, method: init.method || "GET", headers: init.headers || {}, body: init.body });
    const key = `${init.method || "GET"} ${u.pathname}`;
    const handler = routes[key];
    if (!handler) return new Response(JSON.stringify({ error: "not_found" }), { status: 404, headers: { "content-type": "application/json" } });
    const r = typeof handler === "function" ? handler(u, init) : handler;
    return new Response(typeof r.body === "string" ? r.body : JSON.stringify(r.body ?? {}), {
      status: r.status ?? 200,
      headers: { "content-type": "application/json", ...(r.headers || {}) },
    });
  };
  fn.calls = calls;
  return fn;
}

const SERVICE = {
  id: "0fa29d741a5c",
  name: "Solana RPC Example",
  endpoint: "https://rpc.example.com",
  protocol: "x402",
  status: { state: "up", latency_ms: 120 },
  uptime: { probes: 100, ok: 99, pct: 99 },
  trust: { score: 82, grade: "A", basis: "probes" },
};

const SEARCH = { protocol: "sigseek-v1", query: "solana rpc", filters: {}, total_matches: 1, returned: 1, results: [SERVICE] };

const OUTAGES = {
  protocol: "sigchain-outages-v1",
  updated_at: "2026-12-07T19:00:00+00:00",
  counts: { down: 0, degraded: 1, operational: 1 },
  providers: [
    { provider: "aws", name: "AWS", status: "operational", recent_incidents: [] },
    { provider: "cloudflare", name: "Cloudflare", status: "degraded", recent_incidents: [{ service: "Status API", start: "2026-12-07T18:00:00+00:00", end: null, ongoing: true }] },
  ],
};

const QUOTE_402 = {
  x402Version: 1,
  error: "X-PAYMENT header is required",
  accepts: [{ scheme: "exact", network: "solana", maxAmountRequired: "50000", payTo: "PayToPublicAddress", asset: "MintPublicAddress" }],
  sigseek: { op: "report_quote", quote_id: "rq-123", service_id: "0fa29d741a5c", amount: "0.05", asset: "USDC", network: "solana-mainnet" },
};
const V2 = Buffer.from(JSON.stringify({ x402Version: 2, accepts: [{ scheme: "exact", network: "solana:mainnet", amount: "50000" }] })).toString("base64");

test("search sends q and snake_case filters, plus X-Agent-Id", async () => {
  const f = mockFetch({ "GET /seek": { body: SEARCH } });
  const c = new Sigseek({ fetch: f, agentId: "my-agent" });
  const res = await c.search("solana rpc", { protocol: "x402", maxPrice: "0.05", minTrust: 70, status: "up", limit: 5 });
  assert.equal(res.results[0].id, "0fa29d741a5c");
  const call = f.calls[0];
  assert.equal(call.url.searchParams.get("q"), "solana rpc");
  assert.equal(call.url.searchParams.get("max_price"), "0.05");
  assert.equal(call.url.searchParams.get("min_trust"), "70");
  assert.equal(call.url.searchParams.get("protocol"), "x402");
  assert.equal(call.headers["X-Agent-Id"], "my-agent");
});

test("searchPost sends JSON body", async () => {
  const f = mockFetch({ "POST /seek": { body: SEARCH } });
  const c = new Sigseek({ fetch: f });
  await c.searchPost("solana rpc", { minTrust: 50 });
  assert.deepEqual(JSON.parse(f.calls[0].body), { min_trust: 50, q: "solana rpc" });
});

test("outageHistory uses /outages.json and filters by provider alias", async () => {
  const f = mockFetch({ "GET /outages.json": { body: OUTAGES } });
  const c = new Sigseek({ fetch: f });
  const all = await c.outageHistory();
  assert.equal(all.source, "outages.json");
  assert.equal(all.providers.length, 2);
  const aws = await c.outageHistory("AWS us-east-1");
  assert.equal(aws.provider, "aws");
  assert.deepEqual(aws.providers.map((p) => p.provider), ["aws"]);
});

test("outageHistory falls back to the search outage_history block when /outages.json is 404", async () => {
  const f = mockFetch({
    "GET /seek": { body: { ...SEARCH, outage_history: [{ provider: "cloudflare", name: "Cloudflare", status: "degraded" }] } },
  });
  const c = new Sigseek({ fetch: f });
  const r = await c.outageHistory("cloudflare");
  assert.equal(r.source, "search");
  assert.equal(r.providers[0].provider, "cloudflare");
  assert.equal(f.calls[1].url.searchParams.get("q"), "cloudflare outages");
});

test("reputation by SIGSEEK id and by name", async () => {
  const f = mockFetch({
    "GET /seek": (u) => (u.searchParams.get("id") ? { body: { protocol: "sigseek-v1", result: SERVICE } } : { body: SEARCH }),
  });
  const c = new Sigseek({ fetch: f });
  const byId = await c.reputation("0fa29d741a5c");
  assert.equal(byId.matched_by, "id");
  assert.equal(byId.best.trust_score, 82);
  const byName = await c.reputation("solana rpc");
  assert.equal(byName.matched_by, "search");
  assert.equal(byName.best.trust_grade, "A");
});

test("trustReport returns a free report", async () => {
  const f = mockFetch({ "GET /seek/report": { body: { op: "report", free: true, free_searches: { limit: 3, used: 1, remaining: 2 }, report: { trust: SERVICE.trust } } } });
  const c = new Sigseek({ fetch: f, agentId: "my-agent" });
  const r = await c.trustReport("0fa29d741a5c");
  assert.equal(r.free, true);
  assert.equal(r.report.trust.score, 82);
  assert.equal(f.calls[0].url.searchParams.get("agent_id"), "my-agent");
});

test("trustReport 402 without pay raises PaymentRequiredError with v1 + v2 terms", async () => {
  const f = mockFetch({ "GET /seek/report": { status: 402, body: QUOTE_402, headers: { "payment-required": V2 } } });
  const c = new Sigseek({ fetch: f, agentId: "my-agent" });
  await assert.rejects(c.trustReport("0fa29d741a5c"), (err) => {
    assert.ok(err instanceof PaymentRequiredError);
    assert.equal(err.challenge.quote.quote_id, "rq-123");
    assert.equal(err.challenge.accepts.length, 2);
    assert.equal(err.challenge.paymentRequired.x402Version, 2);
    return true;
  });
});

test("trustReport pays with a payer header and retries", async () => {
  let n = 0;
  const f = mockFetch({
    "GET /seek/report": (u, init) => {
      n++;
      if (init.headers["X-PAYMENT"]) return { body: { op: "report", report: { ok: true } } };
      return { status: 402, body: QUOTE_402 };
    },
  });
  let seen;
  const payer = (challenge) => {
    seen = challenge;
    return { header: "X-PAYMENT", value: "cGF5bWVudA==" };
  };
  const c = new Sigseek({ fetch: f, agentId: "my-agent", payer });
  const r = await c.trustReport("0fa29d741a5c", { pay: true });
  assert.equal(n, 2);
  assert.equal(seen.quote.quote_id, "rq-123");
  assert.equal(r.report.ok, true);
});

test("trustReport with wallet tx signature settles via /handshake seek_settle", async () => {
  const f = mockFetch({
    "GET /seek/report": { status: 402, body: QUOTE_402 },
    "POST /handshake": { body: { op: "report", report: { settled: true } } },
  });
  const c = new Sigseek({ fetch: f, agentId: "my-agent", payer: () => ({ txSignature: "sig123" }) });
  const r = await c.trustReport("0fa29d741a5c", { pay: true });
  assert.equal(r.report.settled, true);
  assert.deepEqual(JSON.parse(f.calls[1].body), { op: "seek_settle", quote_id: "rq-123", tx_signature: "sig123" });
});

test("callTool unwraps MCP text content and handles SSE", async () => {
  const rpc = { jsonrpc: "2.0", id: 1, result: { content: [{ type: "text", text: JSON.stringify(SEARCH) }] } };
  const f = mockFetch({ "POST /mcp": { body: `event: message\ndata: ${JSON.stringify(rpc)}\n\n`, headers: { "content-type": "text/event-stream" } } });
  const c = new Sigseek({ fetch: f });
  const r = await c.callTool("search", { q: "solana rpc" });
  assert.equal(r.results[0].name, "Solana RPC Example");
});

test("mcpConfig points at sigchain.dev/mcp", () => {
  assert.equal(mcpConfig().mcpServers.sigseek.url, "https://sigchain.dev/mcp");
});
