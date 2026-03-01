"""
MCP (Model Context Protocol) integration for Mark 2.0.

MCP allows Claude to connect to external services via standardized servers.
Configuration in ~/.mark2/mcp.json:
{
  "Playlistable": {
    "url": "https://mcp.playlistable.io",
    "headers": {}
  }
}
"""

import json
import os
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass


@dataclass
class MCPServer:
    """MCP server configuration."""
    name: str
    url: str
    headers: Dict[str, str]
    tools: List[Dict] = None
    
    def is_available(self) -> bool:
        """Check if server is accessible."""
        try:
            import requests
            resp = requests.get(f"{self.url}/health", timeout=5, headers=self.headers)
            return resp.status_code == 200
        except Exception:
            return False
    
    def list_tools(self) -> List[Dict]:
        """List available tools from MCP server."""
        if self.tools:
            return self.tools
        
        try:
            import requests
            resp = requests.get(
                f"{self.url}/tools",
                headers=self.headers,
                timeout=10
            )
            if resp.status_code == 200:
                self.tools = resp.json().get("tools", [])
                return self.tools
        except Exception as e:
            print(f"MCP {self.name} error: {e}")
        
        return []
    
    def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Dict:
        """Call a tool on the MCP server."""
        try:
            import requests
            resp = requests.post(
                f"{self.url}/call",
                json={"tool": tool_name, "arguments": arguments},
                headers={**self.headers, "Content-Type": "application/json"},
                timeout=30
            )
            
            if resp.status_code == 200:
                return resp.json()
            else:
                return {"error": f"HTTP {resp.status_code}: {resp.text}"}
                
        except Exception as e:
            return {"error": str(e)}


class MCPManager:
    """Manages multiple MCP server connections."""
    
    def __init__(self, config_path: Optional[Path] = None):
        self.config_path = config_path or (Path.home() / ".mark2" / "mcp.json")
        self.servers: Dict[str, MCPServer] = {}
        self._load_config()
    
    def _load_config(self):
        """Load MCP configuration from JSON."""
        if not self.config_path.exists():
            return
        
        try:
            config = json.loads(self.config_path.read_text())
            for name, settings in config.items():
                self.servers[name] = MCPServer(
                    name=name,
                    url=settings.get("url", ""),
                    headers=settings.get("headers", {}),
                )
        except Exception as e:
            print(f"Failed to load MCP config: {e}")
    
    def get_server(self, name: str) -> Optional[MCPServer]:
        """Get a specific MCP server."""
        return self.servers.get(name)
    
    def list_all_tools(self) -> List[Dict]:
        """Aggregate tools from all MCP servers."""
        all_tools = []
        for server in self.servers.values():
            tools = server.list_tools()
            # Prefix tool names with server name to avoid collisions
            for tool in tools:
                tool["original_name"] = tool["name"]
                tool["name"] = f"mcp_{server.name.lower()}_{tool['name']}"
                tool["server"] = server.name
            all_tools.extend(tools)
        return all_tools
    
    def call_tool(self, full_tool_name: str, arguments: Dict) -> Dict:
        """Call a tool by its prefixed name."""
        # Parse mcp_servername_toolname
        parts = full_tool_name.split("_", 2)
        if len(parts) < 3 or parts[0] != "mcp":
            return {"error": f"Invalid MCP tool name: {full_tool_name}"}
        
        server_name = parts[1]
        tool_name = parts[2]
        
        server = self.get_server(server_name)
        if not server:
            return {"error": f"MCP server not found: {server_name}"}
        
        return server.call_tool(tool_name, arguments)
    
    def get_status(self) -> str:
        """Get status of all MCP servers."""
        if not self.servers:
            return "No MCP servers configured."
        
        lines = ["*MCP Servers*\n"]
        for name, server in self.servers.items():
            available = "✅" if server.is_available() else "❌"
            tool_count = len(server.list_tools())
            lines.append(f"{available} *{name}*: {tool_count} tools")
            lines.append(f"   {server.url}\n")
        
        return "\n".join(lines)


# Singleton
_mcp_manager: Optional[MCPManager] = None


def get_mcp_manager() -> MCPManager:
    """Get or create MCP manager."""
    global _mcp_manager
    if _mcp_manager is None:
        _mcp_manager = MCPManager()
    return _mcp_manager


def setup_playlistable():
    """Helper to setup Playlistable MCP config."""
    config = {
        "Playlistable": {
            "url": "https://mcp.playlistable.io",
            "headers": {}
        }
    }
    
    config_path = Path.home() / ".mark2" / "mcp.json"
    config_path.write_text(json.dumps(config, indent=2))
    print(f"✅ Playlistable MCP config saved to {config_path}")
