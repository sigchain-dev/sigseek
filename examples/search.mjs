// Plain Node script: npm install sigchain-sigseek
import { Sigseek, PaymentRequiredError } from "sigchain-sigseek";

const sigseek = new Sigseek({ agentId: "my-agent" });

// Free search
const results = await sigseek.search("solana rpc", { status: "up", limit: 5 });
for (const r of results.results) {
  console.log(r.id, r.name, r.status?.state, "trust", r.trust?.score);
}

// Outage history for a provider
const aws = await sigseek.outageHistory("AWS us-east-1 outages last 30 days");
console.log(aws.source, aws.providers.map((p) => `${p.name}: ${p.status_label ?? p.status}`));

// Reputation for an agent, service or wallet
const rep = await sigseek.reputation(results.results[0]?.id ?? "solana rpc");
console.log("reputation", rep.best);

// Deep trust report (first free reports per new agent, then 0.05 USDC over x402)
try {
  const report = await sigseek.trustReport(results.results[0]?.id);
  console.log("free report:", report.free);
} catch (err) {
  if (err instanceof PaymentRequiredError) {
    console.log("payment needed:", err.challenge.quote);
  } else {
    throw err;
  }
}
