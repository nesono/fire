#!/usr/bin/env python3
"""Tests for language-server hover content."""

from pathlib import Path

import pytest

from fire.lsp.document_parser import Position
from fire.lsp.hover import hover_markdown
from fire.lsp.workspace import Workspace
from fire.starlark.config_models import load_config

_CONFIG = load_config()


def test_requirement_link_hover_reads_target(tmp_path: Path):
    (tmp_path / "target.sysreq.md").write_text(
        "## REQ-2\n\nSIL: QM | Sec: false | Version: 3\n\nThe brake must stop.\n"
    )
    text = "[REQ-2](/target.sysreq.md?version=3#REQ-2)"
    result = hover_markdown(text, Position(0, 5), Workspace(tmp_path), _CONFIG)
    assert (
        result
        == "**REQ-2** (version 3)\n\nSIL: QM, Sec: false, Version: 3\n\nThe brake must stop."
    )


def test_shortcut_parameter_hover_before_colon(tmp_path: Path):
    (tmp_path / "params.yaml").write_text(
        "braking_distance_table_v1:\n  type: table\n  description: Braking distance\n"
        "  columns:\n    - name: velocity\n      unit: m/s\n  rows:\n    - [10.0]\n"
        "    - [20.0]\n"
        ""
    )
    text = (
        "For each velocity and friction coefficient pair in [@braking_distance_table]:\n\n"
        "[@braking_distance_table]: /params.yaml?version=1#braking_distance_table\n"
    )
    result = hover_markdown(text, Position(0, 65), Workspace(tmp_path), _CONFIG)
    assert result is not None


def test_parameter_hover_shows_scalar(tmp_path: Path):
    (tmp_path / "params.yaml").write_text(
        "speed_v1:\n  value: 30\n  unit: m/s\n  description: Maximum speed\n"
    )
    text = "[@speed](/params.yaml?version=1#speed)"
    result = hover_markdown(text, Position(0, 5), Workspace(tmp_path), _CONFIG)
    assert (
        result
        == "**@speed**\n\nVersion: 1\n\nValue: 30\n\nUnit: m/s\n\nDescription: Maximum speed"
    )


def test_metadata_hover_uses_config_description():
    text = "## REQ-1\n\nSIL: QM | Sec: false | Version: 1\n"
    result = hover_markdown(text, Position(2, 6), None, _CONFIG)
    assert result == _CONFIG.field_definitions["sil"].description


def test_todo_hover_shows_ticket():
    result = hover_markdown("TODO(PROJ-42)", Position(0, 5), None, _CONFIG)
    assert result == "TODO: [PROJ-42]"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
