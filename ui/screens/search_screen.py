from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, Label, ListView, ListItem

from core.note_manager import NoteManager
from models.note import Note


class SearchScreen(ModalScreen):
    """Modal search overlay. Returns the selected Note or None."""

    BINDINGS = [
        Binding("escape", "dismiss", "Close"),
        Binding("enter", "select_note", "Open"),
    ]

    def __init__(self, note_manager: NoteManager, **kwargs) -> None:
        super().__init__(**kwargs)
        self.note_manager = note_manager
        self._results: list[Note] = []

    def compose(self) -> ComposeResult:
        with Vertical(id="search-container"):
            yield Label("Search notes", id="search-title")
            yield Input(placeholder="> search or #tag…", id="search-input")
            yield ListView(id="search-results")
            yield Label("[Enter] open   [Esc] close", id="search-hint")

    def on_mount(self) -> None:
        self.query_one("#search-input", Input).focus()
        self._run_search("")

    def on_input_changed(self, event: Input.Changed) -> None:
        self._run_search(event.value)

    def _run_search(self, query: str) -> None:
        self._results = self.note_manager.search_notes(query)
        results_list = self.query_one("#search-results", ListView)
        results_list.clear()
        for note in self._results[:30]:
            tag_str = " ".join(f"#{t}" for t in note.tags[:3])
            item = ListItem(
                Label(f"{note.display_title}  {tag_str}"),
            )
            item.data = note  # type: ignore[attr-defined]
            results_list.append(item)

    def action_select_note(self) -> None:
        results_list = self.query_one("#search-results", ListView)
        highlighted = results_list.highlighted_child
        if highlighted and hasattr(highlighted, "data"):
            self.dismiss(highlighted.data)
        else:
            self.dismiss(None)

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if hasattr(event.item, "data"):
            self.dismiss(event.item.data)
