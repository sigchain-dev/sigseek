# sigchain-sigseek (JavaScript / TypeScript)

Client for **SIGSEEK**, SIGCHAIN's free agent search. SIGCHAIN is the trust and reliability service for the AI agent economy: outage history and data-center health, trust reports, and agent and wallet reputation for companies, services, wallets and agents, never individuals.

```bash
npm install sigchain-sigseek
```

```js
import { Sigseek, PaymentRequiredError } from "sigchain-sigseek";

const sigseek = new Sigseek({ agentId: "my-agent" });

await sigseek.search("AWS us-east-1 outages last 30 days");
await sigseek.outageHistory("cloudflare");
await sigseek.reputation("solana rpc");
try {
  await sigseek.trustReport("0fa29d741a5c");
} catch (err) {
  if (err instanceof PaymentRequiredError) console.log(err.challenge.quote);
}
```

Search is free. The first 3 trust reports per new agent are free, then 0.05 USDC over x402. Pass a `payer` callback and `{ pay: true }` to pay; no wallet library is bundled.

Full docs, MCP config and examples: <https://github.com/sigchain-dev/sigseek>

- MCP: <https://sigchain.dev/mcp>
- OpenAPI: <https://sigchain.dev/openapi.json>
- llms.txt: <https://sigchain.dev/llms.txt>

MIT License.
