"""
Currency conversion tools for Mark 2.0.
Uses exchangerate-api.com (free tier available) or falls back to hardcoded rates.
"""

import os
import time
from typing import Dict, Optional
from functools import lru_cache

from .base import ToolParameter
from .registry import ToolRegistry

currency_tools = ToolRegistry()

# Cache for exchange rates
_last_fetch: float = 0
_cached_rates: Dict[str, float] = {}
CACHE_DURATION = 3600  # 1 hour

# Hardcoded fallback rates (approximate, updated periodically)
FALLBACK_RATES = {
    "USD": 1.0,
    "EUR": 0.92,
    "GBP": 0.79,
    "JPY": 149.50,
    "CAD": 1.35,
    "AUD": 1.52,
    "CHF": 0.88,
    "SEK": 10.35,
    "NOK": 10.55,
    "DKK": 6.90,
    "PLN": 4.05,
    "CZK": 23.20,
    "HUF": 358.0,
    "RON": 4.60,
    "BGN": 1.80,
    "HRK": 6.90,  # Now EUR but kept for reference
    "TRY": 30.50,
    "RUB": 92.0,  # Check current due to sanctions
    "CNY": 7.20,
    "INR": 83.0,
    "BRL": 4.95,
    "MXN": 17.10,
    "ZAR": 18.80,
    "SGD": 1.34,
    "HKD": 7.82,
    "KRW": 1330.0,
    "THB": 35.80,
    "MYR": 4.75,
    "IDR": 15600.0,
    "PHP": 56.0,
    "VND": 24500.0,
    "NZD": 1.62,
    "ILS": 3.70,
    "AED": 3.67,
    "SAR": 3.75,
}


def _fetch_live_rates() -> Dict[str, float]:
    """Fetch live rates from API."""
    global _last_fetch, _cached_rates
    
    # Check cache
    if time.time() - _last_fetch < CACHE_DURATION and _cached_rates:
        return _cached_rates
    
    # Try to fetch from API
    api_key = os.getenv("EXCHANGERATE_API_KEY")
    
    if api_key:
        # Use paid API with more features
        try:
            import requests
            resp = requests.get(
                f"https://v6.exchangerate-api.com/v6/{api_key}/latest/USD",
                timeout=10
            )
            data = resp.json()
            if data.get("result") == "success":
                _cached_rates = data.get("conversion_rates", {})
                _last_fetch = time.time()
                return _cached_rates
        except Exception:
            pass
    
    # Try free API (no key needed, limited to base USD)
    try:
        import requests
        resp = requests.get(
            "https://api.exchangerate-api.com/v4/latest/USD",
            timeout=10
        )
        data = resp.json()
        _cached_rates = data.get("rates", {})
        _last_fetch = time.time()
        return _cached_rates
    except Exception:
        pass
    
    # Return fallback rates
    return FALLBACK_RATES


def _normalize_currency(currency: str) -> str:
    """Normalize currency string to standard code."""
    currency = currency.upper().strip()
    
    # Common aliases
    aliases = {
        "$": "USD",
        "€": "EUR",
        "£": "GBP",
        "¥": "JPY",
        "DOLLAR": "USD",
        "DOLLARS": "USD",
        "EURO": "EUR",
        "EUROS": "EUR",
        "POUND": "GBP",
        "POUNDS": "GBP",
        "YEN": "JPY",
        "FRANC": "CHF",
        "KRONA": "SEK",
        "KRONOR": "SEK",
        "KRONER": "NOK",
        "KORUNA": "CZK",
    }
    
    return aliases.get(currency, currency)


