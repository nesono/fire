#!/usr/bin/env python3
"""Prepare and apply workspace renames for FIRE identifiers."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from pathlib import Path
import re

from lsprotocol import types as lsp

from fire.lsp.conversion import from_lsp_position, to_lsp_range
from fire.lsp.document_parser import (
    Position,
    Range,
    parse_link_definitions,
    parse_links,
)
from fire.lsp.index import parameters_in, requirements_in
from fire.lsp.link_index import PARAMETER, REQUIREMENT, LinkIndex, identify
from fire.lsp.navigation import link_at
from fire.lsp.references import ReferenceTarget, target_at
from fire.lsp.uris import uri_to_path
from fire.lsp.workspace import Workspace
from fire.lsp.workspace_index import WorkspaceIndex
from fire.starlark import patterns

_PARAMETER_BASE_RE = re.compile(r"^[a-z][a-z0-9_]*$")


def _selection(
    text: str,
    position: Position,
    path: Path,
    workspace: Workspace,
    suffixes: tuple[str, ...],
) -> tuple[ReferenceTarget, Range, str] | None:
    target = target_at(text, position, path, workspace, suffixes)
    if target is None:
        return None
    link = link_at(text, position)
    if link is not None:
        range_ = link.text_range
        placeholder = link.text
        if target.kind == PARAMETER:
            range_ = Range(
                Position(range_.start.line, range_.start.character + 1), range_.end
            )
            placeholder = placeholder[1:]
        return target, range_, placeholder
    if target.kind == PARAMETER:
        info = parameters_in(text).get(target.name)
        if info is None or target.version not in info.versions:
            return None
        key_range = info.versions[target.version]
        range_ = Range(
            key_range.start,
            Position(key_range.end.line, key_range.start.character + len(target.name)),
        )
        return target, range_, target.name
    info = requirements_in(text).get(target.name)
    return (target, info.range, target.name) if info else None


def prepare_rename(
    text: str,
    position: lsp.Position,
    path: Path,
    workspace: Workspace,
    suffixes: tuple[str, ...],
) -> lsp.PrepareRenamePlaceholder | None:
    """Return the identifier range and placeholder at the cursor."""
    lines = text.split("\n")
    cursor = from_lsp_position(position, lines)
    selected = _selection(text, cursor, path, workspace, suffixes)
    if selected is None:
        return None
    _, range_, placeholder = selected
    return lsp.PrepareRenamePlaceholder(to_lsp_range(range_, lines), placeholder)


def _valid_name(kind: str, name: str) -> bool:
    if kind == REQUIREMENT:
        return patterns.REQ_ID_PATTERN.fullmatch(name) is not None
    return _PARAMETER_BASE_RE.fullmatch(name) is not None


def _base_parameter(name: str) -> str:
    return name.rsplit("_v", 1)[0]


def _collides(
    target: ReferenceTarget,
    new_name: str,
    index: WorkspaceIndex,
    overlay: Mapping[Path, str],
) -> bool:
    for symbol in index.symbols(overlay):
        if symbol.kind == lsp.SymbolKind.Key and target.kind == REQUIREMENT:
            if symbol.name == new_name:
                return True
        if symbol.kind == lsp.SymbolKind.Constant and target.kind == PARAMETER:
            if _base_parameter(symbol.name) == new_name:
                return True
    return False


def _target_path(workspace: Workspace, link_path: str) -> Path | None:
    located = workspace.locate(link_path)
    return located[0] if located else None


def _range_key(range_: lsp.Range) -> tuple[int, int, int, int]:
    return (
        range_.start.line,
        range_.start.character,
        range_.end.line,
        range_.end.character,
    )


def _add_edit(
    changes: dict[str, list[lsp.TextEdit]],
    path: Path,
    range_: Range,
    replacement: str,
    text: str,
) -> None:
    uri = path.as_uri()
    edit = lsp.TextEdit(to_lsp_range(range_, text.split("\n")), replacement)
    if edit not in changes[uri]:
        changes[uri].append(edit)


def _link_edits(
    target: ReferenceTarget,
    new_name: str,
    workspace: Workspace,
    overlay: Mapping[Path, str],
    link_index: LinkIndex,
    changes: dict[str, list[lsp.TextEdit]],
) -> None:
    selected = [
        item
        for item in link_index.links(overlay)
        if item.kind == target.kind
        and item.name == target.name
        and _target_path(workspace, item.path) == target.path
    ]
    texts: dict[Path, str] = {}
    ranges: dict[str, set[tuple[int, int, int, int]]] = defaultdict(set)
    for item in selected:
        ranges[item.location.uri].add(_range_key(item.location.range))
    for uri, wanted in ranges.items():
        path = uri_to_path(uri)
        if path is None:
            continue
        content = texts.get(path)
        if content is None:
            relative = "/" + path.resolve().relative_to(workspace.root).as_posix()
            content = workspace.read(relative)
            if content is None:
                continue
            texts[path] = content
        for link in parse_links(content):
            if identify(link) != (target.kind, target.name):
                continue
            if _target_path(workspace, link.path) != target.path:
                continue
            link_range = to_lsp_range(link.span, content.split("\n"))
            if _range_key(link_range) not in wanted:
                continue
            if target.kind == PARAMETER:
                start = Position(
                    link.text_range.start.line, link.text_range.start.character + 1
                )
                _add_edit(
                    changes,
                    path,
                    Range(start, link.text_range.end),
                    new_name,
                    content,
                )
            else:
                _add_edit(changes, path, link.text_range, new_name, content)
            if link.usage is not None:
                replacement = f"@{new_name}" if target.kind == PARAMETER else new_name
                for definition in parse_link_definitions(content).values():
                    label = " ".join(definition.label.split()).casefold()
                    if definition.url == link.url and label == link.text.casefold():
                        _add_edit(
                            changes, path, definition.label_range, replacement, content
                        )
            if link.anchor == target.name and link.anchor is not None:
                offset = link.url.rfind("#") + 1
                anchor_range = Range(
                    Position(
                        link.url_range.start.line,
                        link.url_range.start.character + offset,
                    ),
                    Position(
                        link.url_range.start.line,
                        link.url_range.start.character + offset + len(target.name),
                    ),
                )
                _add_edit(changes, path, anchor_range, new_name, content)


def rename_workspace(
    text: str,
    position: lsp.Position,
    path: Path,
    new_name: str,
    workspace: Workspace,
    suffixes: tuple[str, ...],
    overlay: Mapping[Path, str],
    index: WorkspaceIndex,
    link_index: LinkIndex,
) -> lsp.WorkspaceEdit | None:
    """Build workspace edits for a valid, non-colliding identifier rename."""
    lines = text.split("\n")
    cursor = from_lsp_position(position, lines)
    selected = _selection(text, cursor, path, workspace, suffixes)
    if selected is None:
        return None
    target, _, _ = selected
    if not _valid_name(target.kind, new_name):
        return None
    if new_name != target.name and _collides(target, new_name, index, overlay):
        return None
    located = workspace.locate("/" + target.path.relative_to(workspace.root).as_posix())
    declaration = located[1] if located else None
    declaration_ranges = (
        _declaration_ranges(target, declaration) if declaration is not None else []
    )
    if declaration is None or not declaration_ranges:
        return None
    changes: dict[str, list[lsp.TextEdit]] = defaultdict(list)
    for declaration_range in declaration_ranges:
        _add_edit(changes, target.path, declaration_range, new_name, declaration)
    _link_edits(target, new_name, workspace, overlay, link_index, changes)
    return lsp.WorkspaceEdit(changes=dict(changes))


def _declaration_ranges(target: ReferenceTarget, text: str) -> list[Range]:
    if target.kind == REQUIREMENT:
        info = requirements_in(text).get(target.name)
        return [info.range] if info else []
    info = parameters_in(text).get(target.name)
    if info is None:
        return []
    return [
        Range(
            key_range.start,
            Position(key_range.end.line, key_range.start.character + len(target.name)),
        )
        for key_range in info.versions.values()
    ]
