"use strict";
let teamRevision=0,teamPolling=false,teamTimer=null,teamData={subscriptions:[],results:[]};
let teamDisplayed=null,teamTasks=[],teamDecision=null,teamImportDraft=null;
const teamId=()=>globalThis.crypto?.randomUUID ? crypto.randomUUID() : Date.now().toString(36)+Math.random().toString(36).slice(2);
const teamLabels={active:"关注中",completed:"原缺口已补齐，订阅已结束",cancelled:"已取消",expired:"已到期",new_answer_saved:"新回答已保存",pending_verification:"发现冲突，等待有权核验",conflict_unresolved:"冲突仍未解决",gap_incomplete:"原缺口仍未补齐",generation_failed:"重答失败，没有自动重试",result_unknown:"结果未知，没有自动重试",incomplete:"结果不完整",deferred_budget:"受本次调用上限限制，尚未处理"};
function teamButton(label,fn){const b=node('button',label);b.className='secondary';b.addEventListener('click',()=>run(fn));return b;}
function teamClear(){teamRevision++;teamDisplayed=null;['team-old','team-new','team-candidates'].forEach(id=>$(id)?.replaceChildren());if($('team-original'))$('team-original').hidden=true;clearCitation();}
function teamSubscription(){return teamData.subscriptions.find(s=>s.record_id===$('records').value);}
function teamFollowInfo(){const s=teamSubscription();$('follow-state').textContent=s?`${teamLabels[s.status]||s.status} · ${s.focus.gap||'关注后续结论变化'} · ${s.expires_at?'到期 '+s.expires_at:'直到取消'}`:'选择团队新问答查看关注；旧记录不自动猜测关注范围。';}
async function teamRequest(action,data){const response=await fetch('/api/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-Byte-Token':token},body:JSON.stringify(data),cache:'no-store'});if(!response.ok)throw new Error('团队请求不可用，请检查服务；不会自动生成或重试。');return response.json();}
async function teamPoll(){
  if(!state.team_session || busy || teamPolling)return;
  teamPolling=true;const revision=teamRevision;
  try{const value=await teamRequest('follow_list',{});if(revision!==teamRevision)return;
    if(value.status!=='available'){teamData={subscriptions:[],results:[]};teamClear();clearReadPanels();$('team-updates').replaceChildren();$('team-poll-state').textContent='当前授权不可用，旧更新已隐藏。';return;}
    teamData=value;
    if(teamDisplayed && !value.results.some(r=>r.result_id===teamDisplayed.result_id)){teamClear();clearReadPanels();}
    const selected=$('records').value;
    if(selected && !value.subscriptions.some(s=>s.record_id===selected || s.latest_record_id===selected)){teamClear();clearReadPanels();}
    if(state.team_role==='verifier'){
      const current=$('verification-tasks').value,tasks=await teamRequest('verify_tasks',{});if(revision!==teamRevision)return;
      teamTasks=tasks.tasks||[];
      if(current && !teamTasks.some(t=>t.task_id===current)){options('verification-tasks',teamTasks,'task_id',t=>t.question,'选择当前可读核验任务');teamSelectTask();}
    }
    teamRenderUpdates();teamFollowInfo();$('team-poll-state').textContent='已检查当前授权更新 · '+new Date().toLocaleTimeString()+' · 未读不等于采用';
  }catch(error){if(revision===teamRevision){teamData={subscriptions:[],results:[]};teamClear();clearReadPanels();$('team-updates').replaceChildren();$('team-poll-state').textContent='更新暂不可读取，旧详情已隐藏；服务恢复后仅重新读取，不自动重答。';}}
  finally{teamPolling=false;}
}
async function teamRefresh(){
  if(!$('team-work'))return;
  $('team-work').hidden=!state.team_session;$('open-verification').hidden=state.team_role!=='verifier';
  if(!state.team_session)return;
  $('team-role').textContent=`固定本地会话：${{requester:'提问者',contributor:'资料贡献者',verifier:'项目核验负责人'}[state.team_role]||'团队成员'}。身份由服务端指定，网页不能提权。`;
  $('import-confirm').textContent='发布这份独立资料';
  $('open-issue').textContent='发布独立资料补齐';$('nav-issues').textContent='历史个人事项';
  if($('linked-label'))$('linked-label').hidden=true;
  // Refresh occurs inside run(); read directly rather than skipping because busy.
  const revision=teamRevision,value=await teamRequest('follow_list',{});if(revision!==teamRevision)return;
  teamData=value.status==='available'?value:{subscriptions:[],results:[]};
  if(teamDisplayed && !teamData.results.some(r=>r.result_id===teamDisplayed.result_id)){teamClear();clearReadPanels();}
  teamRenderUpdates();teamFollowInfo();
  if(teamTimer===null && typeof setInterval==='function')teamTimer=setInterval(teamPoll,4000);
}
function teamRenderUpdates(){
  const box=$('team-updates');box.replaceChildren();const ids=new Set(teamData.subscriptions.filter(s=>s.project===currentProject()).map(s=>s.subscription_id));
  const results=teamData.results.filter(r=>ids.has(r.subscription_id));
  if(!results.length){box.append(node('p','暂无当前可读更新。页面会自动检查，不会自动提问。'));return;}
  for(const result of results){const sub=teamData.subscriptions.find(s=>s.subscription_id===result.subscription_id),card=node('article','');card.className='team-update'+(result.unread?' unread':'');
    card.append(node('h4',(result.unread?'未读 · ':result.viewed_at?'已查看 · ':'状态记录 · ')+(teamLabels[result.status]||result.status)),node('p','原问题：'+sub.question),node('p',result.reason),node('p',`时间：${result.created_at}；依据版本：${result.version_id}。核验与新答保存均不代表采用。`));
    card.append(teamButton(result.new_record_id?'查看原问与新旧引用':'返回原问题',()=>teamOpenResult(result.result_id)));
    if(result.unread)card.append(teamButton('标记已查看',async()=>{const value=await api('follow_read',{result_id:result.result_id});await teamRefresh();message(value.status==='viewed'?'已记录查看；未表示采用或业务完成。':'当前无权标记此更新。');}));box.append(card);
  }
}
async function teamOpenResult(id){
  const revision=teamRevision,value=await teamRequest('follow_list',{});if(revision!==teamRevision)return;
  const result=value.results?.find(r=>r.result_id===id);if(!result){teamClear();clearReadPanels();message('更新已不可读，旧详情已清除。');return;}
  const old=await api('answer',{record_id:result.original_record_id});if(revision!==teamRevision || old.status!=='available')return;
  const fresh=result.new_record_id?await api('answer',{record_id:result.new_record_id}):null;if(revision!==teamRevision || fresh && fresh.status!=='available')return;
  teamDisplayed=result;renderAnswer('team-old',old,'原回答（保留原文）');$('team-new').replaceChildren();if(fresh)renderAnswer('team-new',fresh,'本次更新后的新回答');
  $('team-original').hidden=false;showPanel('qa');$('team-comparison').scrollIntoView?.({behavior:'smooth',block:'nearest'});
}
async function teamAsk(){const value=await api('follow_ask',{question:needed($('question').value,'请填写问题'),project:currentProject()});await refresh();if(value.status==='saved'){$('records').value=value.record_id;renderAnswer('answer',value);teamFollowInfo();}report(value);}
async function teamEstimate(){const revision=estimateRevision,question=$('question').value,project=currentProject();const value=await api('follow_estimate',{question:needed(question,'请填写问题'),project});if(revision!==estimateRevision || question!==$('question').value || project!==currentProject()){estimateStale();return;}if(value.character_count!==undefined)$('input-estimate').textContent=`团队问答完整字符数 ${value.character_count} / ${value.character_limit}；不是 token 数，未生成或预留。`;report(value);}
async function teamImport(payload){const fingerprint=JSON.stringify(payload);if(!teamImportDraft || teamImportDraft.fingerprint!==fingerprint)teamImportDraft={fingerprint,id:teamId()};const value=await api('contribute',{publication_id:teamImportDraft.id,...payload,project:payload.project||currentProject()});cancelImport();await refresh();report(value);if(value.status==='published'){teamImportDraft=null;showPanel('qa');message('独立资料已发布；相关订阅已按当前权限检查，原提问者不必抄录或点击恢复。');}}
function teamRenderCandidates(value){
  const box=$('team-candidates');if(!box)return;box.replaceChildren();if(!state.team_session || !['saved','available'].includes(value.status))return;
  (value.conflict_candidates||[]).forEach((candidate,index)=>{const card=node('div','');card.append(node('p',candidate.summary));if((candidate.status||'unresolved')==='unresolved')card.append(teamButton('发起有权核验',async()=>{const result=await api('verify_start',{record_id:value.record_id,candidate_index:index});message(result.status==='pending_verification'?'核验已发起。负责人可在独立会话处理，普通贡献不能替代决定。':labels[result.status]||result.status);}));else card.append(node('p','历史矛盾已有决定处置；仍可核对原引用。'));box.append(card);});
}
async function teamConfigure(mode){const payload={record_id:needed($('records').value,'请选择具体回答'),mode};if($('follow-until').value && mode!=='continuous')payload.expires_at=new Date($('follow-until').value).toISOString();const value=await api('follow_set',payload);await teamRefresh();report(value);}
async function teamLoadTasks(){const value=await api('verify_tasks',{});teamTasks=value.tasks||[];options('verification-tasks',teamTasks,'task_id',t=>t.question,'选择当前可读核验任务');teamSelectTask();}
function teamSelectTask(){teamDecision=null;['verification-conclusion','verification-reason','verification-from','verification-until'].forEach(id=>$(id).value='');$('verification-evidence').replaceChildren();$('verification-result').textContent='';const task=teamTasks.find(t=>t.task_id===$('verification-tasks').value);if(!task)return;
  $('verification-evidence').append(node('p',`项目 ${task.project} · 责任范围 ${task.scope} · ${task.candidate.summary}`));
  task.evidence.forEach((e,index)=>{const item=node('div','');item.className='team-evidence';item.append(node('p',`证据 ${index+1} · 版本 ${e.reference.version_id}`),node('p',e.source.paragraph?.text||'当前不可读'));
    const label=node('label','本决定如何处理此证据'),select=node('select','');select.id='disposition-'+index;for(const [key,title] of [['','请选择处置'],['current','当前适用'],['limited','限定适用'],['superseded','本范围被取代']]){const opt=node('option',title);opt.value=key;select.append(opt);}label.append(select);item.append(label);
    const applies=node('label','适用范围 / 限制'),input=node('textarea','');input.id='applicability-'+index;input.rows=2;applies.append(input);item.append(applies);$('verification-evidence').append(item);});
}
async function teamSubmitDecision(){const task=teamTasks.find(t=>t.task_id===$('verification-tasks').value);if(!task)throw new Error('请选择当前可读任务');const decision={decision_id:teamDecision?.id||teamId(),task_id:task.task_id,scope:task.scope,conclusion:needed($('verification-conclusion').value,'请填写明确决定'),reason:needed($('verification-reason').value,'请填写理由'),dispositions:task.evidence.map((_,i)=>({evidence_index:i+1,status:needed($('disposition-'+i).value,'请逐条选择证据处置'),applicability:needed($('applicability-'+i).value,'请逐条填写适用范围')})),effective_from:$('verification-from').value?new Date($('verification-from').value).toISOString():teamDecision?.from||new Date().toISOString(),effective_to:$('verification-until').value?new Date($('verification-until').value).toISOString():null};teamDecision={id:decision.decision_id,from:decision.effective_from};const value=await api('verify_decide',{decision});$('verification-result').textContent=value.status==='decision_published'?'决定来源已发布。相关原问题自动检查；未来生效不会提前执行。':(teamLabels[value.status]||labels[value.status]||value.status)+'；未自动重试。';report(value);}
if($('team-work')){
  bind('follow-gap',()=>teamConfigure('gap'));bind('follow-change',()=>teamConfigure('change'));bind('follow-continuous',()=>teamConfigure('continuous'));
  bind('follow-stop',async()=>{const sub=teamSubscription();if(!sub)throw new Error('请选择可读订阅');report(await api('follow_cancel',{subscription_id:sub.subscription_id}));await teamRefresh();});
  bind('team-original',async()=>{if(!teamDisplayed)return;const value=await api('answer',{record_id:teamDisplayed.original_record_id});if(value.status==='available'){$('records').value=value.record_id;renderAnswer('answer',value);teamFollowInfo();$('answer').scrollIntoView?.({block:'nearest'});}});
  bind('open-verification',async()=>{showPanel('verification');await teamLoadTasks();});bind('verification-refresh',teamLoadTasks);bind('verification-submit',teamSubmitDecision);
  $('verification-tasks').addEventListener('change',teamSelectTask);$('records').addEventListener('change',()=>{teamClear();teamFollowInfo();});projectControl?.addEventListener('change',()=>{teamClear();teamRenderUpdates();teamFollowInfo();});
}
