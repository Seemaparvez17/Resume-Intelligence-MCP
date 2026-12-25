"""One client for every supported language model provider.

OpenAI, Gemini, Groq, and Ollama all accept the same chat completion request, so a provider is
only a set of settings. Nothing is ever sent unless RESUME_LLM_PROVIDER names a provider.
"""

import asyncio
import json
import os
from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass, field
from typing import Any

import httpx

DEFAULT_TIMEOUT = 15.0
MAX_OUTPUT_TOKENS = 4000
RETRY_DELAY = 0.3
_BUSY = {502, 503}


class ProviderError(Exception):
    """A provider problem, worded for the person running the demo. Never quotes a response."""


@dataclass(frozen=True)
class Provider:
    """How to reach a provider and which of its options to use."""

    label: str
    base_url: str
    key_variable: str | None
    default_model: str | None
    local: bool = False
    # Options by model name prefix; the longest matching prefix wins.
    options: Mapping[str, dict[str, Any]] = field(default_factory=dict)
    token_limit_name: str = "max_tokens"
    streams_structured_output: bool = True


PROVIDERS: dict[str, Provider] = {
    "openai": Provider(
        label="OpenAI",
        base_url="https://api.openai.com/v1",
        key_variable="OPENAI_API_KEY",
        default_model="gpt-6-luna",
        options={"gpt-4.1": {"temperature": 0}, "gpt-6": {"reasoning_effort": "none"}},
        token_limit_name="max_completion_tokens",
    ),
    "gemini": Provider(
        label="Google Gemini",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        key_variable="GEMINI_API_KEY",
        default_model="gemini-3.5-flash-lite",
        # The Flash models refuse the lowest setting that the Flash-Lite models accept.
        options={
            "": {"reasoning_effort": "low"},
            "gemini-3.5-flash-lite": {"reasoning_effort": "minimal"},
            "gemini-3.1-flash-lite": {"reasoning_effort": "minimal"},
        },
    ),
    "groq": Provider(
        label="Groq",
        base_url="https://api.groq.com/openai/v1",
        key_variable="GROQ_API_KEY",
        default_model="openai/gpt-oss-20b",
        options={
            "": {"temperature": 0},
            "openai/gpt-oss": {
                "temperature": 0, "reasoning_effort": "low", "include_reasoning": False,
            },
        },
        token_limit_name="max_completion_tokens",
        # Groq refuses to stream when an answer must follow a schema.
        streams_structured_output=False,
    ),
    "ollama": Provider(
        label="Ollama",
        base_url="http://localhost:11434/v1",
        key_variable=None,
        default_model=None,
        local=True,
        options={"": {"temperature": 0}},
    ),
}


@dataclass(frozen=True)
class LLMConfig:
    """The provider and model chosen by whoever started the program."""

    provider: Provider
    model: str
    base_url: str
    api_key: str | None = field(default=None, repr=False)
    timeout: float = DEFAULT_TIMEOUT


@dataclass
class Usage:
    """Tokens a request used, as the provider reports them."""

    input_tokens: int = 0
    output_tokens: int = 0


def load_config(environment: Mapping[str, str] | None = None) -> LLMConfig | None:
    """Read the provider settings, or return None when no provider was chosen."""
    env = os.environ if environment is None else environment
    name = env.get("RESUME_LLM_PROVIDER", "").strip().lower()
    if not name:
        return None  # An API key on its own is not a decision to send resumes anywhere.
    provider = PROVIDERS.get(name)
    if provider is None:
        raise ProviderError(f"RESUME_LLM_PROVIDER must be one of: {', '.join(PROVIDERS)}.")
    model = env.get("RESUME_LLM_MODEL", "").strip() or provider.default_model
    if not model:
        raise ProviderError(f"Set RESUME_LLM_MODEL to the {provider.label} model to use.")
    api_key = env.get(provider.key_variable, "").strip() if provider.key_variable else None
    if provider.key_variable and not api_key:
        raise ProviderError(f"Set {provider.key_variable} to use {provider.label}.")
    base_url = provider.base_url
    if provider.local:
        base_url = env.get("OLLAMA_BASE_URL", "").strip() or base_url
    try:
        timeout = float(env.get("RESUME_LLM_TIMEOUT", "") or DEFAULT_TIMEOUT)
    except ValueError:
        timeout = 0
    if not 0 < timeout <= 300:
        raise ProviderError("RESUME_LLM_TIMEOUT must be a number of seconds from 1 to 300.")
    return LLMConfig(provider, model, base_url.rstrip("/"), api_key, timeout)


