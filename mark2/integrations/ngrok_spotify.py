"""
Automated Spotify OAuth with ngrok tunnel.
Handles the full auth flow automatically.
"""

import json
import subprocess
import time
import urllib.request
from typing import Optional, Tuple


def start_ngrok_tunnel(port: int = 8888) -> Optional[str]:
    """
    Start ngrok tunnel and return public URL.
    
    Returns:
        Public HTTPS URL or None if failed
    """
    try:
        # Check if ngrok is installed
        result = subprocess.run(
            ["which", "ngrok"],
            capture_output=True,
            text=True
        )
        if result.returncode != 0:
            return None
        
        # Start ngrok in background
        subprocess.Popen(
            ["ngrok", "http", str(port), "--log=stdout"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True
        )
        
        # Wait for ngrok to start
        time.sleep(3)
        
        # Get tunnel URL from ngrok API
        try:
            with urllib.request.urlopen(
                "http://localhost:4040/api/tunnels",
                timeout=10
            ) as response:
                data = json.loads(response.read())
                
                for tunnel in data.get("tunnels", []):
                    if tunnel.get("public_url", "").startswith("https://"):
                        return tunnel["public_url"]
        except Exception:
            pass
        
        return None
        
    except Exception as e:
        print(f"ngrok error: {e}")
        return None


def stop_ngrok():
    """Stop ngrok process."""
    try:
        subprocess.run(
            ["pkill", "-f", "ngrok http"],
            capture_output=True
        )
    except Exception:
        pass


def get_auth_url_with_tunnel(client_id: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Get Spotify auth URL with automatic ngrok tunnel.
    
    Returns:
        (auth_url, tunnel_url) or (None, None) if failed
    """
    # Start ngrok
    tunnel_url = start_ngrok_tunnel(8888)
    
    if not tunnel_url:
        return None, None
    
    # Build redirect URI
    redirect_uri = f"{tunnel_url}/callback"
    
    # Build auth URL
    import urllib.parse
    scopes = [
        "playlist-modify-public",
        "playlist-modify-private", 
        "user-read-private",
        "user-read-email",
    ]
    
    params = {
        "client_id": client_id,
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "scope": " ".join(scopes),
        "state": "mark2-ngrok",
    }
    
    auth_url = f"https://accounts.spotify.com/authorize?{urllib.parse.urlencode(params)}"
    
    return auth_url, redirect_uri


def wait_for_callback(timeout: int = 300) -> Optional[str]:
    """
    Wait for OAuth callback via ngrok.
    Polls ngrok requests API for callback.
    
    Returns:
        Authorization code or None
    """
    start_time = time.time()
    
    while time.time() - start_time < timeout:
        try:
            with urllib.request.urlopen(
                "http://localhost:4040/api/requests/http",
                timeout=5
            ) as response:
                data = json.loads(response.read())
                
                # Look for callback request
                for req in data.get("requests", []):
                    uri = req.get("request", {}).get("uri", "")
                    if "/callback?code=" in uri:
                        # Extract code
                        import urllib.parse
                        parsed = urllib.parse.urlparse(uri)
                        params = urllib.parse.parse_qs(parsed.query)
                        code = params.get("code", [None])[0]
                        if code:
                            return code
        except Exception:
            pass
        
        time.sleep(2)
    
    return None


class NgrokSpotifyAuth:
    """Automated Spotify auth with ngrok."""
    
    def __init__(self, client_id: str, client_secret: str):
        self.client_id = client_id
        self.client_secret = client_secret
        self.tunnel_url: Optional[str] = None
        self.redirect_uri: Optional[str] = None
    
    def start(self) -> Optional[str]:
        """
        Start ngrok and return auth URL.
        
        Returns:
            Auth URL to open in browser, or None
        """
        auth_url, redirect_uri = get_auth_url_with_tunnel(self.client_id)
        
        if not auth_url:
            return None
        
        self.redirect_uri = redirect_uri
        self.tunnel_url = redirect_uri.replace("/callback", "")
        
        return auth_url
    
    def wait_for_code(self, timeout: int = 300) -> Optional[str]:
        """Wait for OAuth callback and return code."""
        return wait_for_callback(timeout)
    
    def cleanup(self):
        """Stop ngrok."""
        stop_ngrok()
    
    def get_redirect_uri(self) -> Optional[str]:
        """Get the redirect URI for token exchange."""
        return self.redirect_uri


def run_full_auth_flow(client_id: str, client_secret: str) -> Optional[dict]:
    """
    Run complete auth flow with ngrok.
    
    Returns:
        Token dict with access_token, refresh_token, etc.
    """
    auth = NgrokSpotifyAuth(client_id, client_secret)
    
    try:
        # Start tunnel
        print("🚀 Starting ngrok tunnel...")
        auth_url = auth.start()
        
        if not auth_url:
            print("❌ Failed to start ngrok")
            return None
        
        print(f"✅ Tunnel ready: {auth.tunnel_url}")
        print(f"\n🔗 Open this URL in your browser:")
        print(auth_url)
        print(f"\n⏳ Waiting for you to login... (timeout: 5 min)")
        
        # Wait for callback
        code = auth.wait_for_code(timeout=300)
        
        if not code:
            print("❌ Timeout - no callback received")
            return None
        
        print("✅ Got authorization code!")
        
        # Exchange code for tokens
        import base64
        import urllib.request
        import urllib.parse
        
        auth_str = base64.b64encode(
            f"{client_id}:{client_secret}".encode()
        ).decode()
        
        data = urllib.parse.urlencode({
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": auth.redirect_uri,
        }).encode()
        
        req = urllib.request.Request(
            "https://accounts.spotify.com/api/token",
            data=data,
            headers={
                "Authorization": f"Basic {auth_str}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            method="POST"
        )
        
        with urllib.request.urlopen(req, timeout=30) as response:
            tokens = json.loads(response.read())
            print("✅ Authentication complete!")
            return tokens
            
    finally:
        auth.cleanup()


if __name__ == "__main__":
    # Test
    import os
    client_id = os.getenv("SPOTIFY_CLIENT_ID")
    client_secret = os.getenv("SPOTIFY_CLIENT_SECRET")
    
    if client_id and client_secret:
        tokens = run_full_auth_flow(client_id, client_secret)
        if tokens:
            print(f"\nAccess token: {tokens.get('access_token', 'N/A')[:20]}...")
            print(f"Refresh token: {tokens.get('refresh_token', 'N/A')[:20]}...")
    else:
        print("Set SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET")
