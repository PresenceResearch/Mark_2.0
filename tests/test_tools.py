"""
Tests for the tool calling system.
"""

import pytest

from mark2.tools import ToolRegistry, Tool, ToolParameter, tool


class TestToolParameter:
    """Test ToolParameter dataclass."""

    def test_basic_parameter(self):
        """Test creating a basic parameter."""
        param = ToolParameter(
            name="location",
            type="string",
            description="City name",
            required=True,
        )
        assert param.name == "location"
        assert param.type == "string"
        assert param.required is True

    def test_optional_parameter(self):
        """Test creating an optional parameter with default."""
        param = ToolParameter(
            name="limit",
            type="number",
            description="Max results",
            required=False,
            default=5,
        )
        assert param.required is False
        assert param.default == 5

    def test_enum_parameter(self):
        """Test parameter with enum values."""
        param = ToolParameter(
            name="unit",
            type="string",
            description="Temperature unit",
            enum=["celsius", "fahrenheit"],
        )
        assert param.enum == ["celsius", "fahrenheit"]


class TestTool:
    """Test Tool class."""

    def test_tool_creation(self):
        """Test creating a tool."""
        def mock_func(location: str) -> str:
            return f"Weather in {location}"

        t = Tool(
            name="get_weather",
            description="Get weather",
            parameters=[ToolParameter("location", "string", "City")],
            func=mock_func,
        )
        
        assert t.name == "get_weather"
        assert t.description == "Get weather"

    def test_tool_execution(self):
        """Test executing a tool."""
        def add(a: int, b: int) -> int:
            return a + b

        t = Tool(
            name="add",
            description="Add numbers",
            parameters=[
                ToolParameter("a", "number", "First number"),
                ToolParameter("b", "number", "Second number"),
            ],
            func=add,
        )
        
        result = t.execute(a=2, b=3)
        assert result == 5

    def test_to_claude_schema(self):
        """Test converting tool to Claude schema format."""
        def mock_func(location: str, unit: str = "celsius") -> str:
            return f"Weather in {location}"

        t = Tool(
            name="get_weather",
            description="Get weather for a location",
            parameters=[
                ToolParameter("location", "string", "City name", required=True),
                ToolParameter("unit", "string", "Temperature unit", required=False, enum=["celsius", "fahrenheit"]),
            ],
            func=mock_func,
        )
        
        schema = t.to_claude_schema()
        
        assert schema["name"] == "get_weather"
        assert schema["description"] == "Get weather for a location"
        assert schema["input_schema"]["type"] == "object"
        assert "location" in schema["input_schema"]["properties"]
        assert "unit" in schema["input_schema"]["properties"]
        assert "location" in schema["input_schema"]["required"]
        assert "unit" not in schema["input_schema"]["required"]
        assert schema["input_schema"]["properties"]["unit"]["enum"] == ["celsius", "fahrenheit"]


class TestToolRegistry:
    """Test ToolRegistry class."""

    def test_register_tool(self):
        """Test registering a tool."""
        registry = ToolRegistry()
        
        def mock_func():
            return "test"
        
        t = Tool("test_tool", "Test", [], mock_func)
        registry.register(t)
        
        assert registry.get("test_tool") == t

    def test_list_tools(self):
        """Test listing registered tools."""
        registry = ToolRegistry()
        
        registry.register(Tool("tool1", "Tool 1", [], lambda: None))
        registry.register(Tool("tool2", "Tool 2", [], lambda: None))
        
        tools = registry.list_tools()
        assert len(tools) == 2
        names = [t.name for t in tools]
        assert "tool1" in names
        assert "tool2" in names

    def test_list_schemas(self):
        """Test getting tool schemas for LLM."""
        registry = ToolRegistry()
        
        registry.register(Tool(
            "test",
            "Test tool",
            [ToolParameter("x", "string", "Input")],
            lambda x: x,
        ))
        
        schemas = registry.list_schemas()
        assert len(schemas) == 1
        assert schemas[0]["name"] == "test"
        assert "input_schema" in schemas[0]

    def test_execute_existing_tool(self):
        """Test executing a registered tool."""
        registry = ToolRegistry()
        
        def add(a: int, b: int) -> int:
            return a + b
        
        registry.register(Tool(
            "add",
            "Add numbers",
            [
                ToolParameter("a", "number", "First"),
                ToolParameter("b", "number", "Second"),
            ],
            add,
        ))
        
        result = registry.execute("add", {"a": 5, "b": 3})
        assert result["success"] is True
        assert result["result"] == 8

    def test_execute_missing_tool(self):
        """Test executing a non-existent tool."""
        registry = ToolRegistry()
        
        result = registry.execute("missing", {})
        assert result["success"] is False
        assert "error" in result
        assert "not found" in result["error"]

    def test_execute_tool_error(self):
        """Test handling errors in tool execution."""
        registry = ToolRegistry()
        
        def fail_tool():
            raise ValueError("Something went wrong")
        
        registry.register(Tool("fail", "Failing tool", [], fail_tool))
        
        result = registry.execute("fail", {})
        assert result["success"] is False
        assert "Something went wrong" in result["error"]

    def test_decorator_registration(self):
        """Test using the @registry.tool decorator."""
        registry = ToolRegistry()
        
        @registry.tool(
            name="multiply",
            description="Multiply numbers",
            parameters=[
                ToolParameter("a", "number", "First"),
                ToolParameter("b", "number", "Second"),
            ],
        )
        def multiply(a: int, b: int) -> int:
            return a * b
        
        # Tool should be registered
        assert registry.get("multiply") is not None
        
        # And should be executable
        result = registry.execute("multiply", {"a": 4, "b": 5})
        assert result["success"] is True
        assert result["result"] == 20


class TestBuiltinTools:
    """Test built-in tools."""

    def test_calculator_addition(self):
        """Test calculator tool with addition."""
        from mark2.tools.builtin import builtin_tools
        
        result = builtin_tools.execute("calculate", {"expression": "2 + 3"})
        assert result["success"] is True
        assert "5" in result["result"]

    def test_calculator_multiplication(self):
        """Test calculator with multiplication."""
        from mark2.tools.builtin import builtin_tools
        
        result = builtin_tools.execute("calculate", {"expression": "10 * 5.5"})
        assert result["success"] is True
        assert "55" in result["result"]

    def test_calculator_invalid(self):
        """Test calculator with invalid expression."""
        from mark2.tools.builtin import builtin_tools
        
        result = builtin_tools.execute("calculate", {"expression": "invalid"})
        # Calculator returns error string, not exception
        assert result["success"] is True
        assert "Error" in result["result"]

    def test_get_weather_tool_exists(self):
        """Test that weather tool exists."""
        from mark2.tools.builtin import builtin_tools
        
        tool = builtin_tools.get("get_weather")
        assert tool is not None
        assert "weather" in tool.description.lower()

    def test_search_memory_tool_exists(self):
        """Test that search_memory tool exists."""
        from mark2.tools.builtin import builtin_tools
        
        tool = builtin_tools.get("search_memory")
        assert tool is not None
