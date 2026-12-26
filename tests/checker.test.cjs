'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {inspect}=require('../docs/checker.js');

test('strict JSON syntax',()=>{
  assert.equal(inspect('{')[0].code,'SYNTAX');
});
test('synthetic sample has two errors and one warning',()=>{
  const results=inspect(JSON.stringify({mcpServers:{local:{command:'example-tool',args:['--demo']},incomplete:{args:[42],env:[]}}}));
  assert.equal(results.filter(f=>f.level==='error').length,2);
  assert.equal(results.filter(f=>f.level==='warning').length,1);
});
test('valid command configuration',()=>{
  assert.deepEqual(inspect('{"mcpServers":{"x":{"command":"demo"}}}'),[]);
});
test('credential redaction',()=>{
  const synthetic='ghp_'+'Z'.repeat(30);
  const findings=inspect(JSON.stringify({mcpServers:{x:{command:'demo',env:{KEY:synthetic}}}}));
  assert(findings.some(f=>f.code==='SECRET'));
  assert(!JSON.stringify(findings).includes(synthetic));
});

test('conflicting server maps are rejected',()=>{
  assert.equal(inspect('{"mcpServers":{},"servers":{}}')[0].code,'SERVER_MAP_CONFLICT');
});
test('malformed transport values are errors without duplicate warnings',()=>{
  for(const value of [null,42,false,[],'  ']){
    const f=inspect(JSON.stringify({mcpServers:{demo:{command:value}}}));
    assert.deepEqual(f.map(x=>x.code),['TRANSPORT_VALUE']);
    assert.equal(f[0].level,'error');
  }
});
test('invalid secondary transport is not silently ignored',()=>{
  assert.equal(inspect('{"servers":{"demo":{"command":"demo","url":false}}}')[0].code,'TRANSPORT_VALUE');
});

test('nesting limit is deterministic and ignores quoted brackets',()=>{
  assert.equal(inspect('['.repeat(1500)+'0'+']'.repeat(1500))[0].code,'SYNTAX');
  assert.deepEqual(inspect(JSON.stringify({mcpServers:{},comment:'[{\\\"'.repeat(300)})),[]);
});

const cases = require('./jsonc-cases.json');
for (const fixture of cases) {
  test('shared parser: '+fixture.name,()=>{
    assert.deepEqual(inspect(fixture.raw,{jsonc:fixture.jsonc}).map(f=>f.code),fixture.codes);
  });
}
test('duplicate key and unterminated comment include source lines',()=>{
  assert.equal(inspect('{\n"servers":{},\n"servers":{}\n}',{jsonc:true})[0].line,3);
  assert.equal(inspect('{\n /* incomplete',{jsonc:true})[0].line,2);
});
test('optional mapping preserves explicit null as a finding',()=>{
  assert.deepEqual(inspect('{"general":{}}',{optionalMapping:true}),[]);
  assert.equal(inspect('{"mcpServers":null}',{optionalMapping:true})[0].code,'SERVERS');
});

