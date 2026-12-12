#!/usr/bin/env python3
"""Tests for workspace identifier renames."""

from pathlib import Path

import pytest
from lsprotocol import types as lsp

from fire.lsp.analysis import Analyzer
from fire.starlark.config_models import load_config


def _apply(text: str, edits: list[lsp.TextEdit]) -> str:
    lines = text.split("\n")
    ordered = sorted(
        edits,
        key=lambda edit: (edit.range.start.line, edit.range.start.character),
        reverse=True,
    )
    for edit in ordered:
        start, end = edit.range.start, edit.range.end
        prefix = lines[start.line][: start.character]
        suffix = lines[end.line][end.character :]
        lines[start.line : end.line + 1] = [prefix + edit.new_text + suffix]
    return "\n".join(lines)


def _analyzer() -> Analyzer:
    return Analyzer(load_config())


def test_requirement_rename_updates_heading_parent_and_unsaved_links(tmp_path: Path):
    (tmp_path / "MODULE.bazel").write_text("")
    target = tmp_path / "target.sysreq.md"
    target_text = "## REQ-1\n\nSIL: QM | Sec: false | Version: 1\n"
    target.write_text(target_text)
    source = tmp_path / "source.sysreq.md"
    source_text = (
        "## REQ-2\n\nSIL: QM | Sec: false | Version: 1\n"
        "Parent: [REQ-1](/target.sysreq.md?version=1#REQ-1)\n\n"
        "See [REQ-1](/target.sysreq.md?version=1#REQ-1), [REQ-1][1], "
        "and [REQ-1]:\n\n"
        "[1]: /target.sysreq.md?version=1#REQ-1\n"
        "[REQ-1]: /target.sysreq.md?version=1#REQ-1\n"
    )
    overlay = {source: source_text}
    result = _analyzer().rename(
        target.as_uri(), target_text, lsp.Position(0, 5), "REQ-NEW", overlay
    )
    assert result is not None
    assert _apply(target_text, result.changes[target.as_uri()]) == target_text.replace(
        "REQ-1", "REQ-NEW"
    )
    assert _apply(source_text, result.changes[source.as_uri()]) == source_text.replace(
        "REQ-1", "REQ-NEW"
    )


def test_prepare_rename_returns_only_parameter_base_name(tmp_path: Path):
    (tmp_path / "MODULE.bazel").write_text("")
    target = tmp_path / "params.yaml"
    text = "old_name_v1:\n  value: 1\n  unit: m\n  description: d\n"
    target.write_text(text)
    result = _analyzer().prepare_rename(
        target.as_uri(), text, lsp.Position(0, 3), {target: text}
    )
    assert result is not None
    assert result.placeholder == "old_name"
    assert result.range.start.character == 0
    assert result.range.end.character == len("old_name")


def test_parameter_rename_updates_key_and_link_text_and_anchor(tmp_path: Path):
    (tmp_path / "MODULE.bazel").write_text("")
    target = tmp_path / "params.yaml"
    target_text = (
        "old_name_v1:\n  value: 1\n  unit: m\n  description: d\n"
        "old_name_v2:\n  value: 2\n  unit: m\n  description: d\n"
    )
    target.write_text(target_text)
    source = tmp_path / "requirements.sysreq.md"
    source_text = (
        "## REQ-1\n\nSIL: QM | Sec: false | Version: 1\n\n"
        "Uses [@old_name](/params.yaml?version=1#old_name), [@old_name][speed], "
        "and [@old_name]:\n\n"
        "[speed]: /params.yaml?version=1#old_name\n"
        "[@old_name]: /params.yaml?version=1#old_name\n"
    )
    overlay = {source: source_text}
    result = _analyzer().rename(
        source.as_uri(), source_text, lsp.Position(4, 10), "new_name", overlay
    )
    assert result is not None
    assert _apply(target_text, result.changes[target.as_uri()]) == target_text.replace(
        "old_name", "new_name"
    )
    actual_source = _apply(source_text, result.changes[source.as_uri()])
    expected_source = source_text.replace("old_name", "new_name")
    assert actual_source == expected_source, actual_source


def test_parameter_rename_rejects_invalid_and_colliding_names(tmp_path: Path):
    (tmp_path / "MODULE.bazel").write_text("")
    target = tmp_path / "params.yaml"
    text = (
        "old_name_v1:\n  value: 1\n  unit: m\n  description: d\n"
        "new_name_v1:\n  value: 2\n  unit: m\n  description: d\n"
    )
    target.write_text(text)
    analyzer = _analyzer()
    position = lsp.Position(0, 3)
    assert analyzer.rename(target.as_uri(), text, position, "BadName", {}) is None
    assert analyzer.rename(target.as_uri(), text, position, "new_name", {}) is None


def test_rename_rejects_invalid_and_colliding_names(tmp_path: Path):
    (tmp_path / "MODULE.bazel").write_text("")
    target = tmp_path / "requirements.sysreq.md"
    text = (
        "## REQ-1\n\nSIL: QM | Sec: false | Version: 1\n\n"
        "## REQ-2\n\nSIL: QM | Sec: false | Version: 1\n"
    )
    target.write_text(text)
    analyzer = _analyzer()
    position = lsp.Position(0, 5)
    assert analyzer.rename(target.as_uri(), text, position, "bad", {}) is None
    assert analyzer.rename(target.as_uri(), text, position, "REQ-2", {}) is None


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
