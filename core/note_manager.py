from __future__ import annotations

import asyncio
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import frontmatter

from config import AppConfig
from core.tag_parser import extract_tags, resolve_folder, make_slug, make_filename
from models.note import Note


def _make_id() -> str:
    now = datetime.now()
    return f"note_{now.strftime('%Y%m%d_%H%M%S')}_{secrets.token_hex(2)}"


def _now_date() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _now_time() -> str:
    return datetime.now().strftime("%H:%M")


def _parse_post(path: Path) -> Note:
    post = frontmatter.load(str(path))
    fm = post.metadata
    return Note(
        id=fm.get("id", path.stem),
        path=path,
        title=fm.get("title", ""),
        date=fm.get("date", ""),
        time=fm.get("time", ""),
        tags=fm.get("tags") or [],
        participants=fm.get("participants") or [],
        action_points=fm.get("action_points") or [],
        summary=fm.get("summary", ""),
        category=fm.get("category", "general"),
        folder=fm.get("folder", ""),
        enriched=bool(fm.get("enriched", False)),
        enriched_at=fm.get("enriched_at", ""),
        ai_provider=fm.get("ai_provider", ""),
        body=post.content,
        raw_frontmatter=dict(fm),
    )


class NoteManager:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.vault = config.vault_path.resolve()
        self.vault.mkdir(parents=True, exist_ok=True)
        self._update_lock = asyncio.Lock()

    # ------------------------------------------------------------------
    # Create
    # ------------------------------------------------------------------

    def create_note(self, raw_text: str) -> Note:
        """Save a stub note and return the Note object."""
        tags = extract_tags(raw_text)
        folder = resolve_folder(tags, self.config.tag_folder_rules)
        note_id = _make_id()
        date = _now_date()
        time = _now_time()

        folder_path = (self.vault / folder).resolve()
        if not str(folder_path).startswith(str(self.vault)):
            raise ValueError(f"Resolved folder escapes vault: {folder_path}")
        folder_path.mkdir(parents=True, exist_ok=True)

        filename = make_filename(date, note_id)
        path = folder_path / filename

        post = frontmatter.Post(
            content=raw_text,
            id=note_id,
            title="",
            date=date,
            time=time,
            tags=tags,
            participants=[],
            action_points=[],
            summary="",
            category=folder.split("/")[0],
            folder=folder + "/",
            enriched=False,
            enriched_at="",
            ai_provider="",
        )
        with open(path, "wb") as f:
            frontmatter.dump(post, f)

        return _parse_post(path)

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def get_note(self, note_id: str) -> Optional[Note]:
        for path in self.vault.rglob("*.md"):
            try:
                note = _parse_post(path)
                if note.id == note_id:
                    return note
            except Exception:
                continue
        return None

    def get_note_by_path(self, path: Path) -> Note:
        return _parse_post(path)

    def list_notes(self, folder: Optional[str] = None) -> list[Note]:
        """List notes sorted by modification time, newest first."""
        notes: list[Note] = []
        if folder:
            search_root = (self.vault / folder).resolve()
            if not str(search_root).startswith(str(self.vault)):
                return []
        else:
            search_root = self.vault
        for path in sorted(search_root.rglob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                notes.append(_parse_post(path))
            except Exception:
                continue
        return notes

    def search_notes(self, query: str) -> list[Note]:
        """Full-text + tag search across all notes."""
        query_lower = query.lower().strip()
        if not query_lower:
            return self.list_notes()

        # Tag-only search: "#tag"
        tag_only = query_lower.startswith("#")
        tag_query = query_lower.lstrip("#") if tag_only else None

        results: list[Note] = []
        for note in self.list_notes():
            if tag_query:
                if tag_query in [t.lower() for t in note.tags]:
                    results.append(note)
            else:
                searchable = " ".join([
                    note.title, note.summary, note.body,
                    " ".join(note.tags), " ".join(note.participants),
                ]).lower()
                if query_lower in searchable:
                    results.append(note)
        return results

    # ------------------------------------------------------------------
    # Update
    # ------------------------------------------------------------------

    async def update_frontmatter(self, note_id: str, data: dict, provider_name: str) -> Optional[Note]:
        """Merge enrichment data into a note's frontmatter and rename file if title changed.

        Serialised with an asyncio.Lock to prevent concurrent enrichment workers from
        racing on the same note file (TOCTOU: get_note → rename → write).
        """
        async with self._update_lock:
            note = self.get_note(note_id)
            if note is None:
                return None

            post = frontmatter.load(str(note.path))
            post.metadata.update(data)
            post.metadata["enriched"] = True
            post.metadata["enriched_at"] = datetime.now(timezone.utc).isoformat()
            post.metadata["ai_provider"] = provider_name

            # Rename to slug-based filename if title is available
            new_path = note.path
            new_title = data.get("title", "")
            if new_title:
                slug = make_slug(new_title)
                # Use only the stored date if it matches YYYY-MM-DD; otherwise use today
                raw_date = str(post.metadata.get("date", ""))
                import re as _re
                date = raw_date if _re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_date) else _now_date()
                new_filename = make_filename(date, slug)
                new_path = note.path.parent / new_filename
                # Confirm rename target stays within the vault
                if not str(new_path.resolve()).startswith(str(self.vault)):
                    new_path = note.path  # abort rename, write in place
                elif new_path != note.path and not new_path.exists():
                    note.path.rename(new_path)

            with open(new_path, "wb") as f:
                frontmatter.dump(post, f)

            return _parse_post(new_path)

    def delete_note(self, note_id: str) -> bool:
        """Delete a note file by ID. Returns True if deleted."""
        note = self.get_note(note_id)
        if note is None:
            return False
        note.path.unlink(missing_ok=True)
        return True

    # ------------------------------------------------------------------
    # Vault structure
    # ------------------------------------------------------------------

    def get_vault_tree(self) -> dict:
        """Return a nested dict representing the folder structure."""
        tree: dict = {}
        for path in sorted(self.vault.rglob("*.md")):
            rel = path.parent.relative_to(self.vault)
            parts = rel.parts if rel.parts else ("",)
            node = tree
            for part in parts:
                node = node.setdefault(part, {})
        return tree

    def get_all_tags(self) -> list[str]:
        """Return all unique tags across the vault, sorted."""
        tags: set[str] = set()
        for note in self.list_notes():
            tags.update(note.tags)
        return sorted(tags)
