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
    findings = inspect(raw).map(f => {
      const match = f.code === 'SECRET' && / on line (\d+)/.exec(f.message);
      return {...f, line: match ? Number(match[1]) - 1 : 0};
    });
    // The Gemini MCP mapping is optional. Only parse again when the shared
    // checker has already successfully parsed a bounded, shallow JSON object.
    if (kind === 'gemini' && findings.some(f => f.code === 'SERVERS')) {
      const value = JSON.parse(raw);
      if (!Object.hasOwn(value,'mcpServers') && !Object.hasOwn(value,'servers')) {
        findings = findings.filter(f => f.code !== 'SERVERS');
      }
    }
    if (languageId === 'jsonc') {
      findings = findings.map(f => f.code === 'SYNTAX'
        ? {...f, code:'JSONC_LIMIT', level:'warning', message:'Strict JSON inspection could not complete. JSONC comments or trailing commas are not supported; consult the editor JSONC diagnostics.'}
        : f);
    }
  }
  if (findings.length > 100) {
    return [...findings.slice(0,100), {code:'FINDING_LIMIT',level:'warning',line:0,message:'More findings exist; editor display limited to 100.'}];
  }
  return findings;
}

module.exports = {classify, scan, MAX_BYTES, sizeFinding};
