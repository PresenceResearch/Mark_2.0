"""
Third-party integration tools.
These tools connect to external services like Manus, etc.
"""

from ..integrations.manus import get_manus_client
from .base import ToolParameter
from .registry import ToolRegistry

# Registry for integration tools
integration_tools = ToolRegistry()


@integration_tools.tool(
    name="manus_research",
    description="Delegate deep research tasks to Manus AI. Use this for complex queries requiring web search, data synthesis, or comprehensive analysis. Takes 1-10 minutes depending on depth.",
    parameters=[
        ToolParameter(
            "query",
            "string",
            "Research topic or question. Be specific for better results.",
            required=True,
        ),
        ToolParameter(
            "depth",
            "string",
            'Research depth: "quick" (1 min, shallow), "standard" (3-5 min, balanced), or "deep" (10+ min, comprehensive)',
            required=False,
            enum=["quick", "standard", "deep"],
        ),
    ],
)
def manus_research(query: str, depth: str = "standard") -> str:
    """
    Perform research using Manus AI.
    
    This tool delegates to an autonomous AI agent that can:
    - Search the web
    - Navigate websites
    - Extract and synthesize information
    - Generate structured reports
    
    Best for:
    - Market research
    - Competitive analysis
    - Current events
    - Technical deep-dives
    - Data gathering
    
    Not for:
    - Simple facts (use regular conversation)
    - Real-time data (has latency)
    - Sensitive/personal info
    """
    client = get_manus_client()
    
    if not client.available:
        return (
            "Manus is not configured. To enable:\n"
            "1. Add MANUS_API_KEY to ~/.mark2/.env\n"
            "2. Restart the bot"
        )
    
    return client.research(query, depth=depth)


@integration_tools.tool(
    name="manus_status",
    description="Check if Manus AI integration is available and configured",
    parameters=[],
)
def manus_status() -> str:
    """Check Manus configuration status."""
    client = get_manus_client()
    
    if client.available:
        return "✅ Manus AI is configured and ready."
    else:
        return (
            "❌ Manus AI is not configured.\n"
            "Add MANUS_API_KEY to ~/.mark2/.env to enable research capabilities."
        )


def register_integration_tools(registry: ToolRegistry):
    """Register all integration tools with the main registry."""
    for tool in integration_tools.list_tools():
        registry.register(tool)
