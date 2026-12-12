#!/usr/bin/env python3
"""Locate the workspace root and read repository-relative link targets."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Final

_LOGGER = logging.getLogger(__name__)
_ROOT_MARKERS: Final = ("MODULE.bazel", "WORKSPACE", "WORKSPACE.bazel")
_YAML_SUFFIX: Final = ".yaml"


def find_workspace_root(start: Path) -> Path | None:
    """Return the nearest ancestor of *start* that holds a Bazel root marker."""
    for directory in (start, *start.parents):
        if any((directory / marker).is_file() for marker in _ROOT_MARKERS):
            return directory
    return None


class Workspace:
    """Reads link targets of the form ``/path/from/root``.

    *overlay* maps absolute paths to unsaved editor content, which wins over
    what is on disk.
    """

    def __init__(
        self,
        root: Path,
        overlay: Mapping[Path, str] | None = None,
        disk_cache: dict[Path, tuple[tuple[int, int], str]] | None = None,
    ) -> None:
        self.display_root = root.absolute()
        self.root = root.resolve()
        self._overlay = {p.resolve(): text for p, text in (overlay or {}).items()}
        self._display_paths = {p.resolve(): p.absolute() for p in (overlay or {})}
        self._disk_cache = disk_cache if disk_cache is not None else {}

    def display_path(self, path: Path) -> Path:
        """Return a path using the workspace's and open files' URI spellings."""
        resolved = path.resolve()
        if not resolved.is_relative_to(self.root):
            raise ValueError(f"Path is outside workspace: {path}")
        return self._display_paths.get(
            resolved, self.display_root / resolved.relative_to(self.root)
        )

    def read(self, link_path: str) -> str | None:
        """Return the target's text, or ``None`` if it is missing or outside the root."""
        located = self.locate(link_path)
        return located[1] if located else None

    def locate(self, link_path: str) -> tuple[Path, str] | None:
        """Return the file actually read for *link_path* together with its text."""
        path = self._resolve(link_path)
        if path is None:
            return None
        for candidate in self._candidates(path):
            text = self._read_file(candidate)
            if text is not None:
                return candidate, text
        return None

    def _resolve(self, link_path: str) -> Path | None:
        if not link_path.startswith("/"):
            return None
        path = (self.root / link_path[1:]).resolve()
        return path if path.is_relative_to(self.root) else None

    @staticmethod
    def _candidates(path: Path) -> list[Path]:
        # parameter_library emits foo_validated.yaml for a generated foo.yaml
        if path.suffix == _YAML_SUFFIX:
            return [path, path.with_name(f"{path.stem}_validated{_YAML_SUFFIX}")]
        return [path]

    def _read_file(self, path: Path) -> str | None:
        if path in self._overlay:
            return self._overlay[path]
        try:
            stat = path.stat()
            stamp = (stat.st_mtime_ns, stat.st_size)
            cached = self._disk_cache.get(path)
            if cached and cached[0] == stamp:
                return cached[1]
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            self._disk_cache.pop(path, None)
            return None
        except (OSError, UnicodeDecodeError):
            _LOGGER.exception("Unable to read workspace target %s", path)
            self._disk_cache.pop(path, None)
            return None
        self._disk_cache[path] = (stamp, text)
        return text
