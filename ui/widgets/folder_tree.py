from __future__ import annotations

from pathlib import Path

from textual.widgets import Tree
from textual.widgets._tree import TreeNode


class FolderTree(Tree):
    """A tree widget showing the vault folder structure."""

    def __init__(self, vault_path: Path, **kwargs) -> None:
        super().__init__("VAULT", **kwargs)
        self.vault_path = vault_path
        self.show_root = False

    def on_mount(self) -> None:
        self.refresh_tree()

    def refresh_tree(self) -> None:
        self.clear()
        self._add_folder_nodes(self.root, self.vault_path)
        self.root.expand()

    def _add_folder_nodes(self, parent: TreeNode, folder: Path) -> None:
        try:
            subdirs = sorted(
                [d for d in folder.iterdir() if d.is_dir() and not d.name.startswith(".")],
                key=lambda d: d.name,
            )
        except PermissionError:
            return

        for subdir in subdirs:
            node = parent.add(subdir.name, data=subdir)
            self._add_folder_nodes(node, subdir)
