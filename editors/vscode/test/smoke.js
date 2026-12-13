const assert = require("node:assert/strict");
const vscode = require("vscode");
const path = require("node:path");

async function waitForDiagnostic(uri, code) {
  const deadline = Date.now() + 15000;
  while (Date.now() < deadline) {
    const diagnostic = vscode.languages
      .getDiagnostics(uri)
      .find((item) => item.code === code);
    if (diagnostic) return diagnostic;
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  throw new Error(
    `Timed out waiting for ${code}: ${JSON.stringify(vscode.languages.getDiagnostics(uri))}`,
  );
}

exports.run = async function run() {
  const extension = vscode.extensions.getExtension("nesono.fire-requirements");
  assert.ok(extension, "FIRE extension not found");
  await extension.activate();
  const root = vscode.workspace.workspaceFolders[0].uri;
  const uri = vscode.Uri.joinPath(root, "test.sysreq.md");
  const doc = await vscode.workspace.openTextDocument(uri);
  await vscode.window.showTextDocument(doc);
  const diagnostic = await waitForDiagnostic(uri, "FIRE005");
  assert.equal(diagnostic.source, "fire");
  const definitions = await vscode.commands.executeCommand(
    "vscode.executeDefinitionProvider",
    uri,
    new vscode.Position(4, 4),
  );
  assert.ok(
    definitions.some(
      (location) =>
        location.uri?.fsPath === path.join(root.fsPath, "params.yaml"),
    ),
    "reference-style parameter link did not resolve",
  );
  const hovers = await vscode.commands.executeCommand(
    "vscode.executeHoverProvider",
    uri,
    new vscode.Position(4, 4),
  );
  assert.ok(
    hovers.some((hover) =>
      hover.contents.some((content) => content.value?.includes("Test speed")),
    ),
    "reference-style parameter link did not show FIRE hover information",
  );
};
