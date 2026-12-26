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

// Local migration-boundary preflight; intentionally not conversion or equivalence.
const migrationMessages = Object.freeze({
  UNREADABLE_OR_AMBIGUOUS_INPUT: 'Use an unambiguous editor JSONC and native Copilot JSON pair; remove possible credentials first.',
  EMPTY_SCOPE: 'No servers to review. Choose the intended redacted files.',
  EDITOR_ROOT_SANDBOX: 'Editor root sandbox rules need explicit review in the destination harness.',
  EDITOR_ROOT_INPUT_DEFINITIONS: 'Editor input prompts do not transfer as native Copilot prompts.',
  UNKNOWN_EDITOR_ROOT: 'Other editor root settings need manual review.',
  UNKNOWN_NATIVE_ROOT: 'Other native root settings need manual review.',
  SERVER_SET_CHANGED: 'The exact server-name sets differ; inspect locally before replacing anything.',
  UNKNOWN_EDITOR_SERVER_OPTION: 'An editor server option is outside this preflight subset.',
  UNKNOWN_NATIVE_SERVER_OPTION: 'A native server option is outside this preflight subset.',
  EDITOR_SERVER_SANDBOX: 'Per-server editor sandbox settings do not automatically carry over.',
  EDITOR_ENV_FILE: 'An editor environment file needs manual destination-host review.',
  EDITOR_DEV_OPTIONS: 'Editor development controls are not portable.',
  EDITOR_OAUTH_SETTINGS: 'Review editor OAuth settings with the destination authentication flow.',
  NATIVE_OAUTH_REVIEW: 'Review the native OAuth client setting and authentication separately.',
  NATIVE_TOOL_SCOPE_REVIEW: 'Review the selected native tools and tool approvals; they are not equivalent by default.',
  WORKING_DIRECTORY_REVIEW: 'Verify the working directory on the destination execution host.',
  LEGACY_SSE_REVIEW: 'Review support for the legacy SSE transport in the destination.',
  EDITOR_INPUT_OR_COMMAND_REFERENCE: 'Input/command references require manual review; do not resolve or copy secrets.',
  HOST_ENVIRONMENT_REFERENCE: 'A variable reference needs an approved environment on the destination host.',
  EDITOR_CONTEXT_REFERENCE: 'An editor-specific context reference needs manual review.',
  OTHER_VARIABLE_REFERENCE: 'An unrecognized variable reference needs manual review.',
  ENV_OR_HEADER_REVIEW: 'Check environment/header values locally; this report cannot determine credential or authorization equivalence.',
  STRUCTURE_REVIEW: 'A selected input has structural findings or an ambiguous transport; inspect it locally.'
});
function inspectCopilotMigration(editorRaw, nativeRaw) {
  const flags = [];
  const add = (code, side = 'pair') => {
    if (!flags.some(f => f.code === code && f.side === side)) flags.push({code, side, message:migrationMessages[code]});
  };
  const finish = status => ({status, flags, runtime_assessed:false, migration_approved:false,
    notice:'Static boundary flags only. No configuration is converted, rewritten, resolved, activated, uploaded or executed. No known flags does not establish migration compatibility or security.'});
  const block = () => { add('UNREADABLE_OR_AMBIGUOUS_INPUT'); return finish('blocked'); };
  let editor, native;
  try {
    for (const raw of [editorRaw, nativeRaw]) {
      if (typeof raw !== 'string' || new TextEncoder().encode(raw).length > 1000000 || secret.test(raw)) return block();
    }
    editor = parseJSON(normalizeJSONC(editorRaw.replace(/^\uFEFF/, '')));
    native = parseJSON(nativeRaw.replace(/^\uFEFF/, ''));
    for (const [config, root] of [[editor,'servers'],[native,'mcpServers']]) {
      if (!object(config) || !Object.hasOwn(config,root) || !object(config[root]) || Object.keys(config[root]).length > 256 ||
          ['servers','mcpServers','mcp_servers'].some(key => key !== root && Object.hasOwn(config,key)) ||
          Object.values(config[root]).some(entry => !object(entry))) return block();
      // Recognizable credentials may be encoded with JSON escape sequences.
      // Inspect decoded keys/strings without including them in the report.
      const pending=[config];
      while (pending.length) {
        const value=pending.pop();
        if (typeof value === 'string') { if (secret.test(value)) return block(); }
        else if (Array.isArray(value)) { for (const item of value) pending.push(item); }
        else if (object(value)) { for (const [key,item] of Object.entries(value)) { if (secret.test(key)) return block(); pending.push(item); } }
      }
    }
  } catch { return block(); }
  const editorKeys = new Set(['type','command','args','cwd','env','envFile','dev','sandboxEnabled','sandbox','url','headers','oauth']);
  const nativeKeys = new Set(['type','command','args','env','cwd','url','headers','tools','oauthClientId']);
  const context = new Set(['workspaceFolder','workspaceFolderBasename','file','fileWorkspaceFolder','relativeFile','relativeFileDirname','fileBasename','fileBasenameNoExtension','fileDirname','fileExtname','cwd','userHome','lineNumber','selectedText','execPath','pathSeparator','/']);
  if (Object.hasOwn(editor,'sandbox')) add('EDITOR_ROOT_SANDBOX','editor');
  if (Object.hasOwn(editor,'inputs')) add('EDITOR_ROOT_INPUT_DEFINITIONS','editor');
  if (Object.keys(editor).some(k => !['servers','inputs','sandbox'].includes(k))) add('UNKNOWN_EDITOR_ROOT','editor');
  if (Object.keys(native).some(k => k !== 'mcpServers')) add('UNKNOWN_NATIVE_ROOT','native');
  const left = Object.keys(editor.servers), right = Object.keys(native.mcpServers);
  if (!left.length && !right.length) add('EMPTY_SCOPE');
  if (left.length !== right.length || left.some(k => !Object.hasOwn(native.mcpServers,k))) add('SERVER_SET_CHANGED');
  for (const [side, servers, allowed] of [['editor',editor.servers,editorKeys],['native',native.mcpServers,nativeKeys]]) {
    for (const entry of Object.values(servers)) {
      if (Object.keys(entry).some(k => !allowed.has(k))) add(side === 'editor' ? 'UNKNOWN_EDITOR_SERVER_OPTION' : 'UNKNOWN_NATIVE_SERVER_OPTION',side);
      if ('sandbox' in entry || 'sandboxEnabled' in entry) add('EDITOR_SERVER_SANDBOX',side);
      if ('envFile' in entry) add('EDITOR_ENV_FILE',side);
      if ('dev' in entry) add('EDITOR_DEV_OPTIONS',side);
      if ('oauth' in entry) add('EDITOR_OAUTH_SETTINGS',side);
      if ('oauthClientId' in entry) add('NATIVE_OAUTH_REVIEW',side);
      if ('tools' in entry) add('NATIVE_TOOL_SCOPE_REVIEW',side);
      if ('cwd' in entry) add('WORKING_DIRECTORY_REVIEW',side);
      if (entry.type === 'sse') add('LEGACY_SSE_REVIEW',side);
      if (['env','headers'].some(k => object(entry[k]) && Object.keys(entry[k]).length)) add('ENV_OR_HEADER_REVIEW',side);
      const stack=[entry];
      while (stack.length) {
        const value=stack.pop();
        if (typeof value === 'string') {
          const refs=[...value.matchAll(/\$\{([^{}]+)\}/g)].map(x=>x[1]);
          if (value.includes('${') && !refs.length) add('OTHER_VARIABLE_REFERENCE',side);
          for (const ref of refs) {
            if (/^(input|command):/.test(ref)) add('EDITOR_INPUT_OR_COMMAND_REFERENCE',side);
            else if (side==='editor' && ref.startsWith('env:')) add('HOST_ENVIRONMENT_REFERENCE',side);
            else if (side==='editor' && (context.has(ref) || /^(workspaceFolder|config):/.test(ref))) add('EDITOR_CONTEXT_REFERENCE',side);
            else if (side==='native' && /^[A-Za-z_][A-Za-z0-9_]*(?::-[^{}]*)?$/.test(ref)) add('HOST_ENVIRONMENT_REFERENCE',side);
            else if (side==='native' && /^(env|config):/.test(ref)) add('EDITOR_CONTEXT_REFERENCE',side);
            else add('OTHER_VARIABLE_REFERENCE',side);
          }
        } else if (Array.isArray(value)) { for (const item of value) stack.push(item); }
        else if (object(value)) { for (const item of Object.values(value)) stack.push(item); }
      }
    }
  }
  for (const [side, raw, jsonc] of [['editor',editorRaw,true],['native',nativeRaw,false]]) {
    if (inspect(raw,{jsonc}).length) add('STRUCTURE_REVIEW',side);
  }
  return finish(flags.length ? 'manual-review-required' : 'no-known-boundary-flag');
}

