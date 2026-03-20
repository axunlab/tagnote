from __future__ import annotations

import re
from pathlib import Path


_TAG_RE = re.compile(r"#([a-zA-Z][a-zA-Z0-9_-]*)")


def extract_tags(text: str) -> list[str]:
    """Return deduplicated, lowercased tag names (without '#') from text."""
    seen: set[str] = set()
    result: list[str] = []
    for match in _TAG_RE.finditer(text):
        tag = match.group(1).lower()
        if tag not in seen:
            seen.add(tag)
            result.append(tag)
    return result


def resolve_folder(tags: list[str], rules: list[tuple[str, str]]) -> str:
    """Map a list of tags to a vault sub-folder using the first matching rule."""
    for tag in tags:
        for pattern, template in rules:
            m = re.fullmatch(pattern, tag, re.IGNORECASE)
            if m:
                folder = template
                for i, group in enumerate(m.groups(), start=1):
                    folder = folder.replace(f"{{{i}}}", group)
                return folder
    return "general"


def make_slug(title: str, max_len: int = 40) -> str:
    """Convert a title into a URL-safe filename slug."""
    slug = title.lower()
    slug = re.sub(r"[^a-z0-9\s-]", "", slug)
    slug = re.sub(r"\s+", "-", slug.strip())
    return slug[:max_len].rstrip("-") or "note"


def make_filename(date: str, slug_or_id: str) -> str:
    """Return a Markdown filename: YYYY-MM-DD-{slug}.md"""
    return f"{date}-{slug_or_id}.md"
