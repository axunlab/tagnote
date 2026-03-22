from __future__ import annotations

from pathlib import Path

from textual.app import ComposeResult
from textual.binding import Binding
from textual.screen import Screen, ModalScreen
from textual.widget import Widget
from textual.widgets import Label
from textual.containers import Vertical, Horizontal

from config import AppConfig
from core.note_manager import NoteManager
from models.note import Note
from messages.events import NoteCreated, NoteUpdated, EnrichmentComplete, EnrichmentFailed, FileChanged, NoteDeleted
from ui.widgets.folder_tree import FolderTree
from ui.widgets.note_list import NoteList, NoteListItem
from ui.widgets.compose_pane import ComposePane
from ui.widgets.note_viewer import NoteViewer
from ui.widgets.status_bar import StatusBar


class _ConfirmDelete(ModalScreen[bool]):
    """Simple yes/no confirmation before deleting a note."""

    BINDINGS = [
        Binding("y", "confirm", "Yes", show=True),
        Binding("n", "cancel", "No", show=True),
        Binding("escape", "cancel", "Cancel", show=False),
    ]

    def __init__(self, title: str) -> None:
        super().__init__()
        self._title = title

    def compose(self) -> ComposeResult:
        with Widget(id="confirm-box"):
            yield Label(f"Delete  \"{self._title}\"?", id="confirm-msg")
            yield Label("Press  Y  to confirm  or  N  to cancel.", id="confirm-hint")

    def action_confirm(self) -> None:
        self.dismiss(True)

    def action_cancel(self) -> None:
        self.dismiss(False)


