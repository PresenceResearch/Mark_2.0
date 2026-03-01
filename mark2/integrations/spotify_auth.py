"""
Spotify OAuth flow for user authentication.
This allows creating playlists, adding tracks, etc.
"""

import base64
import json
import os
import time
import urllib.parse
from pathlib import Path
from typing import Optional, Dict

import requests

from .spotify import SpotifyClient, SpotifyError


# Token storage
TOKEN_FILE = Path.home() / ".mark2" / "spotify_tokens.json"


class SpotifyAuthManager:
    """Manages Spotify OAuth tokens."""
    
    def __init__(self, client_id: str, client_secret: str, redirect_uri: str):
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri
        self._tokens: Optional[Dict] = None
        self._load_tokens()
    
    def _load_tokens(self):
        """Load saved tokens."""
        if TOKEN_FILE.exists():
            try:
                self._tokens = json.loads(TOKEN_FILE.read_text())
            except Exception:
                self._tokens = None
    
    def _save_tokens(self, tokens: Dict):
        """Save tokens to file."""
        TOKEN_FILE.write_text(json.dumps(tokens, indent=2))
        TOKEN_FILE.chmod(0o600)
        self._tokens = tokens
    
    def is_authenticated(self) -> bool:
        """Check if we have valid tokens."""
        if not self._tokens:
            return False
        # Check if access token is still valid
        expires_at = self._tokens.get("expires_at", 0)
        return time.time() < expires_at - 60  # 1 min buffer
    
    def get_access_token(self) -> Optional[str]:
        """Get current access token."""
        if self.is_authenticated():
            return self._tokens.get("access_token")
        
        # Try to refresh
        if self._tokens and self._tokens.get("refresh_token"):
            return self._refresh_access_token()
        
        return None
    
    def _refresh_access_token(self) -> Optional[str]:
        """Refresh the access token."""
        if not self._tokens or not self._tokens.get("refresh_token"):
            return None
        
        try:
            auth_str = base64.b64encode(
                f"{self.client_id}:{self.client_secret}".encode()
            ).decode()
            
            response = requests.post(
                "https://accounts.spotify.com/api/token",
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": self._tokens["refresh_token"],
                },
                headers={
                    "Authorization": f"Basic {auth_str}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                timeout=30,
            )
            
            if response.status_code == 200:
                data = response.json()
                self._tokens["access_token"] = data["access_token"]
                self._tokens["expires_at"] = time.time() + data["expires_in"]
                # Keep the old refresh token if not provided
                if "refresh_token" in data:
                    self._tokens["refresh_token"] = data["refresh_token"]
                self._save_tokens(self._tokens)
                return self._tokens["access_token"]
            
        except Exception as e:
            print(f"Token refresh failed: {e}")
        
        return None
    
    def exchange_code(self, code: str) -> bool:
        """Exchange auth code for tokens."""
        try:
            auth_str = base64.b64encode(
                f"{self.client_id}:{self.client_secret}".encode()
            ).decode()
            
            response = requests.post(
                "https://accounts.spotify.com/api/token",
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": self.redirect_uri,
                },
                headers={
                    "Authorization": f"Basic {auth_str}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                timeout=30,
            )
            
            if response.status_code == 200:
                data = response.json()
                self._save_tokens({
                    "access_token": data["access_token"],
                    "refresh_token": data["refresh_token"],
                    "expires_at": time.time() + data["expires_in"],
                    "scope": data.get("scope", ""),
                })
                return True
            else:
                print(f"Token exchange failed: {response.status_code} {response.text}")
                
        except Exception as e:
            print(f"Code exchange error: {e}")
        
        return False
    
    def get_auth_url(self, state: str = "mark2") -> str:
        """Generate Spotify auth URL."""
        scopes = [
            "playlist-modify-public",
            "playlist-modify-private",
            "user-read-private",
            "user-read-email",
        ]
        
        params = {
            "client_id": self.client_id,
            "response_type": "code",
            "redirect_uri": self.redirect_uri,
            "scope": " ".join(scopes),
            "state": state,
        }
        
        return f"https://accounts.spotify.com/authorize?{urllib.parse.urlencode(params)}"


class SpotifyUserClient(SpotifyClient):
    """Spotify client with user authentication."""
    
    def __init__(self):
        super().__init__()
        self.auth = SpotifyAuthManager(
            client_id=self.client_id or "",
            client_secret=self.client_secret or "",
            redirect_uri=self.redirect_uri,
        )
    
    def get_auth_url(self) -> str:
        """Get URL for user to authorize."""
        return self.auth.get_auth_url()
    
    def authenticate(self, code: str) -> bool:
        """Complete authentication with code."""
        return self.auth.exchange_code(code)
    
    def is_user_authenticated(self) -> bool:
        """Check if user is authenticated."""
        return self.auth.is_authenticated()
    
    def _get_user_client(self):
        """Get spotipy client with user auth."""
        import spotipy
        
        token = self.auth.get_access_token()
        if not token:
            raise SpotifyError("Not authenticated. Run /spotify_auth first.")
        
        return spotipy.Spotify(auth=token)
    
    def get_user_info(self) -> Dict:
        """Get current user info."""
        sp = self._get_user_client()
        return sp.current_user()
    
    def create_playlist(
        self,
        name: str,
        description: str = "",
        public: bool = False,
        track_uris: list = None
    ) -> Dict:
        """
        Create a new playlist for the current user.
        
        Args:
            name: Playlist name
            description: Playlist description
            public: Whether playlist is public
            track_uris: Optional list of track URIs to add
        
        Returns:
            Playlist info dict with 'id', 'url', 'name', etc.
        """
        sp = self._get_user_client()
        
        # Get current user ID
        user = sp.current_user()
        user_id = user["id"]
        
        # Create playlist
        playlist = sp.user_playlist_create(
            user=user_id,
            name=name,
            public=public,
            description=description,
        )
        
        # Add tracks if provided
        if track_uris:
            sp.playlist_add_items(playlist["id"], track_uris[:100])  # Max 100 at once
        
        return {
            "id": playlist["id"],
            "name": playlist["name"],
            "url": playlist["external_urls"]["spotify"],
            "description": playlist.get("description", ""),
            "public": playlist["public"],
            "track_count": len(track_uris) if track_uris else 0,
        }


# Singleton
_user_client: Optional[SpotifyUserClient] = None


def get_spotify_user_client() -> SpotifyUserClient:
    """Get or create user client."""
    global _user_client
    if _user_client is None:
        _user_client = SpotifyUserClient()
    return _user_client
