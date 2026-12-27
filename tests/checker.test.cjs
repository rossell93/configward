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
test('server diagnostics identify the entry line without changing the rule report',()=>{
  const text=[
    '{',
    '  "mcpServers": {',
    '    "good": {"command":"demo"},',
    '    "PRIVATE_ARGS": {"command":"demo","args":[42]},',
    '    "PRIVATE_ENTRY": false,',
    '    "PRIVATE_MISSING": {"env":[]},',
    '    "PRIVATE_INVALID": {"command":false},',
    '    "PRIVATE_BOTH": {"command":"demo","url":"https://example.invalid"}',
    '  }',
    '}'
  ].join('\n');
  const results=inspect(text);
  assert.deepEqual(results,[
    {code:'ARGS',message:'MCP args must be an array of strings.',level:'error',line:4},
    {code:'ENTRY',message:'MCP server entry must be an object.',level:'error',line:5},
    {code:'TRANSPORT',message:'No recognized command or URL.',level:'warning',line:6},
    {code:'MAPPING',message:'MCP env must be an object.',level:'error',line:6},
    {code:'TRANSPORT_VALUE',message:'MCP command must be a nonempty string.',level:'error',line:7},
    {code:'MULTI_TRANSPORT',message:'Multiple transports defined.',level:'warning',line:8},
  ]);
  assert(!JSON.stringify(results).includes('PRIVATE_'));
});
test('JSONC direct server keys retain physical lines through escaping, CRLF and comments',()=>{
  const raw=[
    '{',
    '  // misleading "servers": {"3":{}}',
    '  "s\\u0065rvers": {',
    '    "20": {"command":"demo","args":[42],},',
    '    "__proto__": {"command":"demo","sandbox":{"network":{"allowedDomains":false}}},',
    '    /* nested keys must not replace the root entry offset */',
    '    "3": {"command":false,"env":{"20":"private"}},',
    '    "esc\\u0061ped": {"command":"demo","sandboxEnabled":"bad"},',
    '  },',
    '  "sandbox": false,',
    '  "other": {"servers":{"3":{"command":false}}},',
    '}'
  ].join('\r\n');
  const findings=inspect(raw,{jsonc:true});
  // JSON.parse orders integer-like keys numerically; line mapping must follow decoded keys, not order.
  assert.deepEqual(findings.map(f=>[f.code,f.line]),[
    ['VSCODE_SANDBOX_TYPE',0],
    ['TRANSPORT_VALUE',7],
    ['ARGS',4],
    ['VSCODE_SANDBOX_TYPE',5],
    ['VSCODE_SANDBOX_TYPE',8],
  ]);
  assert(!JSON.stringify(findings).includes('__proto__'));
  assert(!JSON.stringify(findings).includes('escaped'));
  assert(!JSON.stringify(findings).includes('private'));
  assert.equal({}.allowedDomains,undefined);
});
test('decoded credential-like server key is never echoed and its own errors use the entry line',()=>{
  const synthetic='ghp_'+'Z'.repeat(30);
  const raw='{\n"mcpServers":{\n"good":{"command":"demo"},\n"\\u0067hp_'+
    'Z'.repeat(30)+'":{"command":null}\n}\n}';
  const findings=inspect(raw);
  assert.deepEqual(findings.map(f=>[f.code,f.line]),[['SECRET',4],['TRANSPORT_VALUE',4]]);
  assert(!JSON.stringify(findings).includes(synthetic));
});
test('line locations remain bounded for a large mapping within the byte limit',()=>{
  const entries=Array.from({length:18000},(_,i)=>'  "'+i+'":{"command":"demo","args":[42]}');
  const raw='{"mcpServers":{\n'+entries.join(',\n')+'\n}}';
  assert(Buffer.byteLength(raw,'utf8')>700000);
  assert(Buffer.byteLength(raw,'utf8')<1000000);
  const findings=inspect(raw);
  assert.equal(findings.length,entries.length);
  assert(findings.every((f,i)=>f.code==='ARGS'&&f.level==='error'&&f.line===i+2));
  assert.deepEqual(inspect(raw+' '.repeat(1000001-Buffer.byteLength(raw,'utf8'))).map(f=>[f.code,f.line]),[['SIZE',0]]);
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
for (const fixture of require('./vscode-sandbox-cases.json')) {
  test('editor sandbox parity: '+fixture.name,()=>{
    const result=inspect(fixture.raw,{jsonc:fixture.jsonc});
    assert.deepEqual(result.map(f=>f.code),fixture.codes);
    assert(result.every(f=>f.level==='error'));
    assert(!JSON.stringify(result).includes('PRIVATE-SYNTHETIC'));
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

const {inspectPublicPluginAuth,mountPublicPluginAuth}=require('../docs/checker.js');
const pluginArm=auth=>JSON.stringify({$schema:'https://agent-plugins.org/schemas/1.0.0/mcp.schema.json',mcpServers:{example:{type:'streamable-http',url:'https://example.invalid/mcp',extensions:{'com.openai':{auth}}}}});
const oauth=(extra={})=>({type:'oauth',authorizationUrl:'https://example.invalid/auth',tokenUrl:'https://example.invalid/token',client:{mode:'provided',clientId:'example-client'},...extra});
const pcodes=r=>r.flags.map(f=>f.code);
test('public fixed remote plugin preflight distinguishes documented auth requirements',()=>{
 for(const a of [{type:'none'},oauth()]){const r=inspectPublicPluginAuth(pluginArm(a));assert.equal(r.status,'no-known-flags');assert.equal(r.submission_approved,false);assert.equal(r.runtime_assessed,false);assert.equal(r.schema_certified,false);}
 const cases=[[oauth({tokenUrl:undefined}),'REQUIRED_OAUTH_HTTPS_ENDPOINT'],[oauth({client:{mode:'dcr'}}),'DCR_REGISTRATION_URL_REQUIRED'],[{type:'api_key',headerScheme:'bearer'},'PUBLIC_AUTH_TYPE_REVIEW'],[oauth({tokenUrl:'http://example.invalid/token'}),'REQUIRED_OAUTH_HTTPS_ENDPOINT'],[oauth({client:{}}),'CLIENT_MODE_REQUIRED'],[oauth({authorizationUrl:'https://example.invalid/auth#fragment'}),'REQUIRED_OAUTH_HTTPS_ENDPOINT'],[oauth({defaultScopes:['  ']}),'SCOPE_FORMAT_REVIEW']];
 for(const [a,code] of cases){const r=inspectPublicPluginAuth(pluginArm(a));assert.equal(r.status,'manual-review-required');assert(pcodes(r).includes(code));assert.equal(r.submission_approved,false);assert(!JSON.stringify(r).includes('example.invalid'));}
});
test('public plugin preflight scope is explicit, unknown fields and malformed URLs require review',()=>{
 for(const url of ['https://example.invalid:99999/token','https://user@example.invalid/token','https://example.invalid/token#','https://example.invalid/\ttoken','https:////example.invalid/token','https://example.invalid\\path','https://@example.invalid/token'])assert(pcodes(inspectPublicPluginAuth(pluginArm(oauth({tokenUrl:url})))).includes('REQUIRED_OAUTH_HTTPS_ENDPOINT'),url);
 const a=JSON.parse(pluginArm({type:'none'}));a.mcpServers.example.extensions['com.openai'].urlTemplates=['https://{tenant}.example.invalid/mcp'];assert(pcodes(inspectPublicPluginAuth(JSON.stringify(a))).includes('OUTSIDE_FIXED_REMOTE_SCOPE'));
 delete a.mcpServers.example.extensions['com.openai'].urlTemplates;a.mcpServers.example.type='stdio';assert(pcodes(inspectPublicPluginAuth(JSON.stringify(a))).includes('OUTSIDE_FIXED_REMOTE_SCOPE'));
 const b=JSON.parse(pluginArm(oauth({extra:'PRIVATE_VALUE',oidcEnabled:'yes'})));b.mcpServers.PRIVATE_SERVER=b.mcpServers.example;delete b.mcpServers.example;const r=inspectPublicPluginAuth(JSON.stringify(b));assert(pcodes(r).includes('AUTH_FIELDS_REVIEW'));assert(pcodes(r).includes('OIDC_FLAG_REVIEW'));assert(!JSON.stringify(r).includes('PRIVATE_'));
});
test('public plugin auth preflight blocks malformed bounded input and credential keys/decoded markers',()=>{
 const raw=pluginArm({type:'none',clientSecret:'synthetic-placeholder'});for(const s of ['{','{"mcpServers":{},"mcpServers":{}}',pluginArm({type:'none'})+' '.repeat(1000001),raw,pluginArm({type:'none',note:'ghp_'+'Z'.repeat(30)}).replace('ghp_','\\u0067hp_')]){const r=inspectPublicPluginAuth(s);assert.equal(r.status,'blocked');assert(!JSON.stringify(r).includes('synthetic-placeholder'));assert(!JSON.stringify(r).includes('ghp_'));}
});
test('public plugin preflight UI clears raw input on review and refusal',()=>{
 const elements=Object.create(null);for(const n of ['input','output','run','sample','clear'])elements['public-plugin-'+n]={value:'',textContent:'',events:{},addEventListener(name,fn){this.events[name]=fn;}};const e=n=>elements['public-plugin-'+n];mountPublicPluginAuth({getElementById:id=>elements[id]});e('sample').events.click();assert(e('input').value);e('run').events.click();assert.equal(e('input').value,'');assert.match(e('output').textContent,/manual-review-required/);assert.match(e('output').textContent,/DCR_REGISTRATION_URL_REQUIRED/);
 e('input').value='PRIVATE_RAW';e('input').events.input();assert.doesNotMatch(e('output').textContent,/DCR_REGISTRATION_URL_REQUIRED/);e('run').events.click();assert.equal(e('input').value,'');assert.match(e('output').textContent,/blocked/);assert.doesNotMatch(e('output').textContent,/PRIVATE_RAW/);e('sample').events.click();e('clear').events.click();assert.equal(e('input').value,'');assert.doesNotThrow(()=>mountPublicPluginAuth({getElementById:()=>null}));
});
test('public plugin preflight cannot silently pass missing or competing scopes',()=>{
 const original=JSON.parse(pluginArm({type:'none'}));
 for(const [mutate,code] of [
   [x=>delete x.$schema,'SCHEMA_MARKER_REVIEW'],
   [x=>x.$schema='https://example.invalid/schema','SCHEMA_MARKER_REVIEW'],
   [x=>x.servers={},'ROOT_FIELDS_REVIEW'],
   [x=>delete x.mcpServers.example.extensions,'AUTH_OBJECT_REQUIRED'],
   [x=>delete x.mcpServers.example.extensions['com.openai'].auth,'AUTH_OBJECT_REQUIRED'],
   [x=>x.mcpServers.example.extensions=null,'EXTENSION_REVIEW'],
   [x=>x.mcpServers.example.url='http://example.invalid/mcp','SERVER_HTTPS_URL_REQUIRED'],
   [x=>x.mcpServers.example.url='https://user@example.invalid/mcp','SERVER_HTTPS_URL_REQUIRED'],
   [x=>x.mcpServers.local={type:'stdio',command:'example'},'OUTSIDE_FIXED_REMOTE_SCOPE']
 ]) {const x=structuredClone(original);mutate(x);const r=inspectPublicPluginAuth(JSON.stringify(x));assert.equal(r.status,'manual-review-required');assert(pcodes(r).includes(code),code);assert.equal(r.runtime_assessed,false);assert.equal(r.submission_approved,false);}
});
test('public plugin preflight checks registered and automatic client modes',()=>{
 for(const a of [oauth({client:{mode:'dcr'},registrationUrl:'https://example.invalid/register'}),oauth({client:{mode:'cimd'}}),oauth({type:'mixed'})])assert.equal(inspectPublicPluginAuth(pluginArm(a)).status,'no-known-flags');
 for(const [a,code] of [[oauth({client:{mode:'provided'}}),'PROVIDED_CLIENT_ID_REQUIRED'],[{type:'none',tokenUrl:'https://example.invalid/token'},'NONE_AUTH_FIELDS_REVIEW'],[oauth({client:{mode:'dcr',clientId:'example-client'},registrationUrl:'https://example.invalid/register'}),'AUTOMATIC_CLIENT_FIELDS_REVIEW'],[oauth({client:{mode:'provided',clientId:'example',tokenEndpointAuthMethod:'unrecognized'}}),'CLIENT_AUTH_METHOD_REVIEW']])assert(pcodes(inspectPublicPluginAuth(pluginArm(a))).includes(code),code);
});
test('public plugin preflight safely handles prototype-like names and bounded large arrays',()=>{
 const raw=pluginArm({type:'none'}).replace('"example":','"__proto__":');
 const r=inspectPublicPluginAuth(raw);assert.equal(r.status,'no-known-flags');assert(!JSON.stringify(r).includes('__proto__'));assert.equal({}.url,undefined);
 const large=inspectPublicPluginAuth(pluginArm(oauth({defaultScopes:Array(100000).fill('x')})));assert.equal(large.status,'no-known-flags');
 const malformed=inspectPublicPluginAuth(pluginArm(oauth({defaultScopes:Array(100000).fill('x').concat(null)})));assert(pcodes(malformed).includes('SCOPE_FORMAT_REVIEW'));
});
test('shared checker recognizes escaped credential markers in decoded JSON values',()=>{
 const fake='ghp_'+'Z'.repeat(30);
 const normal=JSON.stringify({mcpServers:{synthetic:{command:'demo',env:{EXAMPLE:fake}}}});
 const escaped=normal.replace('ghp_',String.raw`\u0067hp_`);
 const findings=inspect(escaped);
 assert.equal(findings.filter(f=>f.code==='SECRET').length,1);
 assert(!JSON.stringify(findings).includes(fake));
 assert.equal(inspect(normal).filter(f=>f.code==='SECRET').length,1);
});
test('shared JSONC checker recognizes escaped credential-like object keys without disclosing them',()=>{
 const fake='ghp_'+'Q'.repeat(30);
 const raw=JSON.stringify({servers:{synthetic:{command:'demo',env:{[fake]:'placeholder'}}}}).replace('ghp_',String.raw`\u0067hp_`);
 const findings=inspect('// synthetic\n'+raw,{jsonc:true});
 assert.equal(findings.filter(f=>f.code==='SECRET').length,1);
 assert(!JSON.stringify(findings).includes(fake));
 assert.equal(inspect('{"mcpServers":{"x":{"command":"demo","args":["\\\\u0067hp_'+ 'Z'.repeat(30)+'"]}}}').filter(f=>f.code==='SECRET').length,0);
});
test('decoded marker diagnostics retain physical JSONC line and do not duplicate raw marker',()=>{
 const fake='ghp_'+'M'.repeat(30);
 const raw=JSON.stringify({servers:{demo:{command:'placeholder',env:{X:fake}}}},null,2).replace('ghp_',String.raw`\u0067hp_`);
 const input='// synthetic\n'+raw;
 const expected=input.split('\n').findIndex(line=>line.includes('u0067hp_'))+1;
 const findings=inspect(input,{jsonc:true}).filter(f=>f.code==='SECRET');
 assert.equal(findings.length,1);assert.equal(findings[0].line,expected);
 assert.equal(inspect(JSON.stringify({servers:{demo:{command:'placeholder',env:{A:fake,B:fake}}}}).replace('ghp_',String.raw`\u0067hp_`)).filter(f=>f.code==='SECRET').length,1);
});
test('malformed escaped marker and JSONC comment are not treated as decoded fields',()=>{
 const marker=String.raw`\u0067hp_`+'Z'.repeat(30);
 const malformed='{"mcpServers":{"x":{"command":"demo","args":["'+marker+'"';
 assert(inspect(malformed).some(f=>f.code==='SYNTAX'));
 assert(!inspect(malformed).some(f=>f.code==='SECRET'));
 const comment='// '+marker+'\n{"servers":{"demo":{"command":"placeholder"}}}';
 assert(!inspect(comment,{jsonc:true}).some(f=>f.code==='SECRET'));
});
