'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {activate}=require('../extension.cjs');

function document(path,text,scheme='file'){
  const doc={uri:{path,scheme,toString:()=>scheme+':'+path},languageId:'json',text,isClosed:false,getText(){return this.text;},offsetAt(){return this.text.length;},
    get lineCount(){return this.text.split('\n').length;},
    lineAt(i){return {text:this.text.split('\n')[i],range:{end:{line:i,character:this.text.split('\n')[i].length}}};}};
  return doc;
}
function host(docs){
  const events={},messages=[],values=new Map();
  let active=true;
  const register=key=>fn=>{events[key]=fn;return {dispose(){delete events[key];}};};
  const collection={set(uri,items){values.set(uri.toString(),items);},delete(uri){values.delete(uri.toString());},clear(){values.clear();},dispose(){values.clear();}};
  const api={
    languages:{createDiagnosticCollection:()=>collection},
    workspace:{textDocuments:docs,getConfiguration:()=>({get:()=>active}),
      onDidOpenTextDocument:register('open'),onDidSaveTextDocument:register('save'),
      onDidChangeTextDocument:register('change'),onDidCloseTextDocument:register('close'),
      onDidChangeConfiguration:register('config')},
    commands:{registerCommand:(name,fn)=>register('command')(fn)},
    window:{activeTextEditor:{document:docs[0]},showInformationMessage:m=>messages.push(m)},
    Range:class {constructor(...args){this.args=args;}},
    Diagnostic:class {constructor(range,message,severity){Object.assign(this,{range,message,severity});}},
    DiagnosticSeverity:{Error:0,Warning:1}
  };
  const ctx={subscriptions:[]};
  activate(ctx,api);
  return {api,events,values,messages,setEnabled:value=>{active=value;},
    dispose:()=>{for(const sub of ctx.subscriptions)sub.dispose();}};
}
test('activation, diagnostics on save, manual check and close',()=>{
  const doc=document('/repo/.mcp.json','{');
  const other=document('/repo/package.json','{');
  const h=host([doc,other]);
  try{
    assert.equal(h.values.get(doc.uri.toString())[0].code,'SYNTAX');
    assert.ok(!h.values.has(other.uri.toString()));
    doc.text='{"mcpServers":{}}';
    h.events.save(doc);
    assert.deepEqual(h.values.get(doc.uri.toString()),[]);
    h.events.command();
    assert.match(h.messages.at(-1),/0 finding/);
    h.events.close(doc);
    assert.ok(!h.values.has(doc.uri.toString()));
  }finally{h.dispose();}
});
test('the editor diagnostic spans the affected server key line',()=>{
  const doc=document('/repo/.mcp.json',['{','"mcpServers":{','"good":{"command":"demo"},',
    '"bad":{"command":"demo","args":[42]}','}','}'].join('\n'));
  const h=host([doc]);
  try{
    const entries=h.values.get(doc.uri.toString());
    assert.equal(entries.length,1);
    assert.equal(entries[0].code,'ARGS');
    assert.deepEqual(entries[0].range.args,[3,0,3,doc.lineAt(3).text.length]);
  }finally{h.dispose();}
});
test('the editor presents separate diagnostic ranges for escaped credential lines',()=>{
  const escaped=letter=>'\\u0067hp_'+letter.repeat(30);
  const doc=document('/repo/.mcp.json',['{','"mcpServers":{"demo":{"command":"demo","args":[',
    '"'+escaped('A')+'",','"'+escaped('B')+'"',']}}','}'].join('\r\n'));
  const h=host([doc]);
  try{
    const entries=h.values.get(doc.uri.toString());
    assert.deepEqual(entries.map(d=>[d.code,d.range.args[0]]),[['SECRET',2],['SECRET',3]]);
    assert(!JSON.stringify(entries).includes('ghp_'+'B'.repeat(30)));
  }finally{h.dispose();}
});
test('toggle setting and reject non-file documents',()=>{
  const doc=document('/repo/.mcp.json','{');
  const other=document('/repo/mcp.json','{','untitled');
  const h=host([doc,other]);
  try{
    assert.ok(!h.values.has(other.uri.toString()));
    h.setEnabled(false);
    h.events.config({affectsConfiguration:()=>true});
    assert.equal(h.values.size,0);
    h.events.command();
    assert.match(h.messages.at(-1),/disabled/);
    h.setEnabled(true);
    h.events.config({affectsConfiguration:()=>true});
    assert.equal(h.values.get(doc.uri.toString())[0].source,'ConfigWard');
  }finally{h.dispose();}
});
test('debounced changes refresh diagnostics, close cancels pending update',async()=>{
  const doc=document('/repo/.mcp.json','{');
  const h=host([doc]);
  try{
    doc.text='{"mcpServers":{}}';
    h.events.change({document:doc,contentChanges:[{}]});
    await new Promise(resolve=>setTimeout(resolve,300));
    assert.deepEqual(h.values.get(doc.uri.toString()),[]);
    doc.text='{';
    h.events.change({document:doc,contentChanges:[{}]});
    doc.isClosed=true;
    h.events.close(doc);
    await new Promise(resolve=>setTimeout(resolve,300));
    assert.ok(!h.values.has(doc.uri.toString()));
  }finally{h.dispose();}
});
test('large document is not copied into the checker',()=>{
  const doc=document('/repo/.mcp.json','x'.repeat(1000001));
  doc.getText=()=>{throw new Error('Unexpected full document read');};
  const h=host([doc]);
  try{assert.equal(h.values.get(doc.uri.toString())[0].code,'SIZE');}finally{h.dispose();}
});
