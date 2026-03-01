"""
Manus AI integration - research and task delegation.

Manus is an autonomous AI agent that can perform research tasks,
navigate websites, and generate comprehensive reports.

API Docs: https://docs.manus.im/
"""

import os
import time
from typing import Optional


class ManusClient:
    """
    Client for the Manus AI API.
    
    Manus operates on a session + task model:
    1. Create a session (or reuse existing)
    2. Submit tasks to the session
    3. Poll for task completion
    4. Retrieve results
    
    Example:
        client = ManusClient()
        result = client.research("Solar incentives in Maryland 2024")
    """

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("MANUS_API_KEY")
        self.base_url = "https://api.manus.im/v1"
        self._session_id: Optional[str] = None
        self._last_task_id: Optional[str] = None

    @property
    def available(self) -> bool:
        """Check if Manus API key is configured."""
        return bool(self.api_key)

    def _headers(self) -> dict:
        """Get API headers with authentication."""
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def create_session(self, name: Optional[str] = None) -> str:
        """
        Create a new Manus session.
        
        Args:
            name: Optional session name
            
        Returns:
            Session ID
        """
        import requests
        
        payload = {"name": name or f"Mark2_Session_{int(time.time())}"}
        
        try:
            resp = requests.post(
                f"{self.base_url}/sessions",
                headers=self._headers(),
                json=payload,
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
            self._session_id = data["session_id"]
            return self._session_id
        except Exception as e:
            raise ManusError(f"Failed to create session: {e}")

    def submit_task(
        self,
        prompt: str,
        session_id: Optional[str] = None,
        max_steps: int = 30,
    ) -> str:
        """
        Submit a task to Manus.
        
        Args:
            prompt: The task description/prompt
            session_id: Optional session ID (creates new if not provided)
            max_steps: Maximum agent steps (1-50)
            
        Returns:
            Task ID
        """
        import requests
        
        if not session_id and not self._session_id:
            self.create_session()
        
        payload = {
            "prompt": prompt,
            "session_id": session_id or self._session_id,
            "max_steps": max_steps,
        }
        
        try:
            resp = requests.post(
                f"{self.base_url}/tasks",
                headers=self._headers(),
                json=payload,
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
            self._last_task_id = data["task_id"]
            return self._last_task_id
        except Exception as e:
            raise ManusError(f"Failed to submit task: {e}")

    def get_task_status(self, task_id: Optional[str] = None) -> dict:
        """
        Get task status and results.
        
        Args:
            task_id: Task ID (uses last submitted if not provided)
            
        Returns:
            Task status dict with keys: status, result, steps_completed, etc.
        """
        import requests
        
        tid = task_id or self._last_task_id
        if not tid:
            raise ManusError("No task ID provided")
        
        try:
            resp = requests.get(
                f"{self.base_url}/tasks/{tid}",
                headers=self._headers(),
                timeout=30,
            )
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            raise ManusError(f"Failed to get task status: {e}")

    def wait_for_task(
        self,
        task_id: Optional[str] = None,
        timeout: int = 300,
        poll_interval: int = 5,
    ) -> dict:
        """
        Poll for task completion.
        
        Args:
            task_id: Task ID to wait for
            timeout: Maximum seconds to wait
            poll_interval: Seconds between polls
            
        Returns:
            Final task result
        """
        import requests
        
        tid = task_id or self._last_task_id
        start = time.time()
        
        while time.time() - start < timeout:
            status = self.get_task_status(tid)
            
            if status.get("status") == "completed":
                return status
            elif status.get("status") == "failed":
                raise ManusError(f"Task failed: {status.get('error', 'Unknown error')}")
            
            time.sleep(poll_interval)
        
        raise ManusError(f"Task timed out after {timeout}s")

    def research(
        self,
        query: str,
        depth: str = "standard",
        timeout: int = 300,
    ) -> str:
        """
        Perform a research task using Manus.
        
        This is a high-level convenience method that:
        1. Creates a session
        2. Submits a research task
        3. Waits for completion
        4. Returns formatted results
        
        Args:
            query: Research query/topic
            depth: "quick" (60s), "standard" (5min), or "deep" (10min+)
            timeout: Maximum seconds to wait
            
        Returns:
            Research report as formatted text
        """
        if not self.available:
            return "Error: Manus API key not configured."
        
        # Map depth to max_steps
        depth_steps = {"quick": 10, "standard": 30, "deep": 50}
        max_steps = depth_steps.get(depth, 30)
        
        # Create prompt
        prompt = f"""Research the following topic thoroughly and provide a comprehensive report:

Topic: {query}

Please:
1. Search for current and relevant information
2. Synthesize findings into key points
3. Provide sources where possible
4. Structure the response clearly
"""
        
        try:
            task_id = self.submit_task(prompt, max_steps=max_steps)
            result = self.wait_for_task(task_id, timeout=timeout)
            
            output = result.get("result", "")
            steps = result.get("steps_completed", 0)
            
            return f"""*Research Complete*

Query: {query}
Steps taken: {steps}

---

{output}

---

_Research performed by Manus AI_"""
            
        except ManusError as e:
            return f"Research failed: {e}"
        except Exception as e:
            return f"Unexpected error: {e}"


class ManusError(Exception):
    """Manus API error."""
    pass


# Singleton instance
_manus_client: Optional[ManusClient] = None


def get_manus_client() -> ManusClient:
    """Get or create the global Manus client."""
    global _manus_client
    if _manus_client is None:
        _manus_client = ManusClient()
    return _manus_client