@currency_tools.tool(
    name="convert_currency",
    description="Convert between currencies using current exchange rates",
    parameters=[
        ToolParameter(
            "amount",
            "number",
            "Amount to convert (e.g., 59, 100.50)",
            required=True,
        ),
        ToolParameter(
            "from_currency",
            "string",
            "Source currency code: USD, EUR, GBP, JPY, etc. (or $, €, £)",
            required=True,
        ),
        ToolParameter(
            "to_currency",
            "string",
            "Target currency code: USD, EUR, GBP, JPY, etc. (defaults to USD)",
            required=False,
        ),
    ],
)
def convert_currency(amount: float, from_currency: str, to_currency: str = "USD") -> str:
    """
    Convert currency using live or cached exchange rates.
    
    Examples:
        convert_currency(59, "EUR", "USD")  # 59 EUR to USD
        convert_currency(100, "USD", "JPY")  # 100 USD to JPY
        convert_currency(50, "£", "€")  # 50 GBP to EUR
    """
    from_curr = _normalize_currency(from_currency)
    to_curr = _normalize_currency(to_currency)
    
    if not from_curr or not to_curr:
        return "Error: Please provide valid currency codes (e.g., USD, EUR, GBP)"
    
    rates = _fetch_live_rates()
    
    # Check if currencies are available
    available = []
    for curr in [from_curr, to_curr]:
        if curr not in rates and curr != "USD":
            available.append(curr)
    
    if available:
        available_list = ", ".join(sorted(rates.keys())[:20]) + "..."
        return f"Error: Unknown currency code(s): {', '.join(available)}. Available: {available_list}"
    
    try:
        amount = float(amount)
    except (ValueError, TypeError):
        return f"Error: Invalid amount '{amount}'"
    
    # Convert to USD first (base currency), then to target
    from_rate = rates.get(from_curr, 1.0 if from_curr == "USD" else None)
    to_rate = rates.get(to_curr, 1.0 if to_curr == "USD" else None)
    
    if from_rate is None or to_rate is None:
        return f"Error: Rate unavailable for {from_curr} or {to_curr}"
    
    # Calculate: amount * (to_rate / from_rate)
    usd_amount = amount / from_rate if from_curr != "USD" else amount
    result = usd_amount * to_rate if to_curr != "USD" else usd_amount
    
    # Get symbols
    symbols = {
        "USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥",
        "CAD": "C$", "AUD": "A$", "CHF": "Fr", "SEK": "kr",
    }
    from_sym = symbols.get(from_curr, from_curr)
    to_sym = symbols.get(to_curr, to_curr)
    
    # Format nicely
    if result >= 100:
        result_str = f"{result:,.2f}"
    else:
        result_str = f"{result:.2f}"
    
    # Get timestamp for rate freshness
    rate_age = int((time.time() - _last_fetch) / 60) if _last_fetch else "unknown"
    
    return (
        f"💱 *{amount:,.2f} {from_sym}* = *{result_str} {to_sym}*\n"
        f"Rate: 1 {from_curr} = {to_rate/from_rate:.4f} {to_curr}\n"
        f"_Rate updated {rate_age} min ago_"
    )


@currency_tools.tool(
    name="get_exchange_rates",
    description="Get current exchange rates for major currencies against USD",
    parameters=[
        ToolParameter(
            "base",
            "string",
            "Base currency (default USD)",
            required=False,
        ),
    ],
)
def get_exchange_rates(base: str = "USD") -> str:
    """Get major exchange rates."""
    rates = _fetch_live_rates()
    base = _normalize_currency(base)
    
    major = ["EUR", "GBP", "JPY", "CAD", "AUD", "CHF", "SEK", "NOK"]
    
    lines = [f"📊 *Exchange Rates (Base: {base})*\n"]
    
    for curr in major:
        if curr in rates:
            if base == "USD":
                rate = rates[curr]
            else:
                # Convert via USD
                rate = rates[curr] / rates.get(base, 1.0)
            lines.append(f"1 {base} = {rate:.4f} {curr}")
    
    return "\n".join(lines)


def register_currency_tools(registry):
    """Register currency tools."""
    for tool in currency_tools.list_tools():
        registry.register(tool)
