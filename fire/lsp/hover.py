#!/usr/bin/env python3
"""Markdown hover information for FIRE documents."""

from __future__ import annotations

from typing import Any

import yaml

from fire.lsp.document_parser import Position, Range, parse_requirements, parse_todos
from fire.lsp.link_diagnostics import is_checked_link, is_parameter_link
from fire.lsp.navigation import link_at
from fire.lsp.workspace import Workspace
from fire.starlark.config_models import FireConfig


def _contains(range_: Range, position: Position) -> bool:
    start = (range_.start.line, range_.start.character)
    end = (range_.end.line, range_.end.character)
    current = (position.line, position.character)
    return start <= current < end


def _paragraph(text: str, requirement_id: str) -> str:
    lines = text.splitlines()
    heading = next(
        (
            i
            for i, line in enumerate(lines)
            if line.startswith("## ") and line[3:].strip() == requirement_id
        ),
        -1,
    )
    if heading < 0:
        return ""
    body = []
    for line in lines[heading + 1 :]:
        if line.startswith("## "):
            break
        if line.strip() and ":" not in line:
            body.append(line.strip())
        elif body and not line.strip():
            break
    return " ".join(body)


def _requirement_hover(link: Any, content: str) -> str | None:
    info = next(
        (
            r
            for r in parse_requirements(content)
            if r.id == link.anchor or r.id == link.text
        ),
        None,
    )
    if info is None:
        return None
    version = next(
        (f.value for f in info.fields if f.key.lower() == "version"), "unknown"
    )
    metadata = ", ".join(f"{f.key}: {f.value}" for f in info.fields)
    paragraph = _paragraph(content, info.id)
    parts = [f"**{info.id}** (version {version})", metadata]
    if paragraph:
        parts.append(paragraph)
    return "\n\n".join(parts)


def _parameter_hover(link: Any, content: str) -> str | None:
    try:
        data: dict[str, Any] = yaml.safe_load(content) or {}
    except yaml.YAMLError:
        return None
    name = link.anchor or link.text.removeprefix("@")
    key = next((key for key in data if key == f"{name}_v{link.version}"), None)
    key = key or next((key for key in data if key.startswith(f"{name}_v")), None)
    value = data.get(key) if key else None
    if not isinstance(value, dict):
        return None
    lines = [f"**@{name}**"]
    if key:
        lines.append(f"Version: {key.rsplit('_v', 1)[-1]}")
    if value.get("type") == "table":
        columns = ", ".join(
            str(column.get("name", "")) for column in value.get("columns", [])
        )
        lines.append(f"Columns: {columns}")
        rows = value.get("rows", [])[:3]
        if rows:
            lines.append("Rows: " + "; ".join(", ".join(map(str, row)) for row in rows))
    else:
        for field in ("value", "unit", "description"):
            if field in value:
                lines.append(f"{field.capitalize()}: {value[field]}")
    return "\n\n".join(lines)


def hover_markdown(
    text: str,
    position: Position,
    workspace: Workspace | None,
    config: FireConfig,
) -> str | None:
    """Return concise Markdown for the item under *position*."""
    link = link_at(text, position)
    if link and workspace and is_checked_link(link):
        target = workspace.read(link.path)
        if target is not None:
            return (
                _parameter_hover(link, target)
                if is_parameter_link(link)
                else _requirement_hover(link, target)
            )
    for requirement in parse_requirements(text):
        for field in requirement.fields:
            if _contains(field.value_range, position):
                definition = next(
                    (
                        config.field_definitions[name]
                        for name in config.field_definitions
                        if config.field_definitions[name].display_name.casefold()
                        == field.key.casefold()
                    ),
                    None,
                )
                return (
                    definition.description
                    if definition and definition.description
                    else None
                )
    for todo in parse_todos(text):
        if todo.valid and _contains(todo.range, position):
            return f"TODO: [{todo.text[5:-1]}]"
    return None
