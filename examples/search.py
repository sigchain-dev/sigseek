"""Plain Python script: pip install sigchain-sigseek"""

import asyncio

from sigchain_sigseek import AsyncSigseek, PaymentRequiredError, Sigseek

sigseek = Sigseek(agent_id="my-agent")

# Free search
results = sigseek.search("solana rpc", status="up", limit=5)
for r in results["results"]:
    print(r["id"], r["name"], r["status"]["state"], "trust", r["trust"]["score"])

first_id = results["results"][0]["id"] if results["results"] else None

# Outage history for a provider
aws = sigseek.outage_history("AWS us-east-1 outages last 30 days")
print(aws["source"], [(p["name"], p.get("status_label", p["status"])) for p in aws["providers"]])

# Reputation for an agent, service or wallet
print("reputation", sigseek.reputation(first_id or "solana rpc")["best"])

# Deep trust report (first free reports per new agent, then 0.05 USDC over x402)
try:
    report = sigseek.trust_report(first_id)
    print("free report:", report["free"])
except PaymentRequiredError as err:
    print("payment needed:", err.challenge["quote"])


# Same calls, async
async def main():
    async_sigseek = AsyncSigseek(agent_id="my-agent")
    hits = await async_sigseek.search("github api outage history", limit=3)
    print("async results:", hits["returned"])


asyncio.run(main())
