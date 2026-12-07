// Use SIGSEEK as LangChain.js tools: npm install sigchain-sigseek @langchain/core zod
import { tool } from "@langchain/core/tools";
import { z } from "zod";
import { Sigseek } from "sigchain-sigseek";

const sigseek = new Sigseek({ agentId: "my-langchain-agent" });

export const sigseekSearch = tool(
  async ({ query }) => JSON.stringify(await sigseek.search(query, { limit: 5 })),
  {
    name: "sigseek_search",
    description: "Search SIGSEEK for x402 services, MCP servers and A2A agents, with live status, price, uptime and trust score. Free.",
    schema: z.object({ query: z.string() }),
  },
);

export const sigseekOutageHistory = tool(
  async ({ provider }) => JSON.stringify(await sigseek.outageHistory(provider)),
  {
    name: "sigseek_outage_history",
    description: "Get SIGCHAIN outage history and current status for a provider such as AWS, Cloudflare, GitHub or Solana.",
    schema: z.object({ provider: z.string() }),
  },
);

export const sigseekReputation = tool(
  async ({ subject }) => JSON.stringify(await sigseek.reputation(subject)),
  {
    name: "sigseek_reputation",
    description: "Get the reputation (trust score, grade, uptime) of an agent, service or wallet from SIGCHAIN's own probes.",
    schema: z.object({ subject: z.string() }),
  },
);
