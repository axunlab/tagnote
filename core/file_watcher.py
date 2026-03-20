from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Callable

from watchfiles import awatch, Change


async def watch_vault(
    vault_path: Path,
    on_change: Callable[[str], None],
    stop_event: asyncio.Event,
) -> None:
    """Watch vault for file changes and invoke callback with changed path."""
    try:
        async for changes in awatch(str(vault_path), stop_event=stop_event):
            for change_type, path_str in changes:
                if path_str.endswith(".md"):
                    on_change(path_str)
    except Exception:
        pass  # Watcher stops cleanly on app exit
