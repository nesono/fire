const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { runTests } = require("@vscode/test-electron");

async function main() {
  const temporary = fs.mkdtempSync(path.join(os.tmpdir(), "fvt-"));
  const workspace = path.join(temporary, "workspace");
  fs.mkdirSync(workspace);
  fs.writeFileSync(
    path.join(workspace, "MODULE.bazel"),
    'module(name = "fire_test")\n',
  );
  fs.writeFileSync(
    path.join(workspace, "test.sysreq.md"),
    "## REQ-1\n\nSIL: ASIL-Z | Sec: false | Version: 1\n\n" +
      "[@speed][target]\n\n[target]: /params.yaml?version=1#speed\n",
  );
  fs.writeFileSync(
    path.join(workspace, "params.yaml"),
    "speed_v1:\n  value: 30\n  unit: m\n  description: Test speed\n",
  );
  try {
    await runTests({
      vscodeExecutablePath: process.env.VSCODE_EXECUTABLE_PATH || undefined,
      extensionDevelopmentPath: path.resolve(__dirname, ".."),
      extensionTestsPath: path.join(__dirname, "smoke.js"),
      launchArgs: [
        workspace,
        "--user-data-dir",
        path.join(temporary, "u"),
        "--extensions-dir",
        path.join(temporary, "e"),
        "--disable-workspace-trust",
        "--skip-welcome",
        "--skip-release-notes",
      ],
    });
  } finally {
    fs.rmSync(temporary, { recursive: true, force: true });
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
