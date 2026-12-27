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
test('server diagnostics point to their entry in the editor rather than the first line',()=>{
  const raw=['{','"servers": {','// synthetic comment','"good":{"command":"demo"},',
    '"bad":{"command":"demo","args":[42],"sandboxEnabled":"invalid"},','},','}'].join('\r\n');
  const findings=scan('/repo/.vscode/mcp.json',raw,'jsonc');
  assert.deepEqual(findings.map(f=>[f.code,f.line]),[['VSCODE_SANDBOX_TYPE',4],['ARGS',4]]);
  assert.equal(scan('/repo/.mcp.json','{\n"mcpServers":{\n"bad":null\n}\n}')[0].line,2);
});
test('JSONC allowed only for known VS Code editor configuration',()=>{
  const raw='{// comment\n"servers":{"demo":{"command":"demo",}},}';
  assert.deepEqual(scan('/repo/.vscode/mcp.json',raw,'jsonc'),[]);
  assert.equal(scan('/repo/.cursor/mcp.json',raw,'jsonc')[0].code,'SYNTAX');
  assert.equal(scan('/repo/mcp.json','{','json')[0].code,'SYNTAX');
});
for(const fixture of require('../../tests/vscode-sandbox-cases.json')){
  test('editor sandbox parity: '+fixture.name,()=>{
    const path=fixture.jsonc?'/repo/.vscode/mcp.json':'/repo/.mcp.json';
    const result=scan(path,fixture.raw,'jsonc');
    assert.deepEqual(result.map(f=>f.code),fixture.codes);
    assert(!JSON.stringify(result).includes('PRIVATE-SYNTHETIC'));
  });
}
test('duplicate keys use the actual editor line',()=>{
  const findings=scan('/repo/.vscode/mcp.json','{\n"servers":{},\n"servers":{},\n}','jsonc');
  assert.equal(findings[0].code,'JSON_DUPLICATE_KEY');
  assert.equal(findings[0].line,2);
});
test('Gemini optional mapping',()=>{
  assert.deepEqual(scan('/repo/.gemini/settings.json','{"general":{}}'),[]);
  assert.equal(scan('/repo/.gemini/settings.json','{"mcpServers":null}')[0].code,'SERVERS');
});
test('multiple escaped credential lines in MCP JSON use correct zero-based editor locations',()=>{
  const escaped=letter=>'\\u0067hp_'+letter.repeat(30);
  const rawMarker='ghp_'+'R'.repeat(30);
  const lines=['{','"mcpServers":{"demo":{"command":"demo","args":[',
    '"'+rawMarker+'","'+escaped('A')+'",','"'+escaped('B')+'"',']}}','}'];
  for(const newline of ['\n','\r\n','\r']){
    const findings=scan('/repo/.mcp.json',lines.join(newline));
    assert.deepEqual(findings.map(f=>[f.code,f.line]),[['SECRET',2],['SECRET',3]]);
    assert(!JSON.stringify(findings).includes(rawMarker));
    assert(!JSON.stringify(findings).includes('ghp_'+'B'.repeat(30)));
  }
});
test('the editor finding cap still applies to many decoded credential lines',()=>{
  const escaped='\\u0067hp_'+'X'.repeat(30);
  const input='{"mcpServers":{"demo":{"command":"demo","args":[\n'+
    Array(110).fill('"'+escaped+'"').join(',\n')+'\n]}}}';
  const findings=scan('/repo/.mcp.json',input);
  assert.equal(findings.length,101);
  assert(findings.slice(0,100).every((f,i)=>f.code==='SECRET'&&f.line===i+1));
  assert.equal(findings.at(-1).code,'FINDING_LIMIT');
  assert(!JSON.stringify(findings).includes('ghp_'+'X'.repeat(30)));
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
