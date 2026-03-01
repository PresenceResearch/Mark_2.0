"""
Weather — pulls current conditions from wttr.in (no API key required).
Results cached for 30 minutes.
"""

import time
import httpx

_WTTR_URL = "https://wttr.in/{location}?format=j1"
_cache: dict = {}
_cache_time: float = 0.0
_CACHE_TTL = 1800  # 30 minutes


def get_weather(location: str = "Baltimore,MD") -> dict:
    global _cache, _cache_time
    if _cache and time.time() - _cache_time < _CACHE_TTL:
        return _cache
    try:
        resp = httpx.get(
            _WTTR_URL.format(location=location.replace(" ", "+")),
            timeout=5,
            follow_redirects=True,
        )
        resp.raise_for_status()
        data = resp.json()
        current = data["current_condition"][0]
        _cache = {
            "temp_f": current["temp_F"],
            "feels_like_f": current["FeelsLikeF"],
            "description": current["weatherDesc"][0]["value"],
            "humidity": current["humidity"],
            "location": location,
        }
        _cache_time = time.time()
        return _cache
    except Exception as e:
        return {"error": str(e)}


def format_weather(location: str = "Baltimore,MD") -> str:
    """Short string suitable for prompt injection or display."""
    w = get_weather(location)
    if "error" in w:
        return ""
    return (
        f"{w['description']}, {w['temp_f']}°F "
        f"(feels like {w['feels_like_f']}°F), {w['humidity']}% humidity"
    )
