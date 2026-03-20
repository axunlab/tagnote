from __future__ import annotations

from textual.app import ComposeResult
from textual.widgets import ListView, ListItem, Label

from models.note import Note


def _status_label(note: Note) -> str:
    if note.enriched:
        return "[done]"
    return "[pending]"


def _status_class(note: Note) -> str:
    return "status-done" if note.enriched else "status-pending"


class NoteListItem(ListItem):
    """A single note entry in the list."""

    def __init__(self, note: Note) -> None:
        super().__init__(classes="note-item")
        self.note = note
        self._note_id = note.id

    def compose(self) -> ComposeResult:
        title = self.note.display_title or "(untitled)"
        status = _status_label(self.note)
        status_cls = _status_class(self.note)
        date = self.note.date or ""

        yield Label(title, classes="note-item-title")
        yield Label(
            f"{date}  {' '.join('#' + t for t in self.note.tags[:3])}  {status}",
            classes=f"note-item-meta {status_cls}",
        )


class NoteList(ListView):
    """ListView of NoteListItem widgets."""

    def load_notes(self, notes: list[Note]) -> None:
        self.clear()
        for note in notes:
            self.append(NoteListItem(note))

    def update_note_status(self, note_id: str, enriched: bool, title: str = "") -> None:
        """Update the status badge of a specific note item."""
        for item in self.query(NoteListItem):
            if item._note_id == note_id:
                if title:
                    item.note.title = title
                item.note.enriched = enriched
                # Re-render the item
                for label in item.query(Label):
                    label.remove()
                item.mount(Label(item.note.display_title, classes="note-item-title"))
                status = _status_label(item.note)
                status_cls = _status_class(item.note)
                date = item.note.date or ""
                item.mount(Label(
                    f"{date}  {' '.join('#' + t for t in item.note.tags[:3])}  {status}",
                    classes=f"note-item-meta {status_cls}",
                ))
                break
