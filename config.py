from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _validate_ollama_host(host: str) -> str:
    """Allow only http/https to localhost or 127.0.0.1 or explicitly allowlisted hosts."""
    allowed = re.compile(
        r"^https?://(localhost|127\.0\.0\.1)(:\d{1,5})?$", re.IGNORECASE
    )
    if not allowed.match(host.rstrip("/")):
        raise ValueError(
            f"OLLAMA_HOST {host!r} is not allowed. "
            "Only http(s)://localhost or http(s)://127.0.0.1 are permitted."
        )
    return host.rstrip("/")

_HERE = Path(__file__).parent

# Tag → folder mapping rules. First match wins.
# Tuple of (regex_pattern, folder_path_template).
# Capture groups in the pattern are interpolated into the template as {1}, {2}, etc.
TAG_FOLDER_RULES: list[tuple[str, str]] = [
    (r"^weeklymeeting$", "meetings/weekly"),
    (r"^meeting", "meetings"),
    (r"^standup$", "meetings/standup"),
    (r"^retro", "meetings/retro"),
    (r"^project-(.+)$", "projects/{1}"),
    (r"^idea", "ideas"),
    (r"^personal", "personal"),
    (r".*", "general"),
]

_CLAUDE_DEFAULT_MODEL = "claude-sonnet-4-6"
_OLLAMA_DEFAULT_MODEL = "mistral:7b"


@dataclass
class AppConfig:
    vault_path: Path = field(
        default_factory=lambda: Path(
            os.getenv("VAULT_PATH") or str(_HERE / "vault")
        )
    )
    ai_provider: str = field(
        default_factory=lambda: os.getenv("AI_PROVIDER", "claude").lower()
    )
    ai_model: str = field(
        default_factory=lambda: os.getenv("AI_MODEL", "")
    )
    anthropic_api_key: str = field(
        default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", "")
    )
    ollama_host: str = field(
        default_factory=lambda: _validate_ollama_host(
            os.getenv("OLLAMA_HOST", "http://localhost:11434")
        )
    )
    ai_fallback_to_claude: bool = field(
        default_factory=lambda: os.getenv("AI_FALLBACK_TO_CLAUDE", "false").lower() == "true"
    )
    ai_timeout_seconds: float = field(
        default_factory=lambda: float(os.getenv("AI_TIMEOUT_SECONDS", "30"))
    )
    tag_folder_rules: list[tuple[str, str]] = field(
        default_factory=lambda: TAG_FOLDER_RULES
    )

    def resolved_ai_model(self) -> str:
        if self.ai_model:
            return self.ai_model
        return _CLAUDE_DEFAULT_MODEL if self.ai_provider == "claude" else _OLLAMA_DEFAULT_MODEL
