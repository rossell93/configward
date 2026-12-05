'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {convert,sample,mount}=require('../docs/converter.js');
const forward='claude-to-codex', reverse='codex-to-claude';
const config=(entry,name='demo')=>JSON.stringify({mcpServers:{[name]:entry}});

test('stdio and HTTP round trip, preserving Unicode and escapes',()=>{
  const original=JSON.stringify({mcpServers:{
    local:{type:'stdio',command:'demo',args:['','café','🚀','a"b','C:\\demo\\path']},
    remote:{type:'http',url:'https://example.invalid/mcp'}
  }});
  const toml=convert(original,forward);
  assert.match(toml,/\[mcp_servers\.local\]/);
  assert.deepEqual(JSON.parse(convert(toml,reverse)),JSON.parse(original));
});
test('both synthetic examples convert',()=>{
  assert.doesNotThrow(()=>convert(sample(forward),forward));
  assert.doesNotThrow(()=>convert(sample(reverse),reverse));
});
test('empty map and explicit parent table',()=>{
  assert.equal(convert('{"mcpServers":{}}',forward),'[mcp_servers]\n');
  assert.deepEqual(JSON.parse(convert('[mcp_servers]\n',reverse)),{mcpServers:{}});
  assert.equal(JSON.parse(convert('[mcp_servers]\n[mcp_servers.demo]\ncommand = "demo"\n',reverse)).mcpServers.demo.command,'demo');
});
test('repeated decoded JSON keys are rejected without echoing names',()=>{
  for(const raw of ['{"mcpServers":{},"mcpServers":{}}',
    '{"mcpServers":{"x":{"command":"a","\\u0063ommand":"b"}}}']){
    assert.throws(()=>convert(raw,forward),/Repeated JSON object key/);
  }
});
test('quoted braces do not count as nesting; excessive nesting rejected',()=>{
  assert.doesNotThrow(()=>convert(config({command:'demo',args:['[{'.repeat(300)]}),forward));
  assert.throws(()=>convert('['.repeat(1500)+'0'+']'.repeat(1500),forward),/nesting/);
});
test('refuse extra root settings and incompatible permissions',()=>{
  assert.throws(()=>convert('{"mcpServers":{},"model":"example"}',forward));
  assert.throws(()=>convert(config({command:'demo',env:{KEY:'sensitive'}}),forward),/Unsupported/);
  assert.throws(()=>convert('[mcp_servers.demo]\ncommand="demo"\nenabled=false',reverse));
});
test('refuse mismatched transport and non-string args',()=>{
  for(const entry of [{url:'https://example.invalid'},{type:'sse',url:'https://example.invalid'},
    {command:'demo',url:'https://example.invalid'},{command:'demo',args:[42]},{command:' '}])
    assert.throws(()=>convert(config(entry),forward));
});
test('refuse credential-like strings and variable expansion',()=>{
  const fake='ghp_'+'Z'.repeat(30);
  assert.throws(()=>convert(config({command:'demo',args:[fake]}),forward),err=>!err.message.includes(fake));
  assert.throws(()=>convert(config({command:'$'+'{HOME}/demo'}),forward),/manual migration/);
  assert.throws(()=>convert('{"mcpServers":{"x":{"command":"demo","args":["\\u0067hp_'+'Z'.repeat(30)+'"]}}}',forward));
});
test('HTTP endpoints are checked but never fetched',()=>{
  for(const url of ['https://user:pass@example.invalid','https://example.invalid?token=x',
    'https://example.invalid/#x','file:///tmp/x','https:///example.invalid','https://example.invalid:99999'])
    assert.throws(()=>convert(config({type:'http',url}),forward));
});
test('reject unsupported, duplicate or malformed TOML',()=>{
  for(const input of ['[mcp_servers.demo]\ncommand="a"\ncommand="b"',
    '[mcp_servers.demo]\ncommand="a"\n[mcp_servers.demo]\ncommand="b"',
    '[mcp_servers."demo"]\ncommand="a"',
    '[mcp_servers.demo]\ncommand="a\\/b"',
    '[mcp_servers.demo]\ncommand="\\uD83D\\uDE80"',
    '[mcp_servers.demo]\ncommand="a"\nargs=["x",]',
    '[mcp_servers.demo]\ncommand="a" # comment'])
    assert.throws(()=>convert(input,reverse));
});
test('valid TOML fragment with whole-line comments',()=>{
  const out=convert('# example\r\n[mcp_servers.demo]\r\ncommand = "demo"\r\nargs = ["a", "b"]\r\n',reverse);
  assert.deepEqual(JSON.parse(out).mcpServers.demo,{type:'stdio',command:'demo',args:['a','b']});
});
test('prototype-like server names are preserved safely',()=>{
  const raw='{"mcpServers":{"__proto__":{"command":"demo"}}}';
  const out=JSON.parse(convert(convert(raw,forward),reverse));
  assert.equal(Object.hasOwn(out.mcpServers,'__proto__'),true);
  assert.equal(out.mcpServers.__proto__.command,'demo');
  assert.equal({}.command,undefined);
});
test('input size and invalid Unicode/control characters rejected',()=>{
  assert.throws(()=>convert(' '.repeat(1000001),forward));
  for(const value of ['line\nbreak','\u007f','\ud800'])
    assert.throws(()=>convert(config({command:'demo',args:[value]}),forward));
});
test('UI clears stale output on input, refusal, direction change and clear',()=>{
  const elements=Object.create(null);
  for(const id of ['convert-direction','convert-input','convert-output','convert-status','convert-run','convert-sample','convert-clear']){
    elements[id]={value:'',textContent:'',events:{},addEventListener(name,fn){this.events[name]=fn;}};
  }
  const el=id=>elements['convert-'+id];
  el('direction').value=forward;
  mount({getElementById:id=>elements[id]});
  el('run').events.click();
  assert.match(el('output').value,/\[mcp_servers.demo\]/);
  el('input').value='{';
  el('input').events.input();
  assert.equal(el('output').value,'');
  el('run').events.click();
  assert.match(el('status').textContent,/refused/);
  assert.equal(el('output').value,'');
  el('direction').value=reverse;
  el('direction').events.change();
  assert.equal(el('input').value,'');
  el('sample').events.click();
  el('run').events.click();
  assert.equal(JSON.parse(el('output').value).mcpServers.demo.command,'demo-server');
  el('clear').events.click();
  assert.equal(el('input').value,'');
  assert.equal(el('output').value,'');
});
