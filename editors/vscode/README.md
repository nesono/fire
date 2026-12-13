# FIRE Requirements for VS Code

This extension connects VS Code to the FIRE language server. The extension and
server are distributed separately.

## Install

1. Install Python 3.11 or newer and pipx.
2. Install the server from the matching GitHub release wheel (replace the example
   version with the release you want):

   ```sh
   VERSION=0.6.2
   pipx install "https://github.com/nesono/fire/releases/download/v${VERSION}/fire_requirements_lsp-${VERSION}-py3-none-any.whl"
   ```

3. Install **FIRE Requirements** from the VS Code Marketplace, or use:

   ```sh
   code --install-extension nesono.fire-requirements
   ```

The matching VSIX is also available on the
[FIRE GitHub release](https://github.com/nesono/fire/releases).

Open a Bazel workspace containing `MODULE.bazel`, `WORKSPACE`, or
`WORKSPACE.bazel`. The extension starts `fire-ls` for Markdown and YAML files;
FIRE ignores unrelated files. The extension supplies Markdown associations for
the built-in requirement suffixes.

## Settings

- `fire.configPath`: optional path to `fire_config.yaml`. Relative paths are
  resolved from the first workspace folder. If omitted, the built-in defaults
  are used.
- `fire.server.command`: server executable, default `fire-ls`.
- `fire.server.args`: additional server command-line arguments.

Use `fire.configPath` to enable document types with custom `.md` suffixes in
`fire_config.yaml`. To use another Python environment, set
`fire.server.command` to its `fire-ls` executable or a wrapper script. Reload the
VS Code window after changing these settings.
