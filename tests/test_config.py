"""
Tests for the configuration module.
"""

import json
import os
from pathlib import Path

import pytest

from mark2 import config as cfg


class TestConfig:
    """Test suite for configuration functions."""

    def test_ensure_dirs_creates_directories(self, temp_dir, monkeypatch):
        """Test that ensure_dirs creates necessary directories."""
        monkeypatch.setattr(cfg, "M2_DIR", temp_dir)
        monkeypatch.setattr(cfg, "LOG_DIR", temp_dir / "logs")
        monkeypatch.setattr(cfg, "CONV_DIR", temp_dir / "conversations")

        cfg.ensure_dirs()

        assert (temp_dir / "logs").exists()
        assert (temp_dir / "conversations").exists()

    def test_load_uses_defaults(self, temp_dir, monkeypatch):
        """Test that load() uses default values when no config exists."""
        monkeypatch.setattr(cfg, "M2_DIR", temp_dir)
        monkeypatch.setattr(cfg, "CONFIG_FILE", temp_dir / "config.json")
        monkeypatch.setattr(cfg, "ENV_FILE", temp_dir / ".env")

        result = cfg.load()

        assert result["provider"] == "claude"
        assert result["ollama_model"] == "mistral"
        assert result["max_messages_in_memory"] == 50

    def test_load_merges_existing_config(self, temp_dir, monkeypatch):
        """Test that load() merges with existing config file."""
        monkeypatch.setattr(cfg, "M2_DIR", temp_dir)
        monkeypatch.setattr(cfg, "CONFIG_FILE", temp_dir / "config.json")
        monkeypatch.setattr(cfg, "ENV_FILE", temp_dir / ".env")

        # Create existing config
        custom_config = {"provider": "nvidia", "custom_key": "custom_value"}
        (temp_dir / "config.json").write_text(json.dumps(custom_config))

        result = cfg.load()

        assert result["provider"] == "nvidia"
        assert result["custom_key"] == "custom_value"
        assert result["ollama_model"] == "mistral"  # Default preserved

    def test_save_splits_secrets(self, temp_dir, monkeypatch):
        """Test that save() splits secrets to .env and settings to .json."""
        monkeypatch.setattr(cfg, "M2_DIR", temp_dir)
        monkeypatch.setattr(cfg, "CONFIG_FILE", temp_dir / "config.json")
        monkeypatch.setattr(cfg, "ENV_FILE", temp_dir / ".env")

        test_config = {
            "provider": "claude",
            "telegram_bot_token": "secret_token_123",
            "anthropic_api_key": "secret_key_456",
            "public_setting": "visible_value",
        }

        cfg.save(test_config)

        # Check JSON file (non-secrets)
        json_content = json.loads((temp_dir / "config.json").read_text())
        assert json_content["provider"] == "claude"
        assert json_content["public_setting"] == "visible_value"
        assert "telegram_bot_token" not in json_content
        assert "anthropic_api_key" not in json_content

        # Check .env file (secrets)
        env_content = (temp_dir / ".env").read_text()
        assert "TELEGRAM_BOT_TOKEN=secret_token_123" in env_content
        assert "ANTHROPIC_API_KEY=secret_key_456" in env_content

    def test_update_modifies_config(self, temp_dir, monkeypatch):
        """Test that update() modifies and saves config."""
        monkeypatch.setattr(cfg, "M2_DIR", temp_dir)
        monkeypatch.setattr(cfg, "CONFIG_FILE", temp_dir / "config.json")
        monkeypatch.setattr(cfg, "ENV_FILE", temp_dir / ".env")

        # Initial save
        cfg.save({"provider": "claude"})

        # Update
        cfg.update(provider="nvidia", new_setting="value")

        # Verify
        result = cfg.load()
        assert result["provider"] == "nvidia"
        assert result["new_setting"] == "value"

    def test_env_file_permissions(self, temp_dir, monkeypatch):
        """Test that .env file is created with restricted permissions."""
        monkeypatch.setattr(cfg, "M2_DIR", temp_dir)
        monkeypatch.setattr(cfg, "CONFIG_FILE", temp_dir / "config.json")
        monkeypatch.setattr(cfg, "ENV_FILE", temp_dir / ".env")

        cfg.save({"telegram_bot_token": "secret"})

        env_path = temp_dir / ".env"
        if os.name != "nt":  # Skip on Windows
            mode = env_path.stat().st_mode
            assert mode & 0o777 == 0o600
