# Changelog

All notable changes to FIRE are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Releases up to and including 0.6.1 are described in the
[GitHub releases](https://github.com/nesono/fire/releases).

## [Unreleased]

### Fixed

- The VS Code extension starts `fire-ls` without an unsupported `--stdio`
  argument, allowing diagnostics and navigation to work.

## [0.7.0] - 2026-12-13

### Breaking changes

Validation is stricter. Projects that built with 0.6.1 can fail with these
changes; each entry says what to change.

- Every H2 heading in a requirement file must be exactly a requirement ID
  (`[A-Z][A-Z0-9_-]+`). Headings such as `## Overview` or `## REQ-1 Title` fail
  validation, because they used to be skipped silently, together with their
  metadata. Use H3 or deeper for structure, and a bold line after the metadata
  for the title. Headings inside fenced code blocks are ignored. (#309)
- Requirement IDs must be unique: among the files of one `requirement_library`
  (validation fails), and among all requirement files of one `release_report`
  (the report is `NOT READY FOR RELEASE`). (#314)
- A parameter reference must name a parameter and a version that the parameter
  file declares, matched by the exact key `<name>_v<N>`. Before, `@speed`
  matched `max_speed_v1`, commented-out keys counted, and a version that is not
  in the file only produced a warning. A reference to an older version that is
  still declared still only warns. (#311)
- Every row of a table parameter must have exactly one value per column. (#316)
- Floating-point parameter values must be finite; `.inf` and `.nan` are
  rejected for scalars and table cells. (#318)
- Parameter units may only contain letters, digits, `/`, `^`, `*`, `·`, `-`,
  spaces, parentheses, and the symbols `°`, `%`, `‰`, `²`, `³`, `µ`, `Ω`. Other
  characters fail validation. Two different parameters, or two table columns,
  that generate the same identifier also fail, for example `speed` in `m` and
  `speed_m` without a unit. (#326)
- The release report requires the coverage that each document type declares
  instead of an implementing and a verifying trace for every requirement. With
  the built-in types, system requirements now need a child requirement (and no
  traces), and regulatory requirements need only a verifying trace. A custom
  `fire_config.yaml` that does not declare `coverage` for a type keeps the
  previous behavior for that type. The report section
  `Implementation & Verification Coverage` is now `Coverage`, and a new
  finding `Missing child requirements` can make the report
  `NOT READY FOR RELEASE`. (#352, #357)
- In `source_traceability`, every key of `implements` or `verifies` must be an
  existing file, in this package (`file.cc`) or another one (`//pkg:file.cc`,
  which the other package has to export); the build fails if it is not, for
  example after a rename or a typo in a package name. Only keys that start with
  a colon (`:test_target`) are identifiers and are not checked, so a
  `//pkg:test_target` key is no longer possible. A path into a subpackage
  (`sub/file.cc`) is rejected as an invalid label; write `//sub:file.cc`. (#363)
- Python 3.10 is no longer supported. (#294)

### Added

- `fire-ls` is packaged as the `fire-lsp` Python wheel and the VS Code extension
  as a VSIX; both are attached to GitHub releases, with the wheel published to
  PyPI and the extension to the VS Code Marketplace. Editor setup for Neovim,
  Helix, Emacs and VS Code is documented. (#341)
- The language server debounces rapid edits, refreshes diagnostics for changed
  documents and their dependents, and keeps serving diagnostics if one document
  analysis fails. Definition results preserve symlinked workspace paths. (#340)
- The language server can rename requirement IDs and parameter names across the
  workspace, including links in unsaved documents. (#337)
- Reference-style shortcut links followed by a colon are resolved when a matching
  definition exists, so editor features work on usages such as `[@parameter]:`.
- The language server provides Markdown hover information for requirement and
  parameter links, metadata fields and ticket TODOs. (#335)
- The language server validates parameter YAML files and reports syntax and
  parameter-model errors (`FIRE017` and `FIRE018`) at the relevant YAML ranges.
  Parameter files are recognized by top-level keys ending in `_v<N>`; unrelated
  YAML files are ignored. (#333)
- `coverage` in `fire_config.yaml` document types: a list of `child`,
  `implementation` and `verification` that the release report requires.
  `coverage: []` requires nothing. The release report lists the required
  coverage per document type, and the generated format specification states it.
  (#352, #357)
- Units are spelled out in generated identifiers: `°C` becomes `degc`, `%`
  becomes `percent`, `m/s²` becomes `mps2`, `µm` becomes `um`, `Ω` becomes
  `ohm`. Before, such units generated invalid code. (#326)
- Python 3.14 and 3.15 are supported. (#294)
- A [safety manual](docs/SAFETY_MANUAL.md) with the intended use, known
  limitations, and assumptions of use. (#308)

### Fixed

- Generated code escapes parameter text. String values and table string cells
  are escaped for each target language, and descriptions and units are
  flattened to one line in generated comments. Before, quotes, backslashes and
  line breaks produced invalid code in all five languages, and a line break in a
  description could inject code. (#320)
- The release workflow opens the Bazel Central Registry pull request against
  the upstream registry. (#291)

[Unreleased]: https://github.com/nesono/fire/compare/v0.7.0...main
[0.7.0]: https://github.com/nesono/fire/compare/0.6.1...v0.7.0
