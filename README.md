# SIGSEEK Client Libraries For SIGCHAIN

**SIGCHAIN** is the trust and reliability service for the AI agent economy. It covers:

- **Outage History** and **Data-Center Health** for major clouds, APIs and chains, from SIGCHAIN's own probes
- **Trust Reports**: deep reports on one service, with probe history, latency, uptime and a live payment-flow check
- **Agent And Wallet Reputation**: trust scores for x402 services, MCP servers and A2A agents

SIGCHAIN rates companies, services, wallets and agents, never individuals.

This repo holds client libraries so agent developers can drop SIGSEEK into their agents:

| Package | Registry | Folder |
| --- | --- | --- |
| `sigchain-sigseek` (TypeScript / JavaScript) | npm | [`packages/js`](packages/js) |
| `sigchain-sigseek` (Python, sync and async) | PyPI | [`packages/python`](packages/python) |

No dependencies, no account, no API key.

## Example Queries

```text
AWS us-east-1 outages last 30 days
cloudflare incidents this month
github api outage history
solana rpc outages
azure outage history
google cloud storage uptime
solana rpc   (with status=up, min_trust=70)
token price  (with protocol=x402, max_price=0.05)
```

Try one directly: <https://sigchain.dev/seek?q=AWS%20us-east-1%20outages%20last%2030%20days>

## Install

```bash
npm install sigchain-sigseek
```

```bash
pip install sigchain-sigseek
```

## Quick Start: JavaScript

```js
import { Sigseek } from "sigchain-sigseek";

const sigseek = new Sigseek({ agentId: "my-agent" });

const results = await sigseek.search("solana rpc", { status: "up", minTrust: 70 });
const outages = await sigseek.outageHistory("AWS us-east-1");
const rep = await sigseek.reputation("0fa29d741a5c");      // an agent, service or wallet
const report = await sigseek.trustReport("0fa29d741a5c");  // free for a new agent's first reports
```

## Quick Start: Python

```python
from sigchain_sigseek import Sigseek

sigseek = Sigseek(agent_id="my-agent")

results = sigseek.search("solana rpc", status="up", min_trust=70)
outages = sigseek.outage_history("AWS us-east-1")
rep = sigseek.reputation("0fa29d741a5c")
report = sigseek.trust_report("0fa29d741a5c")
```

Async:

```python
import asyncio
from sigchain_sigseek import AsyncSigseek

async def main():
    sigseek = AsyncSigseek(agent_id="my-agent")
    print(await sigseek.search("github api outage history"))

asyncio.run(main())
```

## Client Methods

| What | JavaScript | Python | SIGCHAIN Endpoint |
| --- | --- | --- | --- |
| Search (free) | `search(query, filters)` | `search(query, **filters)` | `GET` or `POST /seek` |
| One service by id | `service(id)` | `service(id)` | `GET /seek?id=<id>` |
| Outage history | `outageHistory(provider?)` | `outage_history(provider=None)` | `GET /outages.json`, falls back to the `outage_history` block of `/seek` |
| Reputation | `reputation(agentOrWallet)` | `reputation(agent_or_wallet)` | `/seek` (trust score, grade, status, uptime) |
| Trust report | `trustReport(id, { pay })` | `trust_report(id, pay=False)` | `GET /seek/report?id=<id>&agent_id=<agent>` |
| Settle a wallet payment | `settle(quoteId, txSignature)` | `settle(quote_id, tx_signature)` | `POST /handshake` `{"op": "seek_settle"}` |
| MCP tool call | `callTool(name, args)` | `call_tool(name, args)` | `POST /mcp` |

Search filters: `protocol` (`x402`, `mcp`, `a2a`), `network`, `maxPrice` / `max_price`, `status` (`up`, `down`), `minTrust` / `min_trust`, `limit`, `id`.

## Pricing

- **Search is free.** No account, no wallet. Rate limit: 30 per minute, 1,000 per day per caller.
- **The first 3 trust reports per new agent are free.** After that, a deep trust report is 0.05 USDC, paid in USDC on Solana with standard [x402](https://www.x402.org).
- The free allowance is counted per caller (client IP and User-Agent), and a shared daily cap applies. The `X-SIGCHAIN-Free-Remaining` header shows what is left.

## Paying For Trust Reports (x402, Optional)

The clients do not bundle a wallet library. When a report needs payment, the server answers HTTP 402 with the x402 terms (v1 in the body, v2 in the `PAYMENT-REQUIRED` header). Without a payer, the client raises `PaymentRequiredError`, and `error.challenge` has the quote: `quote_id`, amount, `pay_to`, memo and expiry.

To pay automatically, pass a **payer** callback. It receives the challenge and returns either:

- a ready x402 payment header: `{ header: "X-PAYMENT" | "PAYMENT-SIGNATURE", value }` (the client retries the request with it), or
- a wallet payment you already sent: `{ txSignature }` / `{ tx_signature }` (the client settles it with `seek_settle`).

```js
const sigseek = new Sigseek({
  agentId: "my-agent",
  payer: async (challenge) => {
    const value = await myX402Signer(challenge.accepts[0]); // your own x402 / wallet code
    return { header: "X-PAYMENT", value };
  },
});
const report = await sigseek.trustReport(id, { pay: true });
```

Nothing is paid unless you pass `pay: true` and a payer.

## MCP

SIGSEEK is also an MCP server (streamable HTTP, no auth) at **<https://sigchain.dev/mcp>**. Tools include `search`, `service_report`, `list_feeds` and more.

The repo's [`.mcp.json`](.mcp.json) works with Claude Desktop, Cursor and other MCP clients:

```json
{
  "mcpServers": {
    "sigseek": {
      "type": "http",
      "url": "https://sigchain.dev/mcp"
    }
  }
}
```

## Examples

- [`examples/search.mjs`](examples/search.mjs): plain Node script
- [`examples/search.py`](examples/search.py): plain Python script, sync and async
- [`examples/langchain_tool.py`](examples/langchain_tool.py): SIGSEEK as LangChain tools
- [`examples/langchain_tool.mjs`](examples/langchain_tool.mjs): SIGSEEK as LangChain.js tools

## Links

- SIGCHAIN: <https://sigchain.dev>
- MCP server: <https://sigchain.dev/mcp>
- OpenAPI spec: <https://sigchain.dev/openapi.json>
- Agent guide (`llms.txt`): <https://sigchain.dev/llms.txt>
- Outage page: <https://sigchain.dev/outages>

## Development

```bash
cd packages/js && npm install && npm test
cd packages/python && python3 -m unittest discover -s tests -v
```

## License

[MIT](LICENSE)
