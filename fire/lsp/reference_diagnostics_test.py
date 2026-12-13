#!/usr/bin/env python3
"""Tests for diagnostics that look at link targets on disk."""

from pathlib import Path

import pytest

from fire.lsp.diagnostic import Severity
from fire.lsp.document_parser import Position, Range
import fire.lsp.reference_diagnostics as diagnostics
from fire.lsp.reference_diagnostics import ReferenceChecker
from fire.lsp.workspace import Workspace

_SUFFIXES = (".sysreq.md", ".swreq.md")


@pytest.fixture
def checker(tmp_path: Path) -> ReferenceChecker:
    (tmp_path / "params.yaml").write_text(
        "max_speed_v1:\n  value: 1\nmax_speed_v2:\n  value: 2\n"
    )
    (tmp_path / "other.sysreq.md").write_text(
        "## REQ-OTHER\n\nSIL: QM | Sec: false | Version: 3\n"
    )
    (tmp_path / "notes.md").write_text("# Notes\n")
    return ReferenceChecker(Workspace(tmp_path), _SUFFIXES)


def _param(version: int | str = 2, path: str = "/params.yaml", name: str = "max_speed"):
    return f"[@{name}]({path}?version={version}#{name})"


def _req(version: int = 3, path: str = "/other.sysreq.md", rid: str = "REQ-OTHER"):
    return f"[{rid}]({path}?version={version}#{rid})"


def _codes(checker, text: str) -> list[tuple[str, Severity]]:
    return [(d.code, d.severity) for d in checker.diagnose(text)]


class TestParameterReferences:
    def test_parsed_target_is_cached_until_its_content_changes(
        self, tmp_path, monkeypatch
    ):
        path = tmp_path / "params.yaml"
        path.write_text("x_v1:\n  value: 1\n")
        checker = ReferenceChecker(Workspace(tmp_path), _SUFFIXES)
        original = diagnostics.parameters_in
        calls = 0

        def counted(text):
            nonlocal calls
            calls += 1
            return original(text)

        monkeypatch.setattr(diagnostics, "parameters_in", counted)
        checker.diagnose(_param(1, path="/params.yaml", name="x"))
        checker.diagnose(_param(1, path="/params.yaml", name="x"))
        assert calls == 1
        path.write_text("x_v1:\n  value: 2\n")
        checker.diagnose(_param(1, path="/params.yaml", name="x"))
        assert calls == 2

    def test_existing_parameter_version(self, checker):
        assert checker.diagnose(f"See {_param(2)}.") == []

    def test_missing_file(self, checker):
        (diag,) = checker.diagnose(f"See {_param(path='/nope.yaml')}.")
        assert diag.code == "FIRE012"
        assert diag.severity == Severity.ERROR
        assert diag.range == Range(Position(0, 17), Position(0, 47))

    def test_unknown_parameter(self, checker):
        (diag,) = checker.diagnose(f"See {_param(name='min_speed')}.")
        assert diag.code == "FIRE013"
        assert "min_speed" in diag.message

    def test_similar_name_is_not_a_match(self, checker):
        assert _codes(checker, f"{_param(name='speed')}") == [
            ("FIRE013", Severity.ERROR)
        ]

    def test_future_version_is_an_error(self, checker):
        assert _codes(checker, _param(3)) == [("FIRE014", Severity.ERROR)]

    def test_stale_version_is_a_warning(self, checker):
        assert _codes(checker, _param(1)) == [("FIRE015", Severity.WARNING)]

    def test_undeclared_version_below_the_latest_is_an_error(self, tmp_path):
        (tmp_path / "gap.yaml").write_text(
            "speed_v2:\n  value: 2\nspeed_v3:\n  value: 3\n"
        )
        checker = ReferenceChecker(Workspace(tmp_path), _SUFFIXES)
        text = _param(1, path="/gap.yaml", name="speed")
        (diag,) = checker.diagnose(text)
        assert (diag.code, diag.severity) == ("FIRE013", Severity.ERROR)
        assert "available: 2, 3" in diag.message

    def test_missing_version_query_is_left_to_syntax_rules(self, checker):
        assert checker.diagnose("[@max_speed](/params.yaml#max_speed)") == []


class TestRequirementReferences:
    def test_current_version(self, checker):
        assert checker.diagnose(f"See {_req(3)}.") == []

    def test_missing_file(self, checker):
        assert _codes(checker, _req(path="/nope.sysreq.md")) == [
            ("FIRE012", Severity.ERROR)
        ]

    def test_unknown_id(self, checker):
        (diag,) = checker.diagnose(_req(rid="REQ-MISSING"))
        assert (diag.code, diag.severity) == ("FIRE013", Severity.ERROR)

    def test_future_version_is_a_warning(self, checker):
        assert _codes(checker, _req(4)) == [("FIRE014", Severity.WARNING)]

    def test_stale_version_is_a_warning(self, checker):
        assert _codes(checker, _req(2)) == [("FIRE015", Severity.WARNING)]

    def test_plain_markdown_target_only_needs_to_exist(self, checker):
        assert checker.diagnose(_req(1, path="/notes.md")) == []

    def test_plain_markdown_target_that_is_missing(self, checker):
        assert _codes(checker, _req(1, path="/gone.md")) == [
            ("FIRE012", Severity.ERROR)
        ]

    def test_parent_links_are_checked(self, checker):
        text = f"SIL: QM | Sec: false | Version: 1 | Parent: {_req(2)}"
        assert [d.code for d in checker.diagnose(text)] == ["FIRE015"]


class TestSkippedLinks:
    @pytest.mark.parametrize(
        "link",
        [
            "[@max_speed](params.yaml?version=1#max_speed)",
            "[REQ-OTHER](other.sysreq.md?version=1#REQ-OTHER)",
            "[@config](<TODO(PARAM-789)>)",
            "[docs](https://example.com/x)",
        ],
    )
    def test_not_checked(self, checker, link):
        assert checker.diagnose(link) == []


class TestReferenceStyleLinks:
    def test_missing_file_is_reported_at_the_definition(self, checker):
        text = "See [@max_speed][p].\n\n[p]: /nope.yaml?version=2#max_speed\n"
        (diag,) = checker.diagnose(text)
        assert diag.code == "FIRE012"
        assert diag.range.start.line == 2

    def test_stale_version_is_reported_at_the_definition(self, checker):
        text = "See [REQ-OTHER][r].\n\n[r]: /other.sysreq.md?version=2#REQ-OTHER\n"
        (diag,) = checker.diagnose(text)
        assert (diag.code, diag.range.start.line) == ("FIRE015", 2)

    def test_valid_reference_style_link(self, checker):
        text = "See [@max_speed][p].\n\n[p]: /params.yaml?version=2#max_speed\n"
        assert checker.diagnose(text) == []


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
