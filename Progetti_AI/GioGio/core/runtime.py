"""Small, dependency-free runtime for routing prompts to AI providers."""

from __future__ import annotations

import json
import socket
import time
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class ProviderError(Exception):
    """Raised when a configured provider cannot return a usable response."""


class HTTPProvider:
    """HTTP adapter for Ollama's chat API and OpenAI-compatible chat APIs."""

    def __init__(
        self,
        base_url: str,
        api_style: str = "openai",
        api_key: str | None = None,
        timeout: float = 30.0,
    ) -> None:
        if api_style not in {"openai", "ollama"}:
            raise ValueError("api_style must be 'openai' or 'ollama'")
        if timeout <= 0:
            raise ValueError("timeout must be greater than zero")
        self.base_url = base_url.rstrip("/")
        self.api_style = api_style
        self.api_key = api_key
        self.timeout = timeout

    def generate(self, prompt: str, model: str, timeout: float | None = None) -> str:
        if self.api_style == "ollama":
            endpoint = f"{self.base_url}/api/chat"
            payload = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
            }
        else:
            endpoint = f"{self.base_url}/v1/chat/completions"
            payload = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
            }

        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request = Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )

        try:
            with urlopen(request, timeout=timeout or self.timeout) as response:
                body = response.read().decode("utf-8")
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise ProviderError(f"HTTP {exc.code} from provider: {detail or exc.reason}") from exc
        except (TimeoutError, socket.timeout) as exc:
            raise TimeoutError(f"Provider request timed out: {exc}") from exc
        except URLError as exc:
            reason = exc.reason
            if isinstance(reason, (TimeoutError, socket.timeout)):
                raise TimeoutError(f"Provider request timed out: {reason}") from exc
            raise ConnectionError(f"Could not connect to provider: {reason}") from exc
        except OSError as exc:
            raise ConnectionError(f"Could not connect to provider: {exc}") from exc

        try:
            data = json.loads(body)
        except json.JSONDecodeError as exc:
            raise ProviderError("Provider returned invalid JSON") from exc

        try:
            if self.api_style == "ollama":
                result = data["message"]["content"]
            else:
                choice = data["choices"][0]
                result = choice.get("message", {}).get("content")
                if result is None:
                    result = choice.get("text")
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("Provider response did not contain generated text") from exc

        if not isinstance(result, str):
            raise ProviderError("Provider response content was not a string")
        return result


ProviderHandler = Callable[[str, str, float | None], str]


class AIRuntime:
    """Register providers and models, then route prompts to the selected model."""

    def __init__(self, default_model: str | None = None) -> None:
        self.default_model = default_model
        self._providers: dict[str, Any] = {}
        self._models: dict[str, tuple[str, str]] = {}

    def register_provider(self, name: str, provider: Any) -> None:
        if not name.strip():
            raise ValueError("provider name cannot be empty")
        if not callable(provider) and not callable(getattr(provider, "generate", None)):
            raise TypeError("provider must be callable or expose a generate() method")
        self._providers[name] = provider

    def register_http_provider(
        self,
        name: str,
        base_url: str,
        *,
        api_style: str = "openai",
        api_key: str | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.register_provider(
            name,
            HTTPProvider(base_url, api_style=api_style, api_key=api_key, timeout=timeout),
        )

    def register_model(
        self,
        name: str,
        provider_name: str,
        provider_model: str | None = None,
    ) -> None:
        if not name.strip():
            raise ValueError("model name cannot be empty")
        if provider_name not in self._providers:
            raise ValueError(f"provider is not registered: {provider_name}")
        self._models[name] = (provider_name, provider_model or name)

    def run(
        self,
        prompt: str,
        model: str | None = None,
        *,
        timeout: float | None = None,
    ) -> dict[str, str | float]:
        started = time.perf_counter()
        selected_model = model or self.default_model or ""
        try:
            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError("prompt must be a non-empty string")
            if timeout is not None and timeout <= 0:
                raise ValueError("timeout must be greater than zero")
            if not selected_model:
                raise ValueError("no model selected and no default model configured")
            if selected_model not in self._models:
                raise ValueError(f"model is not registered: {selected_model}")

            provider_name, provider_model = self._models[selected_model]
            provider = self._providers[provider_name]
            if callable(getattr(provider, "generate", None)):
                result = provider.generate(prompt, provider_model, timeout)
            else:
                result = provider(prompt, provider_model, timeout)
            if not isinstance(result, str):
                raise ProviderError("provider result must be a string")
            return {
                "status": "success",
                "model_used": selected_model,
                "result": result,
                "execution_time": time.perf_counter() - started,
            }
        except (TimeoutError, socket.timeout) as exc:
            status_message = f"TimeoutError: {exc}"
        except (ConnectionError, URLError) as exc:
            status_message = f"ConnectionError: {exc}"
        except Exception as exc:
            status_message = f"{type(exc).__name__}: {exc}"

        return {
            "status": "error",
            "model_used": selected_model,
            "result": status_message,
            "execution_time": time.perf_counter() - started,
        }
