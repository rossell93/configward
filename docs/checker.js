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
  for (let i = 0; i < offset; i++) {
    if (raw[i] === '\n' || (raw[i] === '\r' && raw[i+1] !== '\n')) line++;
  }
  return line;
}

// Index physical line starts once for all entry locations. A binary search
// avoids rescanning the original input separately for every server.
function lineLookup(raw) {
  const starts = [0];
  for (let i = 0; i < raw.length; i++) {
    if (raw[i] === '\r') {
      if (raw[i+1] === '\n') i++;
      starts.push(i+1);
    } else if (raw[i] === '\n') starts.push(i+1);
  }
  return offset => {
    if (offset === undefined) return 0;
    let low = 0, high = starts.length;
    while (low+1 < high) {
      const mid = Math.floor((low+high)/2);
      if (starts[mid] <= offset) low = mid;
      else high = mid;
    }
    return low+1;
  };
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

function parseJSON(raw, onDecodedCredential = null, onServerKey = null) {
  // Inspect decoded object keys without exposing key text or values.
  const scopes = [];
  // Associate only direct root server-map objects with their key offsets.
  // Keep decoded names in Maps, never in the returned diagnostics.
  const mapStarts = new Map(), serverScopes = new WeakMap();
  for (let i = 0; i < raw.length; i++) {
    const char = raw[i];
    if (char === '{' || char === '[') {
      const scope = char === '{' ? new Set() : null;
      scopes.push(scope);
      if (scope && mapStarts.has(i)) serverScopes.set(scope, mapStarts.get(i));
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
      if (onDecodedCredential) {
        const token = raw.slice(start, i + 1);
        if (token.includes('\\') && !secret.test(token)) {
          try {
            if (secret.test(JSON.parse(token))) onDecodedCredential(start);
          } catch { /* The full parse below reports malformed JSON without echoing input. */ }
        }
      }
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
          if (onServerKey) {
            if (scopes.length === 1 && (key === 'mcpServers' || key === 'servers')) {
              let valueStart = next + 1;
              while (whitespace(raw[valueStart])) valueStart++;
              if (raw[valueStart] === '{') mapStarts.set(valueStart, key);
            }
            if (serverScopes.has(scope)) onServerKey(serverScopes.get(scope), key, start);
          }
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
  const locate = lineLookup(raw), secretLines = new Set(), decodedLines = new Set();
  raw.split(/\r\n|\n|\r/).forEach((line, i) => {
    if (secret.test(line)) {
      secretLines.add(i+1);
      add('SECRET', 'Possible embedded credential on line '+(i+1)+'. Review and rotate if real.', 'error', i+1);
    }
  });

  let config;
  const serverOffsets = new Map([['mcpServers', new Map()], ['servers', new Map()]]);
  try {
    config = parseJSON(jsonc ? normalizeJSONC(raw) : raw,
      offset => { decodedLines.add(locate(offset)); },
      (mapping, name, offset) => { serverOffsets.get(mapping).set(name, offset); });
  }
  catch (error) {
    if (error instanceof ParseFinding) add(error.code, error.message, 'error', error.line);
    else add('SYNTAX', 'Could not parse JSON configuration.');
    return findings;
  }
  // Only report decoded markers after a valid full parse. The line index
  // and Sets keep each line unique without searching accumulated findings.
  for (const line of decodedLines) {
    if (!secretLines.has(line))
      add('SECRET', 'Possible embedded credential in a decoded JSON string on line '+line+'. Review and rotate if real.', 'error', line);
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
  // JSONC with the editor-managed servers root only, just like the
  // Python scanner's .vscode/mcp.json scope. These are shape checks.
  const isVSCode = jsonc && key === 'servers';
  function checkSandbox(entry, report = add) {
    if (!Object.hasOwn(entry, 'sandbox')) return;
    const sandbox = entry.sandbox;
    if (!object(sandbox)) {
      report('VSCODE_SANDBOX_TYPE', 'VS Code MCP sandbox must be an object.');
      return;
    }
    const fields = {
      filesystem: ['allowWrite','denyRead','denyWrite'],
      network: ['allowedDomains','deniedDomains']
    };
    for (const [section,names] of Object.entries(fields)) {
      if (!Object.hasOwn(sandbox, section)) continue;
      const group = sandbox[section];
      if (!object(group)) {
        report('VSCODE_SANDBOX_TYPE', 'VS Code MCP sandbox.'+section+' must be an object.');
        continue;
      }
      for (const field of names) {
        if (Object.hasOwn(group,field) && (!Array.isArray(group[field]) ||
            !group[field].every(value => typeof value === 'string')))
          report('VSCODE_SANDBOX_TYPE','VS Code MCP sandbox.'+section+'.'+field+' must be an array of strings.');
      }
    }
  }
  if (isVSCode) checkSandbox(config);
  const offsets = serverOffsets.get(key);
  for (const [name, server] of Object.entries(servers)) {
    const line = locate(offsets.get(name));
    const atEntry = (code, message, level = 'error') => add(code, message, level, line);
    if (!object(server)) { atEntry('ENTRY', 'MCP server entry must be an object.'); continue; }
    if (isVSCode) {
      if (Object.hasOwn(server,'sandboxEnabled') && typeof server.sandboxEnabled !== 'boolean')
        atEntry('VSCODE_SANDBOX_TYPE','VS Code MCP sandboxEnabled must be a boolean.');
      checkSandbox(server, atEntry);
    }
    const keys = ['command', 'url', 'httpUrl'];
    const invalid = keys.filter(k => Object.hasOwn(server, k) && !text(server[k]));
    for (const k of invalid) atEntry('TRANSPORT_VALUE', 'MCP '+k+' must be a nonempty string.');
    const count = keys.filter(k => text(server[k])).length;
    if (!count && !invalid.length) atEntry('TRANSPORT', 'No recognized command or URL.', 'warning');
    if (Object.hasOwn(server, 'args') && (!Array.isArray(server.args) || !server.args.every(a => typeof a === 'string')))
      atEntry('ARGS', 'MCP args must be an array of strings.');
    for (const k of ['env', 'headers', 'http_headers']) {
      if (Object.hasOwn(server, k) && !object(server[k])) atEntry('MAPPING', 'MCP '+k+' must be an object.');
    }
    if (count > 1) atEntry('MULTI_TRANSPORT', 'Multiple transports defined.', 'warning');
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
  LITERAL_PAIR_UNASSESSED: 'A shared server has unsupported, ambiguous or nonliteral selected fields; inspect it locally.',
  LITERAL_TRANSPORT_CHANGED: 'A shared server declares a different supported transport; review it locally.',
  LITERAL_COMMAND_CHANGED: 'A shared stdio server declares a different literal command; review it locally.',
  LITERAL_ARGUMENTS_CHANGED: 'A shared stdio server declares different ordered arguments or argument-field presence; review it locally.',
  LITERAL_URL_CHANGED: 'A shared HTTP server declares a different literal URL; review it locally.',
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
// Compare only an explicitly declared, simple transport's literal fields.
// This is not a provider schema validator or effective-setting comparison.
const migrationLiteralString = value => typeof value === 'string' &&
  !value.includes('${') && !/[\u0000-\u001f\u007f\uD800-\uDFFF]/u.test(value);
function migrationLiteralHttp(value) {
  if (!text(value) || !migrationLiteralString(value) ||
      !/^https?:\/\//i.test(value) || /[\s\\?#]/u.test(value)) return false;
  const authority = value.slice(value.indexOf('://')+3).split('/',1)[0];
  if (!authority || authority.includes('@')) return false;
  try {
    const parsed = new URL(value); // Local syntax check; never compare normalized URLs.
    return Boolean(parsed.hostname) && !parsed.username && !parsed.password &&
      ['http:', 'https:'].includes(parsed.protocol);
  } catch { return false; }
}
function migrationLiteralDefinition(entry) {
  const has = key => Object.hasOwn(entry, key);
  if (!has('type') || has('httpUrl') || has('command') === has('url')) return null;
  if (entry.type === 'stdio' && has('command') && text(entry.command) &&
      migrationLiteralString(entry.command)) {
    if (has('args') && (!Array.isArray(entry.args) || !entry.args.every(migrationLiteralString))) return null;
    // null means the argument field was omitted; do not infer a runtime default.
    return {type:'stdio', command:entry.command, args:has('args') ? entry.args : null};
  }
  if (entry.type === 'http' && has('url') && !has('args') && migrationLiteralHttp(entry.url))
    return {type:'http', url:entry.url};
  return null;
}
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
  // Same-name own-property pairs only. Report fixed difference categories,
  // never names, literal values, policy equivalence or a match verdict.
  for (const name of left) {
    if (!Object.hasOwn(native.mcpServers,name)) continue;
    const a = migrationLiteralDefinition(editor.servers[name]);
    const b = migrationLiteralDefinition(native.mcpServers[name]);
    if (!a || !b) { add('LITERAL_PAIR_UNASSESSED'); continue; }
    if (a.type !== b.type) { add('LITERAL_TRANSPORT_CHANGED'); continue; }
    if (a.type === 'http') {
      if (a.url !== b.url) add('LITERAL_URL_CHANGED');
      continue;
    }
    if (a.command !== b.command) add('LITERAL_COMMAND_CHANGED');
    if ((a.args === null) !== (b.args === null) ||
        (a.args !== null && b.args !== null &&
         (a.args.length !== b.args.length || a.args.some((arg,i) => arg !== b.args[i]))))
      add('LITERAL_ARGUMENTS_CHANGED');
  }
  for (const [side, raw, jsonc] of [['editor',editorRaw,true],['native',nativeRaw,false]]) {
    if (inspect(raw,{jsonc}).length) add('STRUCTURE_REVIEW',side);
  }
  return finish(flags.length ? 'manual-review-required' : 'no-known-boundary-flag');
}

const publicAuthMessages = {
  INVALID_INPUT:'Select bounded, unambiguous strict MCP JSON without possible credentials.',
  POSSIBLE_CREDENTIAL:'A recognizable credential or credential-valued field requires local review. Use a redacted copy.',
  SCHEMA_MARKER_REVIEW:'Check the documented Agent Plugins MCP schema marker.',
  ROOT_FIELDS_REVIEW:'Review other root settings outside this preflight subset.',
  SERVER_FIELDS_REVIEW:'Review other server or extension settings outside this subset.',
  EXTENSION_REVIEW:'Review the OpenAI extension object.',
  OUTSIDE_FIXED_REMOTE_SCOPE:'This entry is outside public fixed-remote MCP submission scope; review the applicable private, desktop, local or template requirements separately.',
  SERVER_HTTPS_URL_REQUIRED:'Review the fixed remote server URL: absolute HTTPS, without credentials or fragments.',
  AUTH_OBJECT_REQUIRED:'Review the explicit OpenAI authentication declaration.',
  PUBLIC_AUTH_TYPE_REVIEW:'For public fixed-remote submissions, review the documented none, OAuth or mixed authentication types. Private/fixed-key uses have different rules.',
  AUTH_FIELDS_REVIEW:'Review authentication fields outside this preflight subset.',
  NONE_AUTH_FIELDS_REVIEW:'Review additional authentication fields on a no-sign-in declaration.',
  REQUIRED_OAUTH_HTTPS_ENDPOINT:'Review required absolute HTTPS authorization and token endpoints without credentials or fragments.',
  OAUTH_HTTPS_ENDPOINT_REVIEW:'Review optional OAuth or identity endpoints: absolute HTTPS without credentials or fragments.',
  CLIENT_MODE_REQUIRED:'Review the documented OAuth client identification mode.',
  PROVIDED_CLIENT_ID_REQUIRED:'A provided OAuth client requires its registered client ID.',
  PROVIDED_CLIENT_FIELDS_REVIEW:'Review additional registered-client fields outside this subset.',
  CLIENT_AUTH_METHOD_REVIEW:'Review the documented token-endpoint client authentication method.',
  AUTOMATIC_CLIENT_FIELDS_REVIEW:'For automatic client registration or metadata, review extra client fields.',
  DCR_REGISTRATION_URL_REQUIRED:'Dynamic client registration requires its HTTPS registration endpoint.',
  OIDC_FLAG_REVIEW:'Review the optional identity enablement flag type.',
  RESOURCE_REVIEW:'Review the optional resource identifier.',
  SCOPE_FORMAT_REVIEW:'Review optional scope arrays; each supplied scope must be a nonblank string.'
};
function inspectPublicPluginAuth(raw) {
  const flags=[];const add=code=>{if(!flags.some(f=>f.code===code)) flags.push({code,message:publicAuthMessages[code]});};
  const finish=status=>({status,flags,runtime_assessed:false,submission_approved:false,schema_certified:false,
    notice:'Static public fixed-remote authentication preflight only. No configuration is sent, rewritten, resolved, activated, submitted or executed. No known flags does not establish schema compliance, security, endpoint reachability or directory approval.'});
  const block=code=>{add(code);return finish('blocked');};
  const schema='https://agent-plugins.org/schemas/1.0.0/mcp.schema.json';
  const endpointKeys=['authorizationUrl','tokenUrl','registrationUrl','authorizationServerBase','oidcConfigurationUrl','oidcUserinfoEndpoint'];
  const authKeys=new Set([...endpointKeys,'type','client','resource','baseScopes','defaultScopes','oidcEnabled','oidcScopesSupported']);
  const sensitive=new Set(['clientsecret','client_secret','privatekey','private_key','accesstoken','access_token','refreshtoken','refresh_token','apikey','api_key','token']);
  const unknown=(obj,allowed)=>Object.keys(obj).some(k=>!allowed.includes(k));
  const httpsUrl=value=>{
    if(typeof value!=='string'||!/^https:\/\/[^/?#]+/i.test(value)||/[\s\p{C}\\#]/u.test(value)||/^https:\/\/[^/?#]*@/i.test(value))return false;
    try{const u=new URL(value);return u.protocol==='https:'&&!!u.hostname&&!u.username&&!u.password&&!u.hash;}catch{return false;}
  };
  let input;
  try {
    if(typeof raw!=='string'||new TextEncoder().encode(raw).length>1000000||secret.test(raw))return block('INVALID_INPUT');
    input=parseJSON(raw.replace(/^\uFEFF/,''));
    if(!object(input)||!Object.hasOwn(input,'mcpServers')||!object(input.mcpServers)||!Object.keys(input.mcpServers).length||Object.keys(input.mcpServers).length>256||Object.values(input.mcpServers).some(e=>!object(e)))return block('INVALID_INPUT');
    const pending=[input];while(pending.length){const value=pending.pop();if(typeof value==='string'){if(secret.test(value))return block('POSSIBLE_CREDENTIAL');}else if(Array.isArray(value)){for(const item of value)pending.push(item);}else if(object(value)){for(const [k,item] of Object.entries(value)){if(secret.test(k)||(sensitive.has(k.toLowerCase())&&typeof item==='string'&&item.trim()))return block('POSSIBLE_CREDENTIAL');pending.push(item);}}}
  }catch{return block('INVALID_INPUT');}
  if(input.$schema!==schema)add('SCHEMA_MARKER_REVIEW');
  if(unknown(input,['$schema','mcpServers']))add('ROOT_FIELDS_REVIEW');
  for(const entry of Object.values(input.mcpServers)){
    const ex=Object.hasOwn(entry,'extensions')?entry.extensions:{};const oa=object(ex)&&Object.hasOwn(ex,'com.openai')?ex['com.openai']:{};
    if(!object(ex)||!object(oa)){add('EXTENSION_REVIEW');continue;}
    if(unknown(entry,['type','url','extensions'])||unknown(ex,['com.openai'])||unknown(oa,['auth','urlTemplates']))add('SERVER_FIELDS_REVIEW');
    if(Object.hasOwn(oa,'urlTemplates')||entry.type!=='streamable-http'||Object.hasOwn(entry,'command')){add('OUTSIDE_FIXED_REMOTE_SCOPE');continue;}
    if(!httpsUrl(entry.url))add('SERVER_HTTPS_URL_REQUIRED');
    if(!Object.hasOwn(oa,'auth')||!object(oa.auth)){add('AUTH_OBJECT_REQUIRED');continue;}
    const a=oa.auth;
    if(!['none','oauth','mixed'].includes(a.type)){add('PUBLIC_AUTH_TYPE_REVIEW');continue;}
    if(Object.keys(a).some(k=>!authKeys.has(k)))add('AUTH_FIELDS_REVIEW');
    if(a.type==='none'){if(unknown(a,['type']))add('NONE_AUTH_FIELDS_REVIEW');continue;}
    if(!httpsUrl(a.authorizationUrl)||!httpsUrl(a.tokenUrl))add('REQUIRED_OAUTH_HTTPS_ENDPOINT');
    if(endpointKeys.some(k=>Object.hasOwn(a,k)&&!httpsUrl(a[k])))add('OAUTH_HTTPS_ENDPOINT_REVIEW');
    const c=a.client,mode=object(c)?c.mode:undefined;
    if(!['provided','dcr','cimd'].includes(mode))add('CLIENT_MODE_REQUIRED');
    else if(mode==='provided'){
      if(unknown(c,['mode','clientId','tokenEndpointAuthMethod']))add('PROVIDED_CLIENT_FIELDS_REVIEW');
      if(!text(c.clientId))add('PROVIDED_CLIENT_ID_REQUIRED');
      if(Object.hasOwn(c,'tokenEndpointAuthMethod')&&!['none','client_secret_basic','client_secret_post','private_key_jwt'].includes(c.tokenEndpointAuthMethod))add('CLIENT_AUTH_METHOD_REVIEW');
    }else{
      if(unknown(c,['mode']))add('AUTOMATIC_CLIENT_FIELDS_REVIEW');
      if(mode==='dcr'&&!httpsUrl(a.registrationUrl))add('DCR_REGISTRATION_URL_REQUIRED');
    }
    if(Object.hasOwn(a,'oidcEnabled')&&typeof a.oidcEnabled!=='boolean')add('OIDC_FLAG_REVIEW');
    if(Object.hasOwn(a,'resource')&&!text(a.resource))add('RESOURCE_REVIEW');
    if(['baseScopes','defaultScopes','oidcScopesSupported'].some(k=>Object.hasOwn(a,k)&&(!Array.isArray(a[k])||a[k].some(s=>!text(s)))))add('SCOPE_FORMAT_REVIEW');
  }
  return finish(flags.length?'manual-review-required':'no-known-flags');
}

function mountPublicPluginAuth(doc) {
  const $=id=>doc.getElementById('public-plugin-'+id);
  const input=$('input'),output=$('output'),run=$('run'),sample=$('sample'),clear=$('clear');
  if(![input,output,run,sample,clear].every(Boolean))return;
  const stale=()=>{output.textContent='Input changed. Run a fresh public fixed-remote review.';};
  input.addEventListener('input',stale);
  clear.addEventListener('click',()=>{input.value='';output.textContent='Input and result cleared.';});
  sample.addEventListener('click',()=>{
    input.value=JSON.stringify({$schema:'https://agent-plugins.org/schemas/1.0.0/mcp.schema.json',mcpServers:{sample:{type:'streamable-http',url:'https://example.invalid/mcp',extensions:{'com.openai':{auth:{type:'oauth',authorizationUrl:'https://example.invalid/auth',tokenUrl:'https://example.invalid/token',client:{mode:'dcr'}}}}}}},null,2);stale();
  });
  run.addEventListener('click',()=>{
    let r;try{r=inspectPublicPluginAuth(input.value);}catch{r={status:'blocked',flags:[{code:'INVALID_INPUT',message:publicAuthMessages.INVALID_INPUT}],notice:'Review could not complete. No submission assessment was made.'};}finally{input.value='';}
    output.textContent=r.status+'\n\n'+(r.flags.map(f=>f.code+' — '+f.message).join('\n\n')||'No known flags in this limited subset.')+'\n\n'+r.notice;
  });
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
  mountPublicPluginAuth(document);
}
if (typeof module !== 'undefined') module.exports = {inspect, inspectCopilotMigration, mountCopilotMigration, inspectPublicPluginAuth, mountPublicPluginAuth};
