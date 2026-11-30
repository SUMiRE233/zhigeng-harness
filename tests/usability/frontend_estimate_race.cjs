// Execute production app.js with a deliberately delayed estimate response.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const dir=path.resolve(__dirname,'../web');
let prefix=fs.readFileSync(path.join(dir,'frontend_refresh.cjs'),'utf8').split('\n(async()=>{')[0];
if(process.argv[2]) prefix=prefix.replace('process.argv[2] || path.join(root,"src/byte_app/static/app.js")',JSON.stringify(path.resolve(process.argv[2])));
const fixture=new Function('require','__dirname',prefix+'\nreturn fixture;')(require,dir);

async function scenario(change,continuing=false){
 const original=vm.createContext,calls=[];
 let release,started;
 const waiting=new Promise(resolve=>{started=resolve;});
 const delayed=new Promise(resolve=>{release=resolve;});
 vm.createContext=sandbox=>{
  const base=sandbox.fetch;
  sandbox.fetch=async(url,options={})=>{
   calls.push({url,method:options.method || 'GET',body:options.body});
   if(url==='/api/estimate'){
    started();await delayed;
    return {ok:true,json:async()=>({status:'ready',character_count:1234,character_limit:200000,model_calls:0})};
   }
   const response=await base(url,options);
   if(url!=='/api/state')return response;
   const value=await response.json();value.projects=['A','B'];value.budget={limit:6,reserved:0,remaining:6};
   return {ok:true,json:async()=>value};
  };
  return original(sandbox);
 };
 let f;try{f=await fixture();}finally{vm.createContext=original;}
 f.elements.get('question').value='Q1';f.elements.get('records').value='old';
 const pending=f.elements.get(continuing?'estimate-follow':'estimate-new').click();
 await waiting;
 assert.equal(f.elements.get('question').disabled,false,'question remains editable during estimate');
 const fire=async(id,type)=>{for(const handler of f.elements.get(id).handlers[type] || [])await handler();};
 await change(f,fire);
 const preserved=f.elements.get('question').value;
 assert.match(f.elements.get('input-estimate').textContent,/待更新/);
 release();await pending;
 assert.equal(f.elements.get('question').value,preserved,'response must not replace current input');
 assert.match(f.elements.get('input-estimate').textContent,/待更新/);
 assert.ok(!f.elements.get('input-estimate').textContent.includes('1234'),'stale Q1 estimate must not repaint');
 assert.match(f.elements.get('status').textContent,/旧估算已丢弃/);
 assert.equal(calls.filter(c=>c.url==='/api/estimate').length,1,'no automatic estimate retry');
 assert.ok(!calls.some(c=>['/api/ask','/api/resume','/api/publish'].includes(c.url)),'no generation or publication');
 assert.match(f.elements.get('workspace').textContent,/已预留 0.*剩余 6/,'no reservation increase');
}
(async()=>{
 await scenario(async(f,fire)=>{f.elements.get('question').value='Q2 更长的新问题';await fire('question','input');});
 await scenario(async(f,fire)=>{f.elements.get('question').value='Q2';await fire('question','input');f.elements.get('question').value='Q1';await fire('question','input');});
 await scenario(async(f,fire)=>{f.elements.get('records').value='new';await fire('records','change');},true);
 await scenario(async(f,fire)=>{f.elements.get('projects').value='B';await fire('projects','change');});
 console.log(JSON.stringify({passed:4,scenarios:['edit-before-response','edit-and-return-same-text','history-selection-invalidates','project-selection-invalidates'],generation_requests:0,reservations_added:0,network_requests:0}));
})().catch(error=>{console.error(error);process.exitCode=1;});
