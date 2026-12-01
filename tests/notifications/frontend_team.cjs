const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const dir=path.resolve(__dirname,'../web');
const prefix=fs.readFileSync(path.join(dir,'frontend_refresh.cjs'),'utf8').split('\n(async()=>{')[0];
const fixture=new Function('require','__dirname',prefix+'\nreturn fixture;')(require,dir);
(async()=>{
 const create=vm.createContext;let ctx,release,delay=false,revoked=false,read=false,submitted=null;const calls=[];
 const sub={subscription_id:'sub',record_id:'old',latest_record_id:'new',project:'A',question:'original question',focus:{gap:'requested missing fact'},status:'active',expires_at:null};
 const result={result_id:'result',subscription_id:'sub',original_record_id:'old',new_record_id:'new',status:'new_answer_saved',reason:'new evidence filled original question',created_at:'now',version_id:'v-new',unread:true};
 vm.createContext=sandbox=>{const original=sandbox.fetch;sandbox.setInterval=()=>1;sandbox.clearInterval=()=>{};
 sandbox.fetch=async(url,options={})=>{calls.push(url);
  if(url==='/api/follow_list'){if(delay)await new Promise(resolve=>release=resolve);return {ok:true,json:async()=>({status:'available',subscriptions:revoked?[]:[sub],results:revoked?[]:[{...result,unread:!read,viewed_at:read?'now':null}]})};}
  if(url==='/api/follow_read'){read=true;return {ok:true,json:async()=>({status:'viewed'})};}
  if(url==='/api/verify_tasks')return {ok:true,json:async()=>({status:'available',tasks:[{task_id:'task',project:'A',scope:'retail-applications',question:'original question',candidate:{summary:'Conflict'},evidence:[{reference:{version_id:'v1'},source:{paragraph:{text:'Original evidence'}}}]}]})};
  if(url==='/api/verify_decide'){submitted=JSON.parse(options.body).decision;return {ok:true,json:async()=>({status:'decision_published'})};}
  const response=await original(url,options);if(url!=='/api/state')return response;
  const value=await response.json();return {ok:true,json:async()=>({...value,team_session:'requester',team_role:'requester',projects:['A','B']})};};ctx=create(sandbox);return ctx;};
 let f;try{f=await fixture();}finally{vm.createContext=create;}
 vm.runInContext(fs.readFileSync(path.resolve(__dirname,'../../src/byte_app/static/team.js'),'utf8'),ctx);
 await vm.runInContext('teamRefresh()',ctx);
 assert.match(f.elements.get('team-updates').textContent,/original question/);
 assert.equal(f.elements.get('open-verification').hidden,true);
 await vm.runInContext('teamOpenResult("result")',ctx);assert.match(f.elements.get('team-new').textContent,/REVOKED_NEW_ANSWER/);
 const readButton=f.elements.get('team-updates').children[0].children.find(e=>e.tagName==='BUTTON' && e.textContent.includes('标记'));
 await readButton.click();assert.equal(read,true);assert.match(f.elements.get('team-updates').textContent,/已查看/);
 revoked=true;await vm.runInContext('teamPoll()',ctx);assert.equal(f.elements.get('team-new').textContent,'');assert.equal(f.elements.get('team-updates').textContent.includes('original question'),false);
 revoked=false;delay=true;const pending=vm.runInContext('teamPoll()',ctx);await new Promise(resolve=>setImmediate(resolve));
 vm.runInContext('teamClear(); document.getElementById("projects").value="B";',ctx);release();await pending;
 assert.equal(f.elements.get('team-new').textContent,'');
 assert.equal(calls.some(url=>['/api/ask','/api/follow_ask','/api/verify_resume'].includes(url)),false);
 // T22-R1 regression: conflict candidate rendered WITHOUT opening update detail must clear on revocation + refresh/poll!
 revoked=false;vm.runInContext('teamRenderCandidates({status:"saved",record_id:"new",conflict_candidates:[{summary:"STALE_CONFLICT_CANDIDATE",status:"unresolved"}]})',ctx);
 assert.match(f.elements.get('team-candidates').textContent,/STALE_CONFLICT_CANDIDATE/);
 revoked=true;f.scenario.revoked=true;f.elements.get('records').value='';
 await vm.runInContext('refresh()',ctx);
 assert.equal(f.elements.get('team-candidates').textContent,'','T22-R1: team-candidates must be cleared when source is revoked');
 f.scenario.revoked=false;revoked=false;
 delay=false;await vm.runInContext('teamLoadTasks()',ctx);f.elements.get('verification-tasks').value='task';vm.runInContext('teamSelectTask()',ctx);
 const Element=f.elements.get('question').constructor;
 for(const [id,tag,value] of [['disposition-0','select','current'],['applicability-0','textarea','Shanghai retail scope']]){const element=new Element(tag);element.value=value;f.elements.set(id,element);}
 f.elements.get('verification-conclusion').value='Explicit scoped decision';f.elements.get('verification-reason').value='Reason with evidence';
 await vm.runInContext('teamSubmitDecision()',ctx);assert.equal(submitted.scope,'retail-applications');assert.equal(submitted.dispositions[0].status,'current');assert.equal(calls.filter(url=>url==='/api/verify_decide').length,1);
 console.log(JSON.stringify({passed:6,checks:['poll-displays-original-question','fixed-role-no-escalation','read-and-compare','revocation-clears-details','late-poll-no-repaint','single-explicit-verifier-submit'],model_requests:0,external_requests:0}));
})().catch(error=>{console.error(error);process.exitCode=1;});
