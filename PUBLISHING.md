# Publishing a New Release

1. In CHANGELOG.md, rename `[Unreleased]` to the new version and its date, add a new empty `[Unreleased]` section above it, and update the comparison links at the bottom
2. Change the version field in MODULE.bazel, README.md, pyproject.toml, and integration_test/MODULE.bazel.template
3. Update the `compatibility_level` in MODULE.bazel, if required
4. Create a new GitHub release — `release.yaml` uploads the source tarball, standalone `fire-ls` wheel, and VS Code VSIX; publishes the wheel to PyPI and the VSIX to the VS Code Marketplace; and opens a PR on `nesono/bazel-central-registry` with the new version
5. Check the PyPI and Marketplace publish jobs and review and merge the BCR PR

## VS Code Marketplace setup

The Marketplace publisher ID must match `publisher` in `editors/vscode/package.json`
(currently `nesono`). In the [publisher management portal](https://marketplace.visualstudio.com/manage),
create a Trusted Publishing policy for GitHub Actions with owner `nesono`,
repository `fire`, and workflow `release.yaml`. Leave the environment field empty.
The publishing job uses GitHub OIDC, so no Marketplace token is stored in GitHub.

## PyPI setup

Configure a PyPI Trusted Publisher for project `fire-lsp` with owner `nesono`,
repository `fire`, and workflow `release.yaml`, leaving the environment field
empty. The PyPI job publishes the same wheel attached to the GitHub release.
