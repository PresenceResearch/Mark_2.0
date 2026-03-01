"""
Tool calling system for Mark 2.0.

Tools are functions that Claude can call to perform actions or retrieve information.
Each tool has a schema (name, description, parameters) and an execute method.

Example:
    from mark2.tools import registry
    
    # Get available tools
    tools = registry.list_tools()
    
    # Execute a tool
    result = registry.execute("get_weather", {"location": "Baltimore, MD"})
"""

from .base import Tool, ToolParameter, tool
from .registry import ToolRegistry

# Global registry instance
registry = ToolRegistry()

__all__ = ["ToolRegistry", "Tool", "ToolParameter", "tool", "registry"]
