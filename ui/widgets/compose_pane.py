from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.events import Key
from textual.message import Message
from textual.widget import Widget
from textual.widgets import TextArea, Label
from textual.reactive import reactive

from core.tag_parser import extract_tags, resolve_folder
from config import AppConfig


class _NoteTextArea(TextArea):
    """TextArea that intercepts Ctrl+Enter before TextArea's own key handler."""

    async def _on_key(self, event: Key) -> None:
        if event.key == "ctrl+s":
            event.prevent_default()
            event.stop()
            self.post_message(ComposePane.SaveRequested(self.text))
            return
        await super()._on_key(event)


class ComposePane(Widget):
    """Note input area with live tag detection."""

    BINDINGS = [
        Binding("escape", "clear", "Clear", show=True),
    ]

    detected_tags: reactive[list[str]] = reactive(list, recompose=False)
    predicted_folder: reactive[str] = reactive("general", recompose=False)

    def __init__(self, config: AppConfig, **kwargs) -> None:
        super().__init__(**kwargs)
        self.config = config

    def compose(self) -> ComposeResult:
        yield _NoteTextArea(
            "",
            id="compose-textarea",
            language="markdown",
            show_line_numbers=False,
            tab_behavior="indent",
            soft_wrap=True,
        )
        yield Label(
            "Type your note. Use #tags to organise. Ctrl+S to save.",
            id="compose-hint",
        )
        yield Label("", id="compose-tag-bar")

    def on_text_area_changed(self, event: TextArea.Changed) -> None:
        text = event.text_area.text
        tags = extract_tags(text)
        folder = resolve_folder(tags, self.config.tag_folder_rules) if tags else "general"
        self.detected_tags = tags
        self.predicted_folder = folder
        self._update_tag_bar(tags, folder)

    def _update_tag_bar(self, tags: list[str], folder: str) -> None:
        bar = self.query_one("#compose-tag-bar", Label)
        if tags:
            tag_str = "  ".join(f"#{t}" for t in tags)
            bar.update(f"  {tag_str}   →   {folder}/")
        else:
            bar.update("  No tags detected")

    def get_text(self) -> str:
        return self.query_one("#compose-textarea", _NoteTextArea).text

    def clear_text(self) -> None:
        ta = self.query_one("#compose-textarea", _NoteTextArea)
        ta.clear()
        bar = self.query_one("#compose-tag-bar", Label)
        bar.update("")
        self.detected_tags = []
        self.predicted_folder = "general"

    def action_clear(self) -> None:
        self.clear_text()

    def focus_input(self) -> None:
        self.query_one("#compose-textarea", _NoteTextArea).focus()

    class SaveRequested(Message):
        def __init__(self, text: str) -> None:
            super().__init__()
            self.text = text
