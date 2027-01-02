"""LLM client for Ollama integration.

Provides a simple interface to Ollama's local model runtime with:
- Chat completion with message history
- Streaming support (SSE-like)
- Token budget management
- Timeout and error handling
"""

import json
from typing import Any, Dict, List, Optional, Iterator

import requests


class LLMClient:
    """Client for Ollama local model runtime."""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "llama3.2",
        timeout: float = 120.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self._session = requests.Session()

    def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        stream: bool = False,
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Send a chat completion request to Ollama.

        Args:
            messages: List of message dicts with 'role' and 'content'
            temperature: Sampling temperature (0.0 to 1.0)
            stream: Whether to stream responses
            options: Additional model-specific options

        Returns:
            Dict with 'message' (role/content) and optionally 'done'
        """
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "stream": stream,
        }

        if options:
            payload["options"] = options

        url = f"{self.base_url}/api/chat"

        try:
            response = self._session.post(url, json=payload, timeout=self.timeout)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.Timeout:
            raise Exception(f"Ollama request timed out after {self.timeout}s")
        except requests.exceptions.ConnectionError:
            raise Exception(
                f"Could not connect to Ollama at {self.base_url}. Is Ollama running?"
            )
        except requests.exceptions.HTTPError as e:
            # Try to parse error detail from response
            try:
                err_detail = response.json().get("error", str(e))
            except Exception:
                err_detail = str(e)
            raise Exception(f"Ollama HTTP error: {err_detail}")

    def chat_stream(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        options: Optional[Dict[str, Any]] = None,
    ) -> Iterator[Dict[str, Any]]:
        """Stream chat completion from Ollama.

        Yields dicts with 'message' and 'done' flags as they arrive.

        Args:
            messages: List of message dicts with 'role' and 'content'
            temperature: Sampling temperature
            options: Additional model-specific options

        Yields:
            Dicts with 'content' (text delta) and 'done' boolean
        """
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "stream": True,
        }

        if options:
            payload["options"] = options

        url = f"{self.base_url}/api/chat"

        try:
            response = self._session.post(url, json=payload, timeout=self.timeout, stream=True)
            response.raise_for_status()

            for line in response.iter_lines():
                if line:
                    try:
                        data = json.loads(line)
                        yield data
                    except json.JSONDecodeError:
                        # Skip lines that aren't valid JSON
                        continue
        except requests.exceptions.Timeout:
            raise Exception(f"Ollama streaming request timed out after {self.timeout}s")
        except requests.exceptions.ConnectionError:
            raise Exception(
                f"Could not connect to Ollama at {self.base_url}. Is Ollama running?"
            )