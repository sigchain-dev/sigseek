/**
 * sigchain-sigseek: a small client for SIGSEEK, SIGCHAIN's free agent search.
 *
 * SIGCHAIN is the trust and reliability service for the AI agent economy: outage history and
 * data-center health, trust reports, and agent and wallet reputation for companies, services,
 * wallets and agents, never individuals.
 *
 * No dependencies. Uses the global fetch (Node 18+, Deno, Bun, browsers).
 */

export const VERSION = "0.1.0";
export const DEFAULT_BASE_URL = "https://sigchain.dev";
export const MCP_URL = "https://sigchain.dev/mcp";

/** Providers on the SIGCHAIN outage page (sigchain.dev/outages). */
export const OUTAGE_PROVIDERS: Record<string, string[]> = {
  aws: ["aws", "amazon", "s3"],
  cloudflare: ["cloudflare", "1.1.1.1"],
  "google-cloud": ["google cloud", "gcp", "gcs", "google-cloud"],
  "google-dns": ["google dns", "google public dns", "8.8.8.8", "google-dns", "doh"],
  azure: ["azure", "microsoft azure"],
  github: ["github"],
  openai: ["openai", "chatgpt"],
  anthropic: ["anthropic", "claude"],
  npm: ["npm"],
  pypi: ["pypi", "pip"],
  solana: ["solana", "sol"],
  ethereum: ["ethereum", "eth"],
  bitcoin: ["bitcoin", "btc"],
  kraken: ["kraken"],
  coinbase: ["coinbase"],
  payai: ["payai"],
};

// ---------------------------------------------------------------- types ----

export type Json = Record<string, any>;

export interface SearchFilters {
  /** Limit results to one protocol. */
  protocol?: "x402" | "mcp" | "a2a" | string;
  /** Payment or chain network, for example "solana" or "base". */
  network?: string;
  /** Maximum listed price in USDC per call. */
  maxPrice?: string | number;
  /** Limit results to services last seen up or down. */
  status?: "up" | "down" | string;
  /** Minimum trust score, 0-100. */
  minTrust?: number;
  /** Maximum number of results. */
  limit?: number;
  /** Look up one service by its SIGSEEK id instead of a text query. */
  id?: string;
  /** Your agent id, sent as X-Agent-Id. */
  agentId?: string;
}

export interface Trust {
  score: number | null;
  grade: string;
  basis?: string;
  [key: string]: any;
}

export interface Service {
  id: string;
  name: string;
  endpoint: string;
  what?: string;
  protocol?: string;
  status?: { state: string; latency_ms?: number | null; checked_at?: string | null; [key: string]: any };
  price?: { method?: string; network?: string | null; amount?: string | null; [key: string]: any };
  uptime?: { probes: number; ok: number; pct: number | null; [key: string]: any };
  trust?: Trust;
  [key: string]: any;
}

export interface SearchResponse {
  protocol: string;
  query: string;
  filters: Json;
  total_matches: number;
  returned: number;
  results: Service[];
  /** Present when the search had no words: sample queries to try next. */
  sample_queries?: Json[];
  /** Present when the query names a monitored provider (outage page data). */
  outage_history?: OutageProvider[];
  offers?: Json;
  [key: string]: any;
}

export interface Incident {
  service: string;
  start: string;
  end: string | null;
  duration_s?: number;
  ongoing?: boolean;
  source?: string;
  [key: string]: any;
}

export interface OutageProvider {
  provider: string;
  name: string;
  status: "operational" | "degraded" | "down" | "stale" | string;
  status_label?: string;
  summary?: string;
  last_checked?: string | null;
  issue_started?: string | null;
  last_incident_ended?: string | null;
  recent_incidents?: Incident[];
  [key: string]: any;
}

export interface OutagesOverview {
  protocol?: string;
  updated_at?: string;
  page?: string;
  counts?: Record<string, number>;
  providers: OutageProvider[];
  [key: string]: any;
}

export interface OutageHistory {
  /** Where the data came from: the outage page JSON, or the outage_history block of a search. */
  source: "outages.json" | "search" | "none";
  provider: string | null;
  /** All providers (no provider given) or the matching provider(s). */
  providers: OutageProvider[];
  updated_at?: string | null;
  counts?: Record<string, number>;
  note?: string;
  page: string;
}

