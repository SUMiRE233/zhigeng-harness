// Reuse the existing DOM fixture; execute production event handlers, no network.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const oldDir=path.resolve(__dirname,'../web');
const prefix=fs.readFileSync(path.join(oldDir,'frontend_refresh.cjs'),'utf8').split('\n(async()=>{')[0];
const fixture=new Function('require','__dirname',prefix+'\nreturn fixture;')(require,oldDir);
(async()=>{
  const captured=[],added=[];const original=vm.createContext;
  vm.createContext=sandbox=>{
    const base=sandbox.fetch;
    sandbox.fetch=async(url,options={})=>{
      if(url==='/api/ask'){
        const data=JSON.parse(options.body);captured.push(data);
        const value={status:'saved',record_id:'follow-'+captured.length,project:data.project,question:data.question,answer:'【模拟】只核对上下文，不判断业务结论',citations:[],model_calls:1};
        added.push(value);return {ok:true,json:async()=>structuredClone(value)};
      }
      const response=await base(url,options);
      if(url!=='/api/state')return response;
      const value=await response.json();
      value.projects=['A','B'];value.records=value.records.map(r=>({...r,project:'A'}));
      value.records.push({record_id:'b-original',question:'B root',project:'B'},...added);
      value.issues=value.issues.map(i=>({...i,project:'A'}));
      return {ok:true,json:async()=>value};
    };
    return original(sandbox);
  };
  let f;try{f=await fixture();}finally{vm.createContext=original;}
  assert.equal(f.elements.get('projects').value,'A');
  f.elements.get('records').value='new';f.elements.get('question').value='保持上海服饰预算17，继续呢？';
  await f.elements.get('continue-ask').click();
  assert.deepEqual(captured[0],{question:'保持上海服饰预算17，继续呢？',project:'A',continue_record_id:'new'});
  f.elements.get('projects').value='B';
  for(const handler of f.elements.get('projects').handlers.change)await handler();
  f.emptyPanels();assert.equal(f.elements.get('question').value,'');assert.equal(f.elements.get('issues').value,'');
  assert.ok(f.elements.get('records').children.every(option=>!option.value || option.value==='b-original'));
  f.elements.get('question').value='B独立新问题';await f.elements.get('ask').click();
  assert.deepEqual(captured[1],{question:'B独立新问题',project:'B'});
  assert.ok(!captured.some(payload=>'messages' in payload || 'conversation_record_ids' in payload));
  console.log(JSON.stringify({passed:2,scenarios:['explicit-follow-selected','switch-project-clears-and-new-question-no-chain'],external_requests:0}));
})().catch(error=>{console.error(error);process.exitCode=1;});
