'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {classify,scan,MAX_BYTES}=require('../linter.cjs');

test('only recognized configuration paths',()=>{
  assert.equal(classify('/repo/.vscode/mcp.json'),'mcp');
  assert.equal(classify('C:\\repo\\.gemini\\settings.json'),'gemini');
  assert.equal(classify('/repo/settings.json'),null);
  assert.equal(classify('/repo/.codex/config.toml'),null);
  assert.equal(classify('/repo/AGENTS.md'),'instruction');
  assert.deepEqual(scan('/repo/package.json','{'),[]);
});
test('valid MCP map and transport',()=>{
  assert.deepEqual(scan('/repo/.mcp.json','{"mcpServers":{"demo":{"command":"demo"}}}'),[]);
  assert.equal(scan('/repo/.mcp.json','{"mcpServers":{"demo":{"command":false}}}')[0].code,'TRANSPORT_VALUE');
});
test('strict JSON and honest JSONC limitations',()=>{
  assert.equal(scan('/repo/mcp.json','{','json')[0].code,'SYNTAX');
  const finding=scan('/repo/mcp.json','{// comment\n"servers":{}}','jsonc')[0];
  assert.equal(finding.code,'JSONC_LIMIT');
  assert.equal(finding.level,'warning');
});
test('Gemini optional mapping',()=>{
  assert.deepEqual(scan('/repo/.gemini/settings.json','{"general":{}}'),[]);
  assert.equal(scan('/repo/.gemini/settings.json','{"mcpServers":null}')[0].code,'SERVERS');
});
test('secret diagnostics never include matched values',()=>{
  const fake='ghp_'+'Z'.repeat(30);
  for(const path of ['/repo/.mcp.json','/repo/AGENTS.md']){
    const raw=path.endsWith('.json')?'{"mcpServers":{},\n"comment":"'+fake+'"}':'Instructions\n'+fake;
    const findings=scan(path,raw);
    const secret=findings.find(f=>f.code==='SECRET');
    assert.equal(secret.line,1);
    assert.ok(!JSON.stringify(findings).includes(fake));
  }
});
test('empty instructions, BOM, and byte bounds',()=>{
  assert.equal(scan('/repo/SKILL.md','  ')[0].code,'EMPTY');
  assert.deepEqual(scan('/repo/.mcp.json','\uFEFF{"mcpServers":{}}'),[]);
  assert.equal(scan('/repo/AGENTS.md','é'.repeat(MAX_BYTES/2+1))[0].code,'SIZE');
});
test('cap diagnostic display',()=>{
  const fake='ghp_'+'Z'.repeat(30);
  const findings=scan('/repo/CLAUDE.md',(fake+'\n').repeat(110));
  assert.equal(findings.length,101);
  assert.equal(findings.at(-1).code,'FINDING_LIMIT');
});
