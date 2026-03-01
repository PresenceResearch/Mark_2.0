"""
Spotify integration for Mark 2.0.

Features:
- Search tracks, albums, artists
- Create and manage playlists
- Add tracks to playlists
- Get recommendations
- Control playback (if premium)

Setup:
1. Create app at https://developer.spotify.com/dashboard
2. Set redirect URI to http://localhost:8888/callback
3. Add SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET to .env
"""

import os
import time
from typing import Optional, List, Dict
from dataclasses import dataclass


@dataclass
class Track:
    """Spotify track info."""
    id: str
    name: str
    artist: str
    album: str
    uri: str
    duration_ms: int
    preview_url: Optional[str] = None
    
    def __str__(self) -> str:
        minutes = self.duration_ms // 60000
        seconds = (self.duration_ms % 60000) // 1000
        return f"{self.name} - {self.artist} ({minutes}:{seconds:02d})"


@dataclass
class Playlist:
    """Spotify playlist info."""
    id: str
    name: str
    description: str
    owner: str
    track_count: int
    uri: str
    public: bool
    url: str
    
    def __str__(self) -> str:
        return f"{self.name} ({self.track_count} tracks)"


class SpotifyClient:
    """Spotify API client using Spotipy."""
    
    def __init__(self):
        self._sp = None
        self._token_expires = 0
        self.client_id = os.getenv("SPOTIFY_CLIENT_ID")
        self.client_secret = os.getenv("SPOTIFY_CLIENT_SECRET")
        self.redirect_uri = os.getenv("SPOTIFY_REDIRECT_URI", "http://localhost:8888/callback")
    
    @property
    def available(self) -> bool:
        """Check if Spotify credentials are configured."""
        return bool(self.client_id and self.client_secret)
    
    @property
    def is_authenticated(self) -> bool:
        """Check if we have valid authentication."""
        if not self._sp:
            return False
        return time.time() < self._token_expires - 60  # 1 min buffer
    
    def _get_client(self):
        """Get or create Spotify client."""
        if self._sp and time.time() < self._token_expires - 60:
            return self._sp
        
        try:
            import spotipy
            from spotipy.oauth2 import SpotifyClientCredentials
            
            # For now, use client credentials (no user auth required for search)
            # For user playlists, need OAuth flow
            client_credentials_manager = SpotifyClientCredentials(
                client_id=self.client_id,
                client_secret=self.client_secret
            )
            self._sp = spotipy.Spotify(client_credentials_manager=client_credentials_manager)
            self._token_expires = time.time() + 3600  # Token lasts 1 hour
            return self._sp
        except Exception as e:
            raise SpotifyError(f"Failed to create client: {e}")
    
    def search_tracks(self, query: str, limit: int = 5) -> List[Track]:
        """Search for tracks."""
        sp = self._get_client()
        
        try:
            results = sp.search(q=query, type="track", limit=limit)
            tracks = []
            
            for item in results.get("tracks", {}).get("items", []):
                artist_names = ", ".join([a["name"] for a in item["artists"]])
                tracks.append(Track(
                    id=item["id"],
                    name=item["name"],
                    artist=artist_names,
                    album=item["album"]["name"],
                    uri=item["uri"],
                    duration_ms=item["duration_ms"],
                    preview_url=item.get("preview_url"),
                ))
            
            return tracks
        except Exception as e:
            raise SpotifyError(f"Search failed: {e}")
    
    def get_track(self, track_id: str) -> Optional[Track]:
        """Get a specific track by ID."""
        sp = self._get_client()
        
        try:
            item = sp.track(track_id)
            artist_names = ", ".join([a["name"] for a in item["artists"]])
            return Track(
                id=item["id"],
                name=item["name"],
                artist=artist_names,
                album=item["album"]["name"],
                uri=item["uri"],
                duration_ms=item["duration_ms"],
                preview_url=item.get("preview_url"),
            )
        except Exception:
            return None
    
    def get_recommendations(self, seed_tracks: List[str] = None, 
                           seed_artists: List[str] = None,
                           limit: int = 10) -> List[Track]:
        """Get track recommendations based on seeds."""
        sp = self._get_client()
        
        try:
            results = sp.recommendations(
                seed_tracks=seed_tracks[:5] if seed_tracks else None,
                seed_artists=seed_artists[:5] if seed_artists else None,
                limit=limit
            )
            
            tracks = []
            for item in results.get("tracks", []):
                if not item.get("id"):  # Skip null tracks
                    continue
                artist_names = ", ".join([a["name"] for a in item["artists"]])
                tracks.append(Track(
                    id=item["id"],
                    name=item["name"],
                    artist=artist_names,
                    album=item["album"]["name"],
                    uri=item["uri"],
                    duration_ms=item["duration_ms"],
                    preview_url=item.get("preview_url"),
                ))
            
            return tracks
        except Exception as e:
            raise SpotifyError(f"Recommendations failed: {e}")
    
    def create_playlist(self, user_id: str, name: str, description: str = "", 
                       public: bool = False) -> Playlist:
        """Create a new playlist for the user."""
        # This requires user authentication (OAuth)
        # For now, return instructions
        raise SpotifyError("User authentication required. Use /spotify login first.")
    
    def format_track_list(self, tracks: List[Track], numbered: bool = True) -> str:
        """Format a list of tracks for display."""
        if not tracks:
            return "No tracks found."
        
        lines = []
        for i, track in enumerate(tracks, 1):
            prefix = f"{i}. " if numbered else "• "
            lines.append(f"{prefix}{track}")
        
        return "\n".join(lines)


class SpotifyError(Exception):
    """Spotify API error."""
    pass


# Singleton
_spotify_client: Optional[SpotifyClient] = None


def get_spotify_client() -> SpotifyClient:
    """Get or create the global Spotify client."""
    global _spotify_client
    if _spotify_client is None:
        _spotify_client = SpotifyClient()
    return _spotify_client
