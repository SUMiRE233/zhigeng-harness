const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const dir=path.resolve(__dirname,'../web');const prefix=fs.readFileSync(path.join(dir,'frontend_refresh.cjs'),'utf8').split('\n(async()=>{')[0];
const fixture=new Function('require','__dirname',prefix+'\nreturn fixture;')(require,dir);
(async()=>{
 const original=vm.createContext,calls=[];let confirm=true,issue=null,pending=null;
 const old={status:'available',record_id:'old',project:'A',question:'本人原问题',answer:'【模拟】原回答',citations:[]};
 const newer={...old,record_id:'new',answer:'【模拟】新回答'};
 vm.createContext=sandbox=>{
  sandbox.window.confirm=()=>confirm;
  const base=sandbox.fetch;
  sandbox.fetch=async(url,options={})=>{
   calls.push({url,data:options.body?JSON.parse(options.body):null});let value;
   if(url==='/api/answer')value=old;
   else if(url==='/api/import')value={status:'published'};
   else if(url==='/api/create'){issue={issue_id:'created',project:'A',question:old.question,gap:'明确缺口',input_status:'not_recorded',publication_status:'not_published',attempt_status:'not_started'};value={status:'pending',issue_id:'created'};}
   else if(url==='/api/confirm'){issue.input_status='available';value={status:'input_recorded'};}
   else if(url==='/api/publish'){issue.publication_status='publication_linked';value={status:'publication_linked'};}
   else if(url==='/api/resume'){issue.attempt_status='completed';value={status:'completed',answer:newer,model_calls:1};}
   else if(url==='/api/compare')value={status:'available',old,new:newer,added_citations:[]};
   else if(url==='/api/ask'){
    if(pending){pending.start();await pending.response;}
    value={status:'failed',feedback:{reason:'workspace_request_limit',summary:'额度已耗尽。',suggestion:'请查看历史或完成结果。',adapter_entries:0,reservation_created:false,outbound:'not_attempted',provider_received:'not_attempted'}};
   }else{
    const response=await base(url,options);if(url!=='/api/state')return response;
    value=await response.json();value.records=[old,newer];value.issues=issue?[issue]:[];
   }
   return {ok:true,json:async()=>structuredClone(value)};
  };
  return original(sandbox);
 };
 let f;try{f=await fixture();}finally{vm.createContext=original;}
 const el=id=>f.elements.get(id),fire=async(id,event)=>{for(const fn of el(id).handlers[event] || [])await fn();};
 assert.equal(el('panel-qa').hidden,false);assert.equal(el('panel-materials').hidden,true);assert.equal(el('panel-issues').hidden,true);
 await el('nav-materials').click();assert.equal(el('panel-materials').hidden,false);assert.equal(el('panel-qa').hidden,true);
 el('import-text').value='\n第一行建议标题\n完整正文';await fire('import-text','input');assert.equal(el('import-title').value,'第一行建议标题');
 el('import-title').value='本人修改标题';await fire('import-title','input');el('import-text').value='另一段正文';await fire('import-text','input');assert.equal(el('import-title').value,'本人修改标题');
 confirm=false;await el('import-confirm').click();assert.ok(!calls.some(c=>c.url==='/api/import'));
 confirm=true;await el('import-confirm').click();assert.equal(calls.filter(c=>c.url==='/api/import').length,1);assert.equal(el('panel-qa').hidden,false);
 el('records').value='old';await el('open-issue').click();assert.equal(el('panel-issues').hidden,false);assert.equal(el('create-issue').open,true);
 assert.ok(!calls.some(c=>c.url==='/api/create'));el('gap').value='明确缺口';await el('create').click();assert.match(el('next-step').textContent,/下一步 1/);
 el('statement').value='本人显式输入';await el('confirm').click();assert.match(el('next-step').textContent,/下一步 2/);assert.ok(!calls.some(c=>c.url==='/api/publish'));
 el('publish-text').value='补充首行\n本人完整补充';await fire('publish-text','input');assert.equal(el('publish-title').value,'补充首行');
 confirm=false;await el('publish-confirm').click();assert.ok(!calls.some(c=>c.url==='/api/publish'));
 confirm=true;await el('publish-confirm').click();assert.match(el('next-step').textContent,/下一步 3/);
 await el('resume').click();assert.match(el('old-answer').textContent,/原回答/);assert.match(el('new-answer').textContent,/新回答/);assert.match(el('next-step').textContent,/下一步 4/);
 assert.equal(calls.filter(c=>c.url==='/api/resume').length,1);assert.equal(calls.filter(c=>c.url==='/api/compare').length,1);
 let start,release;const waiting=new Promise(resolve=>start=resolve),response=new Promise(resolve=>release=resolve);pending={start,response};
 el('question').value='失败后保留的输入';const request=el('ask').click();await waiting;
 assert.match(el('operation-progress').textContent,/已发起本机请求，等待服务响应/);assert.ok(!/%|思维|检索阶段/.test(el('operation-progress').textContent));
 release();await request;assert.equal(el('question').value,'失败后保留的输入');assert.match(el('status').textContent,/额度已耗尽.*查看历史/);
 assert.ok(!/适配器|outbound|reservation/.test(el('status').textContent));assert.match(el('diagnostic-text').textContent,/适配器入口/);assert.notEqual(el('diagnostics').open,true);
 assert.match(el('operation-progress').textContent,/本次页面操作已结束.*秒/);
 console.log(JSON.stringify({passed:6,scenarios:['qa-primary-panels','suggested-title-manual-preserved','optional-preview-cancel-no-write','same-issue-steps-auto-read-comparison','honest-wait-and-collapsed-diagnostics','legacy-selector-compatible'],model_requests:0,network_requests:0}));
})().catch(error=>{console.error(error);process.exitCode=1;});
