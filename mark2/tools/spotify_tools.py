"""
Spotify tools for Mark 2.0.
"""

from ..integrations.spotify import get_spotify_client, SpotifyError
from .base import ToolParameter
from .registry import ToolRegistry

spotify_tools = ToolRegistry()


@spotify_tools.tool(
    name="spotify_search",
    description="Search for songs/tracks on Spotify. Returns track names, artists, and Spotify URIs.",
    parameters=[
        ToolParameter(
            "query",
            "string",
            "Search query - song name, artist, or both (e.g., 'Nirvana Smells Like Teen Spirit')",
            required=True,
        ),
        ToolParameter(
            "limit",
            "number",
            "Number of results (1-10, default 5)",
            required=False,
        ),
    ],
)
def spotify_search(query: str, limit: int = 5) -> str:
    """Search Spotify for tracks."""
    client = get_spotify_client()
    
    if not client.available:
        return (
            "❌ Spotify not configured.\n\n"
            "To enable:\n"
            "1. Get credentials from https://developer.spotify.com/dashboard\n"
            "2. Add SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET to ~/.mark2/.env\n"
            "3. Restart the bot"
        )
    
    try:
        limit = max(1, min(10, int(limit)))
        tracks = client.search_tracks(query, limit=limit)
        
        if not tracks:
            return f"No tracks found for: '{query}'"
        
        lines = [f"🎵 *Spotify Search: {query}*\n"]
        
        for i, track in enumerate(tracks, 1):
            spotify_url = f"https://open.spotify.com/track/{track.id}"
            lines.append(f"*{i}. [{track.name}]({spotify_url})*")
            lines.append(f"   👤 {track.artist}")
            lines.append(f"   💿 {track.album}")
            if track.preview_url:
                lines.append(f"   🔊 [Preview]({track.preview_url})")
            lines.append("")
        
        return "\n".join(lines)
        
    except SpotifyError as e:
        return f"❌ {e}"
    except Exception as e:
        return f"❌ Search error: {e}"


@spotify_tools.tool(
    name="spotify_recommendations",
    description="Get song recommendations based on a track or artist. Great for discovering similar music.",
    parameters=[
        ToolParameter(
            "based_on",
            "string",
            "Song or artist to base recommendations on (e.g., 'Radiohead', 'Daft Punk Get Lucky')",
            required=True,
        ),
        ToolParameter(
            "limit",
            "number",
            "Number of recommendations (1-20, default 10)",
            required=False,
        ),
    ],
)
def spotify_recommendations(based_on: str, limit: int = 10) -> str:
    """Get track recommendations from Spotify."""
    client = get_spotify_client()
    
    if not client.available:
        return "❌ Spotify not configured. See /tools for setup."
    
    try:
        # First search for the seed
        search_results = client.search_tracks(based_on, limit=1)
        if not search_results:
            # Try searching for artist
            # For now, return helpful message
            return f"Could not find '{based_on}' on Spotify. Try a more specific search."
        
        seed_track = search_results[0]
        
        limit = max(1, min(20, int(limit)))
        tracks = client.get_recommendations(seed_tracks=[seed_track.id], limit=limit)
        
        if not tracks:
            return "No recommendations found. Try a different track."
        
        lines = [
            f"🎶 *If you like: {seed_track.name}*",
            f"👤 {seed_track.artist}\n",
            f"*You might enjoy:*\n"
        ]
        
        for i, track in enumerate(tracks, 1):
            lines.append(f"{i}. *{track.name}* - {track.artist}")
        
        return "\n".join(lines)
        
    except SpotifyError as e:
        return f"❌ {e}"
    except Exception as e:
        return f"❌ Error: {e}"


@spotify_tools.tool(
    name="spotify_status",
    description="Check Spotify configuration status",
    parameters=[],
)
def spotify_status() -> str:
    """Check if Spotify is configured."""
    client = get_spotify_client()
    
    if client.available:
        return (
            "✅ *Spotify configured*\n\n"
            "Features available:\n"
            "• Search tracks\n"
            "• Get recommendations\n"
            "• View track info\n\n"
            "Try: 'Search Spotify for The Beatles'"
        )
    else:
        return (
            "❌ *Spotify not configured*\n\n"
            "To set up:\n"
            "1. Visit https://developer.spotify.com/dashboard\n"
            "2. Create an app\n"
            "3. Add SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET to ~/.mark2/.env\n"
            "4. Restart the bot"
        )


def register_spotify_tools(registry):
    """Register Spotify tools."""
    for tool in spotify_tools.list_tools():
        registry.register(tool)
