"""
Base classes for tools.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable, TypeVar


@dataclass
class ToolParameter:
    """Schema for a tool parameter."""
    name: str
    type: str  # "string", "number", "boolean", "array", "object"
    description: str
    required: bool = True
    enum: list[Any] = field(default_factory=list)
    default: Any = None


@dataclass  
class Tool:
    """A tool that can be called by the LLM."""
    name: str
    description: str
    parameters: list[ToolParameter]
    func: Callable[..., Any]
    
    def to_claude_schema(self) -> dict:
        """Convert to Claude's tool format."""
        properties = {}
        required = []
        
        for param in self.parameters:
            prop = {"type": param.type, "description": param.description}
            if param.enum:
                prop["enum"] = param.enum
            properties[param.name] = prop
            
            if param.required:
                required.append(param.name)
        
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        }
    
    def execute(self, **kwargs) -> Any:
        """Execute the tool with given arguments."""
        return self.func(**kwargs)


# Decorator type
F = TypeVar("F", bound=Callable[..., Any])


def tool(
    name: str | None = None,
    description: str | None = None,
    parameters: list[ToolParameter] | None = None,
) -> Callable[[F], Tool]:
    """
    Decorator to create a Tool from a function.
    
    Example:
        @tool(
            name="get_weather",
            description="Get current weather for a location",
            parameters=[
                ToolParameter("location", "string", "City name", required=True),
            ]
        )
        def get_weather(location: str) -> str:
            return f"Sunny in {location}"
    """
    def decorator(func: F) -> Tool:
        tool_name = name or func.__name__
        tool_desc = description or func.__doc__ or f"Call {tool_name}"
        
        # Auto-generate parameters from type hints if not provided
        tool_params = parameters or []
        
        return Tool(
            name=tool_name,
            description=tool_desc,
            parameters=tool_params,
            func=func,
        )
    return decorator
