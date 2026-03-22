from __future__ import annotations

from textual.message import Message


class NoteCreated(Message):
    def __init__(self, note_id: str, note_path: str) -> None:
        super().__init__()
        self.note_id = note_id
        self.note_path = note_path


class NoteUpdated(Message):
    def __init__(self, note_id: str) -> None:
        super().__init__()
        self.note_id = note_id


class FileChanged(Message):
    def __init__(self, path: str) -> None:
        super().__init__()
        self.path = path


class EnrichmentStarted(Message):
    def __init__(self, note_id: str) -> None:
        super().__init__()
        self.note_id = note_id


class EnrichmentComplete(Message):
    def __init__(self, note_id: str, title: str) -> None:
        super().__init__()
        self.note_id = note_id
        self.title = title


class EnrichmentFailed(Message):
    def __init__(self, note_id: str, reason: str) -> None:
        super().__init__()
        self.note_id = note_id
        self.reason = reason


class NoteDeleted(Message):
    def __init__(self, note_id: str) -> None:
        super().__init__()
        self.note_id = note_id
