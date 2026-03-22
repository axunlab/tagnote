from __future__ import annotations

import abc
import json
import re
from typing import TYPE_CHECKING, TypedDict

if TYPE_CHECKING:
    from config import AppConfig


class NoteMetadata(TypedDict):
    title: str
    participants: list[str]
    action_points: list[str]
    summary: str
    category: str


class ProviderError(Exception):
    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


# ---------------------------------------------------------------------------
# Shared prompt helpers
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """\
You are a note-taking assistant. Extract structured metadata from the note below.

Return ONLY a valid JSON object — no markdown fences, no explanation, nothing else.
The JSON must contain exactly these keys:
  "title"         — concise descriptive title, max 60 characters
  "participants"  — array of strings, names of people mentioned (empty array if none)
  "action_points" — array of strings, tasks/commitments starting with a verb (empty array if none)
  "summary"       — 1-2 sentence summary of the note (empty string if trivial)
  "category"      — one of: meeting, project, idea, personal, general

Example output:
{"title": "Q1 Planning Sync", "participants": ["Alice", "Bob"], "action_points": ["Alice to send report by Friday"], "summary": "Discussed Q1 roadmap and assigned action items.", "category": "meeting"}
"""


_MAX_NOTE_CHARS = 8_000  # ~2k tokens; caps Denial-of-Wallet and limits injection surface


def _build_user_prompt(raw_text: str, detected_tags: list[str]) -> str:
    # Truncate oversized notes before they reach the API
    truncated = raw_text[:_MAX_NOTE_CHARS]
    tag_hint = f"Detected tags: {', '.join(detected_tags)}" if detected_tags else ""
    # Hard delimiters prevent the note body from being mistaken for instructions
    return (
        f"{tag_hint}\n\n"
        "<note>\n"
        f"{truncated}\n"
        "</note>"
    ).strip()


def _parse_json_response(text: str) -> NoteMetadata:
    """Strip accidental markdown fences then parse and validate the JSON."""
    cleaned = text.strip()
    # Strip ```json ... ``` or ``` ... ``` fences
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"\s*```$", "", cleaned.strip(), flags=re.MULTILINE)
    cleaned = cleaned.strip()

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ProviderError(f"Model returned invalid JSON: {exc}", retryable=False) from exc

    required = {"title", "participants", "action_points", "summary", "category"}
    missing = required - set(data.keys())
    if missing:
        raise ProviderError(f"JSON missing keys: {missing}", retryable=False)

    return NoteMetadata(
        title=str(data.get("title", "")),
        participants=[str(p) for p in (data.get("participants") or [])],
        action_points=[str(a) for a in (data.get("action_points") or [])],
        summary=str(data.get("summary", "")),
        category=str(data.get("category", "general")),
    )


# ---------------------------------------------------------------------------
# Abstract base
# ---------------------------------------------------------------------------

class AIProvider(abc.ABC):

    @abc.abstractmethod
    async def enrich_note(self, raw_text: str, detected_tags: list[str]) -> NoteMetadata:
        """Return structured metadata. Raises ProviderError on failure."""

    @abc.abstractmethod
    async def health_check(self) -> bool:
        """Return True if the provider is reachable. Never raises."""

    @property
    @abc.abstractmethod
    def provider_name(self) -> str:
        """Short display name, e.g. 'claude' or 'ollama'."""

    @property
    @abc.abstractmethod
    def model_name(self) -> str:
        """The model identifier being used."""


# ---------------------------------------------------------------------------
# Claude provider
# ---------------------------------------------------------------------------

class ClaudeProvider(AIProvider):

    def __init__(self, api_key: str, model: str) -> None:
        import anthropic
        self._client = anthropic.AsyncAnthropic(api_key=api_key)
        self._model = model

    @property
    def provider_name(self) -> str:
        return "claude"

    @property
    def model_name(self) -> str:
        return self._model

    async def enrich_note(self, raw_text: str, detected_tags: list[str]) -> NoteMetadata:
        import anthropic
        try:
            response = await self._client.messages.create(
                model=self._model,
                max_tokens=512,
                system=_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": _build_user_prompt(raw_text, detected_tags)}],
            )
        except anthropic.AuthenticationError as exc:
            raise ProviderError(f"Claude auth failed — check ANTHROPIC_API_KEY: {exc}", retryable=False) from exc
        except anthropic.RateLimitError as exc:
            raise ProviderError(f"Claude rate limit: {exc}", retryable=True) from exc
        except anthropic.BadRequestError as exc:
            raise ProviderError(f"Claude bad request: {exc}", retryable=False) from exc
        except anthropic.APIStatusError as exc:
            raise ProviderError(
                f"Claude API error {exc.status_code}: {exc}",
                retryable=exc.status_code >= 500,
            ) from exc
        except anthropic.APIConnectionError as exc:
            raise ProviderError(f"Claude connection error: {exc}", retryable=True) from exc

        return _parse_json_response(response.content[0].text)

    async def health_check(self) -> bool:
        import anthropic
        try:
            await self._client.messages.create(
                model=self._model,
                max_tokens=1,
                messages=[{"role": "user", "content": "ping"}],
            )
            return True
        except Exception:
            return False


# ---------------------------------------------------------------------------
# Ollama provider
# ---------------------------------------------------------------------------

class OllamaProvider(AIProvider):

    def __init__(self, model: str, host: str) -> None:
        import ollama
        self._client = ollama.AsyncClient(host=host)
        self._model = model
        self._host = host

    @property
    def provider_name(self) -> str:
        return "ollama"

    @property
    def model_name(self) -> str:
        return self._model

    async def enrich_note(self, raw_text: str, detected_tags: list[str]) -> NoteMetadata:
        import ollama
        try:
            response = await self._client.chat(
                model=self._model,
                messages=[
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user", "content": _build_user_prompt(raw_text, detected_tags)},
                ],
                format="json",
                options={"temperature": 0.1},
            )
        except ollama.ResponseError as exc:
            retryable = exc.status_code is not None and exc.status_code >= 500
            raise ProviderError(f"Ollama error: {exc}", retryable=retryable) from exc
        except Exception as exc:
            raise ProviderError(f"Ollama unreachable at {self._host}: {exc}", retryable=True) from exc

        return _parse_json_response(response.message.content)

    async def health_check(self) -> bool:
        try:
            await self._client.list()
            return True
        except Exception:
            return False


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

_CLAUDE_DEFAULT_MODEL = "claude-sonnet-4-6"
_OLLAMA_DEFAULT_MODEL = "mistral:7b"


def create_provider(config: AppConfig) -> AIProvider:
    provider = config.ai_provider.lower()
    model = config.ai_model or (
        _CLAUDE_DEFAULT_MODEL if provider == "claude" else _OLLAMA_DEFAULT_MODEL
    )

    if provider == "claude":
        if not config.anthropic_api_key:
            raise ValueError("ANTHROPIC_API_KEY is required when AI_PROVIDER=claude")
        return ClaudeProvider(api_key=config.anthropic_api_key, model=model)

    if provider == "ollama":
        return OllamaProvider(model=model, host=config.ollama_host)

    raise ValueError(f"Unknown AI_PROVIDER: {config.ai_provider!r}. Expected 'claude' or 'ollama'.")
