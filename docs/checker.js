'use strict';

// Shared by the browser and the VS Code extension.
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const text = value => typeof value === 'string' && value.trim().length > 0;
const secret = /-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----|\b(?:ghp_|github_pat_|sk-ant-|sk-proj-)[A-Za-z0-9_-]{20,}/;
const whitespace = char => char !== undefined && ' \t\r\n'.includes(char);

class ParseFinding extends Error {
  constructor(code, message, line = 0) {
    super(message);
    this.code = code;
    this.line = line;
  }
}

function lineAt(raw, offset) {
  let line = 1;
  for (let i = 0; i < offset; i++) if (raw[i] === '\n') line++;
  return line;
}

function normalizeJSONC(raw) {
  const chars = raw.split('');
  let inString = false;
  for (let i = 0; i < raw.length; i++) {
    const char = raw[i];
    if (inString) {
      if (char === '\\') i++;
      else if (char === '"') inString = false;
    } else if (char === '"') {
      inString = true;
    } else if (raw.startsWith('//', i)) {
      while (i < raw.length && raw[i] !== '\r' && raw[i] !== '\n') chars[i++] = ' ';
      i--;
    } else if (raw.startsWith('/*', i)) {
      const end = raw.indexOf('*/', i + 2);
      if (end < 0) throw new ParseFinding('SYNTAX', 'Unterminated JSONC block comment.', lineAt(raw, i));
      for (; i < end + 2; i++) {
        if (raw[i] !== '\r' && raw[i] !== '\n') chars[i] = ' ';
      }
      i--;
    }
  }

  inString = false;
  let previous = '';
  for (let i = 0; i < chars.length; i++) {
    const char = chars[i];
    if (inString) {
      if (char === '\\') i++;
      else if (char === '"') { inString = false; previous = '"'; }
    } else if (char === '"') {
      inString = true;
    } else if (!whitespace(char)) {
      if (char === ',' && previous && !'[{,:'.includes(previous)) {
        let next = i + 1;
        while (whitespace(chars[next])) next++;
        if (chars[next] === ']' || chars[next] === '}') chars[i] = ' ';
      }
      previous = char;
    }
  }
  return chars.join('');
}

function parseJSON(raw) {
  // Inspect decoded object keys without exposing key text or values.
  const scopes = [];
  for (let i = 0; i < raw.length; i++) {
    const char = raw[i];
    if (char === '{' || char === '[') {
      scopes.push(char === '{' ? new Set() : null);
      if (scopes.length > 128)
        throw new ParseFinding('SYNTAX', 'JSON nesting exceeds inspection limit.', lineAt(raw, i));
    } else if (char === '}' || char === ']') {
      scopes.pop();
    } else if (char === '"') {
      const start = i;
      for (i++; i < raw.length; i++) {
        if (raw[i] === '\\') i++;
        else if (raw[i] === '"') break;
      }
      if (i >= raw.length) throw new ParseFinding('SYNTAX', 'Unterminated JSON string.', lineAt(raw, start));
      const scope = scopes.at(-1);
      if (scope instanceof Set) {
        let next = i + 1;
        while (whitespace(raw[next])) next++;
        if (raw[next] === ':') {
          let key;
          try { key = JSON.parse(raw.slice(start, i + 1)); }
          catch { throw new ParseFinding('SYNTAX', 'Invalid JSON object key.', lineAt(raw, start)); }
          if (scope.has(key))
            throw new ParseFinding('JSON_DUPLICATE_KEY', 'Repeated JSON object key; remove the ambiguity.', lineAt(raw, start));
          scope.add(key);
        }
      }
    }
  }
  try { return JSON.parse(raw); }
  catch {
    // Native parser messages may quote input and differ by engine.
    throw new ParseFinding('SYNTAX', 'Invalid JSON configuration.');
  }
}

