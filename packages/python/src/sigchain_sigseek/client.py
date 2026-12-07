"""Sync (Sigseek) and async (AsyncSigseek) clients."""

from __future__ import annotations

import asyncio
import inspect
import json
import urllib.error
import urllib.request
from typing import Any, Dict, Optional

from ._common import (
    DEFAULT_BASE_URL,
    ID_RE,
    VERSION,
    Json,
    Payer,
    PaymentRequiredError,
    SigseekError,
    Transport,
    build_url,
    challenge_from,
    mcp_config,
    outage_from_overview,
    outage_from_search,
    parse_body,
    provider_slug,
    reputation_result,
    search_params,
)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def urllib_transport(timeout: float) -> Transport:
    def send(method: str, url: str, headers: Dict[str, str], body: Optional[bytes]):
        req = urllib.request.Request(url, data=body, method=method, headers=headers)
        try:
            with _OPENER.open(req, timeout=timeout) as res:
                return res.status, {k.lower(): v for k, v in res.headers.items()}, res.read()
        except urllib.error.HTTPError as err:  # 3xx/4xx/5xx: still a response
            return err.code, {k.lower(): v for k, v in (err.headers or {}).items()}, err.read()
        except (urllib.error.URLError, OSError, TimeoutError) as err:
            raise SigseekError(f"Request failed: {err}") from err

    return send


class _Base:
    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        *,
        agent_id: Optional[str] = None,
        payer: Optional[Payer] = None,
        timeout: float = 20.0,
        transport: Optional[Transport] = None,
        user_agent: Optional[str] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.agent_id = agent_id
        self.payer = payer
        self.timeout = timeout
        self.transport = transport or urllib_transport(timeout)
        self.user_agent = user_agent or f"sigchain-sigseek-python/{VERSION}"

    def _prepare(self, method: str, path: str, params: Optional[Json], payload: Any, headers: Optional[Dict[str, str]]):
        url = build_url(self.base_url, path, params)
        h = {"Accept": "application/json", "User-Agent": self.user_agent}
        if self.agent_id:
            h["X-Agent-Id"] = self.agent_id
        h.update(headers or {})
        body = None
        if payload is not None:
            h["Content-Type"] = "application/json"
            body = json.dumps(payload).encode("utf-8")
        return url, h, body


def _check(status: int, body: Json, what: str) -> Json:
    if status != 200:
        raise SigseekError(f"{what} failed (HTTP {status})", status, body)
    return body


def _report_result(status: int, body: Json) -> Json:
    out: Json = {"status": status, "free": bool(body.get("free")), "report": body.get("report"), "body": body}
    if status == 202:
        out["pending"] = True
    return out


def _unwrap_mcp(rpc: Json, status: int) -> Any:
    if isinstance(rpc, dict) and rpc.get("error"):
        err = rpc["error"]
        raise SigseekError(f"MCP error: {err.get('message') if isinstance(err, dict) else err}", status, err)
    result = rpc.get("result", rpc) if isinstance(rpc, dict) else rpc
    content = result.get("content") if isinstance(result, dict) else None
    if isinstance(content, list):
        for c in content:
            if isinstance(c, dict) and c.get("type") == "text" and isinstance(c.get("text"), str):
                try:
                    return json.loads(c["text"])
                except ValueError:
                    return c["text"]
    return result


