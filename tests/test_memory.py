"""
Tests for the conversation memory module.
"""

import json

import pytest

from mark2.core.memory import ConversationMemory


class TestConversationMemory:
    """Test suite for ConversationMemory class."""

    def test_init_creates_database(self, mock_settings):
        """Test that initialization creates the SQLite database."""
        memory = ConversationMemory(mock_settings)
        from pathlib import Path
        db_path = Path(mock_settings["db_path"])
        assert db_path.exists()

    def test_add_and_load(self, mock_settings):
        """Test adding and loading messages."""
        memory = ConversationMemory(mock_settings)
        user_id = 12345

        memory.add(user_id, "user", "Hello")
        memory.add(user_id, "assistant", "Hi there!")

        messages = memory.load(user_id)
        assert len(messages) == 2
        assert messages[0]["role"] == "user"
        assert messages[0]["content"] == "Hello"
        assert messages[1]["role"] == "assistant"

    def test_for_prompt_format(self, mock_settings):
        """Test that for_prompt returns correct format."""
        memory = ConversationMemory(mock_settings)
        user_id = 12345

        memory.add(user_id, "user", "Hello")
        memory.add(user_id, "assistant", "Hi!")

        prompt_msgs = memory.for_prompt(user_id)
        assert len(prompt_msgs) == 2
        assert "role" in prompt_msgs[0]
        assert "content" in prompt_msgs[0]
        assert "timestamp" not in prompt_msgs[0]

    def test_clear(self, mock_settings):
        """Test clearing conversation history."""
        memory = ConversationMemory(mock_settings)
        user_id = 12345

        memory.add(user_id, "user", "Hello")
        memory.add(user_id, "assistant", "Hi!")

        count = memory.clear(user_id)
        assert count == 2

        messages = memory.load(user_id)
        assert len(messages) == 0

    def test_summary(self, mock_settings):
        """Test conversation summary statistics."""
        memory = ConversationMemory(mock_settings)
        user_id = 12345

        memory.add(user_id, "user", "Hello")
        memory.add(user_id, "assistant", "Hi!")
        memory.add(user_id, "user", "How are you?")

        summary = memory.summary(user_id)
        assert summary["total"] == 3
        assert summary["user"] == 2
        assert summary["assistant"] == 1
        assert summary["first"] is not None
        assert summary["last"] is not None

    def test_search(self, mock_settings):
        """Test searching conversation history."""
        memory = ConversationMemory(mock_settings)
        user_id = 12345

        memory.add(user_id, "user", "Hello world")
        memory.add(user_id, "assistant", "Goodbye world")
        memory.add(user_id, "user", "Testing 123")

        results = memory.search(user_id, "world")
        assert len(results) == 2

    def test_export_json(self, mock_settings, sample_conversation):
        """Test JSON export functionality."""
        memory = ConversationMemory(mock_settings)
        user_id = 12345

        for msg in sample_conversation:
            memory.add(user_id, msg["role"], msg["content"])

        result = memory.export(user_id, format="json")
        assert result["count"] == 4
        assert result["filename"].endswith(".json")
        
        data = json.loads(result["content"])
        assert data["user_id"] == user_id
        assert data["message_count"] == 4
        assert len(data["messages"]) == 4

    def test_export_markdown(self, mock_settings, sample_conversation):
        """Test Markdown export functionality."""
        memory = ConversationMemory(mock_settings)
        user_id = 12345

        for msg in sample_conversation:
            memory.add(user_id, msg["role"], msg["content"])

        result = memory.export(user_id, format="md")
        assert result["count"] == 4
        assert result["filename"].endswith(".md")
        assert "# Open Claw Conversation Export" in result["content"]

    def test_import_json(self, mock_settings, sample_export_json):
        """Test JSON import functionality."""
        memory = ConversationMemory(mock_settings)
        user_id = 12345

        result = memory.import_json(user_id, sample_export_json)
        assert result["success"] is True
        assert result["imported"] == 4

        messages = memory.load(user_id)
        assert len(messages) == 4

    def test_import_json_invalid(self, mock_settings):
        """Test import with invalid JSON."""
        memory = ConversationMemory(mock_settings)
        user_id = 12345

        result = memory.import_json(user_id, "not valid json")
        assert result["success"] is False
        assert "error" in result

    def test_import_with_merge(self, mock_settings, sample_export_json):
        """Test import with merge option."""
        memory = ConversationMemory(mock_settings)
        user_id = 12345

        # Add existing message
        memory.add(user_id, "user", "Existing message")

        # Import with merge
        result = memory.import_json(user_id, sample_export_json, merge=True)
        assert result["imported"] == 4

        messages = memory.load(user_id)
        assert len(messages) == 5

    def test_max_in_memory_limit(self, mock_settings):
        """Test that max_messages_in_memory is respected."""
        mock_settings["max_messages_in_memory"] = 3
        memory = ConversationMemory(mock_settings)
        user_id = 12345

        for i in range(5):
            memory.add(user_id, "user", f"Message {i}")

        # Cache should be limited
        assert len(memory._cache[user_id]) == 3

    def test_multiple_users_isolation(self, mock_settings):
        """Test that different users have isolated conversations."""
        memory = ConversationMemory(mock_settings)

        memory.add(1, "user", "User 1 message")
        memory.add(2, "user", "User 2 message")

        user1_msgs = memory.load(1)
        user2_msgs = memory.load(2)

        assert len(user1_msgs) == 1
        assert len(user2_msgs) == 1
        assert user1_msgs[0]["content"] == "User 1 message"
        assert user2_msgs[0]["content"] == "User 2 message"


class TestMemoryCache:
    """Test caching behavior."""

    def test_cache_invalidation_on_clear(self, mock_settings):
        """Test that cache is cleared when conversation is cleared."""
        memory = ConversationMemory(mock_settings)
        user_id = 12345

        memory.add(user_id, "user", "Hello")
        memory.load(user_id)  # Populate cache

        assert user_id in memory._cache

        memory.clear(user_id)
        assert memory._cache[user_id] == []
