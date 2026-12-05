'use strict';
const {classify, scan, MAX_BYTES, sizeFinding} = require('./linter.cjs');

function activate(context, api) {
  const vscode = api || require('vscode');
  const diagnostics = vscode.languages.createDiagnosticCollection('configward');
  const timers = new Map();

  function eligible(doc) {
    return !!doc && ['file','vscode-remote'].includes(doc.uri.scheme) && !!classify(doc.uri.path);
  }
  function enabled(doc) {
    return vscode.workspace.getConfiguration('configward',doc.uri).get('enabled',true);
  }
  function cancel(doc) {
    const key = doc.uri.toString();
    if (timers.has(key)) clearTimeout(timers.get(key));
    timers.delete(key);
  }
  function inspectDocument(doc) {
    cancel(doc);
    if (!eligible(doc) || !enabled(doc)) {
      diagnostics.delete(doc.uri);
      return null;
    }
    const last = doc.lineAt(Math.max(0,doc.lineCount-1));
    const findings = doc.offsetAt(last.range.end) > MAX_BYTES
      ? [sizeFinding()] : scan(doc.uri.path,doc.getText(),doc.languageId);
    const entries = findings.map(f => {
      const line = Math.max(0,Math.min(doc.lineCount-1,f.line));
      const range = new vscode.Range(line,0,line,doc.lineAt(line).text.length);
      const diagnostic = new vscode.Diagnostic(range,f.message,
        f.level === 'error' ? vscode.DiagnosticSeverity.Error : vscode.DiagnosticSeverity.Warning);
      diagnostic.source = 'ConfigWard';
      diagnostic.code = f.code;
      return diagnostic;
    });
    diagnostics.set(doc.uri,entries);
    return entries.length;
  }
  function schedule(doc) {
    cancel(doc);
    if (!eligible(doc) || !enabled(doc)) return;
    const key = doc.uri.toString();
    timers.set(key,setTimeout(() => {
      timers.delete(key);
      if (!doc.isClosed) inspectDocument(doc);
    },200));
  }
  context.subscriptions.push(
    diagnostics,
    vscode.workspace.onDidOpenTextDocument(inspectDocument),
    vscode.workspace.onDidSaveTextDocument(inspectDocument),
    vscode.workspace.onDidChangeTextDocument(event => {
      if (event.contentChanges.length) schedule(event.document);
    }),
    vscode.workspace.onDidCloseTextDocument(doc => {
      cancel(doc);
      diagnostics.delete(doc.uri);
    }),
    vscode.workspace.onDidChangeConfiguration(event => {
      if (event.affectsConfiguration('configward.enabled')) {
        diagnostics.clear();
        for (const doc of vscode.workspace.textDocuments) inspectDocument(doc);
      }
    }),
    vscode.commands.registerCommand('configward.scanActiveFile',() => {
      const doc = vscode.window.activeTextEditor?.document;
      if (!eligible(doc)) {
        vscode.window.showInformationMessage('ConfigWard: open a supported configuration or instruction file.');
        return;
      }
      const count = inspectDocument(doc);
      vscode.window.showInformationMessage(count === null
        ? 'ConfigWard is disabled for this file.'
        : 'ConfigWard: '+count+' finding(s). A clean result is not a security guarantee.');
    }),
    {dispose() { for (const timer of timers.values()) clearTimeout(timer); timers.clear(); }}
  );
  for (const doc of vscode.workspace.textDocuments) inspectDocument(doc);
}

module.exports = {activate};
