"""
Tests for Manus AI integration.
"""

import os
from unittest.mock import Mock, patch, MagicMock

import pytest

from mark2.integrations.manus import ManusClient, ManusError, get_manus_client


class TestManusClient:
    """Test ManusClient functionality."""

    def test_init_with_api_key(self):
        """Test initialization with explicit API key."""
        client = ManusClient(api_key="test_key_123")
        assert client.api_key == "test_key_123"
        assert client.available is True

    def test_init_from_env(self, monkeypatch):
        """Test initialization from environment variable."""
        monkeypatch.setenv("MANUS_API_KEY", "env_key_456")
        client = ManusClient()
        assert client.api_key == "env_key_456"
        assert client.available is True

    def test_init_without_key(self, monkeypatch):
        """Test initialization without API key."""
        monkeypatch.delenv("MANUS_API_KEY", raising=False)
        client = ManusClient()
        assert client.api_key is None
        assert client.available is False

    def test_headers(self):
        """Test header generation."""
        client = ManusClient(api_key="my_key")
        headers = client._headers()
        assert headers["Authorization"] == "Bearer my_key"
        assert headers["Content-Type"] == "application/json"

    @patch("requests.post")
    def test_create_session_success(self, mock_post):
        """Test successful session creation."""
        mock_post.return_value = Mock(
            status_code=200,
            json=lambda: {"session_id": "sess_123"},
        )
        
        client = ManusClient(api_key="test_key")
        session_id = client.create_session(name="Test Session")
        
        assert session_id == "sess_123"
        assert client._session_id == "sess_123"
        mock_post.assert_called_once()

    @patch("requests.post")
    def test_create_session_failure(self, mock_post):
        """Test session creation failure."""
        mock_post.return_value = Mock(
            status_code=401,
            raise_for_status=lambda: (_ for _ in ()).throw(Exception("Unauthorized")),
        )
        
        client = ManusClient(api_key="bad_key")
        with pytest.raises(ManusError):
            client.create_session()

    @patch("requests.post")
    def test_submit_task(self, mock_post):
        """Test task submission."""
        mock_post.return_value = Mock(
            status_code=200,
            json=lambda: {"task_id": "task_789"},
        )
        
        client = ManusClient(api_key="test_key")
        client._session_id = "sess_123"
        
        task_id = client.submit_task("Research something")
        
        assert task_id == "task_789"
        assert client._last_task_id == "task_789"

    @patch("requests.get")
    def test_get_task_status(self, mock_get):
        """Test getting task status."""
        mock_get.return_value = Mock(
            status_code=200,
            json=lambda: {
                "status": "completed",
                "result": "Research complete",
                "steps_completed": 15,
            },
        )
        
        client = ManusClient(api_key="test_key")
        client._last_task_id = "task_123"
        
        status = client.get_task_status()
        
        assert status["status"] == "completed"
        assert status["result"] == "Research complete"

    @patch("requests.get")
    def test_get_task_status_no_task(self, mock_get):
        """Test getting status without task ID."""
        client = ManusClient(api_key="test_key")
        
        with pytest.raises(ManusError):
            client.get_task_status()


class TestManusResearch:
    """Test high-level research method."""

    @patch("mark2.integrations.manus.ManusClient.submit_task")
    @patch("mark2.integrations.manus.ManusClient.wait_for_task")
    def test_research_success(self, mock_wait, mock_submit):
        """Test successful research."""
        mock_submit.return_value = "task_123"
        mock_wait.return_value = {
            "status": "completed",
            "result": "Comprehensive research results here",
            "steps_completed": 25,
        }
        
        client = ManusClient(api_key="test_key")
        result = client.research("Test topic", depth="standard")
        
        assert "Research Complete" in result
        assert "Comprehensive research results" in result
        assert "Steps taken: 25" in result
        mock_submit.assert_called_once()

    def test_research_not_available(self):
        """Test research when not configured."""
        client = ManusClient(api_key=None)
        result = client.research("Test topic")
        
        assert "Error" in result
        assert "not configured" in result

    @patch("mark2.integrations.manus.ManusClient.submit_task")
    def test_research_task_failure(self, mock_submit):
        """Test research when task submission fails."""
        mock_submit.side_effect = ManusError("API Error")
        
        client = ManusClient(api_key="test_key")
        result = client.research("Test topic")
        
        assert "failed" in result or "error" in result.lower()


class TestGetManusClient:
    """Test singleton client getter."""

    def test_singleton(self, monkeypatch):
        """Test that get_manus_client returns singleton."""
        monkeypatch.setenv("MANUS_API_KEY", "test_key")
        
        # Clear any existing singleton
        import mark2.integrations.manus as manus_module
        manus_module._manus_client = None
        
        client1 = get_manus_client()
        client2 = get_manus_client()
        
        assert client1 is client2


class TestIntegrationTools:
    """Test tools registered for Manus."""

    def test_manus_research_tool_exists(self):
        """Test that manus_research tool is registered."""
        from mark2.tools.integrations import integration_tools
        
        tool = integration_tools.get("manus_research")
        assert tool is not None
        assert "research" in tool.description.lower()

    def test_manus_status_tool_exists(self):
        """Test that manus_status tool is registered."""
        from mark2.tools.integrations import integration_tools
        
        tool = integration_tools.get("manus_status")
        assert tool is not None

    def test_manus_research_params(self):
        """Test manus_research parameters."""
        from mark2.tools.integrations import integration_tools
        
        tool = integration_tools.get("manus_research")
        param_names = [p.name for p in tool.parameters]
        
        assert "query" in param_names
        assert "depth" in param_names
        
        # Check depth has enum
        depth_param = next(p for p in tool.parameters if p.name == "depth")
        assert depth_param.enum == ["quick", "standard", "deep"]