function mountCopilotMigration(doc) {
  const $ = id => doc.getElementById('copilot-'+id);
  const editor=$('editor'), native=$('native'), output=$('output'), run=$('run'), sample=$('sample'), clear=$('clear');
  if (![editor,native,output,run,sample,clear].every(Boolean)) return;
  const wipe = () => { editor.value=''; native.value=''; };
  const stale = () => { output.textContent='Inputs changed. Run a fresh boundary review.'; };
  editor.addEventListener('input',stale);native.addEventListener('input',stale);
  clear.addEventListener('click',()=>{wipe();output.textContent='Inputs and result cleared.';});
  sample.addEventListener('click',()=>{
    editor.value=JSON.stringify({servers:{sample:{type:'stdio',command:'example-placeholder',args:[]}},sandbox:{filesystem:{allowWrite:['${workspaceFolder}']}}},null,2);
    native.value=JSON.stringify({mcpServers:{sample:{type:'stdio',command:'example-placeholder',args:[],tools:['*']}}},null,2);
    stale();
  });
  run.addEventListener('click',()=>{
    let r;
    try { r=inspectCopilotMigration(editor.value,native.value); }
    catch { r={status:'blocked',flags:[{code:'UNREADABLE_OR_AMBIGUOUS_INPUT',side:'pair',message:migrationMessages.UNREADABLE_OR_AMBIGUOUS_INPUT}],notice:'Review could not complete. No migration assessment was made.'}; }
    finally { wipe(); }
    output.textContent=r.status+'\n\n'+(r.flags.map(f=>f.code+' ('+f.side+') — '+f.message).join('\n\n')||'No known boundary flags in this limited review.')+'\n\n'+r.notice+'\nRaw inputs cleared.';
  });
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
  mountCopilotMigration(document);
}
if (typeof module !== 'undefined') module.exports = {inspect, inspectCopilotMigration, mountCopilotMigration};
