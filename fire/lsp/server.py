#!/usr/bin/env python3
"""Language server that publishes FIRE diagnostics for open documents."""

from __future__ import annotations

import asyncio
from typing import Final

from lsprotocol import types as lsp
from pygls.capabilities import ServerCapabilitiesBuilder
from pygls.lsp.server import LanguageServer

from fire.lsp.analysis import Analyzer
from fire.lsp.publisher import DiagnosticsPublisher
from fire.lsp.uris import document_overlay, uri_to_path
from fire.starlark.config_models import FireConfig, load_config

_NAME: Final = "fire-ls"
_VERSION: Final = "0.1.0"
_WATCHED_GLOBS: Final = ("**/*.md", "**/*.yaml")
_WATCH_REGISTRATION_ID: Final = "fire-watch-linked-files"
_COMPLETION_TRIGGERS: Final = [":", " ", "(", "/", "?", "#", "=", "@", "["]
_DEBOUNCE_SECONDS: Final = 0.1


def _utf16_positions(
    cls: type[ServerCapabilitiesBuilder], client_capabilities: lsp.ClientCapabilities
) -> lsp.PositionEncodingKind:
    return lsp.PositionEncodingKind.Utf16


def _always_use_utf16() -> None:
    """Answer UTF-16 whatever encodings the client offers.

    All columns are computed in UTF-16 code units, which every client has to
    support. pygls would pick the client's first preference, and Neovim lists
    UTF-8 first, so every column after non-ASCII text would be read as a byte
    offset by the editor.
    """
    ServerCapabilitiesBuilder.choose_position_encoding = classmethod(_utf16_positions)  # type: ignore[assignment]


def _publish(
    server: LanguageServer, uri: str, diagnostics: list[lsp.Diagnostic]
) -> None:
    server.text_document_publish_diagnostics(
        lsp.PublishDiagnosticsParams(uri=uri, diagnostics=diagnostics)
    )


def _supports_watching(server: LanguageServer) -> bool:
    workspace = server.client_capabilities.workspace
    watching = workspace.did_change_watched_files if workspace else None
    return bool(watching and watching.dynamic_registration)


def _register_watching(server: LanguageServer) -> None:
    watchers = [lsp.FileSystemWatcher(glob_pattern=g) for g in _WATCHED_GLOBS]
    registration = lsp.Registration(
        id=_WATCH_REGISTRATION_ID,
        method=lsp.WORKSPACE_DID_CHANGE_WATCHED_FILES,
        register_options=lsp.DidChangeWatchedFilesRegistrationOptions(
            watchers=watchers
        ),
    )
    server.client_register_capability(
        lsp.RegistrationParams(registrations=[registration])
    )