class Sigseek(_Base):
    """Synchronous SIGSEEK client."""

    def _request(self, method: str, path: str, *, params: Optional[Json] = None, payload: Any = None,
                 headers: Optional[Dict[str, str]] = None):
        url, h, body = self._prepare(method, path, params, payload, headers)
        status, rh, raw = self.transport(method, url, h, body)
        return url, status, rh, parse_body(rh, raw)

    # ---- search (free) -------------------------------------------------------

    def search(self, q: str = "", **filters: Any) -> Json:
        """Free agent search: GET /seek?q=... Filters: protocol, network, max_price, status, min_trust, limit, id, agent_id."""
        params, agent_id = search_params(q, filters)
        _, status, _, body = self._request("GET", "/seek", params=params, headers={"X-Agent-Id": agent_id} if agent_id else None)
        return _check(status, body, "Search")

    def search_post(self, q: str = "", **filters: Any) -> Json:
        """Same search as POST /seek with a JSON body."""
        params, agent_id = search_params(q, filters)
        _, status, _, body = self._request("POST", "/seek", payload=params, headers={"X-Agent-Id": agent_id} if agent_id else None)
        return _check(status, body, "Search")

    def service(self, id: str) -> Json:
        """One indexed service by SIGSEEK id: GET /seek?id=<id>."""
        body = self.search(id=id)
        return body.get("result", body)

    # ---- outage history ------------------------------------------------------

    def outage_history(self, provider: Optional[str] = None) -> Json:
        """Outage history for a provider ("aws", "AWS us-east-1", "cloudflare"), or all providers.
        Uses GET /outages.json; falls back to the ``outage_history`` block of a SIGSEEK search."""
        slug = provider_slug(provider) if provider else None
        _, status, _, body = self._request("GET", "/outages.json")
        if status == 200 and isinstance(body.get("providers"), list):
            return outage_from_overview(self.base_url, slug, provider, body)
        if not provider:
            return {"source": "none", "provider": None, "providers": [], "page": f"{self.base_url}/outages",
                    "note": f'The outage page JSON is not available (HTTP {status}). Try outage_history("<provider>").'}
        return outage_from_search(self.base_url, slug, provider, self.search(f"{provider} outages"))

    # ---- reputation ----------------------------------------------------------

    def reputation(self, agent_or_wallet: str, **filters: Any) -> Json:
        """Reputation (trust score 0-100, grade, live status, uptime) for an agent, service or wallet.
        Pass a SIGSEEK id (12 hex chars) or a name, endpoint or wallet address."""
        subject = str(agent_or_wallet or "").strip()
        if not subject:
            raise SigseekError("reputation() needs an agent, service or wallet.")
        if ID_RE.match(subject):
            try:
                one = self.service(subject)
                if isinstance(one, dict) and one.get("id"):
                    return reputation_result(subject, "id", [one])
            except SigseekError as err:
                if err.status != 404:
                    raise
        body = self.search(subject, **{"limit": 10, **filters})
        return reputation_result(subject, "search", body.get("results") or [])

    # ---- trust report (x402) -------------------------------------------------

    def trust_report(self, id: str, *, agent_id: Optional[str] = None, pay: bool = False) -> Json:
        """Deep trust report: GET /seek/report?id=<id>&agent_id=<agent>.
        Each new agent gets its first free trust reports. After that the server answers 402 (0.05 USDC, Solana USDC, x402).
        With pay=True and a payer, the payer is asked and the request retried; otherwise PaymentRequiredError is raised."""
        agent = agent_id or self.agent_id
        if not id:
            raise SigseekError("trust_report() needs a SIGSEEK service id.")
        if not agent:
            raise SigseekError("trust_report() needs an agent id (constructor agent_id or agent_id=).")
        params = {"id": id, "agent_id": agent}
        url, status, rh, body = self._request("GET", "/seek/report", params=params)
        if status in (200, 202):
            return _report_result(status, body)
        if status != 402:
            raise SigseekError(f"Trust report failed (HTTP {status})", status, body)
        challenge = challenge_from(url, status, rh, body)
        if not pay or not self.payer:
            raise PaymentRequiredError(challenge)
        paid = self.payer(challenge)
        if inspect.isawaitable(paid):
            raise SigseekError("This payer is async; use AsyncSigseek.")
        if not paid:
            raise PaymentRequiredError(challenge)
        if paid.get("tx_signature"):
            settled = self.settle(paid.get("quote_id") or (challenge.get("quote") or {}).get("quote_id"), paid["tx_signature"])
            return {"status": 200, "free": False, "report": settled.get("report"), "body": settled}
        url, status, rh, body = self._request("GET", "/seek/report", params=params, headers={paid["header"]: paid["value"]})
        if status in (200, 202):
            return _report_result(status, body)
        if status == 402:
            raise PaymentRequiredError(challenge_from(url, status, rh, body))
        raise SigseekError(f"Trust report failed (HTTP {status})", status, body)

    def settle(self, quote_id: str, tx_signature: str) -> Json:
        """After paying a trust-report quote by wallet: POST /handshake {"op": "seek_settle", ...}."""
        if not quote_id or not tx_signature:
            raise SigseekError("settle() needs quote_id and tx_signature.")
        _, status, _, body = self._request("POST", "/handshake", payload={"op": "seek_settle", "quote_id": quote_id, "tx_signature": tx_signature})
        return _check(status, body, "Settle")

    # ---- MCP -----------------------------------------------------------------

    def call_tool(self, name: str, arguments: Optional[Json] = None) -> Any:
        """Call an MCP tool on https://sigchain.dev/mcp, e.g. call_tool("search", {"q": "solana rpc"})."""
        _, status, _, body = self._request(
            "POST", "/mcp",
            payload={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments or {}}},
            headers={"Accept": "application/json, text/event-stream"},
        )
        _check(status, body, "MCP call")
        return _unwrap_mcp(body, status)

    @staticmethod
    def mcp_config() -> Json:
        return mcp_config()


