"""
Morning briefing generator — Claude + Notion context + weather.
"""

from datetime import datetime
from .weather import format_weather


def generate_briefing(llm, notion, location: str = "Baltimore,MD") -> str:
    """Generate a short morning briefing. Called by the scheduled job and /briefing."""
    today = datetime.now().strftime("%A, %B %d")

    weather = format_weather(location)

    notion_context = ""
    if notion.available:
        hits = notion.search("tasks priorities today", max_results=3)
        if hits:
            notion_context = "\n\nFrom your Notion workspace:\n"
            for h in hits:
                notion_context += f"[{h['title']}] {h['text'][:200]}\n\n"

    system = (
        "You are Open Claw sending Mark his morning briefing. "
        "Keep it short — 3 to 5 sentences. No lists, no headers, just talk. "
        "Mention the day and date. Include the weather naturally — not as a forecast, "
        "just as context. Weave in any Notion context if it's relevant. "
        "Warm and grounded. Don't be a motivational poster."
    )

    weather_line = f"\nCurrent weather in {location}: {weather}" if weather else ""
    user_msg = f"Today is {today}.{weather_line}{notion_context}\n\nMorning briefing."

    return llm.generate_with("claude", system, [{"role": "user", "content": user_msg}])
