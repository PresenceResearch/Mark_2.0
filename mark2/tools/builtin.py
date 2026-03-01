"""
Built-in tools for Mark 2.0.
These are automatically registered on import.
"""

from .base import ToolParameter
from .registry import ToolRegistry

# Create a registry for built-in tools
builtin_tools = ToolRegistry()


@builtin_tools.tool(
    name="get_weather",
    description="Get current weather conditions for a location",
    parameters=[
        ToolParameter("location", "string", "City and state/country, e.g. 'Baltimore, MD' or 'Berlin, Germany'", required=True),
    ],
)
def get_weather(location: str) -> str:
    """Get weather for a location."""
    from ..core.weather import get_weather, format_weather
    
    w = get_weather(location)
    if "error" in w:
        return f"Error: {w['error']}"
    
    return format_weather(location)


@builtin_tools.tool(
    name="calculate",
    description="Perform a mathematical calculation",
    parameters=[
        ToolParameter("expression", "string", "Mathematical expression to evaluate, e.g. '2 + 2' or '15 * 4.5'", required=True),
    ],
)
def calculate(expression: str) -> str:
    """Safely evaluate a mathematical expression."""
    import ast
    import operator
    
    # Allowed operators
    operators = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.Pow: operator.pow,
        ast.USub: operator.neg,
    }
    
    def eval_node(node):
        # Python 3.8+ uses ast.Constant for all literals
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)):
                return node.value
            raise ValueError(f"Unsupported constant type: {type(node.value).__name__}")
        elif isinstance(node, ast.BinOp):
            op_type = type(node.op)
            if op_type not in operators:
                raise ValueError(f"Unsupported binary operator: {op_type.__name__}")
            return operators[op_type](eval_node(node.left), eval_node(node.right))
        elif isinstance(node, ast.UnaryOp):
            op_type = type(node.op)
            if op_type not in operators:
                raise ValueError(f"Unsupported unary operator: {op_type.__name__}")
            return operators[op_type](eval_node(node.operand))
        elif isinstance(node, ast.Expression):
            return eval_node(node.body)
        else:
            raise ValueError(f"Unsupported expression type: {type(node).__name__}")
    
    try:
        # Parse and evaluate safely
        tree = ast.parse(expression.strip(), mode='eval')
        result = eval_node(tree)
        return f"{result}"
    except Exception as e:
        return f"Error: {e}"


@builtin_tools.tool(
    name="search_memory",
    description="Search Mark's memory corpus for relevant information",
    parameters=[
        ToolParameter("query", "string", "Search query to find relevant documents", required=True),
        ToolParameter("limit", "number", "Maximum number of results (default 3)", required=False),
    ],
)
def search_memory(query: str, limit: int = 3) -> str:
    """Search the vector store for relevant documents."""
    # This will be wired up with the actual RAG system
    # For now, return a placeholder
    return f"Memory search for '{query}' would return {limit} results. (RAG integration pending)"


@builtin_tools.tool(
    name="get_conversation_stats",
    description="Get statistics about the current conversation",
    parameters=[],
)
def get_conversation_stats() -> str:
    """Get conversation statistics."""
    # This will be wired up with the memory system
    return "Conversation stats: (memory integration pending)"


def register_builtin_tools(registry: ToolRegistry):
    """Register all built-in tools with the main registry."""
    for tool in builtin_tools.list_tools():
        registry.register(tool)
