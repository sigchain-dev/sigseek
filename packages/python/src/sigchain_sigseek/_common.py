"""Shared pieces: constants, errors, request building and response parsing."""

from __future__ import annotations

import base64
import json
import re
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlencode

VERSION = "0.1.0"
DEFAULT_BASE_URL = "https://sigchain.dev"
MCP_URL = "https://sigchain.dev/mcp"

OUTAGE_PROVIDERS: Dict[str, List[str]] = {
    "aws": ["aws", "amazon", "s3"],
    "cloudflare": ["cloudflare", "1.1.1.1"],
    "google-cloud": ["google cloud", "gcp", "gcs", "google-cloud"],
    "google-dns": ["google dns", "google public dns", "8.8.8.8", "google-dns", "doh"],
    "azure": ["azure", "microsoft azure"],
    "github": ["github"],
    "openai": ["openai", "chatgpt"],
    "anthropic": ["anthropic", "claude"],
    "npm": ["npm"],
    "pypi": ["pypi", "pip"],
    "solana": ["solana", "sol"],
    "ethereum": ["ethereum", "eth"],
    "bitcoin": ["bitcoin", "btc"],
    "kraken": ["kraken"],
    "coinbase": ["coinbase"],
    "payai": ["payai"],
}

Json = Dict[str, Any]

# A transport takes (method, url, headers, body_bytes) and returns (status, response_headers_lower, body_bytes).
Transport = Callable[[str, str, Dict[str, str], Optional[bytes]], "tuple[int, Dict[str, str], bytes]"]

# A payer takes a PaymentChallenge dict and returns one of:
#   {"header": "X-PAYMENT" | "PAYMENT-SIGNATURE", "value": "<base64 x402 payment>"}
#   {"tx_signature": "<solana tx signature>", "quote_id": "<optional>"}
#   None  (do not pay)
Payer = Callable[[Json], Optional[Json]]


class SigseekError(Exception):
    """Any SIGSEEK client or HTTP error."""

    def __init__(self, message: str, status: int = 0, body: Any = None) -> None:
        super().__init__(message)
        self.status = status
        self.body = body


class PaymentRequiredError(SigseekError):
    """Raised on HTTP 402 when no payer is used. ``challenge`` holds the x402 payment terms."""

    def __init__(self, challenge: Json) -> None:
        amount = (challenge.get("quote") or {}).get("amount")
        super().__init__(
            "Payment required"
            + (f" ({amount} USDC on Solana via x402)" if amount else "")
            + ". Pass a payer and pay=True to pay, or settle a wallet payment with settle().",
            402,
            challenge.get("body"),
        )
        self.challenge = challenge


def mcp_config() -> Json:
    """MCP client config snippet for SIGSEEK (streamable HTTP, no auth)."""
    return {"mcpServers": {"sigseek": {"type": "http", "url": MCP_URL}}}


def build_url(base: str, path: str, params: Optional[Json] = None) -> str:
    clean = {k: v for k, v in (params or {}).items() if v is not None and v != ""}
    return base + path + (("?" + urlencode(clean)) if clean else "")


def search_params(q: str, filters: Json) -> "tuple[Json, Optional[str]]":
    f = dict(filters)
    agent_id = f.pop("agent_id", None)
    params: Json = {}
    if not f.get("id") and q:
        params["q"] = q
    for key in ("protocol", "network", "status", "limit", "id"):
        if f.get(key) is not None:
            params[key] = f[key]
    if f.get("max_price") is not None:
        params["max_price"] = f["max_price"]
    if f.get("min_trust") is not None:
        params["min_trust"] = f["min_trust"]
    return params, agent_id


def parse_body(headers: Dict[str, str], raw: bytes) -> Json:
    text = raw.decode("utf-8", errors="replace")
    if "text/event-stream" in (headers.get("content-type") or ""):
        data = [line[5:].strip() for line in text.splitlines() if line.startswith("data:")]
        if data:
            text = data[-1]
    if not text:
        return {}
    try:
        parsed = json.loads(text)
    except ValueError:
        return {"raw": text}
    return parsed if isinstance(parsed, dict) else {"data": parsed}


def b64json(value: Optional[str]) -> Optional[Json]:
    if not value:
        return None
    for attempt in (value, value + "=" * (-len(value) % 4)):
        for decoder in (base64.b64decode, base64.urlsafe_b64decode):
            try:
                parsed = json.loads(decoder(attempt).decode("utf-8"))
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                continue
    return None


def challenge_from(url: str, status: int, headers: Dict[str, str], body: Json) -> Json:
    v2 = b64json(headers.get("payment-required"))
    v1 = body.get("accepts") if isinstance(body.get("accepts"), list) else []
    v2a = v2.get("accepts") if isinstance((v2 or {}).get("accepts"), list) else []
    return {
        "status": status,
        "url": url,
        "body": body,
        "payment_required": v2,
        "accepts": list(v1) + list(v2a),
        "quote": body.get("sigseek"),
    }


def provider_slug(provider: str) -> str:
    text = " " + " ".join(str(provider or "").lower().replace(",", " ").split()) + " "
    for slug, words in OUTAGE_PROVIDERS.items():
        if f" {slug} " in text or any(f" {w} " in text for w in words):
            return slug
    return re.sub(r"\s+", "-", str(provider or "").strip().lower())


def rep_view(s: Optional[Json]) -> Optional[Json]:
    if not s:
        return None
    trust = s.get("trust") or {}
    return {
        "id": s.get("id"),
        "name": s.get("name"),
        "endpoint": s.get("endpoint"),
        "protocol": s.get("protocol"),
        "status": (s.get("status") or {}).get("state"),
        "uptime_pct": (s.get("uptime") or {}).get("pct"),
        "trust_score": trust.get("score"),
        "trust_grade": trust.get("grade"),
        "trust_basis": trust.get("basis"),
    }


def reputation_result(subject: str, matched_by: str, matches: List[Json]) -> Json:
    views = [v for v in (rep_view(m) for m in matches) if v]
    return {
        "subject": subject,
        "matched_by": matched_by,
        "found": bool(views),
        "best": views[0] if views else None,
        "others": views[1:],
        "note": "Trust scores come from SIGCHAIN's own probes. For the full probe history use trust_report(id)."
        if views
        else "No indexed service, agent or wallet matched. SIGCHAIN covers companies, services, wallets and agents, never individuals.",
    }


def outage_from_overview(base: str, slug: Optional[str], provider: Optional[str], body: Json) -> Json:
    everything = body.get("providers") or []
    providers = [p for p in everything if p.get("provider") == slug] if slug else list(everything)
    out: Json = {
        "source": "outages.json",
        "provider": slug,
        "providers": providers,
        "updated_at": body.get("updated_at"),
        "counts": body.get("counts"),
        "page": f"{base}/outages",
    }
    if slug and not providers:
        out["note"] = f'No outage record for "{provider}". Providers: ' + ", ".join(str(p.get("provider")) for p in everything)
    return out


def outage_from_search(base: str, slug: Optional[str], provider: Optional[str], search: Json) -> Json:
    blocks = search.get("outage_history") if isinstance(search.get("outage_history"), list) else []
    if blocks:
        return {"source": "search", "provider": slug, "providers": blocks, "page": f"{base}/outages"}
    return {
        "source": "none",
        "provider": slug,
        "providers": [],
        "note": search.get("outage_history_note") or f'No outage history for "{provider}" yet.',
        "page": f"{base}/outages",
    }


ID_RE = re.compile(r"^[0-9a-f]{12}$", re.IGNORECASE)
