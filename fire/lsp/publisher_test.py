#!/usr/bin/env python3
"""Tests for refreshing and publishing diagnostics of open documents."""

import logging
from pathlib import Path

import pytest
from lsprotocol import types as lsp

from fire.lsp.publisher import DiagnosticsPublisher

_A = "file:///repo/a.sysreq.md"
_B = "file:///repo/b.sysreq.md"


def _diag(message: str) -> lsp.Diagnostic:
    rng = lsp.Range(lsp.Position(0, 0), lsp.Position(0, 1))
    return lsp.Diagnostic(range=rng, message=message)


class _FakeAnalyzer:
    def __init__(self) -> None:
        self.results: dict[str, list[lsp.Diagnostic]] = {}
        self.overlays: list[dict[Path, str]] = []
        self.calls: list[str] = []
        self.dependencies: dict[str, set[Path]] = {}
        self.failures: set[str] = set()

    def diagnose(self, uri, text, overlay):
        self.calls.append(uri)
        self.overlays.append(dict(overlay))
        if uri in self.failures:
            raise ValueError("bad document")
        return self.results.get(uri, [])

    def depends_on(self, uri, text, changed_paths):
        return bool(self.dependencies.get(uri, set()) & changed_paths)


@pytest.fixture
def analyzer() -> _FakeAnalyzer:
    return _FakeAnalyzer()


@pytest.fixture
def published() -> list[tuple[str, list[lsp.Diagnostic]]]:
    return []


@pytest.fixture
def publisher(analyzer, published) -> DiagnosticsPublisher:
    return DiagnosticsPublisher(analyzer, lambda uri, d: published.append((uri, d)))


class TestRefresh:
    def test_publishes_new_diagnostics(self, publisher, analyzer, published):
        analyzer.results[_A] = [_diag("x")]
        publisher.refresh({_A: "text"})
        assert published == [(_A, [_diag("x")])]

    def test_unchanged_diagnostics_are_not_republished(
        self, publisher, analyzer, published
    ):
        analyzer.results[_A] = [_diag("x")]
        publisher.refresh({_A: "text"})
        publisher.refresh({_A: "text"})
        assert len(published) == 1

    def test_changed_diagnostics_are_republished(self, publisher, analyzer, published):
        analyzer.results[_A] = [_diag("x")]
        publisher.refresh({_A: "text"})
        analyzer.results[_A] = []
        publisher.refresh({_A: "text"})
        assert published[-1] == (_A, [])

    def test_clean_new_document_publishes_nothing(self, publisher, published):
        publisher.refresh({_A: "text"})
        assert published == []

    def test_closed_document_is_cleared_once(self, publisher, analyzer, published):
        analyzer.results[_A] = [_diag("x")]
        publisher.refresh({_A: "text"})
        publisher.refresh({})
        publisher.refresh({})
        assert published[1:] == [(_A, [])]

    def test_every_open_document_is_refreshed(self, publisher, analyzer, published):
        analyzer.results[_A] = [_diag("a")]
        analyzer.results[_B] = [_diag("b")]
        publisher.refresh({_A: "1", _B: "2"})
        assert {uri for uri, _ in published} == {_A, _B}

    def test_only_changed_documents_and_their_dependents_are_refreshed(
        self, publisher, analyzer
    ):
        analyzer.dependencies[_B] = {Path("/repo/a.sysreq.md")}
        publisher.refresh({_A: "1", _B: "2"})
        analyzer.calls.clear()
        publisher.refresh({_A: "changed", _B: "2"}, {_A})
        assert set(analyzer.calls) == {_A, _B}

    def test_one_analysis_failure_does_not_skip_other_documents(
        self, publisher, analyzer, published, caplog
    ):
        analyzer.results[_B] = [_diag("b")]
        analyzer.failures.add(_A)
        with caplog.at_level(logging.ERROR):
            publisher.refresh({_A: "bad", _B: "good"})
        assert published == [(_B, [_diag("b")])]
        assert "Could not analyze" in caplog.text


class TestOverlay:
    def test_overlay_holds_all_open_file_documents(self, publisher, analyzer):
        publisher.refresh({_A: "one", _B: "two", "untitled:1": "three"})
        assert analyzer.overlays[0] == {
            Path("/repo/a.sysreq.md"): "one",
            Path("/repo/b.sysreq.md"): "two",
        }


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
