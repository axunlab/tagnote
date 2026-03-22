from __future__ import annotations

from textual.app import ComposeResult
from textual.widget import Widget
from textual.widgets import Markdown, DataTable, Label, Static

from models.note import Note


class NoteViewer(Widget):
    """Shows the body of a note and its enriched metadata."""

    DEFAULT_CSS = ""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._current_note: Note | None = None

    def compose(self) -> ComposeResult:
        yield Static("Select a note to view.", id="viewer-empty")
        yield Markdown("", id="viewer-markdown")
        with Widget(id="viewer-metadata"):
            yield Label("— Metadata —", id="viewer-metadata-title")
            yield DataTable(id="viewer-metadata-table", show_cursor=False)

    def on_mount(self) -> None:
        self.query_one("#viewer-markdown").display = False
        self.query_one("#viewer-metadata").display = False

    def load_note(self, note: Note) -> None:
        self._current_note = note
        self._render_note(note)

    def _render_note(self, note: Note) -> None:
        self.query_one("#viewer-empty").display = False
        self.query_one("#viewer-markdown").display = True
        self.query_one("#viewer-metadata").display = True

        body = note.body.strip() or "_No content._"
        self.query_one("#viewer-markdown", Markdown).update(body)

        table = self.query_one("#viewer-metadata-table", DataTable)
        table.clear(columns=True)
        table.add_columns("Field", "Value")

        rows = [
            ("Tags", "  ".join(f"#{t}" for t in note.tags) or "—"),
            ("Date", f"{note.date} {note.time}".strip() or "—"),
            ("Participants", ", ".join(note.participants) or "—"),
            ("Summary", note.summary or "—"),
            ("Enriched", "yes" if note.enriched else "pending…"),
            ("AI provider", note.ai_provider or "—"),
        ]
        for field, value in rows:
            table.add_row(field, value)

        if note.action_points:
            for i, ap in enumerate(note.action_points):
                label = "Action" if i == 0 else ""
                table.add_row(label, f"• {ap}")

    def update_enrichment(self, note: Note) -> None:
        if self._current_note and self._current_note.id == note.id:
            self._current_note = note
            self._render_note(note)
