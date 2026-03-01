"""
Pytest configuration and fixtures for Mark 2.0 tests.
"""

import json
import os
import tempfile
from pathlib import Path

import pytest


@pytest.fixture
def temp_dir():
    """Create a temporary directory for test data."""
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp)


@pytest.fixture
def mock_settings(temp_dir):
    """Create mock settings dict pointing to temp directories."""
    return {
        "db_path": str(temp_dir / "test.db"),
        "vectors_path": str(temp_dir / "vectors"),
        "max_messages_in_memory": 10,
        "max_messages_in_prompt": 5,
        "top_k_results": 3,
        "embedding_model": "all-MiniLM-L6-v2",
    }


@pytest.fixture
def sample_conversation():
    """Sample conversation data for testing."""
    return [
        {"role": "user", "content": "Hello", "timestamp": "2024-01-01T10:00:00"},
        {"role": "assistant", "content": "Hi there!", "timestamp": "2024-01-01T10:00:01"},
        {"role": "user", "content": "How are you?", "timestamp": "2024-01-01T10:00:02"},
        {"role": "assistant", "content": "I'm doing well!", "timestamp": "2024-01-01T10:00:03"},
    ]


@pytest.fixture
def sample_export_json(sample_conversation):
    """Sample export JSON for testing import."""
    return json.dumps({
        "user_id": 12345,
        "exported_at": "2024-01-01T12:00:00",
        "message_count": len(sample_conversation),
        "messages": sample_conversation
    })


@pytest.fixture(autouse=True)
def clean_env():
    """Clean environment variables before each test."""
    # Store original values
    original = {}
    keys = ["TELEGRAM_BOT_TOKEN", "ANTHROPIC_API_KEY", "NVIDIA_API_KEY", "KIMI_API_KEY"]
    for key in keys:
        original[key] = os.environ.get(key)
        if key in os.environ:
            del os.environ[key]
    
    yield
    
    # Restore original values
    for key, value in original.items():
        if value is not None:
            os.environ[key] = value
        elif key in os.environ:
            del os.environ[key]
