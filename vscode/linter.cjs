'use strict';
const {inspect} = require('./checker.cjs');
const MAX_BYTES = 1000000;
const JSON_NAMES = new Set(['.mcp.json', 'mcp.json', 'mcp_config.json', 'mcp-config.json', 'claude_desktop_config.json']);
const INSTRUCTIONS = new Set(['AGENTS.md', 'CLAUDE.md', 'GEMINI.md', 'SKILL.md']);
const SECRET = /-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----|\b(?:ghp_|github_pat_|sk-ant-|sk-proj-)[A-Za-z0-9_-]{20,}/;

function classify(filePath) {
  const name = filePath.replace(/\\/g, '/').split('/').pop();
  const normalized = filePath.replace(/\\/g, '/');
  if (/(^|\/)\.gemini\/settings\.json$/.test(normalized)) return 'gemini';
  if (JSON_NAMES.has(name)) return 'mcp';
  if (INSTRUCTIONS.has(name)) return 'instruction';
  return null;
}

function sizeFinding() {
  return {code:'SIZE', message:'File exceeds the 1 MB inspection limit.', level:'warning', line:0};
}

function scan(filePath, raw, languageId = '') {
  const kind = classify(filePath);
  if (!kind) return [];
  if (Buffer.byteLength(raw, 'utf8') > MAX_BYTES) return [sizeFinding()];
  raw = raw.replace(/^\uFEFF/, '');
  let findings;
  if (kind === 'instruction') {
    findings = [];
    if (!raw.trim()) findings.push({code:'EMPTY', message:'Instruction file is empty.', level:'error', line:0});
    raw.split(/\r?\n/).forEach((line,i) => {
      if (SECRET.test(line)) findings.push({code:'SECRET', message:'Possible embedded credential. Review and rotate if real.', level:'error', line:i});
    });
  } else {
    // Only the known editor-managed path opts into JSONC automatically.
    const jsonc = /(^|\/)\.vscode\/mcp\.json$/.test(filePath.replace(/\\/g, '/'));
    findings = inspect(raw, {jsonc, optionalMapping:kind === 'gemini'})
      .map(f => ({...f, line:Math.max(0, (f.line || 1) - 1)}));
  }
  if (findings.length > 100) {
    return [...findings.slice(0,100), {code:'FINDING_LIMIT',level:'warning',line:0,message:'More findings exist; editor display limited to 100.'}];
  }
  return findings;
}

module.exports = {classify, scan, MAX_BYTES, sizeFinding};
