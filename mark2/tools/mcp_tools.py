"""
MCP tool integration for Mark 2.0.
"""

from ..integrations.mcp import get_mcp_manager
from .base import ToolParameter
from .registry import ToolRegistry

mcp_tool_registry = ToolRegistry()


@mcp_tool_registry.tool(
    name="playlistable_create_playlist",
    description="Create a Spotify playlist using Playlistable. Creates a playlist based on mood, genre, or artist preferences.",
    parameters=[
        ToolParameter(
            "name",
            "string",
            "Playlist name",
            required=True,
        ),
        ToolParameter(
            "description",
            "string",
            "Playlist description",
            required=False,
        ),
        ToolParameter(
            "based_on",
            "string",
            "What to base the playlist on - mood (e.g., 'chill', 'workout'), genre (e.g., 'techno', 'jazz'), or artist (e.g., 'Daft Punk')",
            required=True,
        ),
        ToolParameter(
            "track_count",
            "number",
            "Number of tracks (10-50, default 20)",
            required=False,
        ),
    ],
)
def playlistable_create_playlist(name: str, based_on: str, description: str = "", track_count: int = 20) -> str:
    """Create a playlist via Playlistable MCP."""
    mcp = get_mcp_manager()
    server = mcp.get_server("Playlistable")
    
    if not server:
        return (
            "❌ Playlistable not configured.\n\n"
            "Configuration should be in ~/.mark2/mcp.json:\n"
            '{\n  "Playlistable": {\n    "url": "https://mcp.playlistable.io",\n    "headers": {}\n  }\n}'
        )
    
    try:
        result = server.call_tool("create_playlist", {
            "name": name,
            "description": description or f"Playlist based on {based_on}",
            "seed": based_on,
            "track_count": min(50, max(10, int(track_count)))
        })
        
        if "error" in result:
            return f"❌ Error: {result['error']}"
        
        playlist = result.get("playlist", {})
        return (
            f"🎵 *Playlist Created!*\n\n"
            f"*{playlist.get('name', name)}*\n"
            f"{playlist.get('description', '')}\n\n"
            f"🎧 [Open in Spotify]({playlist.get('url', '')})\n"
            f"📊 {playlist.get('track_count', 0)} tracks\n\n"
            f"Enjoy your {based_on} vibes!"
        )
        
    except Exception as e:
        return f"❌ Failed: {e}"


@mcp_tool_registry.tool(
    name="playlistable_add_tracks",
    description="Add tracks to an existing Spotify playlist using Playlistable",
    parameters=[
        ToolParameter(
            "playlist_id",
            "string",
            "Spotify playlist ID or URL",
            required=True,
        ),
        ToolParameter(
            "tracks",
            "string",
            "Comma-separated list of tracks to add (e.g., 'Get Lucky, One More Time')",
            required=True,
        ),
    ],
)
def playlistable_add_tracks(playlist_id: str, tracks: str) -> str:
    """Add tracks to a playlist via Playlistable MCP."""
    mcp = get_mcp_manager()
    server = mcp.get_server("Playlistable")
    
    if not server:
        return "❌ Playlistable not configured."
    
    try:
        track_list = [t.strip() for t in tracks.split(",")]
        
        result = server.call_tool("add_tracks", {
            "playlist_id": playlist_id,
            "tracks": track_list
        })
        
        if "error" in result:
            return f"❌ Error: {result['error']}"
        
        added = result.get("added_count", 0)
        return f"✅ Added {added} tracks to playlist!"
        
    except Exception as e:
        return f"❌ Failed: {e}"


@mcp_tool_registry.tool(
    name="mcp_status",
    description="Check MCP (Model Context Protocol) server status and available tools",
    parameters=[],
)
def mcp_status() -> str:
    """Check MCP status."""
    mcp = get_mcp_manager()
    return mcp.get_status()


def register_mcp_tools(registry):
    """Register MCP tools."""
    for tool in mcp_tool_registry.list_tools():
        registry.register(tool)
