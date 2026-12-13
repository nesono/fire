import * as path from "node:path";
import * as vscode from "vscode";
import {
  LanguageClient,
  LanguageClientOptions,
  ServerOptions,
  TransportKind,
} from "vscode-languageclient/node";

let client: LanguageClient | undefined;

function serverArguments(folder: vscode.WorkspaceFolder | undefined): string[] {
  const settings = vscode.workspace.getConfiguration("fire");
  const args = settings.get<string[]>("server.args", []);
  const configuredPath = settings.get<string>("configPath", "").trim();
  if (!configuredPath) return args;
  const configPath = path.isAbsolute(configuredPath)
    ? configuredPath
    : path.resolve(folder?.uri.fsPath ?? process.cwd(), configuredPath);
  return [...args, "--config", configPath];
}

async function startClient(context: vscode.ExtensionContext): Promise<void> {
  const folder = vscode.workspace.workspaceFolders?.[0];
  const settings = vscode.workspace.getConfiguration("fire");
  const command = settings.get<string>("server.command", "fire-ls");
  const args = serverArguments(folder);
  const serverOptions: ServerOptions = {
    command,
    args,
    transport: TransportKind.stdio,
    options: { cwd: folder?.uri.fsPath },
  };
  const clientOptions: LanguageClientOptions = {
    documentSelector: [
      { scheme: "file", pattern: "**/*.md" },
      { scheme: "file", pattern: "**/*.yaml" },
    ],
    outputChannelName: "FIRE Language Server",
  };
  const languageClient = new LanguageClient(
    "fire-ls",
    "FIRE Language Server",
    serverOptions,
    clientOptions,
  );
  client = languageClient;
  context.subscriptions.push(languageClient);
  try {
    await languageClient.start();
  } catch (error) {
    client = undefined;
    await languageClient.stop().catch(() => undefined);
    const detail = error instanceof Error ? error.message : String(error);
    void vscode.window.showErrorMessage(
      `Could not start FIRE Language Server using '${command}': ${detail}. Install it with 'pipx install git+https://github.com/nesono/fire.git' or set fire.server.command.`,
    );
  }
}

export async function activate(
  context: vscode.ExtensionContext,
): Promise<void> {
  await startClient(context);
}

export async function deactivate(): Promise<void> {
  await client?.stop();
}
