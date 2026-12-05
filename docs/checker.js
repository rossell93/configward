'use strict';
const object=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const text=x=>typeof x==='string'&&x.trim().length>0;
function inspect(raw){
const f=[];
const add=(code,message,level='error')=>f.push({code,message,level});
if(!raw.trim()){add('EMPTY','Configuration is empty.');return f;}
if(new TextEncoder().encode(raw).length>1000000){add('SIZE','Input exceeds inspection limit.','warning');return f;}
const secret=/-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----|\b(?:ghp_|github_pat_|sk-ant-|sk-proj-)[A-Za-z0-9_-]{20,}/;
raw.split(/\r?\n/).forEach((line,i)=>{if(secret.test(line))add('SECRET','Possible embedded credential on line '+(i+1)+'. Review and rotate if real.');});
let depth=0,inString=false,escaped=false;
for(const char of raw){
  if(inString){if(escaped)escaped=false;else if(char==='\\')escaped=true;else if(char==='"')inString=false;}
  else if(char==='"')inString=true;
  else if(char==='['||char==='{'){if(++depth>128){add('SYNTAX','JSON nesting exceeds inspection limit.');return f;}}
  else if(char===']'||char==='}')depth--;
}
let c;try{c=JSON.parse(raw);}catch{add('SYNTAX','Invalid strict JSON.');return f;}
if(!object(c)){add('OBJECT','Expected a configuration object.');return f;}
if(Object.hasOwn(c,'mcpServers')&&Object.hasOwn(c,'servers')){add('SERVER_MAP_CONFLICT','Multiple MCP server mappings; choose the intended client format.');return f;}
const servers=Object.hasOwn(c,'mcpServers')?c.mcpServers:c.servers;
if(!object(servers)){add('SERVERS','No supported MCP server mapping found.','warning');return f;}
for(const s of Object.values(servers)){
if(!object(s)){add('ENTRY','MCP server entry must be an object.');continue;}
const keys=['command','url','httpUrl'];
const invalid=keys.filter(k=>Object.hasOwn(s,k)&&!text(s[k]));
for(const k of invalid)add('TRANSPORT_VALUE','MCP '+k+' must be a nonempty string.');
const n=keys.filter(k=>text(s[k])).length;
if(!n&&!invalid.length)add('TRANSPORT','No recognized command or URL.','warning');
if(Object.hasOwn(s,'args')&&(!Array.isArray(s.args)||!s.args.every(a=>typeof a==='string')))add('ARGS','MCP args must be an array of strings.');
for(const k of ['env','headers','http_headers']){if(Object.hasOwn(s,k)&&!object(s[k]))add('MAPPING','MCP '+k+' must be an object.');}
if(n>1)add('MULTI_TRANSPORT','Multiple transports defined.','warning');
}
return f;
}
if(typeof document!=='undefined'){
const input=document.getElementById('input'),out=document.getElementById('output');
function run(){const f=inspect(input.value);const errors=f.filter(x=>x.level==='error').length;out.textContent=errors+' error(s) / '+(f.length-errors)+' warning(s)\n\n'+(f.map(x=>x.level.toUpperCase()+' '+x.code+' — '+x.message).join('\n\n')||'No issues found by these limited checks.');}
function sample(){input.value=JSON.stringify({mcpServers:{local:{command:'example-tool',args:['--demo']},incomplete:{args:[42],env:[]}}},null,2);run();}
document.getElementById('run').addEventListener('click',run);
document.getElementById('sample').addEventListener('click',sample);
input.addEventListener('input',()=>{out.textContent='Configuration changed. Run checks again.';});
sample();
}
if(typeof module!=='undefined')module.exports={inspect};
