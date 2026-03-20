from __future__ import annotations

from textual.app import ComposeResult
from textual.widget import Widget
from textual.widgets import Label
from textual.reactive import reactive


class StatusBar(Widget):
    """Bottom status bar showing provider, note count, enrichment state."""

    enriching_count: reactive[int] = reactive(0)
    notes_count: reactive[int] = reactive(0)

    def __init__(self, provider_display: str, **kwargs) -> None:
        super().__init__(**kwargs)
        self.provider_display = provider_display

    def compose(self) -> ComposeResult:
        yield Label("tagnote", id="status-app")
        yield Label(f"AI: {self.provider_display}", id="status-provider")
        yield Label("0 notes", id="status-notes-count")
        yield Label("", id="status-enriching")

    def watch_notes_count(self, count: int) -> None:
        label = self.query_one("#status-notes-count", Label)
        label.update(f"{count} note{'s' if count != 1 else ''}")

    def watch_enriching_count(self, count: int) -> None:
        label = self.query_one("#status-enriching", Label)
        if count > 0:
            label.update(f"Enriching {count}…")
        else:
            label.update("")
