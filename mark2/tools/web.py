"""
Web search and browsing tools for Mark 2.0.
"""

import os
import re
import time
from typing import Optional
from urllib.parse import urlparse

from .base import ToolParameter
from .registry import ToolRegistry

web_tools = ToolRegistry()


@web_tools.tool(
    name="web_search",
    description="Search the web for current information, news, or specific topics. Returns summarized search results.",
    parameters=[
        ToolParameter(
            "query",
            "string",
            "Search query - be specific for better results",
            required=True,
        ),
        ToolParameter(
            "num_results",
            "number",
            "Number of results to return (1-10, default 5)",
            required=False,
        ),
    ],
)
def web_search(query: str, num_results: int = 5) -> str:
    """
    Search the web using DuckDuckGo (no API key required).
    Returns formatted search results with titles, snippets, and URLs.
    """
    try:
        from duckduckgo_search import DDGS
        
        num_results = max(1, min(10, int(num_results)))
        
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=num_results))
        
        if not results:
            return f"No results found for: {query}"
        
        lines = [f"*Web Search: {query}*\n"]
        
        for i, r in enumerate(results, 1):
            title = r.get("title", "No title")
            snippet = r.get("body", "No description")[:200]
            url = r.get("href", "")
            
            lines.append(f"*{i}. {title}*")
            lines.append(f"{snippet}...")
            if url:
                lines.append(f"_{url[:80]}_")
            lines.append("")
        
        return "\n".join(lines)
        
    except ImportError:
        return "Error: duckduckgo-search not installed. Run: pip install duckduckgo-search"
    except Exception as e:
        return f"Search error: {e}"


@web_tools.tool(
    name="fetch_url",
    description="Fetch and extract text content from a URL. Use this to read articles, documentation, or specific web pages.",
    parameters=[
        ToolParameter(
            "url",
            "string",
            "Full URL to fetch (e.g., https://example.com/article)",
            required=True,
        ),
        ToolParameter(
            "max_length",
            "number",
            "Maximum characters to return (default 3000)",
            required=False,
        ),
    ],
)
def fetch_url(url: str, max_length: int = 3000) -> str:
    """
    Fetch content from a URL using trafilatura.
    Returns extracted text content.
    """
    # Validate URL
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return "Error: Invalid URL. Must start with http:// or https://"
    
    try:
        import trafilatura
        
        # Fetch with timeout
        downloaded = trafilatura.fetch_url(url, timeout=30)
        if not downloaded:
            return f"Error: Could not fetch {url}"
        
        # Extract text
        text = trafilatura.extract(downloaded, include_comments=False, include_tables=False)
        if not text:
            return f"Error: Could not extract text from {url}"
        
        # Get metadata
        metadata = trafilatura.extract_metadata(downloaded)
        title = metadata.title if metadata and metadata.title else "Untitled"
        
        # Truncate if needed
        if len(text) > max_length:
            text = text[:max_length] + "\n\n... [truncated]"
        
        return f"*{title}*\n\n{text}\n\n_Source: {url}_"
        
    except ImportError:
        return "Error: trafilatura not installed"
    except Exception as e:
        return f"Fetch error: {e}"


@web_tools.tool(
    name="check_internet",
    description="Check internet connectivity and get basic network info",
    parameters=[],
)
def check_internet() -> str:
    """Check if internet is working and return connection status."""
    import socket
    import requests
    
    try:
        # Check DNS resolution
        socket.gethostbyname("google.com")
        
        # Check HTTP connectivity
        response = requests.get("https://httpbin.org/ip", timeout=5)
        
        if response.status_code == 200:
            ip_data = response.json()
            origin = ip_data.get("origin", "unknown")
            return f"✅ Internet connected\nPublic IP: {origin}"
        else:
            return f"⚠️  Connected but HTTP test returned {response.status_code}"
            
    except socket.gaierror:
        return "❌ No internet connection (DNS failed)"
    except requests.exceptions.Timeout:
        return "⚠️  Internet slow or intermittent (timeout)"
    except Exception as e:
        return f"❌ Connection error: {e}"


@web_tools.tool(
    name="get_weather_detailed",
    description="Get detailed weather forecast including temperature, humidity, wind, and conditions",
    parameters=[
        ToolParameter(
            "location",
            "string",
            "City name, optionally with country (e.g., 'Berlin, Germany' or 'Baltimore, MD')",
            required=True,
        ),
        ToolParameter(
            "days",
            "number",
            "Number of forecast days (1-3, default 1)",
            required=False,
        ),
    ],
)
def get_weather_detailed(location: str, days: int = 1) -> str:
    """Get detailed weather from wttr.in (no API key required)."""
    try:
        import requests
        
        days = max(1, min(3, int(days)))
        
        # Format location for URL
        location_encoded = location.replace(" ", "+")
        
        # Get weather data
        url = f"https://wttr.in/{location_encoded}?format=j1"
        response = requests.get(url, timeout=10)
        
        if response.status_code != 200:
            return f"Weather data unavailable for {location}"
        
        data = response.json()
        current = data.get("current_condition", [{}])[0]
        
        # Extract current conditions
        temp_c = current.get("temp_C", "?")
        temp_f = current.get("temp_F", "?")
        feels_c = current.get("FeelsLikeC", "?")
        feels_f = current.get("FeelsLikeF", "?")
        humidity = current.get("humidity", "?")
        wind = current.get("windspeedKmph", "?")
        desc = current.get("weatherDesc", [{}])[0].get("value", "Unknown")
        
        lines = [
            f"*Weather: {location}*",
            f"",
            f"{desc}",
            f"🌡️  {temp_c}°C / {temp_f}°F (feels like {feels_c}°C)",
            f"💧 Humidity: {humidity}%",
            f"💨 Wind: {wind} km/h",
        ]
        
        # Add forecast if requested
        if days > 1:
            forecast = data.get("weather", [])
            lines.append(f"\n*Forecast:*")
            
            for day_data in forecast[1:days]:
                date = day_data.get("date", "?")
                max_temp = day_data.get("maxtempC", "?")
                min_temp = day_data.get("mintempC", "?")
                desc = day_data.get("hourly", [{}])[0].get("weatherDesc", [{}])[0].get("value", "?")
                
                lines.append(f"{date}: {desc}, {min_temp}°C - {max_temp}°C")
        
        return "\n".join(lines)
        
    except Exception as e:
        return f"Weather error: {e}"


def register_web_tools(registry: ToolRegistry):
    """Register all web tools with the main registry."""
    for tool in web_tools.list_tools():
        registry.register(tool)
