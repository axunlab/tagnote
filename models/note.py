from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Note:
    id: str
    path: Path
    title: str
    date: str
    time: str
    tags: list[str]
    participants: list[str]
    action_points: list[str]
    summary: str
    category: str
    folder: str
    enriched: bool
    enriched_at: str
    ai_provider: str
    body: str
    raw_frontmatter: dict = field(default_factory=dict)

    @property
    def display_title(self) -> str:
        return self.title or self.path.stem

    @property
    def enrichment_status(self) -> str:
        if self.enriched:
            return "done"
        return "pending"