const {inspectCopilotMigration}=require('../docs/checker.js');
const native=(entry={},root={})=>JSON.stringify({mcpServers:{demo:{type:'stdio',command:'example-placeholder',...entry}},...root});
const editor=(entry={},root={})=>JSON.stringify({servers:{demo:{type:'stdio',command:'example-placeholder',...entry}},...root});
const codes=r=>r.flags.map(x=>x.code);
test('Copilot preflight flags six concrete migration boundaries',()=>{
 const cases=[
  [editor(),native({tools:['*']}),'NATIVE_TOOL_SCOPE_REVIEW'],
  [editor({env:{KEY:'${input:private-id}'}},{inputs:[{type:'promptString',id:'private-id',password:true}]}),native({env:{KEY:'${SYNTHETIC_KEY}'}}),'EDITOR_INPUT_OR_COMMAND_REFERENCE'],
  [editor({sandboxEnabled:true}),native(),'EDITOR_SERVER_SANDBOX'],
  [editor({},{sandbox:{filesystem:{allowWrite:['${workspaceFolder}']}}}),native(),'EDITOR_ROOT_SANDBOX'],
  [editor({envFile:'${workspaceFolder}/.env'}),native(),'EDITOR_ENV_FILE'],
  [editor({oauth:{clientId:'synthetic-id'}}),native(),'EDITOR_OAUTH_SETTINGS']
 ];
 for(const [a,b,code] of cases){const r=inspectCopilotMigration(a,b);assert.equal(r.status,'manual-review-required');assert(codes(r).includes(code));assert.equal(r.runtime_assessed,false);assert.equal(r.migration_approved,false);}
});
test('Copilot preflight detects context and host references separately without revealing values',()=>{
 const r=inspectCopilotMigration(editor({cwd:'${workspaceFolder}',args:['${env:PRIVATE_ENV}','${command:PRIVATE_COMMAND}']}),native({tools:['PRIVATE_TOOL'],env:{NAME:'${PRIVATE_NATIVE:-default}'}}));
 assert(codes(r).includes('EDITOR_CONTEXT_REFERENCE'));assert(codes(r).includes('HOST_ENVIRONMENT_REFERENCE'));assert(codes(r).includes('EDITOR_INPUT_OR_COMMAND_REFERENCE'));assert(codes(r).includes('NATIVE_TOOL_SCOPE_REVIEW'));assert(!JSON.stringify(r).includes('PRIVATE_'));
});
test('Copilot preflight never interprets no boundary flags as migration approval',()=>{
 const r=inspectCopilotMigration(editor(),native());assert.equal(r.status,'no-known-boundary-flag');assert.equal(r.runtime_assessed,false);assert.equal(r.migration_approved,false);
 const empty=inspectCopilotMigration('{"servers":{}}','{"mcpServers":{}}');assert.equal(empty.status,'manual-review-required');assert(codes(empty).includes('EMPTY_SCOPE'));
});
test('Copilot preflight fails closed on malformed, conflicting, oversized or secret inputs',()=>{
 const token='ghp_'+'Z'.repeat(30);for(const a of ['{"servers":{},"servers":{}}','{"servers":{},"mcpServers":{}}','{"servers":{"demo":null}}','{"servers":{}}'+' '.repeat(1000001),editor({env:{KEY:token}})]){const r=inspectCopilotMigration(a,native());assert.equal(r.status,'blocked');assert.equal(r.migration_approved,false);assert(!JSON.stringify(r).includes(token));}
 assert.equal(inspectCopilotMigration(editor(),'{"mcpServers":{},}').status,'blocked');
 assert.notEqual(inspectCopilotMigration('{/* comment */"servers":{"demo":{"type":"stdio","command":"example-placeholder",},},}',native()).status,'blocked');
});
test('Copilot preflight reports server scope and unknown fields without names or contents',()=>{
 const r=inspectCopilotMigration(editor({PRIVATE_OPTION:'PRIVATE_VALUE'},{PRIVATE_ROOT:'PRIVATE_DATA'}),JSON.stringify({mcpServers:{PRIVATE_SERVER:{type:'stdio',command:'example-placeholder'}}}));assert(codes(r).includes('UNKNOWN_EDITOR_SERVER_OPTION'));assert(codes(r).includes('UNKNOWN_EDITOR_ROOT'));assert(codes(r).includes('SERVER_SET_CHANGED'));assert(!JSON.stringify(r).includes('PRIVATE_'));
});

test('Copilot preflight UI clears raw input after analysis or refusal and invalidates stale output',()=>{
 const {mountCopilotMigration}=require('../docs/checker.js');
 const elements=Object.create(null);
 for(const id of ['copilot-editor','copilot-native','copilot-run','copilot-sample','copilot-clear','copilot-output']) elements[id]={value:'',textContent:'',events:{},addEventListener(name,fn){this.events[name]=fn;}};
 const el=id=>elements['copilot-'+id];mountCopilotMigration({getElementById:id=>elements[id]});
 el('sample').events.click();assert(el('editor').value);assert(el('native').value);el('run').events.click();assert.equal(el('editor').value,'');assert.equal(el('native').value,'');assert.match(el('output').textContent,/manual-review-required/);assert.match(el('output').textContent,/EDITOR_ROOT_SANDBOX/);
 el('editor').value='PRIVATE_RAW';el('editor').events.input();assert.doesNotMatch(el('output').textContent,/EDITOR_ROOT_SANDBOX/);el('run').events.click();assert.equal(el('editor').value,'');assert.equal(el('native').value,'');assert.match(el('output').textContent,/blocked/);assert.doesNotMatch(el('output').textContent,/PRIVATE_RAW/);
 el('sample').events.click();el('clear').events.click();assert.equal(el('editor').value,'');assert.equal(el('native').value,'');assert.doesNotMatch(el('output').textContent,/blocked/);
 assert.doesNotThrow(()=>mountCopilotMigration({getElementById:()=>null}));
});

test('Copilot preflight handles a large bounded array without exposing or throwing',()=>{
 const raw=editor({args:Array(180000).fill('a')});assert(new TextEncoder().encode(raw).length<1000000);assert.doesNotThrow(()=>inspectCopilotMigration(raw,native()));
});

test('Copilot preflight blocks recognisable credentials even if the JSON escapes the prefix',()=>{
 const raw='{"servers":{"demo":{"type":"stdio","command":"example-placeholder","env":{"KEY":"\\u0067hp_'+ 'Z'.repeat(30)+'"}}}}';const r=inspectCopilotMigration(raw,native());assert.equal(r.status,'blocked');assert(!JSON.stringify(r).includes('ghp_'));assert(!JSON.stringify(r).includes('ZZZZ'));
});
test('Copilot preflight handles prototype-like names without disclosing or polluting',()=>{
 const r=inspectCopilotMigration('{"servers":{"__proto__":{"type":"stdio","command":"x"}}}','{"mcpServers":{"constructor":{"type":"stdio","command":"x"}}}');assert(codes(r).includes('SERVER_SET_CHANGED'));assert(!JSON.stringify(r).includes('__proto__'));assert(!JSON.stringify(r).includes('constructor'));assert.equal({}.command,undefined);
});
