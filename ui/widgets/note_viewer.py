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

    def load_note(self, note: Note) -> None:
        self._current_note = note
        self._render_note(note)

    def _render_note(self, note: Note) -> None:
        # Remove all existing children
        for child in list(self.children):
            child.remove()

        # Markdown body
        body = note.body.strip() or "_No content._"
        md = Markdown(body, id="viewer-markdown")
        self.mount(md)

        # Metadata section
        meta = Widget(id="viewer-metadata")
        self.mount(meta)

        title_label = Label("— Metadata —", id="viewer-metadata-title")
        meta.mount(title_label)

        table = DataTable(id="viewer-metadata-table", show_cursor=False)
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

        meta.mount(table)

    def update_enrichment(self, note: Note) -> None:
        if self._current_note and self._current_note.id == note.id:
            self._current_note = note
            self._render_note(note)