def create_server(config: FireConfig | None = None) -> LanguageServer:
    """Create a server using *config*, or the built-in default configuration."""
    _always_use_utf16()
    server = LanguageServer(_NAME, _VERSION)
    analyzer = Analyzer(config or load_config())
    publisher = DiagnosticsPublisher(
        analyzer, lambda uri, diagnostics: _publish(server, uri, diagnostics)
    )

    def open_documents() -> dict[str, str]:
        documents = server.workspace.text_documents
        return {uri: doc.source for uri, doc in documents.items()}

    pending_changes: dict[str, int] = {}
    change_generation = 0

    def refresh_affected(uris: set[str]) -> None:
        publisher.refresh(open_documents(), uris)

    def next_generation() -> int:
        nonlocal change_generation
        change_generation += 1
        return change_generation

    def cancel_pending(uri: str) -> None:
        pending_changes.pop(uri, None)
        next_generation()

    @server.feature(lsp.TEXT_DOCUMENT_DID_OPEN)
    def did_open(params: lsp.DidOpenTextDocumentParams) -> None:
        uri = params.text_document.uri
        cancel_pending(uri)
        refresh_affected({uri})

    @server.feature(lsp.TEXT_DOCUMENT_DID_CHANGE)
    async def did_change(params: lsp.DidChangeTextDocumentParams) -> None:
        uri = params.text_document.uri
        generation = next_generation()
        pending_changes[uri] = generation
        await asyncio.sleep(_DEBOUNCE_SECONDS)
        if pending_changes.get(uri) == generation:
            pending_changes.pop(uri, None)
            refresh_affected({uri})

    @server.feature(lsp.TEXT_DOCUMENT_DID_CLOSE)
    def did_close(params: lsp.DidCloseTextDocumentParams) -> None:
        uri = params.text_document.uri
        cancel_pending(uri)
        path = uri_to_path(uri)
        if path is not None:
            analyzer.invalidate({path})
        refresh_affected({uri})

    @server.feature(lsp.WORKSPACE_DID_CHANGE_WATCHED_FILES)
    def watched_files_changed(params: lsp.DidChangeWatchedFilesParams) -> None:
        uris = {change.uri for change in params.changes}
        paths = {path for uri in uris if (path := uri_to_path(uri)) is not None}
        analyzer.invalidate(paths)
        refresh_affected(uris)

    @server.feature(lsp.TEXT_DOCUMENT_HOVER)
    def hover(params: lsp.HoverParams) -> lsp.Hover | None:
        documents = open_documents()
        uri = params.text_document.uri
        text = documents.get(uri)
        if text is None:
            return None
        return analyzer.hover(uri, text, params.position, document_overlay(documents))

    @server.feature(lsp.TEXT_DOCUMENT_PREPARE_RENAME)
    def prepare_rename(
        params: lsp.PrepareRenameParams,
    ) -> lsp.PrepareRenamePlaceholder | None:
        documents = open_documents()
        uri = params.text_document.uri
        text = documents.get(uri)
        if text is None:
            return None
        return analyzer.prepare_rename(
            uri, text, params.position, document_overlay(documents)
        )

    @server.feature(lsp.TEXT_DOCUMENT_RENAME)
    def rename(params: lsp.RenameParams) -> lsp.WorkspaceEdit | None:
        documents = open_documents()
        uri = params.text_document.uri
        text = documents.get(uri)
        if text is None:
            return None
        return analyzer.rename(
            uri, text, params.position, params.new_name, document_overlay(documents)
        )

    @server.feature(lsp.TEXT_DOCUMENT_DEFINITION)
    def definition(params: lsp.DefinitionParams) -> lsp.Location | None:
        documents = open_documents()
        uri = params.text_document.uri
        overlay = document_overlay(documents)
        return analyzer.definition(uri, documents[uri], params.position, overlay)

    @server.feature(
        lsp.TEXT_DOCUMENT_COMPLETION,
        lsp.CompletionOptions(trigger_characters=_COMPLETION_TRIGGERS),
    )
    def completion(params: lsp.CompletionParams) -> lsp.CompletionList:
        uri = params.text_document.uri
        text = open_documents().get(uri)
        items = (
            analyzer.completions(uri, text, params.position) if text is not None else []
        )
        return lsp.CompletionList(is_incomplete=False, items=items)

    @server.feature(
        lsp.TEXT_DOCUMENT_CODE_ACTION,
        lsp.CodeActionOptions(
            code_action_kinds=[
                lsp.CodeActionKind.QuickFix,
                lsp.CodeActionKind.RefactorRewrite,
            ]
        ),
    )
    def code_action(params: lsp.CodeActionParams) -> list[lsp.CodeAction]:
        documents = open_documents()
        uri = params.text_document.uri
        if uri not in documents:
            return []
        overlay = document_overlay(documents)
        return analyzer.code_actions(uri, documents[uri], params.range, overlay)

    @server.feature(lsp.TEXT_DOCUMENT_REFERENCES)
    def references(params: lsp.ReferenceParams) -> list[lsp.Location]:
        documents = open_documents()
        uri = params.text_document.uri
        if uri not in documents:
            return []
        overlay = document_overlay(documents)
        include = params.context.include_declaration
        return analyzer.references(
            uri, documents[uri], params.position, include, overlay
        )

    @server.feature(lsp.TEXT_DOCUMENT_DOCUMENT_SYMBOL)
    def document_symbol(params: lsp.DocumentSymbolParams) -> list[lsp.DocumentSymbol]:
        uri = params.text_document.uri
        text = open_documents().get(uri)
        return analyzer.document_symbols(uri, text) if text is not None else []

    @server.feature(lsp.WORKSPACE_SYMBOL)
    def workspace_symbol(
        params: lsp.WorkspaceSymbolParams,
    ) -> list[lsp.WorkspaceSymbol]:
        documents = open_documents()
        uris = [*(f.uri for f in server.workspace.folders.values()), *documents]
        paths = [path for uri in uris if (path := uri_to_path(uri)) is not None]
        overlay = document_overlay(documents)
        return analyzer.workspace_symbols(params.query, paths, overlay)

    @server.feature(lsp.INITIALIZED)
    def initialized(params: lsp.InitializedParams) -> None:
        if _supports_watching(server):
            _register_watching(server)

    return server
