"""
Spotify playlist creation with user authentication.
"""

from ..integrations.spotify_auth import get_spotify_user_client
from .base import ToolParameter
from .registry import ToolRegistry

playlist_tools = ToolRegistry()


@playlist_tools.tool(
    name="create_spotify_playlist",
    description="Create a real Spotify playlist in your account with AI-selected tracks based on mood, genre, or artist.",
    parameters=[
        ToolParameter("name", "string", "Playlist name", required=True),
        ToolParameter("based_on", "string", "Mood, genre, or artist (e.g., 'chill evening', 'techno workout', 'Daft Punk')", required=True),
        ToolParameter("description", "string", "Playlist description", required=False),
        ToolParameter("track_count", "number", "Number of tracks 5-30 (default 15)", required=False),
    ],
)
def create_spotify_playlist(name: str, based_on: str, description: str = "", track_count: int = 15) -> str:
    """Create a real Spotify playlist."""
    from ..integrations.spotify import get_spotify_client
    
    # Check basic API
    client = get_spotify_client()
    if not client.available:
        return "❌ Spotify API not configured."
    
    # Check user auth
    user_client = get_spotify_user_client()
    if not user_client.is_user_authenticated():
        auth_url = user_client.get_auth_url()
        return (
            "🔐 *Spotify Login Required*\n\n"
            "To create playlists, I need permission:\n\n"
            f"[👉 Click here to authorize]({auth_url})\n\n"
            "1. Login to Spotify\n"
            "2. Click 'Agree'\n"
            "3. You'll be redirected to localhost (ignore the error)\n"
            "4. Copy the 'code=XXX' from the URL\n"
            "5. Run: `/spotify_auth <paste_code_here>`"
        )
    
    try:
        track_count = min(30, max(5, int(track_count)))
        
        # Search for seed tracks
        seeds = client.search_tracks(based_on, limit=3)
        if not seeds:
            return f"❌ Could not find tracks matching '{based_on}'"
        
        # Get recommendations
        seed_ids = [t.id for t in seeds[:2]]
        recommendations = client.get_recommendations(seed_tracks=seed_ids, limit=track_count)
        
        if not recommendations:
            return "❌ Could not generate recommendations"
        
        # Create the actual playlist
        playlist = user_client.create_playlist(
            name=name,
            description=description or f"AI-generated playlist based on: {based_on}",
            public=False,
            track_uris=[t.uri for t in recommendations]
        )
        
        # Build success message
        track_preview = "\n".join([f"• {t.name} - {t.artist}" for t in recommendations[:5]])
        
        return (
            f"🎵 *Playlist Created!*\n\n"
            f"*{playlist['name']}*\n"
            f"_{playlist.get('description', '')}_\n\n"
            f"[🎧 Open in Spotify]({playlist['url']})\n"
            f"📊 {playlist['track_count']} tracks\n\n"
            f"*First 5 tracks:*\n"
            f"{track_preview}\n"
            f"{'• ...' if len(recommendations) > 5 else ''}\n\n"
            f"Enjoy your *{based_on}* vibes! 🎉"
        )
        
    except Exception as e:
        return f"❌ Error creating playlist: {e}"


@playlist_tools.tool(
    name="spotify_auth_status",
    description="Check Spotify authentication status for playlist creation",
    parameters=[],
)
def spotify_auth_status() -> str:
    """Check auth status."""
    user_client = get_spotify_user_client()
    
    if not user_client.available:
        return "❌ Spotify API not configured"
    
    if user_client.is_user_authenticated():
        try:
            info = user_client.get_user_info()
            return (
                f"✅ *Authenticated as {info.get('display_name', 'User')}*\n"
                f"📧 {info.get('email', 'N/A')}\n"
                f"🎵 Ready to create playlists!"
            )
        except Exception as e:
            return f"⚠️ Auth issue: {e}"
    else:
        auth_url = user_client.get_auth_url()
        return (
            "🔐 *Not Authenticated*\n\n"
            f"[👉 Login to Spotify]({auth_url})\n\n"
            "Then run: `/spotify_auth <code>`"
        )


def register_spotify_playlist_tools(registry):
    """Register playlist tools."""
    for tool in playlist_tools.list_tools():
        registry.register(tool)
