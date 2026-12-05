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