export interface Reputation {
  subject: string;
  /** "service" when matched by SIGSEEK id, else "search". */
  matched_by: "id" | "search";
  found: boolean;
  best: null | {
    id: string;
    name: string;
    endpoint: string;
    protocol?: string;
    status?: string;
    uptime_pct?: number | null;
    trust_score: number | null;
    trust_grade: string | null;
    trust_basis?: string;
  };
  /** Other matches, best first (as ranked by SIGSEEK). */
  others: Reputation["best"][];
  note: string;
}

/** One x402 payment option from a 402 response (v1 body or v2 PAYMENT-REQUIRED header). */
export interface PaymentRequirement {
  scheme: string;
  network: string;
  asset?: string;
  payTo?: string;
  maxAmountRequired?: string;
  amount?: string;
  maxTimeoutSeconds?: number;
  extra?: Json;
  [key: string]: any;
}

export interface PaymentChallenge {
  /** HTTP status (402). */
  status: number;
  /** The URL that answered 402. */
  url: string;
  /** x402 v1 body: { x402Version, error, accepts, sigseek }. */
  body: Json;
  /** Decoded x402 v2 PAYMENT-REQUIRED header, if the server sent one. */
  paymentRequired: Json | null;
  /** Payment options (v1 accepts, plus v2 accepts when present). */
  accepts: PaymentRequirement[];
  /** SIGSEEK quote details: quote_id, amount, asset, network, pay_to, memo, expires_at, how_to_pay. */
  quote: Json | null;
}

/**
 * What a payer returns.
 * - `{ header, value }`: a ready x402 payment header (base64 JSON). Sent as X-PAYMENT (v1) or PAYMENT-SIGNATURE (v2).
 * - `{ txSignature }`: you paid the quoted USDC by wallet; the client settles it (POST /handshake op seek_settle).
 * - `null`/`undefined`: do not pay.
 */
export type PayerResult =
  | { header: "X-PAYMENT" | "PAYMENT-SIGNATURE"; value: string }
  | { txSignature: string; quoteId?: string }
  | null
  | undefined;

/** Your payment function. Called only when a request answers 402 and `pay` is true. */
export type Payer = (challenge: PaymentChallenge) => Promise<PayerResult> | PayerResult;

export interface TrustReportOptions {
  /** Your agent id (required by the server). Defaults to the client's agentId. */
  agentId?: string;
  /** When true and a payer is set, pay a 402 automatically. Default false: a 402 raises PaymentRequiredError. */
  pay?: boolean;
}

export interface TrustReportResult {
  status: number;
  /** True when the server granted one of the free first trust reports. */
  free: boolean;
  report: Json | null;
  /** Present on a 202: payment landed but is not confirmed yet; call settle() later. */
  pending?: boolean;
  body: Json;
}

export interface ClientOptions {
  baseUrl?: string;
  /** Sent as X-Agent-Id on every request. */
  agentId?: string;
  /** Optional payer for x402 (trust reports). No wallet library is bundled. */
  payer?: Payer;
  /** Custom fetch implementation. */
  fetch?: typeof fetch;
  /** Request timeout in ms (default 20000). */
  timeoutMs?: number;
  userAgent?: string;
}

// --------------------------------------------------------------- errors ----

export class SigseekError extends Error {
  status: number;
  body: any;
  constructor(message: string, status = 0, body: any = null) {
    super(message);
    this.name = "SigseekError";
    this.status = status;
    this.body = body;
  }
}

/** Raised on HTTP 402 when no payer is used. `challenge` has the x402 payment terms. */
export class PaymentRequiredError extends SigseekError {
  challenge: PaymentChallenge;
  constructor(challenge: PaymentChallenge) {
    const amount = challenge.quote?.amount;
    super(
      `Payment required${amount ? ` (${amount} USDC on Solana via x402)` : ""}. Pass a payer and { pay: true } to pay, or settle a wallet payment with settle().`,
      402,
      challenge.body,
    );
    this.name = "PaymentRequiredError";
    this.challenge = challenge;
  }
}

// -------------------------------------------------------------- helpers ----

function b64json(value: string | null): Json | null {
  if (!value) return null;
  try {
    const text = atob(value);
    const parsed = JSON.parse(text);
    return parsed && typeof parsed === "object" ? parsed : null;
  } catch {
    return null;
  }
}

