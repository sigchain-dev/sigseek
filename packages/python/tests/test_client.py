import asyncio
import base64
import json
import unittest
from urllib.parse import urlparse, parse_qs

from sigchain_sigseek import AsyncSigseek, PaymentRequiredError, Sigseek, mcp_config

SERVICE = {
    "id": "0fa29d741a5c",
    "name": "Solana RPC Example",
    "endpoint": "https://rpc.example.com",
    "protocol": "x402",
    "status": {"state": "up", "latency_ms": 120},
    "uptime": {"probes": 100, "ok": 99, "pct": 99},
    "trust": {"score": 82, "grade": "A", "basis": "probes"},
}
SEARCH = {"protocol": "sigseek-v1", "query": "solana rpc", "filters": {}, "total_matches": 1, "returned": 1, "results": [SERVICE]}
OUTAGES = {
    "protocol": "sigchain-outages-v1",
    "updated_at": "2026-12-07T19:00:00+00:00",
    "counts": {"down": 0, "degraded": 1, "operational": 1},
    "providers": [
        {"provider": "aws", "name": "AWS", "status": "operational", "recent_incidents": []},
        {"provider": "cloudflare", "name": "Cloudflare", "status": "degraded", "recent_incidents": []},
    ],
}
QUOTE_402 = {
    "x402Version": 1,
    "error": "X-PAYMENT header is required",
    "accepts": [{"scheme": "exact", "network": "solana", "maxAmountRequired": "50000"}],
    "sigseek": {"op": "report_quote", "quote_id": "rq-123", "service_id": "0fa29d741a5c", "amount": "0.05"},
}
V2 = base64.b64encode(json.dumps({"x402Version": 2, "accepts": [{"scheme": "exact", "amount": "50000"}]}).encode()).decode()


class FakeTransport:
    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def __call__(self, method, url, headers, body):
        u = urlparse(url)
        self.calls.append({"method": method, "url": u, "query": {k: v[0] for k, v in parse_qs(u.query).items()},
                           "headers": headers, "body": json.loads(body) if body else None})
        handler = self.routes.get(f"{method} {u.path}")
        if handler is None:
            return 404, {"content-type": "application/json"}, b'{"error":"not_found"}'
        status, rh, payload = handler(self.calls[-1]) if callable(handler) else handler
        raw = payload.encode() if isinstance(payload, str) else json.dumps(payload).encode()
        return status, {"content-type": "application/json", **rh}, raw


def ok(body, headers=None):
    return 200, headers or {}, body


