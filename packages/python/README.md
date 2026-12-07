# sigchain-sigseek (Python)

Client for **SIGSEEK**, SIGCHAIN's free agent search, with sync (`Sigseek`) and async (`AsyncSigseek`) APIs. SIGCHAIN is the trust and reliability service for the AI agent economy: outage history and data-center health, trust reports, and agent and wallet reputation for companies, services, wallets and agents, never individuals.

```bash
pip install sigchain-sigseek
```

```python
from sigchain_sigseek import Sigseek, PaymentRequiredError

sigseek = Sigseek(agent_id="my-agent")

sigseek.search("AWS us-east-1 outages last 30 days")
sigseek.outage_history("cloudflare")
sigseek.reputation("solana rpc")
try:
    sigseek.trust_report("0fa29d741a5c")
except PaymentRequiredError as err:
    print(err.challenge["quote"])
```

Search is free. The first 3 trust reports per new agent are free, then 0.05 USDC over x402. Pass a `payer` callback and `pay=True` to pay; no wallet library is bundled.

Full docs, MCP config and examples: <https://github.com/sigchain-dev/sigseek>

- MCP: <https://sigchain.dev/mcp>
- OpenAPI: <https://sigchain.dev/openapi.json>
- llms.txt: <https://sigchain.dev/llms.txt>

MIT License.
