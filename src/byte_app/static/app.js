"use strict";
const $ = id => document.getElementById(id);
let token = "", busy = false, state = {records: [], issues: []};
let importDraft = null, publishDraft = null;
let estimateRevision = 0;
const projectControl = $("projects"); // Missing in an older cached page/DOM fixture.
const currentProject = () => projectControl ? projectControl.value : "A";
const linkedRequested = () => $("linked-mode")?.checked === true;
let selectedBlock = null;
let citationRevision = 0;
const labels = {available:"可读取",saved:"回答已生成并保存",published:"资料已导入",pending:"仍待确认",input_recorded:"本人输入已记录，尚不等于发布",already_recorded:"已记录输入，不会重复提交",publication_linked:"补充已独立发布并关联",completed:"新回答已保存，不等于采用或解决",not_ready:"尚未就绪，请先记录输入并独立发布",unavailable:"当前授权或关联不可用",incomplete:"结果未完成或未知，不会自动重试",failed:"操作失败，不会自动重试",started:"上次结果未知，不会自动重试",rejected:"请求被拒绝",cancelled:"已取消"};
function message(value) { $("status").textContent = value; }
function node(tag, value) { const el = document.createElement(tag); el.textContent = String(value); return el; }
function needed(value, title) { if (!value.trim()) throw new Error(title); return value; }
function clearReadPanels() {
  ["answer","citation","old-answer","new-answer"].forEach(id=>$(id).replaceChildren());
  $("comparison-note").textContent="";
  clearCitation();
}
function clearCitation() {
  citationRevision++;
  if(selectedBlock)selectedBlock.className="answer-block";
  selectedBlock=null;$("citation").replaceChildren();
  if($("citation-close"))$("citation-close").hidden=true;
}
async function openCitation(record_id,index,binding=null) {
  clearCitation();const revision=citationRevision;
  const value=await api("citation",{record_id,index});
  if(value.status === "available" && revision !== citationRevision){message("选择已变化，旧引用结果已丢弃。");return;}
  renderCitation(value,binding);report(value);
}
async function api(action, data) {
  const response = await fetch("/api/" + action, {method:"POST",headers:{"Content-Type":"application/json","X-Byte-Token":token},body:JSON.stringify(data),cache:"no-store"});
  if (!response.ok) throw new Error("本地请求被拒绝或服务不可用；不会自动重试。");
  const value = await response.json();
  if (value.status === "unavailable") {
    clearReadPanels();
    await refresh();
  }
  return value;
}
function report(value) {
  const f=value.feedback;
  if(f && ["failed","incomplete","unavailable","rejected","blocked","started"].includes(value.status)) {
    const transport={not_attempted:"未进入传输",attempted:"已进入传输过程，服务商接收未知",not_applicable:"离线模拟，不外发",unknown:"传输结果未知"};
    message(`${f.summary} ${f.suggestion} 适配器入口：${f.adapter_entries}；本次新预留：${f.reservation_created === true ? "是" : f.reservation_created === false ? "否" : "未知"}；${transport[f.outbound] || "传输未知"}。`);return;
  }
  message((value.reason === "context_char_limit" ? "完整上下文超过上限，未调用模型；请明确作为新问题" : labels[value.status] || "操作状态：" + value.status) + (value.model_calls !== undefined ? "；本次适配器入口次数（不是外发次数）：" + value.model_calls : "") + (value.needs_new_attempt ? "。需本人另外选择新尝试。" : ""));
}
function estimateStale() {estimateRevision++;if($("input-estimate"))$("input-estimate").textContent="输入用量待更新：问题、项目、选择或资料状态可能变化。可显式重新估算；提交时服务端会重新授权并组装，不截断、不压缩。";}
function requestButtons() {
  const exhausted=state.mode === "gateway" && (state.budget ? state.budget.remaining : state.remaining) === 0;
  ["ask","continue-ask","retry"].forEach(id=>{if($(id))$(id).disabled=busy || exhausted;});
  const issue=state.issues.find(i=>i.issue_id === $("issues").value);
  $("resume").disabled=busy || (exhausted && (!issue || issue.attempt_status !== "completed"));
}
function options(id, items, key, describe, empty) {
  const target = $(id), prior = target.value;
  target.replaceChildren(); const none = node("option", empty); none.value = ""; target.append(none);
  items.forEach((item, index) => { const option = node("option", `${index+1}. ${describe(item)}`); option.value = item[key]; target.append(option); });
  if (items.some(item => item[key] === prior)) target.value = prior;
}
function issueInfo() {
  const issue = state.issues.find(item => item.issue_id === $("issues").value);
  const phase = value => ({not_recorded:"尚未输入",not_published:"尚未发布",not_started:"尚未开始",intent_recorded:"发布意图已记录"}[value] || labels[value] || "待核对");
  $("issue-state").textContent = issue ? `缺口：${issue.gap}；事项仍为待确认。输入：${phase(issue.input_status)}；发布：${phase(issue.publication_status)}；恢复：${phase(issue.attempt_status)}` : "请选择当前有权读取的事项。";
  requestButtons();
}
async function refresh() {
  // A surviving issue does not authorize its old derived answer or citation.
  // Discard rendered reads before every refresh, including a failed refresh.
  clearReadPanels();
  estimateStale();
  const response = await fetch("/api/state", {cache:"no-store"});
  if (!response.ok) throw new Error("工作区暂不可读取。");
  const value = await response.json(); token = value.token; state = {...value, records:value.records || [], issues:value.issues || []};
  $("workspace").textContent = value.workspace ? `工作区：${value.workspace} · ${value.mode === "stub" ? "离线模拟（不判断业务结论）" : "真实模式（仅合成资料）"} · 保守预留 ${value.reserved} 次${value.remaining === null ? "" : " / 剩余 " + value.remaining + " 次"}` : "本人当前授权或工作区不可用";
  if(value.workspace && value.budget)$("workspace").textContent=`工作区：${value.workspace} · ${value.mode === "stub" ? "离线模拟，不判断业务结论" : "真实模式，仅合成资料"} · 真实请求总上限 ${value.budget.limit} / 已预留 ${value.budget.reserved} / 剩余 ${value.budget.remaining}。同工作区网页、终端及重开共享；预留不等于实际外发或计费。`;
  if(projectControl) {
    const projects = state.projects || (value.status === "available" ? ["A"] : []);
    const previous = projectControl.value;
    options("projects",projects.map(project=>({project})),"project",r=>r.project,"选择已授权项目");
    projectControl.value=projects.includes(previous) ? previous : projects[0] || "";
  }
  projectLists();
  if (!$("records").value) { $("answer").replaceChildren(); $("citation").replaceChildren(); }
  if (!$("issues").value) { $("old-answer").replaceChildren(); $("new-answer").replaceChildren(); $("comparison-note").textContent=""; }
  issueInfo();
}
function projectLists() {
  options("records",state.records.filter(r=>(r.project || "A")===currentProject()),"record_id",r=>r.question,"选择本人历史");
  options("issues",state.issues.filter(r=>(r.project || "A")===currentProject()),"issue_id",r=>r.gap,"选择待确认事项");
}
if(projectControl) projectControl.addEventListener("change",()=>{
  clearReadPanels();cancelImport();cancelPublish();$("records").value="";$("issues").value="";
  estimateStale();
  ["question","gap","statement","import-title","import-text","publish-title","publish-text"].forEach(id=>$(id).value="");
  projectLists();issueInfo();message("已切换项目；原选择及显示已清除，不继承其他项目上下文。");
});
async function run(fn) {
  if (busy) return;
  busy = true; document.querySelectorAll("button,select").forEach(el=>el.disabled=true); message("正在处理，请稍候；不会自动重试…");
  try { await fn(); }
  catch (error) { message(error.message || "操作未完成，不会自动重试。"); }
  finally { busy=false; document.querySelectorAll("button,select").forEach(el=>el.disabled=false);requestButtons(); }
}
function bind(id, fn) { $(id).addEventListener("click",()=>run(fn)); }
function cancelImport() { importDraft=null; $("import-preview-text").hidden=true; $("import-confirm").hidden=true; }
function cancelPublish() { publishDraft=null; $("publish-preview-text").hidden=true; $("publish-confirm").hidden=true; }
function renderAnswer(target, value, heading="回答") {
  const box=$(target); box.replaceChildren();
  clearCitation();
  if (value.status !== "available" && value.status !== "saved") { box.append(node("p",labels[value.status] || "当前不可读取")); return; }
  box.append(node("h3",heading),node("p","问题："+value.question));
  if(value.answer_mode === "linked" && Array.isArray(value.blocks)) {
    value.blocks.forEach((block,index)=>{
      const section=node("div","");section.className="answer-block";
      section.append(node("h4",`${index+1} · ${{conclusion:"关键结论",condition:"适用条件",gap:"待确认边界"}[block.kind] || "段落"}`),node("p",block.text));
      block.citation_indices.forEach(number=>{
        const button=node("button",`[${number}] 核对原文`);button.className="secondary";
        button.addEventListener("click",()=>run(()=>openCitation(value.record_id,number-1,{section,number:index+1,text:block.text,reference:number})));section.append(button);
      });box.append(section);
    });return;
  }
  box.append(node("p",value.answer),node("p","本记录仅保留全局引用，未推断结论与引用对应。"));
  (value.citations || []).forEach((ref,index)=>{
    const button=node("button",`引用 ${index+1} · ${ref.paragraph_id}`); button.className="secondary";
    button.addEventListener("click",()=>run(()=>openCitation(value.record_id,index))); box.append(button);
  });
}
function renderCitation(value,binding=null) {
  clearCitation();const box=$("citation");
  if(value.status !== "available") {box.append(node("p","当前无权展开引用"));return;}
  if(binding){selectedBlock=binding.section;selectedBlock.className="answer-block selected";box.append(node("p",`正在核对结论 ${binding.number} 的引用 [${binding.reference}]：${binding.text}`));}
  const s=value.source, identity=value.current_identity;
  box.append(node("h3","引用原文"),node("p",`当前来源标题：${value.current_title}；当前登记身份：${identity.publication_class} / ${identity.publisher_id}`),node("p",`原版本：${s.version_id}；段落：${s.paragraph.id}\n发布：${s.published_at}；生效：${s.effective_from}；接入：${s.ingested_at}`),node("p",s.paragraph.text));
  box.scrollIntoView({behavior:"smooth",block:"nearest"});
  if($("citation-close"))$("citation-close").hidden=false;
}
if($("citation-close"))$("citation-close").addEventListener("click",clearCitation);
if($("linked-mode"))$("linked-mode").addEventListener("change",()=>{estimateStale();clearReadPanels();});
bind("import-preview",async()=>{importDraft={title:needed($("import-title").value,"请填写标题"),text:needed($("import-text").value,"请粘贴完整正文"),confirmed:true,...(projectControl?{project:needed(currentProject(),"请选择授权项目")}:{} )};$("import-preview-text").textContent=importDraft.title+"\n\n"+importDraft.text+"\n\n身份：本人输入，不是组织批准。";$("import-preview-text").hidden=false;$("import-confirm").hidden=false;message("请核对完整正文，确认后才会导入。");});
$("import-cancel").addEventListener("click",()=>{cancelImport();message("已取消预览，没有发送导入请求。");});
["import-title","import-text"].forEach(id=>$(id).addEventListener("input",cancelImport));
bind("import-confirm",async()=>{if(!importDraft)return;const value=await api("import",importDraft);cancelImport();await refresh();report(value);});
async function ask(continuing) {
  const payload={question:needed($("question").value,"请填写问题"),...(projectControl?{project:needed(currentProject(),"请选择授权项目")}:{} )};
  if(linkedRequested())payload.answer_mode="linked";
  if(continuing) {payload.project=currentProject();payload.continue_record_id=needed($("records").value,"请选择要继续的问答");}
  const value=await api("ask",payload);await refresh();
  if(value.status==="saved" && state.records.some(r=>r.record_id===value.record_id && (r.project || "A")===currentProject())){$("records").value=value.record_id;renderAnswer("answer",value);$("citation").replaceChildren();}report(value);
}
async function estimate(continuing) {
  const payload={question:needed($("question").value,"请填写问题"),...(projectControl?{project:needed(currentProject(),"请选择授权项目")}:{} )};
  const linked=linkedRequested();if(linked)payload.answer_mode="linked";
  if(continuing){payload.project=currentProject();payload.continue_record_id=needed($("records").value,"请选择要继续的问答");}
  const revision=estimateRevision;
  const value=await api("estimate",payload);
  const changed=revision !== estimateRevision || linked !== linkedRequested() || payload.question !== $("question").value || (payload.project !== undefined && payload.project !== currentProject()) || (continuing && payload.continue_record_id !== $("records").value);
  if(value.character_count !== undefined && changed) {
    estimateStale();message("输入或选择已变化，旧估算已丢弃；请明确重新估算。未新增生成或额度预留。");return;
  }
  if(value.character_count !== undefined)$("input-estimate").textContent=`本次完整消息序列化字符数 ${value.character_count} / 应用阈值 ${value.character_limit}；包含当前资料、显式历史、问题及系统提示，不是模型 token 窗口。未预留额度、未调用模型，提交仍会重核。`;
  else estimateStale();
  report(value);
}
if($("estimate-new"))bind("estimate-new",()=>estimate(false));if($("estimate-follow"))bind("estimate-follow",()=>estimate(true));
$("question").addEventListener("input",estimateStale);$("records").addEventListener("change",estimateStale);
bind("ask",()=>ask(false));if($("continue-ask"))bind("continue-ask",()=>ask(true));
bind("view",async()=>{const value=await api("answer",{record_id:needed($("records").value,"请选择历史")});$("citation").replaceChildren();renderAnswer("answer",value);report(value);});
$("records").addEventListener("change",()=>{$("answer").replaceChildren();clearCitation();});
bind("create",async()=>{const value=await api("create",{record_id:needed($("records").value,"请选择原回答"),gap:needed($("gap").value,"请填写明确缺口")});await refresh();if(value.issue_id)$("issues").value=value.issue_id;issueInfo();report(value);});
$("issues").addEventListener("change",()=>{cancelPublish();issueInfo();clearCitation();$("old-answer").replaceChildren();$("new-answer").replaceChildren();$("comparison-note").textContent="";});
bind("confirm",async()=>{const value=await api("confirm",{issue_id:needed($("issues").value,"请选择事项"),statement:needed($("statement").value,"请填写本人显式输入")});await refresh();report(value);});
bind("publish-preview",async()=>{publishDraft={issue_id:needed($("issues").value,"请选择事项"),title:needed($("publish-title").value,"请填写补充标题"),text:needed($("publish-text").value,"请填写完整补充正文"),confirmed:true};$("publish-preview-text").textContent=publishDraft.title+"\n\n"+publishDraft.text+"\n\n身份：本人合成输入，不代表组织批准。";$("publish-preview-text").hidden=false;$("publish-confirm").hidden=false;message("完整补充尚未发布；核对后另行明确点击发布。");});
$("publish-cancel").addEventListener("click",()=>{cancelPublish();message("已取消预览，没有发送发布请求。");});
["publish-title","publish-text"].forEach(id=>$(id).addEventListener("input",cancelPublish));
bind("publish-confirm",async()=>{if(!publishDraft)return;const value=await api("publish",publishDraft);cancelPublish();await refresh();report(value);});
async function resume(newAttempt) {
  if(newAttempt && !window.confirm("这是明确的新模型尝试，会消耗预算；不会替代未知尝试。确认继续？")) {message("已取消，没有发送恢复请求。");return;}
  const value=await api("resume",{issue_id:needed($("issues").value,"请选择事项"),new_attempt:newAttempt});await refresh();
  if(value.answer && state.records.some(r=>r.record_id===value.answer.record_id)) {$('records').value=value.answer.record_id;renderAnswer("answer",value.answer,"恢复后的新回答");}
  report(value);
}
bind("resume",()=>resume(false)); bind("retry",()=>resume(true));
bind("compare",async()=>{const value=await api("compare",{issue_id:needed($("issues").value,"请选择事项")});$("old-answer").replaceChildren();$("new-answer").replaceChildren();$("comparison-note").textContent="";
  if(value.status==="available"){renderAnswer("old-answer",value.old,"原回答（保留原文）");renderAnswer("new-answer",value.new,"新回答");$("comparison-note").textContent=`新增引用绑定 ${value.added_citations.length} 条。原记录与新记录已关联；引用变化不证明语义结论改变，仍需核对范围与未决条件，事项仍待确认。`;}report(value);});
run(async()=>{await refresh();message("已加载。可粘贴本人合成资料开始；页面加载不会提问。");});
