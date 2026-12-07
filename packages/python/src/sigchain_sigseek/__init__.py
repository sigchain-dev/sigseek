"""sigchain-sigseek: a small client for SIGSEEK, SIGCHAIN's free agent search.

SIGCHAIN is the trust and reliability service for the AI agent economy: outage history and
data-center health, trust reports, and agent and wallet reputation for companies, services,
wallets and agents, never individuals.

Standard library only (sync: urllib; async: asyncio.to_thread around the same code).
"""

from .client import (
    AsyncSigseek,
    PaymentRequiredError,
    Sigseek,
    SigseekError,
    mcp_config,
)
from ._common import DEFAULT_BASE_URL, MCP_URL, OUTAGE_PROVIDERS, VERSION

__all__ = [
    "AsyncSigseek",
    "Sigseek",
    "SigseekError",
    "PaymentRequiredError",
    "mcp_config",
    "DEFAULT_BASE_URL",
    "MCP_URL",
    "OUTAGE_PROVIDERS",
    "VERSION",
]
__version__ = VERSION
