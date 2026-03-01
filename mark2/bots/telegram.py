"""
Mark 2.0 Telegram bot — the public interface for Open Claw.
"""

import logging
import os
import tempfile
from datetime import time as dtime
from zoneinfo import ZoneInfo

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

from ..core.llm import LLMInterface
from ..core.memory import ConversationMemory
from ..core.persona import ClaraPersona
from ..core.rag import ClaraRAG
from ..core.briefing import generate_briefing
from ..core.ingestor import Ingestor
from ..core.weather import get_weather, format_weather
from ..tools import registry as tool_registry
from ..tools.builtin import register_builtin_tools
from ..tools.integrations import register_integration_tools
from ..tools.web import register_web_tools
from ..tools.currency import register_currency_tools
from ..tools.spotify_tools import register_spotify_tools
from ..tools.spotify_playlists import register_spotify_playlist_tools
from ..tools.mcp_tools import register_mcp_tools
from .. import config as cfg

logger = logging.getLogger(__name__)


class OpenClawBot:
    def __init__(self, settings: dict):
        self.token = os.getenv("TELEGRAM_BOT_TOKEN")
        if not self.token:
            raise ValueError("TELEGRAM_BOT_TOKEN not set. Run `m2 onboard`.")

        self.settings = settings
        self.rag = ClaraRAG(settings)
        self.llm = LLMInterface(settings)
        self.memory = ConversationMemory(settings)
        self.persona = ClaraPersona()
        self.ingestor = Ingestor(settings)
        self._whisper = None  # loaded lazily on first voice message
        self._user_modes = {}  # user_id -> "work" | "chill" | "german"
        self._briefing_chat_ids: set[int] = set(settings.get("briefing_chat_ids", []))
        
        # Initialize tool registry
        register_builtin_tools(tool_registry)
        register_integration_tools(tool_registry)
        register_web_tools(tool_registry)
        register_currency_tools(tool_registry)
        register_spotify_tools(tool_registry)
        register_spotify_playlist_tools(tool_registry)
        register_mcp_tools(tool_registry)
        self.tools_enabled = settings.get("tools_enabled", True)
        self._tools_for_claude = tool_registry.list_schemas()

    # ── chat_id registration ───────────────────────────────────────────────────

    def _register_chat_id(self, chat_id: int):
        """Persist a chat_id for morning briefings (runs once per new user)."""
        if chat_id not in self._briefing_chat_ids:
            self._briefing_chat_ids.add(chat_id)
            cfg.update(briefing_chat_ids=list(self._briefing_chat_ids))
            logger.info(f"Registered chat_id {chat_id} for morning briefing.")

    # ── commands ──────────────────────────────────────────────────────────────

    async def cmd_start(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        user = update.effective_user
        self._register_chat_id(update.effective_chat.id)
        await update.message.reply_text(
            f"Hey {user.first_name}. Open Claw is online.\n\n"
            f"I know your work, your patterns, your history. Just talk.",
        )

    async def cmd_help(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        tools_status = "✅ on" if self.tools_enabled else "❌ off"
        await update.message.reply_text(
            "*Open Claw — Commands*\n\n"
            "/clear — Archive and reset conversation\n"
            "/stats — Conversation statistics\n"
            "/history <query> — Search your conversation history\n"
            "/export [json|md] — Export conversation\n"
            "/import — Import conversation (reply to JSON file)\n"
            "/search <query> — Search memory corpus\n"
            "/ingest <url> — Add a URL to memory\n"
            "/weather — Current conditions\n"
            "/weatherhere — Local weather (share location)\n"
            "/convert <amount> <from> <to> — Currency converter\n"
            "/spotify <query> — Search Spotify for music\n"
            "/spotify_auth — Login to create playlists\n"
            "/playlist <mood/artist> — Create Spotify playlist\n"
            "/briefing — Get your morning briefing now\n"
            "/mode work | chill | german — Switch modes\n"
            "/tools — List available tools\n"
            "/help — This message\n\n"
            f"_Tools: {tools_status} — Claude can call functions automatically._",
            parse_mode="Markdown",
        )

    async def cmd_tools(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        """List available tools."""
        from ..integrations.manus import get_manus_client
        
        tools = tool_registry.list_tools()
        if not tools:
            await update.message.reply_text("No tools available.")
            return
        
        lines = ["*Available Tools*\n"]
        
        # Group tools by category
        builtin = []
        integrations = []
        
        for t in tools:
            if t.name.startswith("manus_"):
                integrations.append(t)
            else:
                builtin.append(t)
        
        if builtin:
            lines.append("*Built-in:*")
            for tool in builtin:
                lines.append(f"• *{tool.name}*: {tool.description[:80]}...")
        
        if integrations:
            lines.append("\n*Integrations:*")
            for tool in integrations:
                lines.append(f"• *{tool.name}*: {tool.description[:80]}...")
        
        # Show Manus status
        manus = get_manus_client()
        if manus.available:
            lines.append("\n✅ *Manus AI*: Ready for research tasks")
        else:
            lines.append("\n❌ *Manus AI*: Not configured")
        
        lines.append(f"\n_Tools are automatically used when relevant._")
        await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

    async def cmd_stats(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        s = self.memory.summary(update.effective_user.id)
        await update.message.reply_text(
            f"*Conversation stats*\n\n"
            f"Total: {s['total']}\n"
            f"Yours: {s['user']}\n"
            f"Mine: {s['assistant']}\n"
            f"First: {s['first'] or 'N/A'}\n"
            f"Last: {s['last'] or 'N/A'}",
            parse_mode="Markdown",
        )

    async def cmd_clear(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        count = self.memory.clear(update.effective_user.id)
        await update.message.reply_text(
            f"Cleared. {count} messages archived. Starting fresh."
        )

    async def cmd_search(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        query = " ".join(ctx.args)
        if not query:
            await update.message.reply_text("Usage: /search <query>")
            return
        memories = self.rag.retrieve(query, top_k=3)
        if not memories:
            await update.message.reply_text("No corpus loaded or no results found.")
            return
        lines = [f"*Search: {query}*\n"]
        for i, m in enumerate(memories, 1):
            lines.append(f"*{i}. {m['title']}*\n{m['text'][:200]}...\n")
        await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

    async def cmd_mode(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        arg = ctx.args[0].lower() if ctx.args else ""
        if arg not in ("work", "chill", "german"):
            current = self._user_modes.get(user_id, "work")
            await update.message.reply_text(
                f"Current mode: *{current}*\n\nUsage: /mode work | /mode chill | /mode german",
                parse_mode="Markdown",
            )
            return
        self._user_modes[user_id] = arg
        logger.info(f"User {user_id} switched to {arg} mode")
        if arg == "chill":
            await update.message.reply_text("Chill mode. Claude's up.")
        elif arg == "german":
            await update.message.reply_text("German mode. Auf geht's! 🇩🇪")
        else:
            await update.message.reply_text("Work mode. Back to business.")

    async def cmd_briefing(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        """Trigger the morning briefing on demand."""
        self._register_chat_id(update.effective_chat.id)
        await update.message.chat.send_action("typing")
        try:
            location = self.settings.get("weather_location", "Baltimore,MD")
            text = generate_briefing(self.llm, self.rag._notion, location=location)
            await update.message.reply_text(text)
        except Exception as e:
            logger.error(f"Briefing error: {e}")
            await update.message.reply_text("Couldn't generate briefing.")

    async def cmd_weather(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        """Show current weather."""
        location = self.settings.get("weather_location", "Baltimore,MD")
        w = get_weather(location)
        if "error" in w:
            await update.message.reply_text(f"Weather unavailable: {w['error']}")
        else:
            await update.message.reply_text(
                f"{w['description']}\n{w['temp_f']}°F · feels like {w['feels_like_f']}°F · {w['humidity']}% humidity\n_{location}_",
                parse_mode="Markdown",
            )

    async def cmd_weatherhere(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        """Request location from user to get local weather."""
        from telegram import KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove
        
        keyboard = [[KeyboardButton("📍 Share Location", request_location=True)]]
        reply_markup = ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
        
        await update.message.reply_text(
            "Tap the button to share your location for local weather:",
            reply_markup=reply_markup
        )

    async def handle_location(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        """Handle location sharing for weather."""
        from telegram import ReplyKeyboardRemove
        
        location = update.message.location
        if not location:
            await update.message.reply_text("No location received.", reply_markup=ReplyKeyboardRemove())
            return
        
        # Convert lat/lon to city name using reverse geocoding
        try:
            import requests
            resp = requests.get(
                f"https://api.bigdatacloud.net/data/reverse-geocode-client?latitude={location.latitude}&longitude={location.longitude}&localityLanguage=en",
                timeout=10
            )
            data = resp.json()
            city = data.get("city") or data.get("locality") or "Unknown"
            country = data.get("countryName", "")
            location_name = f"{city}, {country}" if country else city
        except Exception:
            location_name = f"{location.latitude:.2f}, {location.longitude:.2f}"
        
        # Get weather
        w = get_weather(location_name)
        
        await update.message.reply_text(
            f"📍 *{location_name}*\n\n"
            f"{w['description']}\n"
            f"🌡️ {w['temp_c']}°C / {w['temp_f']}°F (feels like {w['feels_like_c']}°C)\n"
            f"💧 {w['humidity']}% humidity",
            parse_mode="Markdown",
            reply_markup=ReplyKeyboardRemove()
        )

    async def cmd_convert(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        """Convert currency: /convert 59 EUR USD or /convert 5 euro usd"""
        from ..tools.currency import convert_currency
        
        args = ctx.args
        if len(args) < 2:
            await update.message.reply_text(
                "Usage: /convert <amount> <from> <to>\n"
                "Examples:\n"
                "/convert 59 EUR USD\n"
                "/convert 5 euro usd\n"
                "/convert 100 € $",
                parse_mode="Markdown"
            )
            return
        
        # Parse arguments flexibly
        try:
            amount = float(args[0])
            from_curr = args[1]
            to_curr = args[2] if len(args) > 2 else "USD"
        except (ValueError, IndexError):
            await update.message.reply_text(
                "Could not parse. Try: /convert 59 EUR USD"
            )
            return
        
        await update.message.chat.send_action("typing")
        
        result = convert_currency(amount, from_curr, to_curr)
        await update.message.reply_text(result, parse_mode="Markdown")

    async def cmd_spotify(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        """Search Spotify: /spotify <song or artist>"""
        from ..integrations.spotify import get_spotify_client
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup
        
        query = " ".join(ctx.args)
        if not query:
            await update.message.reply_text(
                "Usage: /spotify <search query>\n"
                "Examples:\n"
                "/spotify Daft Punk\n"
                "/spotify Nirvana Smells Like Teen Spirit\n"
                "/spotify progressive house",
                parse_mode="Markdown"
            )
            return
        
        await update.message.chat.send_action("typing")
        
        client = get_spotify_client()
        if not client.available:
            await update.message.reply_text(
                "❌ Spotify not configured.\n\n"
                "To enable:\n"
                "1. Get credentials from https://developer.spotify.com/dashboard\n"
                "2. Add SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET to ~/.mark2/.env\n"
                "3. Restart the bot"
            )
            return
        
        try:
            tracks = client.search_tracks(query, limit=5)
            
            if not tracks:
                await update.message.reply_text(f"No tracks found for: '{query}'")
                return
            
            # Build message with inline buttons
            lines = [f"🎵 *Spotify Search: {query}*\n"]
            buttons = []
            
            for i, track in enumerate(tracks, 1):
                spotify_url = f"https://open.spotify.com/track/{track.id}"
                lines.append(f"*{i}. [{track.name}]({spotify_url})*")
                lines.append(f"   👤 {track.artist}")
                lines.append(f"   💿 {track.album}\n")
                
                # Add button for each track
                buttons.append([InlineKeyboardButton(
                    f"▶️ {track.name[:30]}{'...' if len(track.name) > 30 else ''}",
                    url=spotify_url
                )])
            
            # Add a "Search on Spotify" button at the bottom
            search_url = f"https://open.spotify.com/search/{query.replace(' ', '%20')}"
            buttons.append([InlineKeyboardButton("🔍 Open Search in Spotify", url=search_url)])
            
            await update.message.reply_text(
                "\n".join(lines),
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup(buttons),
                disable_web_page_preview=True
            )
            
        except Exception as e:
            logger.error(f"Spotify error: {e}")
            await update.message.reply_text(f"❌ Spotify error: {e}")

    async def cmd_spotify_auth(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        """Authenticate with Spotify - fully automated with ngrok tunnel!"""
        from ..integrations.spotify_auth import get_spotify_user_client
        from ..integrations.ngrok_spotify import NgrokSpotifyAuth
        import asyncio
        
        user_client = get_spotify_user_client()
        
        if not user_client.available:
            await update.message.reply_text("❌ Spotify not configured")
            return
        
        # Check if already authenticated
        if user_client.is_user_authenticated():
            info = user_client.get_user_info()
            await update.message.reply_text(
                f"✅ *Already authenticated!*\n\n"
                f"Welcome back, {info.get('display_name', 'User')}!\n"
                f"🎵 Ready to create playlists!",
                parse_mode="Markdown"
            )
            return
        
        # Start automated auth flow
        await update.message.reply_text(
            "🚀 *Starting automatic Spotify auth...*\n"
            "This will take ~30 seconds\n\n"
            "⏳ Starting ngrok tunnel...",
            parse_mode="Markdown"
        )
        
        # Run auth flow in background (blocking)
        try:
            auth = NgrokSpotifyAuth(user_client.client_id, user_client.client_secret)
            
            # Start tunnel
            auth_url = auth.start()
            
            if not auth_url:
                await update.message.reply_text(
                    "❌ Failed to start ngrok tunnel.\n\n"
                    "Make sure ngrok is installed:\n"
                    "brew install ngrok"
                )
                return
            
            # Show auth URL
            await update.message.reply_text(
                "✅ *Tunnel ready!*\n\n"
                "1️⃣ [👉 Click here to login to Spotify]({})\n\n"
                "2️⃣ Click 'Agree'\n\n"
                "3️⃣ Come back here - I'll catch the auth automatically!".format(auth_url),
                parse_mode="Markdown"
            )
            
            # Wait for callback (this blocks, so use asyncio)
            loop = asyncio.get_event_loop()
            code = await loop.run_in_executor(None, auth.wait_for_code, 300)
            
            if not code:
                await update.message.reply_text(
                    "❌ Timeout - no auth received.\n\n"
                    "Try again with `/spotify_auth`"
                )
                auth.cleanup()
                return
            
            # Exchange code
            await update.message.reply_text("✅ Got auth code! Exchanging for tokens...")
            
            import base64
            import urllib.request
            import urllib.parse
            
            auth_str = base64.b64encode(
                f"{user_client.client_id}:{user_client.client_secret}".encode()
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
                
                # Save tokens
                from pathlib import Path
                import json as json_mod
                token_file = Path.home() / ".mark2" / "spotify_tokens.json"
                token_file.write_text(json_mod.dumps({
                    "access_token": tokens["access_token"],
                    "refresh_token": tokens["refresh_token"],
                    "expires_at": __import__('time').time() + tokens["expires_in"],
                }))
                
                # Reload client
                user_client.auth._tokens = None
                user_client.auth._load_tokens()
                
                info = user_client.get_user_info()
                await update.message.reply_text(
                    f"🎉 *SUCCESS!*\n\n"
                    f"Welcome, {info.get('display_name', 'User')}!\n"
                    f"✅ You're authenticated!\n"
                    f"🎵 You can now create Spotify playlists!\n\n"
                    f"Try: `/playlist chill evening`",
                    parse_mode="Markdown"
                )
            
            auth.cleanup()
            
        except Exception as e:
            await update.message.reply_text(f"❌ Auth error: {e}")
            import traceback
            traceback.print_exc()

    async def cmd_playlist(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        """Create Spotify playlist: /playlist <mood/artist/genre>"""
        from ..tools.spotify_playlists import create_spotify_playlist
        
        query = " ".join(ctx.args)
        if not query:
            await update.message.reply_text(
                "Usage: /playlist <mood, artist, or genre>\n"
                "Examples:\n"
                "/playlist chill evening\n"
                "/playlist Daft Punk style\n"
                "/playlist workout techno\n"
                "/playlist jazz focus",
                parse_mode="Markdown"
            )
            return
        
        await update.message.chat.send_action("typing")
        
        # Generate playlist name
        playlist_name = f"Mark's {query.title()} Mix"
        
        # Execute the tool
        tool = create_spotify_playlist
        if hasattr(tool, 'execute'):
            result = tool.execute(
                name=playlist_name,
                based_on=query,
                track_count=20
            )
        else:
            result = tool.func(
                name=playlist_name,
                based_on=query,
                track_count=20
            )
        
        await update.message.reply_text(result, parse_mode="Markdown")

    async def cmd_ingest(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        """Ingest a URL: /ingest <url>"""
        url = " ".join(ctx.args).strip()
        if not url:
            await update.message.reply_text("Usage: /ingest <url>")
            return
        await update.message.reply_text(f"Fetching and ingesting...")
        result = self.ingestor.ingest_url(url)
        if "error" in result:
            await update.message.reply_text(f"Ingestion failed: {result['error']}")
        else:
            await update.message.reply_text(
                f"Ingested: *{result['title']}*\n{result['chunks']} chunks · {result['chars']} chars",
                parse_mode="Markdown",
            )

    async def cmd_history(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        """Search conversation history: /history <query>"""
        query = " ".join(ctx.args)
        if not query:
            await update.message.reply_text("Usage: /history <query>")
            return
        
        results = self.memory.search(update.effective_user.id, query)
        if not results:
            await update.message.reply_text("No matching messages found.")
            return
        
        lines = [f"*History search: {query}*\n"]
        for i, msg in enumerate(results[:5], 1):
            role = "You" if msg["role"] == "user" else "Open Claw"
            preview = msg["content"][:150].replace("\n", " ")
            lines.append(f"*{i}. {role}* ({msg['timestamp'][:10]})\n{preview}...\n")
        
        await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

    async def cmd_export(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        """Export conversation: /export [json|md]"""
        fmt = ctx.args[0].lower() if ctx.args else "json"
        if fmt not in ("json", "md", "markdown"):
            await update.message.reply_text("Usage: /export json or /export md")
            return
        
        if fmt == "markdown":
            fmt = "md"
        
        await update.message.chat.send_action("upload_document")
        result = self.memory.export(update.effective_user.id, format=fmt)
        
        # Write to temp file and send
        with tempfile.NamedTemporaryFile(mode="w", suffix=f".{fmt}", delete=False) as tmp:
            tmp.write(result["content"])
            tmp_path = tmp.name
        
        try:
            with open(tmp_path, "rb") as f:
                await update.message.reply_document(
                    document=f,
                    filename=result["filename"],
                    caption=f"Exported {result['count']} messages"
                )
        finally:
            os.unlink(tmp_path)

    async def cmd_import(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        """Import conversation: reply to a JSON file with /import [merge]"""
        merge = "merge" in ctx.args
        
        # Check if this is a reply to a document
        if not update.message.reply_to_message or not update.message.reply_to_message.document:
            await update.message.reply_text(
                "Reply to a JSON export file with `/import` to import it.\n"
                "Add `merge` to append instead of replacing: `/import merge`",
                parse_mode="Markdown"
            )
            return
        
        doc = update.message.reply_to_message.document
        if not doc.file_name.endswith(".json"):
            await update.message.reply_text("Please reply to a .json export file.")
            return
        
        await update.message.chat.send_action("typing")
        
        try:
            file = await doc.get_file()
            with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
                await file.download_to_drive(tmp.name)
                tmp_path = tmp.name
            
            with open(tmp_path, "r") as f:
                content = f.read()
            
            os.unlink(tmp_path)
            
            result = self.memory.import_json(
                update.effective_user.id, content, merge=merge
            )
            
            if result["success"]:
                action = "merged" if merge else "imported"
                await update.message.reply_text(
                    f"✅ {action.capitalize()} {result['imported']} messages."
                )
            else:
                await update.message.reply_text(
                    f"❌ Import failed: {result['error']}"
                )
        except Exception as e:
            logger.error(f"Import error: {e}")
            await update.message.reply_text("Couldn't import that file.")

    async def handle_document(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        """Handle PDF (and plain text) file uploads."""
        doc = update.message.document
        mime = doc.mime_type or ""
        name = doc.file_name or "document"

        if mime not in ("application/pdf", "text/plain") and not name.lower().endswith((".pdf", ".txt")):
            await update.message.reply_text("Send me a PDF or .txt file to ingest.")
            return

        await update.message.reply_text(f"Ingesting {name}...")
        try:
            file = await doc.get_file()
            suffix = ".pdf" if "pdf" in mime or name.lower().endswith(".pdf") else ".txt"
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                await file.download_to_drive(tmp.name)
                tmp_path = tmp.name

            if suffix == ".pdf":
                result = self.ingestor.ingest_pdf(tmp_path, title=name)
            else:
                text = open(tmp_path).read()
                result = self.ingestor.ingest_text(text, title=name, source=name)

            os.unlink(tmp_path)

            if "error" in result:
                await update.message.reply_text(f"Ingestion failed: {result['error']}")
            else:
                await update.message.reply_text(
                    f"Ingested: *{result['title']}*\n{result['chunks']} chunks · {result['chars']} chars",
                    parse_mode="Markdown",
                )
        except Exception as e:
            logger.error(f"Document ingest error: {e}")
            await update.message.reply_text("Couldn't ingest that file.")

    # ── scheduled briefing job ─────────────────────────────────────────────────

    async def _send_morning_briefing(self, context: ContextTypes.DEFAULT_TYPE):
        if not self._briefing_chat_ids:
            return
        try:
            location = self.settings.get("weather_location", "Baltimore,MD")
            text = generate_briefing(self.llm, self.rag._notion, location=location)
        except Exception as e:
            logger.error(f"Briefing generation error: {e}")
            return
        for chat_id in self._briefing_chat_ids:
            try:
                await context.bot.send_message(chat_id=chat_id, text=text)
            except Exception as e:
                logger.error(f"Briefing send error (chat {chat_id}): {e}")

    # ── voice handler ─────────────────────────────────────────────────────────

    def _load_whisper(self):
        if self._whisper is None:
            import whisper
            self._whisper = whisper.load_model("base")
        return self._whisper

    async def handle_voice(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        await update.message.chat.send_action("typing")
        try:
            voice_file = await update.message.voice.get_file()
            with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as tmp:
                await voice_file.download_to_drive(tmp.name)
                ogg_path = tmp.name

            model = self._load_whisper()
            result = model.transcribe(ogg_path)
            text = result["text"].strip()
            os.unlink(ogg_path)

            if not text:
                await update.message.reply_text("Couldn't make out what you said.")
                return

            await update.message.reply_text(f"_{text}_", parse_mode="Markdown")
            await self._process_text(update, text)

        except Exception as e:
            logger.error(f"Voice error: {e}")
            await update.message.reply_text("Couldn't process voice message.")

    # ── message handler ────────────────────────────────────────────────────────

    def _execute_tool(self, name: str, arguments: dict) -> dict:
        """Execute a tool and return result."""
        return tool_registry.execute(name, arguments)

    async def _process_text(self, update: Update, text: str):
        user_id = update.effective_user.id
        self._register_chat_id(update.effective_chat.id)
        mode = self._user_modes.get(user_id, "work")
        logger.info(f"Processing message from {user_id} in {mode} mode")
        self.memory.add(user_id, "user", text)
        await update.message.chat.send_action("typing")
        try:
            system = self.rag.build_system_prompt(
                query=text,
                persona_addition=self.persona.prompt_addition(),
                mode=mode,
            )
            messages = self.memory.for_prompt(user_id)
            
            # Determine provider:
            # - chill mode: Claude (best for presence/relationship)
            # - german mode: Claude (best German language capabilities)
            # - work mode: NVIDIA (fast, good for technical tasks)
            provider = "claude" if mode in ("chill", "german") else "nvidia"
            
            # Use tool calling if:
            # 1. Tools are enabled
            # 2. Using Claude (only Claude supports native tool calling currently)
            # 3. We have tools registered
            # 4. Not in german mode (keep german mode clean for language practice)
            if (
                self.tools_enabled 
                and provider == "claude" 
                and mode != "german"
                and self._tools_for_claude
            ):
                response = self.llm.generate_with_tools(
                    system=system,
                    messages=messages,
                    tools=self._tools_for_claude,
                    tool_executor=self._execute_tool,
                    max_iterations=5,
                )
            else:
                response = self.llm.generate_with(provider, system, messages)
            
            self.memory.add(user_id, "assistant", response)
            await update.message.reply_text(response)
        except Exception as e:
            logger.error(f"Error: {e}")
            await update.message.reply_text("Something broke. Try again?")

    async def handle_message(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        text = update.message.text.strip()
        # If the whole message is a bare URL, ingest it automatically
        if text.startswith(("http://", "https://")) and " " not in text:
            await update.message.reply_text("Fetching and ingesting...")
            result = self.ingestor.ingest_url(text)
            if "error" in result:
                await update.message.reply_text(f"Ingestion failed: {result['error']}")
            else:
                await update.message.reply_text(
                    f"Ingested: *{result['title']}*\n{result['chunks']} chunks · {result['chars']} chars",
                    parse_mode="Markdown",
                )
            return
        await self._process_text(update, text)

    # ── bot lifecycle ──────────────────────────────────────────────────────────

    def run(self):
        logging.basicConfig(
            format="%(asctime)s %(name)s %(levelname)s %(message)s",
            level=logging.INFO,
        )
        app = Application.builder().token(self.token).build()

        app.add_handler(CommandHandler("start", self.cmd_start))
        app.add_handler(CommandHandler("help", self.cmd_help))
        app.add_handler(CommandHandler("stats", self.cmd_stats))
        app.add_handler(CommandHandler("clear", self.cmd_clear))
        app.add_handler(CommandHandler("history", self.cmd_history))
        app.add_handler(CommandHandler("export", self.cmd_export))
        app.add_handler(CommandHandler("import", self.cmd_import))
        app.add_handler(CommandHandler("search", self.cmd_search))
        app.add_handler(CommandHandler("mode", self.cmd_mode))
        app.add_handler(CommandHandler("briefing", self.cmd_briefing))
        app.add_handler(CommandHandler("weather", self.cmd_weather))
        app.add_handler(CommandHandler("weatherhere", self.cmd_weatherhere))
        app.add_handler(CommandHandler("convert", self.cmd_convert))
        app.add_handler(CommandHandler("spotify", self.cmd_spotify))
        app.add_handler(CommandHandler("spotify_auth", self.cmd_spotify_auth))
        app.add_handler(CommandHandler("playlist", self.cmd_playlist))
        app.add_handler(CommandHandler("ingest", self.cmd_ingest))
        app.add_handler(CommandHandler("tools", self.cmd_tools))
        app.add_handler(
            MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message)
        )
        app.add_handler(
            MessageHandler(filters.VOICE, self.handle_voice)
        )
        app.add_handler(
            MessageHandler(filters.Document.ALL, self.handle_document)
        )
        app.add_handler(
            MessageHandler(filters.LOCATION, self.handle_location)
        )

        # ── schedule morning briefing ──────────────────────────────────────────
        if self.settings.get("briefing_enabled", True):
            if app.job_queue:
                time_str = self.settings.get("briefing_time", "07:00")
                tz_str = self.settings.get("briefing_timezone", "America/New_York")
                h, m = map(int, time_str.split(":"))
                tz = ZoneInfo(tz_str)
                app.job_queue.run_daily(
                    self._send_morning_briefing,
                    time=dtime(hour=h, minute=m, tzinfo=tz),
                )
                logger.info(f"Morning briefing scheduled at {time_str} {tz_str}.")
            else:
                logger.warning(
                    "Briefing enabled but JobQueue unavailable. "
                    "Install python-telegram-bot[job-queue]."
                )

        logger.info("Open Claw online.")
        app.run_polling(allowed_updates=Update.ALL_TYPES)


def run_bot(settings: dict):
    """Entry point called by `m2 run`."""
    bot = OpenClawBot(settings)
    bot.run()
