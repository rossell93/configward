/* Conservative browser MCP converter. No network, storage or server execution. */
(function () {
  'use strict';
  const own = (obj, key) => Object.hasOwn(obj, key);
  const object = x => x !== null && typeof x === 'object' && !Array.isArray(x);
  const secret = /-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----|\b(?:ghp_|github_pat_|sk-ant-|sk-proj-)[A-Za-z0-9_-]{20,}/;
  const namePattern = /^[A-Za-z0-9_-]+$/;
  function fail(message) { throw new Error(message); }

  function portableText(value, empty = false) {
    if (typeof value !== 'string' || (!empty && !value.trim()))
      fail('Expected a nonempty string, or a string argument.');
    for (const char of value) {
      const code = char.codePointAt(0);
      if (code < 32 || code === 127 || (code >= 0xD800 && code <= 0xDFFF))
        fail('Control characters or invalid Unicode are not supported.');
    }
    if (value.includes('$' + '{') || secret.test(value))
      fail('Variables or possible credentials require manual migration.');
    return value;
  }

  function strictJSON(raw) {
    // JSON.parse alone silently overwrites duplicate object keys. Inspect the
    // token stream too, comparing decoded keys separately for each object.
    const tokens = /"(?:\\[\s\S]|[^"\\])*"|[{}\[\]]/g;
    const stack = [];
    let token;
    while ((token = tokens.exec(raw)) !== null) {
      const value = token[0];
      if (value === '{' || value === '[') {
        stack.push(value === '{' ? new Set() : null);
        if (stack.length > 128) fail('JSON nesting exceeds the inspection limit.');
      } else if (value === '}' || value === ']') {
        stack.pop();
      } else if (stack.length && stack[stack.length - 1] instanceof Set) {
        let next = tokens.lastIndex;
        while (next < raw.length && /[ \t\r\n]/.test(raw[next])) next++;
        if (raw[next] === ':') {
          let key;
          try { key = JSON.parse(value); } catch { fail('Invalid JSON.'); }
          const seen = stack[stack.length - 1];
          if (seen.has(key)) fail('Repeated JSON object key; conversion refused.');
          seen.add(key);
        }
      }
    }
    try { return JSON.parse(raw); } catch { fail('Invalid strict JSON.'); }
  }

  function parseCodexSubset(raw) {
    // Deliberately not a general TOML parser: only bare MCP table names,
    // single-line basic strings/arrays of strings, blank lines and whole-line comments.
    const servers = Object.create(null);
    let active = null, rootSeen = false, tableSeen = false;
    const scalar = /^"(?:[^"\\\x00-\x1f]|\\(?:["\\bfnrt]|u[0-9A-Fa-f]{4}))*"$/;
    const array = /^\[\s*(?:"(?:[^"\\\x00-\x1f]|\\(?:["\\bfnrt]|u[0-9A-Fa-f]{4}))*"(?:\s*,\s*"(?:[^"\\\x00-\x1f]|\\(?:["\\bfnrt]|u[0-9A-Fa-f]{4}))*")*)?\s*\]$/;
    for (const rawLine of raw.split(/\r?\n/)) {
      if (/[\r\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/.test(rawLine))
        fail('Unsupported TOML control character.');
      const line = rawLine.replace(/^[ \t]+|[ \t]+$/g, '');
      if (!line || line.startsWith('#')) continue;
      if (line === '[mcp_servers]') {
        if (rootSeen || tableSeen) fail('Repeated or misplaced MCP root table.');
        rootSeen = true;
        active = null;
        continue;
      }
      const table = /^\[mcp_servers\.([A-Za-z0-9_-]+)\]$/.exec(line);
      if (table) {
        const name = table[1];
        if (own(servers, name)) fail('Repeated MCP server table.');
        active = Object.create(null);
        servers[name] = active;
        tableSeen = true;
        continue;
      }
      const field = /^(command|args|url)[ \t]*=[ \t]*(.+)$/.exec(line);
      if (!active || !field || own(active, field[1]))
        fail('Unsupported or repeated TOML setting; use the Python CLI for broader TOML support.');
      const key = field[1], value = field[2];
      if (!(key === 'args' ? array : scalar).test(value) || /\\u[dD][89a-fA-F][0-9A-Fa-f]{2}/.test(value))
        fail('Use single-line double-quoted strings or arrays of strings in the browser converter.');
      try { active[key] = JSON.parse(value); } catch { fail('Unsupported TOML value.'); }
    }
    if (!rootSeen && !tableSeen) fail('Expected MCP server tables.');
    return servers;
  }

  function normalize(name, entry, source) {
    if (!namePattern.test(name) || secret.test(name) || !object(entry))
      fail('Unsupported server name or entry.');
    const command = own(entry, 'command'), url = own(entry, 'url');
    if (command === url) fail('Each server must have exactly one command or URL.');
    const kind = command ? 'stdio' : 'http';
    const allowed = command ? ['command', 'args'] : ['url'];
    if (source === 'claude') {
      allowed.push('type');
      if ((own(entry, 'type') ? entry.type : 'stdio') !== kind)
        fail('Unsupported or mismatched transport. Claude HTTP must be explicit.');
    }
    if (Object.keys(entry).some(k => !allowed.includes(k)))
      fail('Unsupported client-specific setting. No partial output was produced.');
    if (command) {
      const args = own(entry, 'args') ? entry.args : [];
      if (!Array.isArray(args)) fail('Arguments must be an array of strings.');
      return {type: 'stdio', command: portableText(entry.command), args: args.map(x => portableText(x, true))};
    }
    const value = portableText(entry.url);
    // URL validation only: never fetch or resolve an endpoint.
    const authority = /^https?:\/\/([^/?#\\]+)(?:[/?#]|$)/.exec(value);
    if (!authority || authority[1].includes('@') || /[?#\\\s]/.test(value))
      fail('Use an absolute HTTP(S) URL without credentials, query, or fragment.');
    let parsed;
    try { parsed = new URL(value); } catch { fail('Invalid HTTP(S) URL.'); }
    if (!parsed.hostname || parsed.username || parsed.password || !['http:', 'https:'].includes(parsed.protocol))
      fail('Invalid HTTP(S) URL.');
    return {type: 'http', url: value};
  }

  function convert(raw, direction) {
    if (typeof raw !== 'string' || new TextEncoder().encode(raw).length > 1000000)
      fail('Input must be text of at most 1 MB.');
    if (secret.test(raw)) fail('Possible embedded credential; remove it before converting.');
    let servers, source;
    if (direction === 'claude-to-codex') {
      source = 'claude';
      const root = strictJSON(raw);
      if (!object(root) || Object.keys(root).length !== 1 || !own(root, 'mcpServers') || !object(root.mcpServers))
        fail('Expected an MCP-only JSON object with one mcpServers mapping.');
      servers = root.mcpServers;
    } else if (direction === 'codex-to-claude') {
      source = 'codex';
      servers = parseCodexSubset(raw);
    } else {
      fail('Choose a supported conversion direction.');
    }
    const output = Object.create(null);
    for (const name of Object.keys(servers).sort()) output[name] = normalize(name, servers[name], source);
    if (source === 'codex') return JSON.stringify({mcpServers: output}, null, 2) + '\n';
    const blocks = Object.entries(output).map(([name, entry]) => {
      const lines = ['[mcp_servers.' + name + ']'];
      for (const key of ['command', 'args', 'url'])
        if (own(entry, key)) lines.push(key + ' = ' + JSON.stringify(entry[key]));
      return lines.join('\n');
    });
    return blocks.length ? blocks.join('\n\n') + '\n' : '[mcp_servers]\n';
  }

  function sample(direction) {
    const json = JSON.stringify({mcpServers: {
      demo: {type: 'stdio', command: 'demo-server', args: ['--example']},
      remote: {type: 'http', url: 'https://example.invalid/mcp'}
    }}, null, 2);
    return direction === 'codex-to-claude' ? convert(json, 'claude-to-codex') : json;
  }

  function mount(doc) {
    const direction = doc.getElementById('convert-direction');
    const input = doc.getElementById('convert-input');
    const output = doc.getElementById('convert-output');
    const status = doc.getElementById('convert-status');
    function reset(message) { output.value = ''; status.textContent = message; }
    function load() { input.value = sample(direction.value); reset('Example loaded. Select Convert.'); }
    function run() {
      reset('');
      try {
        output.value = convert(input.value, direction.value);
        status.textContent = 'Conversion complete. Review every command and permission before use.';
      } catch (error) {
        reset('Conversion refused: ' + error.message);
      }
    }
    direction.addEventListener('change', () => { input.value = ''; reset('Direction changed. Paste an MCP-only fragment or load an example.'); });
    input.addEventListener('input', () => reset('Input changed. Select Convert again.'));
    doc.getElementById('convert-run').addEventListener('click', run);
    doc.getElementById('convert-sample').addEventListener('click', load);
    doc.getElementById('convert-clear').addEventListener('click', () => { input.value = ''; reset('Cleared.'); });
    load();
  }
  if (typeof module !== 'undefined') module.exports = {convert, sample, mount};
  if (typeof document !== 'undefined') mount(document);
}());
