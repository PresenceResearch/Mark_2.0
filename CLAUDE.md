# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

**Mark 2.0** — a Python CLI (`m2`) that installs Open Claw as a persistent macOS daemon running a Telegram bot. Second brain as infrastructure.

## Install and run

```bash
# Install in editable mode (makes `m2` available as a shell command)
pip install -e .

# Interactive setup + install daemon in one shot
m2 onboard --install-daemon

# Manual lifecycle
m2 run          # foreground (what the daemon runs internally)
m2 start        # launchctl start
m2 stop         # launchctl stop
m2 status       # check daemon status
m2 mode claude  # switch LLM provider (claude | ollama | both)
m2 uninstall    # remove LaunchAgent
```

## Architecture

```
mark2/
├── cli.py              # Click CLI — onboard, run, start, stop, status, mode, uninstall
├── config.py           # ~/.mark2/ path constants + load/save config + secrets
├── daemon.py           # macOS launchd plist generation and launchctl wrappers
├── core/
│   ├── llm.py          # LLM abstraction: Claude (Anthropic SDK) or Ollama, switchable
│   ├── memory.py       # Per-user conversation JSON in ~/.mark2/conversations/
│   ├── persona.py      # Stub — single unified personality from YAML
│   └── rag.py          # Optional ChromaDB retrieval + system prompt assembly
├── bots/
│   └── telegram.py     # python-telegram-bot v20 async bot — wires all core modules
└── prompts/
    └── clara.yaml      # Open Claw personality (system_prompt: key is what runs)
```

## Config and secrets

`m2 onboard` writes two files:
- `~/.mark2/config.json` — non-secret settings (provider, model, limits)
- `~/.mark2/.env` — secrets (TELEGRAM_BOT_TOKEN, ANTHROPIC_API_KEY), chmod 600

`config.py:load()` merges both and loads `.env` into environment via `python-dotenv`.

## LLM interface

`core/llm.py` accepts `generate(system: str, messages: list[dict])`:
- **claude**: uses `client.messages.create()` with proper `system` + `messages` params — model is `claude-sonnet-4-6`
- **ollama**: converts messages to a `Mark: ... Open Claw:` string prompt
- **both**: tries Ollama first, falls back to Claude

Switch provider live: `m2 mode [claude|ollama|both]` then restart daemon.

## RAG

`core/rag.py` is optional. On init it checks for `~/.mark2/chroma_db`. If absent, it skips vector retrieval and uses only the `system_prompt` string from the personality YAML. If present, it embeds the user query with `all-MiniLM-L6-v2` and retrieves top-K memory chunks into the system prompt.

To embed a corpus into ChromaDB, copy `../Clara_Core/8_DEPLOYMENT/embed_corpus.py` and point `VECTOR_DB_PATH` at `~/.mark2/chroma_db`.

## Personality

`mark2/prompts/clara.yaml` is the source of truth. The only key that runs at inference time is `system_prompt` — a flat string. Everything else in the YAML is reference/metadata. Edit `system_prompt` to change how Open Claw speaks; no code changes needed.

## Daemon (macOS only)

The LaunchAgent plist lives at `~/Library/LaunchAgents/com.markmanthy.m2.plist`. It:
- Runs `m2 run` on login
- Restarts on crash (`KeepAlive: true`, `ThrottleInterval: 10s`)
- Logs to `~/.mark2/logs/m2.log` and `m2.err`

## Telegram bot commands

`/clear` — archive + reset conversation | `/stats` — message counts
`/search <query>` — search corpus directly | `/help` — command list

## Key paths at runtime

| Purpose | Path |
|---|---|
| Config | `~/.mark2/config.json` |
| Secrets | `~/.mark2/.env` |
| Conversations | `~/.mark2/conversations/user_<id>.json` |
| Vector DB | `~/.mark2/chroma_db/` |
| Logs | `~/.mark2/logs/m2.log` |
| Daemon plist | `~/Library/LaunchAgents/com.markmanthy.m2.plist` |
