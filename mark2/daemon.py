"""
macOS launchd daemon management for Mark 2.0.
Installs Open Claw as a LaunchAgent that auto-starts on login.
"""

import shutil
import subprocess
import sys
from pathlib import Path

from .config import PLIST_PATH, LOG_DIR, ENV_FILE, M2_DIR

LABEL = "com.markmanthy.m2"

# Venv always lives at ~/.mark2/venv — outside Dropbox so launchd can execute it
M2_VENV_BIN = M2_DIR / "venv" / "bin" / "m2"


def generate_plist() -> str:
    log_out = str(LOG_DIR / "m2.log")
    log_err = str(LOG_DIR / "m2.err")
    bin_path = M2_VENV_BIN

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>{LABEL}</string>

    <key>ProgramArguments</key>
    <array>
        <string>{bin_path}</string>
        <string>run</string>
    </array>

    <key>EnvironmentVariables</key>
    <dict>
        <key>M2_ENV</key>
        <string>{ENV_FILE}</string>
        <key>PATH</key>
        <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
    </dict>

    <key>RunAtLoad</key>
    <true/>

    <key>KeepAlive</key>
    <true/>

    <key>StandardOutPath</key>
    <string>{log_out}</string>

    <key>StandardErrorPath</key>
    <string>{log_err}</string>

    <key>ThrottleInterval</key>
    <integer>10</integer>
</dict>
</plist>
"""


def install() -> bool:
    """Write the plist and load it with launchctl."""
    if not shutil.which("launchctl"):
        print("launchctl not found — macOS only.")
        return False

    PLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
    PLIST_PATH.write_text(generate_plist())
    PLIST_PATH.chmod(0o644)

    result = subprocess.run(
        ["launchctl", "load", "-w", str(PLIST_PATH)],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        print(f"launchctl load failed: {result.stderr.strip()}")
        return False
    return True


def uninstall() -> bool:
    """Unload and remove the plist."""
    if PLIST_PATH.exists():
        subprocess.run(
            ["launchctl", "unload", "-w", str(PLIST_PATH)],
            capture_output=True
        )
        PLIST_PATH.unlink()
        return True
    return False


def start() -> bool:
    result = subprocess.run(
        ["launchctl", "start", LABEL],
        capture_output=True, text=True
    )
    return result.returncode == 0


def stop() -> bool:
    result = subprocess.run(
        ["launchctl", "stop", LABEL],
        capture_output=True, text=True
    )
    return result.returncode == 0


def status() -> str:
    """Return human-readable daemon status."""
    result = subprocess.run(
        ["launchctl", "list"],
        capture_output=True, text=True
    )
    for line in result.stdout.splitlines():
        if LABEL in line:
            parts = line.split()
            pid = parts[0] if parts[0] != "-" else None
            exit_code = parts[1]
            if pid:
                return f"running (pid {pid})"
            elif exit_code == "0":
                return "stopped (last exit 0)"
            else:
                return f"stopped (last exit {exit_code})"
    if PLIST_PATH.exists():
        return "installed but not loaded"
    return "not installed"