class MainScreen(Screen):
    """Primary three-column layout with compose pane."""

    BINDINGS = [
        Binding("ctrl+p", "search", "Search", show=True),
        Binding("ctrl+n", "focus_compose", "New note", show=True),
        Binding("d", "delete_note", "Delete note", show=True),
        Binding("f1", "focus_tree", "Folders", show=False),
        Binding("tab", "cycle_focus", "Next panel", show=False),
        Binding("o", "open_in_editor", "Open in editor", show=False),
        Binding("e", "edit_note", "Edit note", show=False),
    ]

    def __init__(self, config: AppConfig, note_manager: NoteManager, **kwargs) -> None:
        super().__init__(**kwargs)
        self.config = config
        self.note_manager = note_manager
        self._current_folder: str | None = None
        self._selected_note: Note | None = None
        self._focus_order = ["folder-tree", "note-list", "viewer-section", "compose-pane"]
        self._focus_index = 3  # start at compose

    def compose(self) -> ComposeResult:
        provider = self.config.ai_provider
        model = self.config.resolved_ai_model()

        with Vertical(id="upper"):
            with Horizontal():
                # Sidebar
                with Vertical(id="sidebar"):
                    yield Label("VAULT", id="sidebar-title")
                    yield FolderTree(self.config.vault_path, id="folder-tree")
                # Note list
                with Vertical(id="note-list-section"):
                    yield Label("NOTES", id="note-list-title")
                    yield NoteList(id="note-list")
                # Viewer
                with Vertical(id="viewer-section"):
                    yield Label("NOTE", id="viewer-title")
                    yield NoteViewer(id="note-viewer")

        # Compose section
        with Vertical(id="compose-section"):
            yield Label("COMPOSE  ·  Ctrl+S to save  ·  Ctrl+P to search", id="compose-header")
            yield ComposePane(self.config, id="compose-pane")

        yield StatusBar(f"{provider}/{model}", id="status-bar")

    def on_mount(self) -> None:
        self._load_notes()
        self.query_one(ComposePane).focus_input()

    def _load_notes(self, folder: str | None = None) -> None:
        notes = self.note_manager.list_notes(folder)
        note_list = self.query_one(NoteList)
        note_list.load_notes(notes)
        status = self.query_one(StatusBar)
        status.notes_count = len(notes)
        title = self.query_one("#note-list-title", Label)
        if folder:
            title.update(f"NOTES  ({folder})")
        else:
            title.update("NOTES")

    # ------------------------------------------------------------------
    # Folder tree interaction
    # ------------------------------------------------------------------

    def on_tree_node_selected(self, event) -> None:
        node = event.node
        if node.data and isinstance(node.data, Path):
            folder_path = node.data
            try:
                rel = folder_path.relative_to(self.config.vault_path)
                self._current_folder = str(rel)
            except ValueError:
                self._current_folder = None
            self._load_notes(self._current_folder)

    # ------------------------------------------------------------------
    # Note list interaction
    # ------------------------------------------------------------------

    def on_list_view_selected(self, event) -> None:
        item = event.item
        if isinstance(item, NoteListItem):
            self._selected_note = item.note
            viewer = self.query_one(NoteViewer)
            viewer.load_note(item.note)
            self.query_one("#viewer-title", Label).update(f"NOTE  ·  {item.note.display_title}")

    # ------------------------------------------------------------------
    # Compose pane save request
    # ------------------------------------------------------------------

    def on_compose_pane_save_requested(self, event: ComposePane.SaveRequested) -> None:
        text = event.text.strip()
        if not text:
            self.notify("Cannot save an empty note.", severity="warning")
            return
        # Delegate to app for enrichment worker
        self.post_message(NoteCreated(note_id="", note_path=text))  # text is raw content here
        self.query_one(ComposePane).clear_text()

    # ------------------------------------------------------------------
    # Enrichment events
    # ------------------------------------------------------------------

    def on_enrichment_complete(self, event: EnrichmentComplete) -> None:
        note = self.note_manager.get_note(event.note_id)
        note_list = self.query_one(NoteList)
        note_list.update_note_status(event.note_id, enriched=True, title=event.title)
        if note and self._selected_note and self._selected_note.id == event.note_id:
            self.query_one(NoteViewer).update_enrichment(note)
        status = self.query_one(StatusBar)
        status.enriching_count = max(0, status.enriching_count - 1)
        self.notify(f"Enriched: {event.title}", severity="information", timeout=3)

    def on_enrichment_failed(self, event: EnrichmentFailed) -> None:
        status = self.query_one(StatusBar)
        status.enriching_count = max(0, status.enriching_count - 1)
        self.notify(f"Enrichment failed: {event.reason}", severity="warning", timeout=5)

    def on_note_created(self, _event: NoteCreated) -> None:
        self._load_notes(self._current_folder)

    def on_note_updated(self, _event: NoteUpdated) -> None:
        self._load_notes(self._current_folder)

    def on_file_changed(self, _event: FileChanged) -> None:
        self._load_notes(self._current_folder)
        self.query_one(FolderTree).refresh_tree()

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_search(self) -> None:
        from ui.screens.search_screen import SearchScreen

        def on_dismiss(note: Note | None) -> None:
            if note:
                self._selected_note = note
                self.query_one(NoteViewer).load_note(note)
                self.query_one("#viewer-title", Label).update(f"NOTE  ·  {note.display_title}")

        self.app.push_screen(SearchScreen(self.note_manager), on_dismiss)

    def action_focus_compose(self) -> None:
        self.query_one(ComposePane).focus_input()

    def action_focus_tree(self) -> None:
        self.query_one(FolderTree).focus()

    def action_cycle_focus(self) -> None:
        self._focus_index = (self._focus_index + 1) % len(self._focus_order)
        widget_id = self._focus_order[self._focus_index]
        try:
            self.query_one(f"#{widget_id}").focus()
        except Exception:
            pass

    def action_open_in_editor(self) -> None:
        if self._selected_note:
            import subprocess
            import sys
            path = str(self._selected_note.path)
            if sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
            self.notify(f"Opened in editor: {self._selected_note.path.name}")

    def action_edit_note(self) -> None:
        if self._selected_note:
            compose = self.query_one(ComposePane)
            ta = compose.query_one("#compose-textarea")
            ta.load_text(self._selected_note.body)
            compose.focus_input()

    def action_delete_note(self) -> None:
        if not self._selected_note:
            self.notify("No note selected.", severity="warning")
            return
        note = self._selected_note
        self.app.push_screen(
            _ConfirmDelete(note.display_title),
            callback=lambda confirmed: self._do_delete(note.id) if confirmed else None,
        )

    def _do_delete(self, note_id: str) -> None:
        deleted = self.note_manager.delete_note(note_id)
        if deleted:
            self._selected_note = None
            viewer = self.query_one(NoteViewer)
            viewer.query_one("#viewer-empty").display = True
            viewer.query_one("#viewer-markdown").display = False
            viewer.query_one("#viewer-metadata").display = False
            self._load_notes(self._current_folder)
            self.post_message(NoteDeleted(note_id))
            self.notify("Note deleted.", severity="information", timeout=2)
        else:
            self.notify("Could not delete note.", severity="error")

    def on_note_deleted(self, _event: NoteDeleted) -> None:
        self._load_notes(self._current_folder)