class AsyncSigseek(_Base):
    """Async SIGSEEK client. Same API as Sigseek, with await. Runs the standard-library HTTP call in a thread."""

    async def _request(self, method: str, path: str, *, params: Optional[Json] = None, payload: Any = None,
                       headers: Optional[Dict[str, str]] = None):
        url, h, body = self._prepare(method, path, params, payload, headers)
        status, rh, raw = await asyncio.to_thread(self.transport, method, url, h, body)
        return url, status, rh, parse_body(rh, raw)

    async def search(self, q: str = "", **filters: Any) -> Json:
        params, agent_id = search_params(q, filters)
        _, status, _, body = await self._request("GET", "/seek", params=params, headers={"X-Agent-Id": agent_id} if agent_id else None)
        return _check(status, body, "Search")

    async def search_post(self, q: str = "", **filters: Any) -> Json:
        params, agent_id = search_params(q, filters)
        _, status, _, body = await self._request("POST", "/seek", payload=params, headers={"X-Agent-Id": agent_id} if agent_id else None)
        return _check(status, body, "Search")

    async def service(self, id: str) -> Json:
        body = await self.search(id=id)
        return body.get("result", body)

    async def outage_history(self, provider: Optional[str] = None) -> Json:
        slug = provider_slug(provider) if provider else None
        _, status, _, body = await self._request("GET", "/outages.json")
        if status == 200 and isinstance(body.get("providers"), list):
            return outage_from_overview(self.base_url, slug, provider, body)
        if not provider:
            return {"source": "none", "provider": None, "providers": [], "page": f"{self.base_url}/outages",
                    "note": f'The outage page JSON is not available (HTTP {status}). Try outage_history("<provider>").'}
        return outage_from_search(self.base_url, slug, provider, await self.search(f"{provider} outages"))

    async def reputation(self, agent_or_wallet: str, **filters: Any) -> Json:
        subject = str(agent_or_wallet or "").strip()
        if not subject:
            raise SigseekError("reputation() needs an agent, service or wallet.")
        if ID_RE.match(subject):
            try:
                one = await self.service(subject)
                if isinstance(one, dict) and one.get("id"):
                    return reputation_result(subject, "id", [one])
            except SigseekError as err:
                if err.status != 404:
                    raise
        body = await self.search(subject, **{"limit": 10, **filters})
        return reputation_result(subject, "search", body.get("results") or [])

    async def trust_report(self, id: str, *, agent_id: Optional[str] = None, pay: bool = False) -> Json:
        agent = agent_id or self.agent_id
        if not id:
            raise SigseekError("trust_report() needs a SIGSEEK service id.")
        if not agent:
            raise SigseekError("trust_report() needs an agent id (constructor agent_id or agent_id=).")
        params = {"id": id, "agent_id": agent}
        url, status, rh, body = await self._request("GET", "/seek/report", params=params)
        if status in (200, 202):
            return _report_result(status, body)
        if status != 402:
            raise SigseekError(f"Trust report failed (HTTP {status})", status, body)
        challenge = challenge_from(url, status, rh, body)
        if not pay or not self.payer:
            raise PaymentRequiredError(challenge)
        paid = self.payer(challenge)
        if inspect.isawaitable(paid):
            paid = await paid
        if not paid:
            raise PaymentRequiredError(challenge)
        if paid.get("tx_signature"):
            settled = await self.settle(paid.get("quote_id") or (challenge.get("quote") or {}).get("quote_id"), paid["tx_signature"])
            return {"status": 200, "free": False, "report": settled.get("report"), "body": settled}
        url, status, rh, body = await self._request("GET", "/seek/report", params=params, headers={paid["header"]: paid["value"]})
        if status in (200, 202):
            return _report_result(status, body)
        if status == 402:
            raise PaymentRequiredError(challenge_from(url, status, rh, body))
        raise SigseekError(f"Trust report failed (HTTP {status})", status, body)

    async def settle(self, quote_id: str, tx_signature: str) -> Json:
        if not quote_id or not tx_signature:
            raise SigseekError("settle() needs quote_id and tx_signature.")
        _, status, _, body = await self._request("POST", "/handshake", payload={"op": "seek_settle", "quote_id": quote_id, "tx_signature": tx_signature})
        return _check(status, body, "Settle")

    async def call_tool(self, name: str, arguments: Optional[Json] = None) -> Any:
        _, status, _, body = await self._request(
            "POST", "/mcp",
            payload={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments or {}}},
            headers={"Accept": "application/json, text/event-stream"},
        )
        _check(status, body, "MCP call")
        return _unwrap_mcp(body, status)

    @staticmethod
    def mcp_config() -> Json:
        return mcp_config()
