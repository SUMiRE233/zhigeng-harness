const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const dir=path.resolve(__dirname,'../web');const prefix=fs.readFileSync(path.join(dir,'frontend_refresh.cjs'),'utf8').split('\n(async()=>{')[0];
const fixture=new Function('require','__dirname',prefix+'\nreturn fixture;')(require,dir);
(async()=>{
 const original=vm.createContext,calls=[];
 const ref={paragraph_id:'p',version_id:'v',source_key:{namespace:'local',upstream_source_id:'s'}};
 const r1={status:'available',record_id:'old',project:'A',question:'R1 原问题',answer:'R1 回答',citations:[ref]};
 const r2={...r1,record_id:'new',question:'R2 原问题',answer:'R2 回答'};
 const issues=[{issue_id:'issue',question:r1.question,gap:'I1 缺口',input_status:'available',publication_status:'publication_linked',attempt_status:'completed'}];
 vm.createContext=sandbox=>{const base=sandbox.fetch;sandbox.fetch=async(url,options={})=>{
  const data=options.body?JSON.parse(options.body):{};calls.push({url,data});let value;
  if(url==='/api/answer')value=data.record_id==='new'?r2:r1;
  else if(url==='/api/compare')value={status:'available',old:r1,new:r2,added_citations:[]};
  else if(url==='/api/citation')value={status:'available',current_title:data.record_id==='old'?'R1 来源':'R2 来源',current_identity:{publication_class:'personal_input',publisher_id:'本人'},source:{version_id:'v',paragraph:{id:'p',text:data.record_id==='old'?'R1 原文':'R2 原文'},published_at:'t',effective_from:'t',ingested_at:'t'}};
  else if(url==='/api/create'){issues.push({issue_id:'i2',question:r2.question,gap:data.gap,input_status:'not_recorded',publication_status:'not_published',attempt_status:'not_started'});value={status:'pending',issue_id:'i2'};}
  else if(url==='/api/confirm')value={status:'input_recorded'};
  else{const response=await base(url,options);if(url!=='/api/state')return response;value=await response.json();value.records=[r1,r2];value.issues=issues;}
  return {ok:true,json:async()=>structuredClone(value)};
 };return original(sandbox);};
 let f;try{f=await fixture();}finally{vm.createContext=original;}
 const e=id=>f.elements.get(id),change=async()=>{for(const fn of e('issues').handlers.change)await fn();};
 e('issues').value='issue';await change();await e('nav-issues').click();await e('compare').click();
 assert.equal(e('panel-qa').hidden,true);assert.equal(e('panel-issues').hidden,false);
 for(const [id,rid,source] of [['old-answer','old','R1 原文'],['new-answer','new','R2 原文']]){
  await e(id).children.find(el=>el.tagName==='BUTTON').click();
  assert.equal(calls.filter(c=>c.url==='/api/citation').at(-1).data.record_id,rid);
  assert.match(e('citation').textContent,new RegExp(source));assert.equal(e('citation-close').hidden,false);
  assert.equal(e('panel-qa').hidden,true,'source visible without entering QA');
 }
 await e('citation-close').click();assert.equal(e('citation').textContent,'');
 e('statement').value='I1旧输入';e('publish-title').value='I1旧标题';e('publish-text').value='I1旧正文';e('gap').value='I1旧缺口';
 e('records').value='new';await e('open-issue').click();
 assert.equal(e('issues').value,'');assert.match(e('issue-origin').textContent,/R2 原问题/);
 for(const id of ['statement','publish-title','publish-text','gap','old-answer','new-answer','comparison-note','citation'])assert.equal(e(id).value || e(id).textContent,'',id);
 e('statement').value='针对R2的补充';await e('confirm').click();await e('resume').click();
 assert.ok(!calls.some(c=>['/api/confirm','/api/resume','/api/publish'].includes(c.url)),'must not write into I1');
 e('issues').value='issue';await change();assert.match(e('issue-origin').textContent,/R1 原问题/);
 e('records').value='new';await e('open-issue').click();e('gap').value='R2 缺口';await e('create').click();
 assert.equal(calls.find(c=>c.url==='/api/create').data.record_id,'new');assert.equal(e('issues').value,'i2');assert.match(e('issue-origin').textContent,/R2 原问题/);
 e('statement').value='R2明确输入';await e('confirm').click();assert.equal(calls.filter(c=>c.url==='/api/confirm').at(-1).data.issue_id,'i2');
 console.log(JSON.stringify({passed:2,scenarios:['two-answers-old-issue-reset-write-gate','comparison-old-new-shared-visible-citations'],model_requests:0,network_requests:0}));
})().catch(error=>{console.error(error);process.exitCode=1;});
