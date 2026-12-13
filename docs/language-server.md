# Language Server

`fire-ls` reports FIRE validation errors in your editor while you type. It
currently publishes diagnostics for requirement documents (`.sysreq.md`,
`.swreq.md`, `.regreq.md` and custom suffixes from `fire_config.yaml`). See
[the design](design/language-server.md) for what is planned.

## Installing and running

Install the server without checking out the repository (Python 3.11+). For a
release wheel, replace the example version with the release you want:

```bash
VERSION=0.6.2
pipx install "https://github.com/nesono/fire/releases/download/v${VERSION}/fire_requirements_lsp-${VERSION}-py3-none-any.whl"
```

For development, install directly from the repository:

```bash
pipx install git+https://github.com/nesono/fire.git
```

Both provide the `fire-ls` command. The VS Code extension is available on the
Marketplace and as a VSIX asset on the matching
[GitHub release](https://github.com/nesono/fire/releases).

For development, build the server from this checkout and run it on stdio:

```bash
bazel build //fire/lsp:fire_ls
bazel-bin/fire/lsp/fire_ls [--config path/to/fire_config.yaml]
```

Without Bazel, install the server-only pinned dependencies with
`pip install -r requirements-lsp.txt` and run `python -m fire.lsp` from the
repository root. `fire-ls` and `python -m fire.lsp` both accept
`--config path/to/fire_config.yaml`; without it they use FIRE's built-in defaults.

## Neovim (0.11+)

```lua
vim.lsp.config("fire_ls", {
  cmd = { "fire-ls" },
  filetypes = { "markdown", "yaml" },
  root_markers = { "MODULE.bazel", "WORKSPACE", "WORKSPACE.bazel" },
})
vim.lsp.enable("fire_ls")
```

To pass a workspace config, add `"--config", "/absolute/path/to/fire_config.yaml"`
to `cmd`. `"yaml"` is only needed for parameter files, see below.

## VS Code

Install **FIRE Requirements** from the VS Code Marketplace, or run:

```bash
code --install-extension nesono.fire-requirements
```

Alternatively, download and install the `fire-requirements-<version>.vsix` asset
from the matching [GitHub release](https://github.com/nesono/fire/releases).

Install the `fire-ls` command as described above. The extension starts it for
Markdown and YAML files; FIRE ignores unrelated files. Configure
`fire.configPath` to use a workspace `fire_config.yaml`, or set
`fire.server.command` and `fire.server.args` to use a custom server command.
Reload the VS Code window after changing these settings.

## Helix

Add the server command and enable it for Markdown and YAML in `languages.toml`:

```toml
[language-server.fire-ls]
command = "fire-ls"
# Optional workspace config:
args = ["--config", "fire_config.yaml"]

[[language]]
name = "markdown"
language-servers = ["fire-ls"]

[[language]]
name = "yaml"
language-servers = ["fire-ls"]
```

Merge `fire-ls` into your existing language entries so other language servers
remain enabled. For custom suffixes, ensure Helix assigns the files to Markdown.

## Emacs (Eglot)

Install `fire-ls`, then add this to your Emacs configuration:

```elisp
(with-eval-after-load 'eglot
  (add-to-list 'eglot-server-programs
               '((markdown-mode yaml-mode) . ("fire-ls"))))
```

For a custom config, add `"--config" "path/to/fire_config.yaml"` to the command
list. Start Eglot with `M-x eglot` in a requirement or parameter buffer.

Documents whose file name does not end in a configured document-type suffix are
ignored, so other Markdown files are unaffected.

## Link styles

Inline links (`[text](url)`) and reference-style links (`[text][1]`, `[text][]`
and `[text]` with a `[1]: url` definition) are understood by every feature.
For a reference-style link, problems with the target (path, version, missing
file, stale version) are reported at the definition line, once per definition,
while the label and text rules apply at the usage. A `[text]` without a
definition is plain text; `[REQ-ID][label]` or `[@name][label]` with an
undefined label is reported as `FIRE016`. Hover, go to definition and find
references work from the usage of a reference-style link, but not yet from its
definition line.

## Go to definition

On a parameter or requirement link, go to definition jumps to the linked
`name_vN` key or requirement heading. If the exact version is not defined, it
jumps to the latest one; if the file exists but the ID or parameter does not, it
jumps to the top of the file. In Neovim use `vim.lsp.buf.definition()` or
`<C-]>`. Unsaved buffers are preferred over files on disk.

## Hover

Hover over a requirement or parameter link to see its target metadata and a
short description. Requirement hovers show the ID, version, metadata and first
paragraph; scalar parameters show their value, unit and description, while
tables show their columns and first rows. Hovering a metadata value shows its
field description from `fire_config.yaml`, and hovering `TODO(KEY-123)` shows
the ticket identifier. In Neovim use `vim.lsp.buf.hover()`.

## Completion

In a requirement document the metadata line under a requirement heading is
completed: field names of the document type (required fields first, fields
already present left out) and, after `Key:`, the allowed values (enum values,
`true`/`false`) and a `TODO(KEY-1234)` snippet where the field allows a TODO.
Inside the URL of a link (`[text](url)` or a `[label]: url` definition) the
parts are completed in order: after `](` the repository-relative paths of the
requirement and parameter files of the workspace, after `?` the `version=`
parameter, after `?version=` the current version of the linked requirement (or
the versions of the linked parameter, latest first), and after `#` the
requirement IDs or parameter names in the target file, the linked one first.
The link text (`REQ-1` or `@name`), or the anchor after the cursor, tells which
requirement or parameter is meant. Unsaved documents are offered and used.
Typing `[@` offers the parameters of the workspace and typing `[` followed by a
capital letter (`[REQ`) the requirement IDs. Choosing one replaces what was
typed, including a closing `]` added by an auto-pairing plugin, with the
complete link to the latest version, for example
`[@max_speed](/examples/vehicle_params.yaml?version=3#max_speed)`. The path and
version are shown next to each entry, which tells apart an ID defined in more
than one file. Nothing is offered when the cursor is inside an existing link.
Nothing else is offered outside the metadata line. The server asks the editor to
trigger completion after `:`, a space, `(`, `/`, `?`, `#`, `=`, `@` and `[`. Completion plugins such as
blink.cmp or nvim-cmp use it automatically; Neovim's built-in completion needs
`vim.lsp.completion.enable(true, client_id, bufnr, { autotrigger = true })`,
for example in an `LspAttach` autocommand.

In parameter files (see below) the field names are completed under a parameter
name: `value`, `unit`, `description` and `type` (only needed for tables), or
`description`, `columns` and `rows` once `type: table` is present, and `name` and
`unit` in a column item. Fields already present are left out. After `type:` the
only value is `table`. After `unit:` the units already used in the parameter files
of the workspace are offered first, then a short list of common units; values
that YAML would read as something else, such as `1` or `%`, are always inserted
quoted. Other units follow the style of the file: quoted if most `unit:` values in
the file are quoted, plain if most are plain; on a tie the style of the
workspace's parameter files decides, and without any example they are quoted. A
quote you have already typed is kept, and an auto-paired closing quote is
replaced together with it.
Parameter names and `value` are free text and are not completed.

## Find references

On a requirement heading ID, a `name_vN` key in a parameter file, or a link,
find references lists every link in the workspace that points at that
requirement or parameter, including `Parent:` links. Links to exactly the
version at the cursor come first. With `includeDeclaration` the heading or key
itself is listed first. Open, unsaved documents are searched with their current
content. In Neovim use `vim.lsp.buf.references()`.

## Rename

Rename a requirement ID from its heading or link, or a parameter name from its
`name_vN` key or link. The server updates declarations and links across the
workspace, including unsaved open documents. Names must match the requirement ID
or parameter naming pattern and cannot collide with an existing workspace name.
In Neovim use `vim.lsp.buf.rename()`.

## Code actions

Quick fixes for the diagnostic under the cursor or selection:

- `FIRE015` stale version: update the link to the target's latest version, or
  update all stale links in the file at once.
- `FIRE010` missing `?version=N`: add the target's current version.
- `FIRE004` bare `TODO`: replace it with the `TODO(KEY-1234)` template.
- `FIRE009` relative path: add the leading `/`. A path relative to the
  document's folder is resolved against it when the file is found there.
- `FIRE003` missing metadata line: insert one with the document type's required
  fields.
- `FIRE006` missing required field: append it to the metadata line.
- `FIRE005` invalid enum or boolean value: replace it with one of the valid
  values.

On a requirement's heading or metadata line, "Increment REQ-ID to version N"
bumps its `Version` field. Links to the requirement are not updated; they show
`FIRE015` until you bump them.

In Neovim use `vim.lsp.buf.code_action()`.

## Document symbols

The outline of a requirement file lists each requirement ID with its metadata
as detail. In a parameter YAML file it lists each `name_vN` key. In Neovim use
`vim.lsp.buf.document_symbol()`. Parameter files are only outlined if the editor
sends them to the server (`"yaml"` in `filetypes`).

## Parameter files

Parameter YAML files are validated with the same rules as the build, and each
error is shown where it occurs. A `.yaml` file is treated as a parameter file if
it has a top-level key ending in `_v<digits>` (such as `max_speed_v1:`), so CI or
Docker YAML files are ignored. A wrongly written key like `maxSpeed_v1` still
counts, but a file whose only key lost its `_vN` suffix no longer does. The editor
must send YAML files to the server, so add `"yaml"` to `filetypes`.

Like the build, the whole-file rules (key names, version gaps, more than two
versions, colliding identifiers) are only checked once every parameter itself is
valid, so they can appear after earlier errors are fixed.

## Workspace symbols

Search requirement IDs and parameter keys (`name_vN`) across the whole
workspace by name. Matching is case-insensitive; prefix matches rank first, then
substring matches, then in-order character matches, and at most 200 results are
returned. Hidden directories, `bazel-*` output directories and `node_modules`
are skipped. Open, unsaved documents are searched with their current content.
In Neovim use `vim.lsp.buf.workspace_symbol("query")`.

## Diagnostics

| Code      | Meaning                                                  |
| --------- | -------------------------------------------------------- |
| `FIRE001` | Heading is not a valid requirement ID                    |
| `FIRE002` | Duplicate requirement ID                                 |
| `FIRE003` | Requirement has no metadata line                         |
| `FIRE004` | Bare or malformed `TODO`                                 |
| `FIRE005` | Invalid metadata field value                             |
| `FIRE006` | Missing required metadata field                          |
| `FIRE007` | Unknown metadata field                                   |
| `FIRE008` | `Parent` entry is not a link or `TODO(..)`               |
| `FIRE009` | Reference path is not repository-relative                |
| `FIRE010` | Reference is missing `?version=N`                        |
| `FIRE011` | Parameter link text does not match its anchor            |
| `FIRE012` | Linked file does not exist                               |
| `FIRE013` | Linked requirement ID or parameter not found in the file |
| `FIRE014` | Link points at a version newer than the file has         |
| `FIRE015` | Link points at an older version than the file has        |
| `FIRE016` | Reference-style link uses a label that is not defined    |
| `FIRE017` | Parameter file is not valid YAML                         |
| `FIRE018` | Parameter file violates a parameter rule                 |

Links are resolved against the nearest ancestor directory that contains a
`MODULE.bazel` or `WORKSPACE` file; without one only the syntax checks run.
Open documents are re-checked whenever another open document changes, using
its unsaved content, and when a Markdown or YAML file changes on disk (the
client must support dynamic file watching, which Neovim does).
`FIRE014` is an error for parameters and a warning for requirements, matching
the build. `FIRE015` is always a warning.
