# Mark 2.0 - Open Claw 🤖

A personal AI companion running as a persistent Telegram bot with multiple personalities, tool calling, and integrations.

## Features

- **Multi-Modal Personalities**: Work (Recursive Challenger), Chill (Steady Witness), German (Language Buddy)
- **Multi-Provider LLM**: Claude, NVIDIA, Kimi, Ollama
- **Tool Calling**: Spotify, Web Search, Currency Conversion, Weather
- **Memory**: SQLite-based conversation persistence
- **Integrations**: Spotify (OAuth), Manus AI, MCP servers
- **Deployment**: Hybrid (Mac Mini primary + Railway backup)

## Quick Start

### Local (Mac Mini)

```bash
# Install
cd ~/Code/mark2
pip install -e .

# Configure secrets
cat ~/.mark2/.env
TELEGRAM_BOT_TOKEN=your_token
ANTHROPIC_API_KEY=your_key
SPOTIFY_CLIENT_ID=your_id
SPOTIFY_CLIENT_SECRET=your_secret

# Run
m2 run
```

### Railway (Cloud Backup)

1. Fork this repo to GitHub
2. Create Railway account: https://railway.app
3. New Project → Deploy from GitHub
4. Add environment variables in Railway dashboard
5. Deploy!

## Commands

| Command | Description |
|---------|-------------|
| `/mode work/chill/german` | Switch personality |
| `/playlist <mood>` | Create Spotify playlist |
| `/spotify <query>` | Search Spotify |
| `/convert 59 EUR USD` | Currency conversion |
| `/weatherhere` | Local weather (location) |
| `/tools` | List available tools |

## Architecture

```
mark2/
├── bots/telegram.py      # Telegram interface
├── core/                 # LLM, memory, RAG
├── integrations/         # Spotify, Manus, MCP
├── tools/                # Tool registry & implementations
├── prompts/              # Personality YAML files
└── tests/                # pytest suite
```

## Hybrid Deployment

- **Primary**: Mac Mini at home (~/Code/mark2)
- **Backup**: Railway.app (auto-deploy from GitHub)
- **Data**: SQLite persisted locally, synced separately

## License

MIT - For personal use by Mark Manthy