function inspect(raw, {jsonc = false, optionalMapping = false} = {}) {
  const findings = [];
  const add = (code, message, level = 'error', line = 0) => findings.push({code, message, level, line});
  if (new TextEncoder().encode(raw).length > 1000000) {
    add('SIZE', 'Input exceeds inspection limit.', 'warning');
    return findings;
  }
  raw = raw.replace(/^\uFEFF/, '');
  if (!raw.trim()) { add('EMPTY', 'Configuration is empty.'); return findings; }
  raw.split(/\r?\n/).forEach((line, i) => {
    if (secret.test(line)) add('SECRET', 'Possible embedded credential on line '+(i+1)+'. Review and rotate if real.', 'error', i+1);
  });

  let config;
  try { config = parseJSON(jsonc ? normalizeJSONC(raw) : raw); }
  catch (error) {
    if (error instanceof ParseFinding) add(error.code, error.message, 'error', error.line);
    else add('SYNTAX', 'Could not parse JSON configuration.');
    return findings;
  }
  if (!object(config)) { add('OBJECT', 'Expected a configuration object.'); return findings; }
  if (Object.hasOwn(config, 'mcpServers') && Object.hasOwn(config, 'servers')) {
    add('SERVER_MAP_CONFLICT', 'Multiple MCP server mappings; choose the intended client format.');
    return findings;
  }
  const key = Object.hasOwn(config, 'mcpServers') ? 'mcpServers' : Object.hasOwn(config, 'servers') ? 'servers' : null;
  if (key === null && optionalMapping) return findings;
  const servers = key === null ? undefined : config[key];
  if (!object(servers)) {
    add('SERVERS', 'No supported MCP server mapping found.', 'warning');
    return findings;
  }
  for (const server of Object.values(servers)) {
    if (!object(server)) { add('ENTRY', 'MCP server entry must be an object.'); continue; }
    const keys = ['command', 'url', 'httpUrl'];
    const invalid = keys.filter(k => Object.hasOwn(server, k) && !text(server[k]));
    for (const k of invalid) add('TRANSPORT_VALUE', 'MCP '+k+' must be a nonempty string.');
    const count = keys.filter(k => text(server[k])).length;
    if (!count && !invalid.length) add('TRANSPORT', 'No recognized command or URL.', 'warning');
    if (Object.hasOwn(server, 'args') && (!Array.isArray(server.args) || !server.args.every(a => typeof a === 'string')))
      add('ARGS', 'MCP args must be an array of strings.');
    for (const k of ['env', 'headers', 'http_headers']) {
      if (Object.hasOwn(server, k) && !object(server[k])) add('MAPPING', 'MCP '+k+' must be an object.');
    }
    if (count > 1) add('MULTI_TRANSPORT', 'Multiple transports defined.', 'warning');
  }
  return findings;
}

if (typeof document !== 'undefined') {
  const input = document.getElementById('input'), out = document.getElementById('output');
  const mode = document.getElementById('checker-jsonc');
  function run() {
    const findings = inspect(input.value, {jsonc:mode.checked});
    const errors = findings.filter(x => x.level === 'error').length;
    out.textContent = errors+' error(s) / '+(findings.length-errors)+' warning(s)\n\n'+
      (findings.map(x => x.level.toUpperCase()+' '+x.code+(x.line ? ' [line '+x.line+']' : '')+' — '+x.message).join('\n\n') ||
       'No issues found by these limited checks.');
  }
  function sample() {
    input.value = JSON.stringify({mcpServers:{local:{command:'example-tool',args:['--demo']},incomplete:{args:[42],env:[]}}},null,2);
    run();
  }
  document.getElementById('run').addEventListener('click',run);
  document.getElementById('sample').addEventListener('click',sample);
  input.addEventListener('input',()=>{out.textContent='Configuration changed. Run checks again.';});
  mode.addEventListener('change',()=>{out.textContent='Mode changed. Run checks again.';});
  sample();
}
if (typeof module !== 'undefined') module.exports = {inspect};
