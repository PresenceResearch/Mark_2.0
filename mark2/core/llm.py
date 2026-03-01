"""
LLM abstraction — Claude, NVIDIA, Kimi, or Ollama, switchable at runtime.
With tool calling support for Claude.
"""

import os
from typing import Optional, Any


class LLMInterface:
    def __init__(self, settings: dict):
        self.provider = settings.get("provider", "claude").lower()
        self.claude_model = "claude-sonnet-4-6"
        self.nvidia_model = settings.get("nvidia_model", "meta/llama-3.1-70b-instruct")
        self.kimi_model = settings.get("kimi_model", "moonshot-v1-32k")
        self.ollama_model = settings.get("ollama_model", "mistral")
        self.temperature = float(settings.get("temperature", 0.85))
        self.top_p = float(settings.get("top_p", 0.9))
        self.max_tokens = int(settings.get("max_tokens", 2000))

        self._claude = None
        self._nvidia = None
        self._kimi = None
        self._ollama = None

        # Always init Claude and NVIDIA if keys are present — needed for mode switching
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if api_key:
            from anthropic import Anthropic
            self._claude = Anthropic(api_key=api_key)

        api_key = os.getenv("NVIDIA_API_KEY")
        if api_key:
            from openai import OpenAI
            self._nvidia = OpenAI(
                api_key=api_key,
                base_url="https://integrate.api.nvidia.com/v1",
            )

        if self.provider == "kimi":
            api_key = os.getenv("KIMI_API_KEY")
            if api_key:
                from openai import OpenAI
                self._kimi = OpenAI(
                    api_key=api_key,
                    base_url="https://api.moonshot.cn/v1",
                )

        if self.provider in ("ollama", "both"):
            try:
                import ollama
                self._ollama = ollama
            except ImportError:
                pass

    def generate(self, system: str, messages: list[dict]) -> str:
        if self.provider == "claude":
            return self._gen_claude(system, messages) or "Error: Claude unavailable."
        elif self.provider == "nvidia":
            return self._gen_nvidia(system, messages) or "Error: NVIDIA unavailable."
        elif self.provider == "kimi":
            return self._gen_kimi(system, messages) or "Error: Kimi unavailable."
        elif self.provider == "ollama":
            return self._gen_ollama(system, messages) or "Error: Ollama unavailable. Is it running?"
        elif self.provider == "both":
            response = self._gen_ollama(system, messages)
            if response:
                return response
            return self._gen_claude(system, messages) or "Error: Both Ollama and Claude failed."
        return "Error: Invalid provider."

    def generate_with_tools(
        self,
        system: str,
        messages: list[dict],
        tools: list[dict],
        tool_executor: callable,
        max_iterations: int = 5,
    ) -> str:
        """
        Generate with tool calling support.
        
        Args:
            system: System prompt
            messages: Conversation history
            tools: List of tool schemas for Claude
            tool_executor: Function that takes (tool_name, arguments) and returns result
            max_iterations: Maximum tool call rounds
            
        Returns:
            Final response text
        """
        if self.provider != "claude" or not self._claude:
            # Fall back to regular generation for non-Claude providers
            return self.generate(system, messages)
        
        return self._generate_with_tools_claude(
            system, messages, tools, tool_executor, max_iterations
        )

    def _generate_with_tools_claude(
        self,
        system: str,
        messages: list[dict],
        tools: list[dict],
        tool_executor: callable,
        max_iterations: int,
    ) -> str:
        """Claude-specific tool calling implementation."""
        from anthropic.types import TextBlock, ToolUseBlock
        
        # Convert messages to Claude format
        claude_messages = []
        for m in messages:
            if m["role"] == "system":
                continue  # System is passed separately
            claude_messages.append({
                "role": m["role"],
                "content": m["content"],
            })
        
        for _ in range(max_iterations):
            try:
                resp = self._claude.messages.create(
                    model=self.claude_model,
                    max_tokens=self.max_tokens,
                    system=system,
                    messages=claude_messages,
                    tools=tools if tools else None,
                )
            except Exception as e:
                return f"Error: Claude API error: {e}"
            
            # Check if response has tool calls
            has_tool_use = any(
                isinstance(block, ToolUseBlock) for block in resp.content
            )
            
            if not has_tool_use:
                # Return text response
                text_parts = [
                    block.text for block in resp.content
                    if isinstance(block, TextBlock)
                ]
                return "".join(text_parts)
            
            # Process tool calls
            tool_results = []
            for block in resp.content:
                if isinstance(block, ToolUseBlock):
                    # Execute tool
                    result = tool_executor(block.name, block.input)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": str(result),
                    })
            
            # Add assistant's tool use request to messages
            assistant_content = []
            for block in resp.content:
                if isinstance(block, ToolUseBlock):
                    assistant_content.append({
                        "type": "tool_use",
                        "id": block.id,
                        "name": block.name,
                        "input": block.input,
                    })
                elif isinstance(block, TextBlock):
                    assistant_content.append({
                        "type": "text",
                        "text": block.text,
                    })
            
            claude_messages.append({
                "role": "assistant",
                "content": assistant_content,
            })
            
            # Add tool results
            claude_messages.append({
                "role": "user",
                "content": tool_results,
            })
        
        return "Error: Maximum tool iterations reached."

    def _gen_claude(self, system: str, messages: list[dict]) -> Optional[str]:
        if not self._claude:
            return None
        try:
            resp = self._claude.messages.create(
                model=self.claude_model,
                max_tokens=self.max_tokens,
                system=system,
                messages=messages,
            )
            return resp.content[0].text
        except Exception as e:
            print(f"Claude error: {e}")
            return None

    def _gen_nvidia(self, system: str, messages: list[dict]) -> Optional[str]:
        if not self._nvidia:
            return None
        try:
            resp = self._nvidia.chat.completions.create(
                model=self.nvidia_model,
                messages=[{"role": "system", "content": system}] + messages,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )
            return resp.choices[0].message.content
        except Exception as e:
            print(f"NVIDIA error: {e}")
            return None

    def _gen_kimi(self, system: str, messages: list[dict]) -> Optional[str]:
        if not self._kimi:
            return None
        try:
            resp = self._kimi.chat.completions.create(
                model=self.kimi_model,
                messages=[{"role": "system", "content": system}] + messages,
                temperature=self.temperature,
            )
            return resp.choices[0].message.content
        except Exception as e:
            print(f"Kimi error: {e}")
            return None

    def _gen_ollama(self, system: str, messages: list[dict]) -> Optional[str]:
        if not self._ollama:
            return None
        history = ""
        for msg in messages[:-1]:
            role = "Mark" if msg["role"] == "user" else "Open Claw"
            history += f"{role}: {msg['content']}\n"
        last = messages[-1]["content"] if messages else ""
        prompt = f"{system}\n\n{history}Mark: {last}\n\nOpen Claw:"
        try:
            resp = self._ollama.generate(
                model=self.ollama_model,
                prompt=prompt,
                options={"temperature": self.temperature, "top_p": self.top_p},
            )
            return resp["response"]
        except Exception as e:
            print(f"Ollama error: {e}")
            return None

    def generate_with(self, provider: str, system: str, messages: list[dict]) -> str:
        """Generate using a specific provider, regardless of default config."""
        if provider == "claude":
            return self._gen_claude(system, messages) or "Error: Claude unavailable."
        elif provider == "nvidia":
            return self._gen_nvidia(system, messages) or "Error: NVIDIA unavailable."
        return self.generate(system, messages)

    def switch_provider(self, provider: str):
        self.provider = provider.lower()
