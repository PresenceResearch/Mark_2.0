"""
Mark 2.0 CLI — onboard, run, start, stop, status, mode
"""

import sys
import click
from pathlib import Path

from . import config as cfg


@click.group()
def cli():
    """m2 — Mark 2.0 second brain as a persistent daemon."""
    pass


# ── onboard ──────────────────────────────────────────────────────────────────

@cli.command()
@click.option("--install-daemon", is_flag=True, default=False,
              help="Install Open Claw as a macOS LaunchAgent after setup.")
def onboard(install_daemon):
    """Interactive setup. Collects API keys and wires up Open Claw."""
    click.echo("\n  m2 onboard\n  Open Claw is coming online.\n")

    current = cfg.load()

    token = click.prompt(
        "  Telegram bot token",
        default=current.get("telegram_bot_token", ""),
        hide_input=True,
    )

    provider = click.prompt(
        "  LLM provider",
        type=click.Choice(["claude", "nvidia", "kimi", "ollama", "both"], case_sensitive=False),
        default=current.get("provider", "claude"),
    )

    anthropic_key = current.get("anthropic_api_key", "")
    kimi_key = current.get("kimi_api_key", "")
    kimi_model = current.get("kimi_model", "moonshot-v1-32k")
    ollama_model = current.get("ollama_model", "mistral")

    if provider in ("claude", "both"):
        anthropic_key = click.prompt(
            "  Anthropic API key",
            default=anthropic_key,
            hide_input=True,
        )

    if provider == "kimi":
        kimi_key = click.prompt(
            "  Kimi API key",
            default=kimi_key,
            hide_input=True,
        )
        kimi_model = click.prompt(
            "  Kimi model",
            default=kimi_model,
        )

    if provider in ("ollama", "both"):
        ollama_model = click.prompt(
            "  Ollama model",
            default=ollama_model,
        )

    new_cfg = {
        **current,
        "telegram_bot_token": token,
        "provider": provider.lower(),
        "anthropic_api_key": anthropic_key,
        "kimi_api_key": kimi_key,
        "kimi_model": kimi_model,
        "ollama_model": ollama_model,
    }
    cfg.save(new_cfg)
    click.echo(f"\n  Config saved to {cfg.CONFIG_FILE}")
    click.echo(f"  Secrets saved to {cfg.ENV_FILE}")

    if install_daemon:
        from . import daemon
        click.echo("\n  Installing daemon...")
        if daemon.install():
            click.echo("  LaunchAgent installed and loaded.")
            click.echo(f"  Logs: {cfg.LOG_DIR}/m2.log")
            click.echo("\n  Open Claw is running. Talk to him on Telegram.")
        else:
            click.echo("  Daemon install failed. Run `m2 run` to start manually.")
    else:
        click.echo("\n  Run `m2 run` to start Open Claw.")
        click.echo("  Run `m2 onboard --install-daemon` to install the daemon.\n")


# ── run (foreground, used by daemon plist) ───────────────────────────────────

@cli.command()
def run():
    """Start the Telegram bot in the foreground (used by the daemon)."""
    settings = cfg.load()
    from .bots.telegram import run_bot
    run_bot(settings)


# ── start / stop / status ─────────────────────────────────────────────────────

@cli.command()
def start():
    """Start the installed daemon."""
    from . import daemon
    if daemon.start():
        click.echo("Open Claw started.")
    else:
        click.echo("Failed to start. Is the daemon installed? Run `m2 onboard --install-daemon`.")


@cli.command()
def stop():
    """Stop the running daemon."""
    from . import daemon
    if daemon.stop():
        click.echo("Open Claw stopped.")
    else:
        click.echo("Failed to stop (may not be running).")


@cli.command()
def status():
    """Show daemon status."""
    from . import daemon
    s = daemon.status()
    click.echo(f"Open Claw: {s}")


# ── mode ──────────────────────────────────────────────────────────────────────

@cli.command()
@click.argument("provider", type=click.Choice(["claude", "ollama", "both"], case_sensitive=False))
def mode(provider):
    """Switch LLM provider (claude | ollama | both). Takes effect on next restart."""
    settings = cfg.load()
    settings["provider"] = provider.lower()
    cfg.save(settings)
    click.echo(f"Provider set to: {provider}")
    click.echo("Restart for this to take effect: `m2 stop && m2 start`")


# ── uninstall ─────────────────────────────────────────────────────────────────

@cli.command()
def uninstall():
    """Unload and remove the LaunchAgent."""
    from . import daemon
    if daemon.uninstall():
        click.echo("Daemon uninstalled.")
    else:
        click.echo("Daemon was not installed.")


if __name__ == "__main__":
    cli()
