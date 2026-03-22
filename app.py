from __future__ import annotations

import asyncio

from textual.app import App, ComposeResult
from textual.binding import Binding

from config import AppConfig
from core.ai_provider import create_provider, ProviderError, AIProvider
from core.file_watcher import watch_vault
from core.note_manager import NoteManager
from messages.events import (
    NoteCreated,
    EnrichmentComplete,
    EnrichmentFailed,
    FileChanged,
)
from ui.screens.main_screen import MainScreen


class TagNoteApp(App):
    """TagNote — Tag + AI driven note-taking tool."""

    CSS_PATH = "ui/css/app.tcss"

    BINDINGS = [
        Binding("ctrl+q", "quit", "Quit", show=True),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.config = AppConfig()
        self.note_manager = NoteManager(self.config)
        self._provider: AIProvider | None = None
        self._watcher_stop = asyncio.Event()

    def on_mount(self) -> None:
        try:
            self._provider = create_provider(self.config)
        except ValueError as exc:
            self.notify(str(exc), severity="error", timeout=10)

        # Push the main screen (Screens must be pushed, not yielded from compose)
        self.push_screen(MainScreen(self.config, self.note_manager))

        # Start vault file watcher
        self.run_worker(
            self._file_watcher_worker(),
            name="vault-watcher",
            exclusive=False,
            thread=False,
        )

    async def _file_watcher_worker(self) -> None:
        def on_change(path: str) -> None:
            self.post_message(FileChanged(path))

        await watch_vault(self.config.vault_path, on_change, self._watcher_stop)

    async def on_unmount(self) -> None:
        self._watcher_stop.set()

    def compose(self) -> ComposeResult:
        return
        yield  # App compose is empty — MainScreen is pushed in on_mount

    # ------------------------------------------------------------------
    # Note creation flow
    # ------------------------------------------------------------------

    def on_note_created(self, event: NoteCreated) -> None:
        """Intercept NoteCreated to actually create the file and kick off enrichment."""
        raw_text = event.note_path  # note_path carries raw_text when note_id is empty
        if not event.note_id:
            note = self.note_manager.create_note(raw_text)
            # Re-post with real note ID so main screen can refresh
            self.post_message(NoteCreated(note_id=note.id, note_path=str(note.path)))
            # Start enrichment
            self._start_enrichment(note.id, raw_text)

    def _start_enrichment(self, note_id: str, raw_text: str) -> None:
        if self._provider is None:
            return
        from core.tag_parser import extract_tags
        tags = extract_tags(raw_text)
        provider = self._provider

        screen = self.screen
        status = screen.query_one("StatusBar")
        status.enriching_count += 1

        self.run_worker(
            self._enrich_worker(note_id, raw_text, tags, provider),
            name=f"enrich-{note_id}",
            exclusive=False,
            thread=False,
        )

    async def _enrich_worker(
        self,
        note_id: str,
        raw_text: str,
        tags: list[str],
        provider: AIProvider,
    ) -> None:
        try:
            metadata = await asyncio.wait_for(
                provider.enrich_note(raw_text, tags),
                timeout=self.config.ai_timeout_seconds,
            )
        except (ProviderError, asyncio.TimeoutError, Exception) as exc:
            # Optional fallback to Claude
            if (
                self.config.ai_fallback_to_claude
                and self.config.ai_provider == "ollama"
                and isinstance(exc, (ProviderError, asyncio.TimeoutError))
                and (not isinstance(exc, ProviderError) or exc.retryable)
            ):
                try:
                    from core.ai_provider import ClaudeProvider, _CLAUDE_DEFAULT_MODEL
                    fallback = ClaudeProvider(
                        api_key=self.config.anthropic_api_key,
                        model=self.config.ai_model or _CLAUDE_DEFAULT_MODEL,
                    )
                    metadata = await asyncio.wait_for(
                        fallback.enrich_note(raw_text, tags),
                        timeout=self.config.ai_timeout_seconds,
                    )
                except Exception as fb_exc:
                    self.post_message(EnrichmentFailed(note_id, str(fb_exc)))
                    return
            else:
                reason = str(exc) if str(exc) else type(exc).__name__
                self.post_message(EnrichmentFailed(note_id, reason))
                return

        # Update the note file (async + locked to prevent TOCTOU races)
        updated = await self.note_manager.update_frontmatter(
            note_id,
            dict(metadata),
            provider.provider_name,
        )
        if updated:
            self.post_message(EnrichmentComplete(note_id=updated.id, title=updated.title))
        else:
            self.post_message(EnrichmentFailed(note_id, "Note file not found after enrichment"))