function query(params: Record<string, unknown>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") q.set(k, String(v));
  }
  const s = q.toString();
  return s ? `?${s}` : "";
}

function providerSlug(provider: string): string {
  const text = ` ${String(provider || "").toLowerCase().replace(/[,]/g, " ").split(/\s+/).filter(Boolean).join(" ")} `;
  for (const [slug, words] of Object.entries(OUTAGE_PROVIDERS)) {
    if (text.includes(` ${slug} `) || words.some((w) => text.includes(` ${w} `))) return slug;
  }
  return String(provider || "").trim().toLowerCase().replace(/\s+/g, "-");
}

function repView(s: Service | undefined | null): Reputation["best"] {
  if (!s) return null;
  return {
    id: s.id,
    name: s.name,
    endpoint: s.endpoint,
    protocol: s.protocol,
    status: s.status?.state,
    uptime_pct: s.uptime?.pct ?? null,
    trust_score: s.trust?.score ?? null,
    trust_grade: s.trust?.grade ?? null,
    trust_basis: s.trust?.basis,
  };
}

/** MCP client config snippet for SIGSEEK (streamable HTTP, no auth). */
export function mcpConfig(): Json {
  return { mcpServers: { sigseek: { type: "http", url: MCP_URL } } };
}

// --------------------------------------------------------------- client ----

interface RawResponse {
  status: number;
  body: Json;
  headers: Headers;
}

export class Sigseek {
  readonly baseUrl: string;
  agentId?: string;
  payer?: Payer;
  private readonly fetchImpl: typeof fetch;
  private readonly timeoutMs: number;
  private readonly userAgent: string;

  constructor(options: ClientOptions = {}) {
    this.baseUrl = (options.baseUrl || DEFAULT_BASE_URL).replace(/\/+$/, "");
    this.agentId = options.agentId;
    this.payer = options.payer;
    const f = options.fetch || globalThis.fetch;
    if (!f) throw new Error("No fetch available. Use Node 18+ or pass options.fetch.");
    this.fetchImpl = f;
    this.timeoutMs = options.timeoutMs ?? 20000;
    this.userAgent = options.userAgent || `sigchain-sigseek-js/${VERSION}`;
  }

