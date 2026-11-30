const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const dir=path.resolve(__dirname,'../web');
const prefix=fs.readFileSync(path.join(dir,'frontend_refresh.cjs'),'utf8').split('\n(async()=>{')[0];
const fixture=new Function('require','__dirname',prefix+'\nreturn fixture;')(require,dir);
(async()=>{
 const original=vm.createContext,calls=[];
 vm.createContext=sandbox=>{
  const base=sandbox.fetch;
  sandbox.fetch=async(url,options={})=>{
   calls.push({url,options});
   if(url==='/api/estimate')return {ok:true,json:async()=>({status:'ready',character_count:1234,character_limit:200000,model_calls:0})};
   if(url==='/api/resume')return {ok:true,json:async()=>({status:'completed',model_calls:0})};
   const response=await base(url,options);
   if(url!=='/api/state')return response;
   const value=await response.json();value.mode='gateway';value.remaining=0;value.budget={limit:6,reserved:6,remaining:0};
   return {ok:true,json:async()=>value};
  };
  return original(sandbox);
 };
 let f;try{f=await fixture();}finally{vm.createContext=original;}
 assert.match(f.elements.get('workspace').textContent,/总上限 6.*已预留 6.*剩余 0/);
 for(const id of ['ask','continue-ask','retry'])assert.equal(f.elements.get(id).disabled,true,id);
 for(const id of ['view','compare','estimate-new'])assert.equal(f.elements.get(id).disabled,false,id);
 f.elements.get('issues').value='issue';
 for(const handler of f.elements.get('issues').handlers.change)await handler();
 assert.equal(f.elements.get('resume').disabled,false,'completed replay stays usable');
 f.elements.get('records').value='old';await f.elements.get('view').click();
 assert.match(f.elements.get('answer').textContent,/ORIGINAL_ALLOWED_TEXT/);
 f.elements.get('question').value='保留这条输入';await f.elements.get('estimate-new').click();
 assert.match(f.elements.get('input-estimate').textContent,/1234.*200000/);
 assert.equal(f.elements.get('question').value,'保留这条输入');
 for(const handler of f.elements.get('question').handlers.input)await handler();
 assert.match(f.elements.get('input-estimate').textContent,/待更新/);
 await f.elements.get('resume').click();
 assert.ok(!calls.some(c=>['/api/ask','/api/publish'].includes(c.url)));
 assert.equal(calls.filter(c=>c.url==='/api/estimate').length,1);
 console.log(JSON.stringify({passed:4,scenarios:['quota-zero-blocks-new-only','read-and-completed-replay-usable','explicit-estimate-no-generation','edit-marks-stale-input-preserved'],network_requests:0}));
})().catch(error=>{console.error(error);process.exitCode=1;});