def _explain_status(status: int, label: str) -> str:
    if status in {401, 403}:
        return f"{label} refused the API key."
    if status == 404:
        return f"{label} does not offer this model. Check RESUME_LLM_MODEL."
    if status == 429:
        return f"{label} reports that its usage limit has been reached."
    return f"{label} could not answer (status {status})."


class LLMClient:
    """Request answers that follow a JSON schema."""

    def __init__(
        self, config: LLMConfig, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self.config = config
        headers = {"Authorization": f"Bearer {config.api_key}"} if config.api_key else {}
        self._http = httpx.AsyncClient(
            headers=headers, timeout=config.timeout, transport=transport
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    def _request(self, system: str, user: str, name: str, schema: dict[str, Any]) -> dict:
        provider = self.config.provider
        prefixes = [key for key in provider.options if self.config.model.startswith(key)]
        options = provider.options[max(prefixes, key=len)] if prefixes else {}
        stream = provider.streams_structured_output
        return {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": system}, {"role": "user", "content": user},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": name, "strict": True, "schema": schema},
            },
            provider.token_limit_name: MAX_OUTPUT_TOKENS,
            "stream": stream,
            **({"stream_options": {"include_usage": True}} if stream else {}),
            **options,
        }

    async def _send(self, body: dict[str, Any]) -> httpx.Response:
        """Send a request, once more if the provider is briefly overloaded."""
        url = f"{self.config.base_url}/chat/completions"
        response = await self._http.send(
            self._http.build_request("POST", url, json=body), stream=True
        )
        if response.status_code not in _BUSY:
            return response
        await response.aclose()
        await asyncio.sleep(RETRY_DELAY)
        return await self._http.send(
            self._http.build_request("POST", url, json=body), stream=True
        )

    async def stream_text(
        self, system: str, user: str, name: str, schema: dict[str, Any], usage: Usage
    ) -> AsyncIterator[str]:
        """Yield an answer in the pieces it arrives in, in one piece if it is not streamed."""
        label = self.config.provider.label
        body = self._request(system, user, name, schema)
        # One limit for the whole answer: a provider may keep a slow connection alive for minutes.
        deadline = asyncio.get_running_loop().time() + self.config.timeout
        response = None
        try:
            async with asyncio.timeout_at(deadline):
                response = await self._send(body)
            if response.status_code != 200:
                raise ProviderError(_explain_status(response.status_code, label))
            if not body["stream"]:
                async with asyncio.timeout_at(deadline):
                    data = json.loads(await response.aread())
                self._count(data, usage)
                yield data["choices"][0]["message"]["content"] or ""
                return
            lines = response.aiter_lines()
            while True:
                async with asyncio.timeout_at(deadline):
                    line = await anext(lines, None)
                if line is None:
                    return
                if not line.startswith("data:") or line[5:].strip() == "[DONE]":
                    continue
                data = json.loads(line[5:])
                self._count(data, usage)
                for choice in data.get("choices") or []:
                    if text := (choice.get("delta") or {}).get("content"):
                        yield text
        except (httpx.TimeoutException, TimeoutError):
            raise ProviderError(f"{label} did not answer in time.") from None
        except httpx.HTTPError:
            raise ProviderError(f"{label} could not be reached.") from None
        except (ValueError, LookupError, TypeError, AttributeError):
            raise ProviderError(f"{label} sent an answer that could not be read.") from None
        finally:
            if response is not None:
                await response.aclose()

    @staticmethod
    def _count(data: dict[str, Any], usage: Usage) -> None:
        if reported := data.get("usage"):
            usage.input_tokens = reported.get("prompt_tokens") or 0
            usage.output_tokens = reported.get("completion_tokens") or 0