  private async request(method: string, path: string, opts: { params?: Record<string, unknown>; json?: unknown; headers?: Record<string, string> } = {}): Promise<RawResponse> {
    const url = this.baseUrl + path + query(opts.params || {});
    const headers: Record<string, string> = { Accept: "application/json", "User-Agent": this.userAgent, ...(opts.headers || {}) };
    if (this.agentId && !headers["X-Agent-Id"]) headers["X-Agent-Id"] = this.agentId;
    let body: string | undefined;
    if (opts.json !== undefined) {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(opts.json);
    }
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.timeoutMs);
    let res: Response;
    try {
      res = await this.fetchImpl(url, { method, headers, body, signal: controller.signal });
    } catch (err: any) {
      throw new SigseekError(`Request failed: ${err?.message || err}`);
    } finally {
      clearTimeout(timer);
    }
    let text = await res.text();
    if ((res.headers.get("content-type") || "").includes("text/event-stream")) {
      // Streamable HTTP may answer as SSE: take the last data: line.
      const data = text.split(/\r?\n/).filter((l) => l.startsWith("data:")).map((l) => l.slice(5).trim());
      if (data.length) text = data[data.length - 1];
    }
    let parsed: Json = {};
    try {
      parsed = text ? JSON.parse(text) : {};
    } catch {
      parsed = { raw: text };
    }
    return { status: res.status, body: parsed, headers: res.headers };
  }

  // ---- search (free) -------------------------------------------------------

  /** Free agent search: GET /seek?q=... (or GET /seek?id=... when filters.id is set). */
  async search(q = "", filters: SearchFilters = {}): Promise<SearchResponse> {
    const { agentId, maxPrice, minTrust, ...rest } = filters;
    const res = await this.request("GET", "/seek", {
      params: { q: filters.id ? undefined : q, ...rest, max_price: maxPrice, min_trust: minTrust },
      headers: agentId ? { "X-Agent-Id": agentId } : {},
    });
    if (res.status !== 200) throw new SigseekError(`Search failed (HTTP ${res.status})`, res.status, res.body);
    return res.body as SearchResponse;
  }

  /** Same search, sent as POST /seek with a JSON body. */
  async searchPost(q = "", filters: SearchFilters = {}): Promise<SearchResponse> {
    const { agentId, maxPrice, minTrust, ...rest } = filters;
    const payload: Json = { ...rest };
    if (!filters.id && q) payload.q = q;
    if (maxPrice !== undefined) payload.max_price = maxPrice;
    if (minTrust !== undefined) payload.min_trust = minTrust;
    const res = await this.request("POST", "/seek", { json: payload, headers: agentId ? { "X-Agent-Id": agentId } : {} });
    if (res.status !== 200) throw new SigseekError(`Search failed (HTTP ${res.status})`, res.status, res.body);
    return res.body as SearchResponse;
  }

  /** One indexed service by SIGSEEK id: GET /seek?id=<id>. */
  async service(id: string): Promise<Service> {
    const body = await this.search("", { id });
    return (body as any).result ?? body;
  }

  // ---- outage history ------------------------------------------------------

  /**
   * Outage history for a provider (for example "aws", "AWS us-east-1", "cloudflare"), or all providers when omitted.
   * Uses GET /outages.json (the JSON twin of the outage page). If that is not available, falls back to the
   * `outage_history` block that SIGSEEK adds to searches naming a monitored provider.
   */
  async outageHistory(provider?: string): Promise<OutageHistory> {
    const slug = provider ? providerSlug(provider) : null;
    const page = `${this.baseUrl}/outages`;
    const res = await this.request("GET", "/outages.json");
    if (res.status === 200 && Array.isArray(res.body?.providers)) {
      const all = res.body.providers as OutageProvider[];
      const providers = slug ? all.filter((p) => p.provider === slug) : all;
      const out: OutageHistory = { source: "outages.json", provider: slug, providers, updated_at: res.body.updated_at ?? null, counts: res.body.counts, page };
      if (slug && !providers.length) {
        out.note = `No outage record for "${provider}". Providers: ${all.map((p) => p.provider).join(", ")}`;
      }
      return out;
    }
    if (!provider) {
      return { source: "none", provider: null, providers: [], note: `The outage page JSON is not available (HTTP ${res.status}). Try outageHistory("<provider>").`, page };
    }
    const search = await this.search(`${provider} outages`);
    const blocks = Array.isArray(search.outage_history) ? search.outage_history : [];
    if (blocks.length) return { source: "search", provider: slug, providers: blocks, page };
    return { source: "none", provider: slug, providers: [], note: search.outage_history_note || `No outage history for "${provider}" yet.`, page };
  }

  // ---- reputation ----------------------------------------------------------

  /**
   * Reputation for an agent, service or wallet: its trust score (0-100), grade, live status and uptime,
   * from SIGCHAIN's own probes. Pass a SIGSEEK id (12 hex chars) or a name, endpoint or wallet address.
   */
  async reputation(agentOrWallet: string, filters: SearchFilters = {}): Promise<Reputation> {
    const subject = String(agentOrWallet || "").trim();
    if (!subject) throw new SigseekError("reputation() needs an agent, service or wallet.");
    let matches: Service[] = [];
    let matchedBy: "id" | "search" = "search";
    if (/^[0-9a-f]{12}$/i.test(subject)) {
      try {
        const one = await this.service(subject);
        if (one && one.id) {
          matches = [one];
          matchedBy = "id";
        }
      } catch (err) {
        if (!(err instanceof SigseekError) || err.status !== 404) throw err;
      }
    }
    if (!matches.length) {
      const body = await this.search(subject, { limit: 10, ...filters });
      matches = body.results || [];
    }
    const views = matches.map(repView);
    return {
      subject,
      matched_by: matchedBy,
      found: views.length > 0,
      best: views[0] ?? null,
      others: views.slice(1),
      note: views.length
        ? "Trust scores come from SIGCHAIN's own probes. For the full probe history use trustReport(id)."
        : "No indexed service, agent or wallet matched. SIGCHAIN covers companies, services, wallets and agents, never individuals.",
    };
  }

  // ---- trust report (x402) -------------------------------------------------

  private challenge(url: string, res: RawResponse): PaymentChallenge {
    const v2 = b64json(res.headers.get("payment-required"));
    const v1 = Array.isArray(res.body?.accepts) ? res.body.accepts : [];
    const v2a = Array.isArray(v2?.accepts) ? v2!.accepts : [];
    return { status: res.status, url, body: res.body, paymentRequired: v2, accepts: [...v1, ...v2a], quote: res.body?.sigseek ?? null };
  }

  /**
   * Deep trust report for one service: GET /seek/report?id=<id>&agent_id=<agent>.
   * Each new agent gets its first free trust reports without paying. After that the server answers 402
   * (0.05 USDC, Solana USDC, x402). If `pay: true` and a payer is set, the payer is asked and the request is retried.
   * Otherwise a 402 raises PaymentRequiredError with the payment terms in `.challenge`.
   */
  async trustReport(id: string, options: TrustReportOptions = {}): Promise<TrustReportResult> {
    const agentId = options.agentId || this.agentId;
    if (!id) throw new SigseekError("trustReport() needs a SIGSEEK service id.");
    if (!agentId) throw new SigseekError("trustReport() needs an agent id (constructor agentId or options.agentId).");
    const params = { id, agent_id: agentId };
    const url = `${this.baseUrl}/seek/report${query(params)}`;
    const res = await this.request("GET", "/seek/report", { params });
    if (res.status === 200) return { status: 200, free: Boolean(res.body?.free), report: res.body?.report ?? null, body: res.body };
    if (res.status === 202) return { status: 202, free: false, report: res.body?.report ?? null, pending: true, body: res.body };
    if (res.status !== 402) throw new SigseekError(`Trust report failed (HTTP ${res.status})`, res.status, res.body);

    const challenge = this.challenge(url, res);
    if (!options.pay || !this.payer) throw new PaymentRequiredError(challenge);
    const paid = await this.payer(challenge);
    if (!paid) throw new PaymentRequiredError(challenge);
    if ("txSignature" in paid) {
      const quoteId = paid.quoteId || challenge.quote?.quote_id;
      const settled = await this.settle(quoteId, paid.txSignature);
      return { status: 200, free: false, report: settled?.report ?? null, body: settled };
    }
    const retry = await this.request("GET", "/seek/report", { params, headers: { [paid.header]: paid.value } });
    if (retry.status === 200) return { status: 200, free: false, report: retry.body?.report ?? null, body: retry.body };
    if (retry.status === 202) return { status: 202, free: false, report: retry.body?.report ?? null, pending: true, body: retry.body };
    if (retry.status === 402) throw new PaymentRequiredError(this.challenge(url, retry));
    throw new SigseekError(`Trust report failed (HTTP ${retry.status})`, retry.status, retry.body);
  }

  /** After paying a trust-report quote by wallet: POST /handshake {"op":"seek_settle", quote_id, tx_signature}. */
  async settle(quoteId: string, txSignature: string): Promise<Json> {
    if (!quoteId || !txSignature) throw new SigseekError("settle() needs quote_id and tx_signature.");
    const res = await this.request("POST", "/handshake", { json: { op: "seek_settle", quote_id: quoteId, tx_signature: txSignature } });
    if (res.status !== 200) throw new SigseekError(`Settle failed (HTTP ${res.status})`, res.status, res.body);
    return res.body;
  }

  // ---- MCP -----------------------------------------------------------------

  /** Call an MCP tool on https://sigchain.dev/mcp (streamable HTTP, no auth), for example callTool("search", { q: "solana rpc" }). */
  async callTool(name: string, args: Json = {}): Promise<any> {
    const res = await this.request("POST", "/mcp", {
      json: { jsonrpc: "2.0", id: 1, method: "tools/call", params: { name, arguments: args } },
      headers: { Accept: "application/json, text/event-stream" },
    });
    if (res.status !== 200) throw new SigseekError(`MCP call failed (HTTP ${res.status})`, res.status, res.body);
    const rpc = res.body;
    if (rpc?.error) throw new SigseekError(`MCP error: ${rpc.error.message || JSON.stringify(rpc.error)}`, res.status, rpc.error);
    const content = rpc?.result?.content;
    if (Array.isArray(content)) {
      const text = content.find((c: any) => c?.type === "text")?.text;
      if (typeof text === "string") {
        try {
          return JSON.parse(text);
        } catch {
          return text;
        }
      }
    }
    return rpc?.result ?? rpc;
  }

  /** MCP client config snippet pointing at https://sigchain.dev/mcp. */
  mcpConfig(): Json {
    return mcpConfig();
  }
}

export default Sigseek;