class SyncTests(unittest.TestCase):
    def test_search_filters(self):
        t = FakeTransport({"GET /seek": ok(SEARCH)})
        c = Sigseek(agent_id="my-agent", transport=t)
        res = c.search("solana rpc", protocol="x402", max_price="0.05", min_trust=70, status="up", limit=5)
        self.assertEqual(res["results"][0]["id"], "0fa29d741a5c")
        q = t.calls[0]["query"]
        self.assertEqual(q["q"], "solana rpc")
        self.assertEqual(q["max_price"], "0.05")
        self.assertEqual(q["min_trust"], "70")
        self.assertEqual(t.calls[0]["headers"]["X-Agent-Id"], "my-agent")

    def test_search_post(self):
        t = FakeTransport({"POST /seek": ok(SEARCH)})
        Sigseek(transport=t).search_post("solana rpc", min_trust=50)
        self.assertEqual(t.calls[0]["body"], {"min_trust": 50, "q": "solana rpc"})

    def test_outage_history_overview(self):
        t = FakeTransport({"GET /outages.json": ok(OUTAGES)})
        c = Sigseek(transport=t)
        self.assertEqual(len(c.outage_history()["providers"]), 2)
        aws = c.outage_history("AWS us-east-1")
        self.assertEqual(aws["source"], "outages.json")
        self.assertEqual([p["provider"] for p in aws["providers"]], ["aws"])

    def test_outage_history_fallback(self):
        t = FakeTransport({"GET /seek": ok({**SEARCH, "outage_history": [{"provider": "cloudflare", "status": "degraded"}]})})
        r = Sigseek(transport=t).outage_history("cloudflare")
        self.assertEqual(r["source"], "search")
        self.assertEqual(t.calls[1]["query"]["q"], "cloudflare outages")

    def test_reputation(self):
        def seek(call):
            if "id" in call["query"]:
                return ok({"protocol": "sigseek-v1", "result": SERVICE})
            return ok(SEARCH)
        c = Sigseek(transport=FakeTransport({"GET /seek": seek}))
        by_id = c.reputation("0fa29d741a5c")
        self.assertEqual(by_id["matched_by"], "id")
        self.assertEqual(by_id["best"]["trust_score"], 82)
        self.assertEqual(c.reputation("solana rpc")["best"]["trust_grade"], "A")

    def test_free_trust_report(self):
        t = FakeTransport({"GET /seek/report": ok({"op": "report", "free": True, "report": {"trust": SERVICE["trust"]}})})
        r = Sigseek(agent_id="my-agent", transport=t).trust_report("0fa29d741a5c")
        self.assertTrue(r["free"])
        self.assertEqual(t.calls[0]["query"]["agent_id"], "my-agent")

    def test_402_raises_with_challenge(self):
        t = FakeTransport({"GET /seek/report": (402, {"payment-required": V2}, QUOTE_402)})
        with self.assertRaises(PaymentRequiredError) as ctx:
            Sigseek(agent_id="my-agent", transport=t).trust_report("0fa29d741a5c")
        ch = ctx.exception.challenge
        self.assertEqual(ch["quote"]["quote_id"], "rq-123")
        self.assertEqual(len(ch["accepts"]), 2)
        self.assertEqual(ch["payment_required"]["x402Version"], 2)

    def test_payer_header_retry(self):
        def report(call):
            if call["headers"].get("X-PAYMENT"):
                return ok({"op": "report", "report": {"ok": True}})
            return 402, {}, QUOTE_402
        t = FakeTransport({"GET /seek/report": report})
        c = Sigseek(agent_id="my-agent", payer=lambda ch: {"header": "X-PAYMENT", "value": "cGF5"}, transport=t)
        r = c.trust_report("0fa29d741a5c", pay=True)
        self.assertTrue(r["report"]["ok"])
        self.assertEqual(len(t.calls), 2)

    def test_payer_tx_signature_settles(self):
        t = FakeTransport({"GET /seek/report": (402, {}, QUOTE_402), "POST /handshake": ok({"op": "report", "report": {"settled": True}})})
        c = Sigseek(agent_id="my-agent", payer=lambda ch: {"tx_signature": "sig123"}, transport=t)
        r = c.trust_report("0fa29d741a5c", pay=True)
        self.assertTrue(r["report"]["settled"])
        self.assertEqual(t.calls[1]["body"], {"op": "seek_settle", "quote_id": "rq-123", "tx_signature": "sig123"})

    def test_mcp_sse(self):
        rpc = {"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": json.dumps(SEARCH)}]}}
        t = FakeTransport({"POST /mcp": (200, {"content-type": "text/event-stream"}, f"event: message\ndata: {json.dumps(rpc)}\n\n")})
        r = Sigseek(transport=t).call_tool("search", {"q": "solana rpc"})
        self.assertEqual(r["results"][0]["name"], "Solana RPC Example")

    def test_mcp_config(self):
        self.assertEqual(mcp_config()["mcpServers"]["sigseek"]["url"], "https://sigchain.dev/mcp")


class AsyncTests(unittest.TestCase):
    def test_async_search_and_reputation(self):
        t = FakeTransport({"GET /seek": ok(SEARCH), "GET /outages.json": ok(OUTAGES)})
        c = AsyncSigseek(transport=t)

        async def run():
            s = await c.search("solana rpc", limit=1)
            r = await c.reputation("solana rpc")
            o = await c.outage_history("cloudflare")
            return s, r, o
        s, r, o = asyncio.run(run())
        self.assertEqual(s["returned"], 1)
        self.assertEqual(r["best"]["trust_score"], 82)
        self.assertEqual(o["providers"][0]["provider"], "cloudflare")

    def test_async_payer(self):
        def report(call):
            if call["headers"].get("PAYMENT-SIGNATURE"):
                return ok({"op": "report", "report": {"ok": True}})
            return 402, {}, QUOTE_402

        async def payer(ch):
            return {"header": "PAYMENT-SIGNATURE", "value": "cGF5"}
        c = AsyncSigseek(agent_id="a", payer=payer, transport=FakeTransport({"GET /seek/report": report}))
        r = asyncio.run(c.trust_report("0fa29d741a5c", pay=True))
        self.assertTrue(r["report"]["ok"])

    def test_async_402(self):
        c = AsyncSigseek(agent_id="a", transport=FakeTransport({"GET /seek/report": (402, {}, QUOTE_402)}))
        with self.assertRaises(PaymentRequiredError):
            asyncio.run(c.trust_report("0fa29d741a5c"))


if __name__ == "__main__":
    unittest.main()
