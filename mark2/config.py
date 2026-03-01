"""
Mark 2.0 configuration — reads/writes ~/.mark2/config.json and .env
"""

import json
import os
from pathlib import Path

# Support Railway persistent storage
M2_DIR = Path(os.getenv("M2_DIR", Path.home() / ".mark2"))
CONFIG_FILE = M2_DIR / "config.json"
ENV_FILE = M2_DIR / ".env"
LOG_DIR = M2_DIR / "logs"
CONV_DIR = M2_DIR / "conversations"
CHROMA_DIR = M2_DIR / "chroma_db"
VECTORS_DIR = M2_DIR / "vectors"
DB_FILE = M2_DIR / "mark2.db"
PLIST_PATH = Path.home() / "Library" / "LaunchAgents" / "com.markmanthy.m2.plist"

DEFAULTS = {
    "provider": "claude",
    "ollama_model": "mistral",
    "max_messages_in_memory": 50,
    "max_messages_in_prompt": 20,
    "top_k_results": 5,
    "briefing_enabled": True,
    "briefing_time": "07:00",
    "briefing_timezone": "America/New_York",
    "briefing_chat_ids": [],
    "weather_location": "Baltimore,MD",
    "tools_enabled": True,
    "max_tokens": 2000,
}


def ensure_dirs():
    for d in (M2_DIR, LOG_DIR, CONV_DIR):
        d.mkdir(parents=True, exist_ok=True)


def load() -> dict:
    ensure_dirs()
    cfg = dict(DEFAULTS)
    if CONFIG_FILE.exists():
        try:
            cfg.update(json.loads(CONFIG_FILE.read_text()))
        except Exception:
            pass
    # overlay .env values into environment so other modules can use os.getenv
    if ENV_FILE.exists():
        from dotenv import load_dotenv
        load_dotenv(ENV_FILE, override=True)
    return cfg


def save(cfg: dict):
    ensure_dirs()
    # Split secrets out to .env, keep non-secret settings in config.json
    secrets = {}
    plain = {}
    secret_keys = {"telegram_bot_token", "anthropic_api_key", "nvidia_api_key", "kimi_api_key", "notion_api_key", "manus_api_key", "spotify_client_id", "spotify_client_secret"}
    for k, v in cfg.items():
        if k in secret_keys:
            secrets[k] = v
        else:
            plain[k] = v

    CONFIG_FILE.write_text(json.dumps(plain, indent=2))

    lines = []
    for k, v in secrets.items():
        lines.append(f"{k.upper()}={v}")
    if lines:
        ENV_FILE.write_text("\n".join(lines) + "\n")
        ENV_FILE.chmod(0o600)


def update(**kwargs):
    """Load config, apply updates, and save. Use for runtime state changes."""
    current = load()
    current.update(kwargs)
    save(current)


def get_env(key: str, default: str | None = None) -> str | None:
    return os.getenv(key.upper(), default)
