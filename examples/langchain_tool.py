"""Use SIGSEEK as LangChain tools: pip install sigchain-sigseek langchain-core"""

from langchain_core.tools import tool

from sigchain_sigseek import Sigseek

sigseek = Sigseek(agent_id="my-langchain-agent")


@tool
def sigseek_search(query: str) -> dict:
    """Search SIGSEEK for x402 services, MCP servers and A2A agents, with live status, price, uptime and trust score. Free."""
    body = sigseek.search(query, limit=5)
    return {"results": body.get("results", []), "outage_history": body.get("outage_history", [])}


@tool
def sigseek_outage_history(provider: str) -> dict:
    """Get SIGCHAIN outage history and current status for a provider such as AWS, Cloudflare, GitHub or Solana."""
    return sigseek.outage_history(provider)


@tool
def sigseek_reputation(agent_or_wallet: str) -> dict:
    """Get the reputation (trust score, grade, uptime) of an agent, service or wallet from SIGCHAIN's own probes."""
    return sigseek.reputation(agent_or_wallet)


# Give the tools to your agent, e.g. with LangGraph:
# from langgraph.prebuilt import create_react_agent
# agent = create_react_agent(model, [sigseek_search, sigseek_outage_history, sigseek_reputation])

if __name__ == "__main__":
    print(sigseek_outage_history.invoke({"provider": "cloudflare"}))
