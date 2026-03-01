"""
Tool registry for managing and executing tools.
"""

from typing import Any

from .base import Tool, tool as tool_decorator


class ToolRegistry:
    """Registry for tools that can be called by the LLM."""
    
    def __init__(self):
        self._tools: dict[str, Tool] = {}
    
    def register(self, tool: Tool) -> Tool:
        """Register a tool."""
        self._tools[tool.name] = tool
        return tool
    
    def get(self, name: str) -> Tool | None:
        """Get a tool by name."""
        return self._tools.get(name)
    
    def list_tools(self) -> list[Tool]:
        """List all registered tools."""
        return list(self._tools.values())
    
    def list_schemas(self) -> list[dict]:
        """Get schemas for all tools (for LLM)."""
        return [tool.to_claude_schema() for tool in self._tools.values()]
    
    def execute(self, name: str, arguments: dict) -> Any:
        """
        Execute a tool by name with given arguments.
        
        Args:
            name: Tool name
            arguments: Arguments dict from LLM tool_use
            
        Returns:
            Tool result (should be JSON-serializable)
        """
        tool = self.get(name)
        if not tool:
            return {"success": False, "error": f"Tool '{name}' not found"}
        
        try:
            result = tool.execute(**arguments)
            return {"success": True, "result": result}
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def tool(self, name: str | None = None, description: str | None = None, parameters: list | None = None):
        """Decorator to register a function as a tool."""
        def decorator(func):
            t = tool_decorator(name, description, parameters)(func)
            return self.register(t)
        return decorator


# Re-export
tool = tool_decorator
