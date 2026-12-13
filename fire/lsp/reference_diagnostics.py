#!/usr/bin/env python3
"""Check that link targets exist and that the linked version is current.

Severity follows the build: a parameter link to a future version is an error,
while version differences on requirement links are only warnings.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fire.lsp.diagnostic import Diagnostic, error, warning
from fire.lsp.document_parser import Link, parse_links
from fire.lsp.index import (
    ParameterInfo,
    RequirementInfo,
    parameters_in,
    requirements_in,
)
from fire.lsp.link_diagnostics import is_checked_link, is_parameter_link
from fire.lsp.workspace import Workspace


@dataclass
class _ParsedTarget:
    text: str
    parameters: dict[str, ParameterInfo] | None = None
    requirements: dict[str, RequirementInfo] | None = None


class _Targets:
    """Read target content once per analysis and reuse its parsed indexes."""

    def __init__(self, workspace: Workspace, parsed: dict[str, _ParsedTarget]) -> None:
        self._workspace = workspace
        self._parsed = parsed
        self._texts: dict[str, str | None] = {}

    def text(self, path: str) -> str | None:
        if path not in self._texts:
            self._texts[path] = self._workspace.read(path)
        return self._texts[path]

    def data(self, path: str) -> _ParsedTarget | None:
        text = self.text(path)
        if text is None:
            return None
        data = self._parsed.get(path)
        if data is None or data.text != text:
            data = _ParsedTarget(text)
            self._parsed[path] = data
        return data

    def parameters(self, path: str) -> dict[str, ParameterInfo] | None:
        data = self.data(path)
        if data is None:
            return None
        if data.parameters is None:
            data.parameters = parameters_in(data.text)
        return data.parameters

    def requirements(self, path: str) -> dict[str, RequirementInfo] | None:
        data = self.data(path)
        if data is None:
            return None
        if data.requirements is None:
            data.requirements = requirements_in(data.text)
        return data.requirements


def _stale_or_future(
    link: Link, current: int | None, label: str, future_is_error: bool
) -> list[Diagnostic]:
    if link.version is None or current is None or link.version == current:
        return []
    if link.version > current:
        message = f"{label} expects a future version ({link.version}), but the latest is {current}"
        make = error if future_is_error else warning
        return [make(link.url_range, "FIRE014", message)]
    message = f"{label} links version {link.version}, but the latest is {current}"
    return [warning(link.url_range, "FIRE015", message, {"latest": current})]


def _parameter_diagnostics(link: Link, targets: _Targets) -> list[Diagnostic]:
    parameters = targets.parameters(link.path)
    if parameters is None:
        message = f"Parameter file does not exist: {link.path}"
        return [error(link.url_range, "FIRE012", message)]
    name = link.anchor or link.text[1:]
    info = parameters.get(name)
    if info is None:
        message = f"Parameter '{name}' not found in {link.path}"
        return [error(link.text_range, "FIRE013", message)]
    latest = max(info.versions)
    if link.version is not None and link.version < latest:
        if link.version not in info.versions:
            available = ", ".join(str(v) for v in sorted(info.versions))
            message = (
                f"Parameter '{name}' has no version {link.version} "
                f"(available: {available})"
            )
            return [error(link.url_range, "FIRE013", message)]
    return _stale_or_future(link, latest, f"Parameter '{name}'", True)


def _requirement_diagnostics(
    link: Link, targets: _Targets, suffixes: tuple[str, ...]
) -> list[Diagnostic]:
    if targets.text(link.path) is None:
        message = f"Requirement file does not exist: {link.path}"
        return [error(link.url_range, "FIRE012", message)]
    if not link.path.endswith(suffixes):
        return []
    requirements = targets.requirements(link.path)
    info = requirements.get(link.text)
    if info is None:
        message = f"Requirement file {link.path} does not contain ID '{link.text}'"
        return [error(link.text_range, "FIRE013", message)]
    return _stale_or_future(link, info.version, f"Requirement '{link.text}'", False)


class ReferenceChecker:
    """Checks parameter and requirement links against files in a workspace.

    *suffixes* are the document-type file suffixes. Requirement links to other
    Markdown files only need to resolve to an existing file.
    """

    def __init__(self, workspace: Workspace, suffixes: tuple[str, ...]) -> None:
        self._workspace = workspace
        self._suffixes = suffixes
        self._parsed: dict[str, _ParsedTarget] = {}

    def update_workspace(self, workspace: Workspace) -> None:
        """Use the latest open-document overlay while keeping parsed targets."""
        self._workspace = workspace

    def invalidate_paths(self, paths: set[Path]) -> None:
        """Discard parsed targets named by watched-file notifications."""
        changed = {path.resolve() for path in paths}
        for link_path in list(self._parsed):
            target = (self._workspace.root / link_path.lstrip("/")).resolve()
            aliases = {target}
            if target.suffix == ".yaml":
                aliases.add(target.with_name(f"{target.stem}_validated.yaml"))
                if target.stem.endswith("_validated"):
                    aliases.add(target.with_name(f"{target.stem[:-10]}.yaml"))
            if aliases & changed:
                self._parsed.pop(link_path, None)

    def diagnose(self, text: str) -> list[Diagnostic]:
        targets = _Targets(self._workspace, self._parsed)
        diagnostics: list[Diagnostic] = []
        for link in parse_links(text):
            if is_checked_link(link) and link.path.startswith("/"):
                diagnostics.extend(self._diagnose_link(link, targets))
        return diagnostics

    def latest_version(self, link: Link) -> int | None:
        """The newest version of the parameter or requirement *link* points at."""
        if not (is_checked_link(link) and link.path.startswith("/")):
            return None
        targets = _Targets(self._workspace, self._parsed)
        if is_parameter_link(link):
            parameters = targets.parameters(link.path)
            info = parameters.get(link.anchor or link.text[1:]) if parameters else None
            return max(info.versions) if info and info.versions else None
        if not link.path.endswith(self._suffixes):
            return None
        requirements = targets.requirements(link.path)
        requirement = requirements.get(link.text) if requirements else None
        return requirement.version if requirement else None

    def _diagnose_link(self, link: Link, targets: _Targets) -> list[Diagnostic]:
        if is_parameter_link(link):
            return _parameter_diagnostics(link, targets)
        return _requirement_diagnostics(link, targets, self._suffixes)
