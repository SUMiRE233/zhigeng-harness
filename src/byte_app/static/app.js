"use strict";
const $ = id => document.getElementById(id);
let token = "", busy = false, state = {records: [], issues: []};
let importDraft = null, publishDraft = null;
let estimateRevision = 0;
const projectControl = $("projects");
const currentProject = () => projectControl ? projectControl.value : "A";
const linkedRequested = () => $("linked-mode")?.checked === true;
let selectedBlock = null;
let citationRevision = 0;
const titleState = {import: {manual: false, last: ""}, publish: {manual: false, last: ""}};
let progressStarted = 0, progressPhase = "", pillHideTimer = null;

const PICKER_MAP = {
  records: {trigger: "records-trigger", menu: "records-menu", empty: "选择历史记录"},
  "verification-tasks": {trigger: "tasks-trigger", menu: "tasks-menu", empty: "选择待裁决冲突事项"}
};

function closeAllPickers() {
  Object.values(PICKER_MAP).forEach(cfg => { if ($(cfg.menu)) $(cfg.menu).hidden = true; });
}

function closeFloatingDrawer() {
  clearCitation();
  if ($("knock-drawer-body")) { $("knock-drawer-body").replaceChildren(); $("knock-drawer-body").hidden = true; }
  if ($("shared-citation")) $("shared-citation").hidden = true;
}

function showPanel(name) {
  closeAllPickers();
  closeFloatingDrawer();
  if ($("panel-verification")) $("panel-verification").hidden = name !== "verification";
  if ($("panel-handover")) $("panel-handover").hidden = name !== "handover";
  const navMap = {
    qa: "nav-qa",
    handover: "nav-handover",
    materials: "nav-materials",
    verification: "nav-verification-pill",
    issues: "nav-issues"
  };
  ["qa", "materials", "issues"].forEach(key => {
    const panel = $("panel-" + key);
    if (panel) panel.hidden = key !== name;
  });
  Object.entries(navMap).forEach(([key, btnId]) => {
    const button = $(btnId);
    if (button) {
      button.className = key === name ? "" : "secondary";
      if (typeof button.setAttribute === "function") button.setAttribute("aria-pressed", String(key === name));
    }
  });
}

function showFloatingPill(text, mode = "busy") {
  const pill = $("floating-progress-pill"), label = $("floating-progress-text");
  if (!pill || !label) return;
  if (pillHideTimer && typeof clearTimeout === "function") { clearTimeout(pillHideTimer); pillHideTimer = null; }
  label.textContent = text;
  pill.className = "floating-progress-pill" + (mode === "error" ? " is-error" : mode === "done" ? " is-done" : "");
  pill.hidden = false;
  if (mode !== "busy" && typeof setTimeout === "function") {
    pillHideTimer = setTimeout(() => { if (!busy && $("floating-progress-pill")) $("floating-progress-pill").hidden = true; }, mode === "error" ? 3200 : 1500);
  }
}

function progress(phase, humanText = null) {
  progressPhase = phase;
  const elapsed = Math.max(0, (Date.now() - progressStarted) / 1000).toFixed(1);
  if ($("operation-progress")) $("operation-progress").textContent = `${phase} · 已用 ${elapsed} 秒`;
  if (busy) {
    const cleanPhase = humanText || (phase.includes("等待服务响应") ? `正在核查项目 ${currentProject()} 依据并推理` : phase);
    showFloatingPill(`${cleanPhase} · ${elapsed}s`, "busy");
  }
}

function suggestTitle(kind) {
  const title = $(kind + "-title"), body = $(kind + "-text"), tracking = titleState[kind];
  if (!title || !body || tracking.manual) return;
  if (title.value && title.value !== tracking.last) { tracking.manual = true; return; }
  const suggestion = (body.value.split(/\r?\n/).find(line => line.trim()) || "").trim().slice(0, 80);
  title.value = suggestion;
  tracking.last = suggestion;
}

function importPayload() {
  const base = {
    title: needed($("import-title").value, "请填写标题"),
    text: needed($("import-text").value, "请粘贴完整正文"),
    confirmed: true,
    ...(projectControl ? {project: needed(currentProject(), "请选择授权项目")} : {})
  };
  if (state.team_session && $("import-effective")?.value) {
    base.effective_from = new Date($("import-effective").value).toISOString();
  }
  return base;
}

function publishPayload() {
  return {
    issue_id: needed($("issues").value, "请选择事项"),
    title: needed($("publish-title").value, "请填写补充标题"),
    text: needed($("publish-text").value, "请填写完整补充正文"),
    confirmed: true
  };
}

const labels = {
  available: "可读取",
  saved: "回答已生成并保存",
  published: "资料已发布入库",
  pending: "仍待确认",
  input_recorded: "本人输入已记录，尚不等于发布",
  already_recorded: "已记录输入，不会重复提交",
  publication_linked: "补充已独立发布并关联",
  completed: "新回答已保存，不等于采用或解决",
  not_ready: "尚未就绪，请先记录输入并独立发布",
  unavailable: "当前授权或关联不可用",
  incomplete: "结果未完成或未知，不会自动重试",
  failed: "操作失败，不会自动重试",
  started: "上次结果未知，不会自动重试",
  rejected: "请求被拒绝",
  cancelled: "已取消"
};

function message(value) { $("status").textContent = value; }
function node(tag, value) { const el = document.createElement(tag); el.textContent = String(value); return el; }
function needed(value, title) { if (!value.trim()) throw new Error(title); return value; }

function clearCitation() {
  citationRevision++;
  if (selectedBlock) selectedBlock.className = "answer-block";
  selectedBlock = null;
  $("citation").replaceChildren();
  const knockOpen = $("knock-drawer-body") && !$("knock-drawer-body").hidden;
  if (!knockOpen) {
    if ($("citation-close")) $("citation-close").hidden = true;
    if ($("shared-citation")) $("shared-citation").hidden = true;
  }
}

function clearReadPanels() {
  ["answer", "citation", "old-answer", "new-answer"].forEach(id => $(id)?.replaceChildren());
  if ($("answer")) $("answer").className = "answer-stage result";
  if ($("comparison-note")) $("comparison-note").textContent = "";
  if ($("issue-origin")) $("issue-origin").textContent = "可从当前可读回答进入，或选择已有事项继续。";
  if (typeof teamClear === "function") teamClear();
  else clearCitation();
}

async function openCitation(record_id, index, binding = null) {
  clearCitation();
  const revision = citationRevision;
  const value = await api("citation", {record_id, index});
  if (value.status === "available" && revision !== citationRevision) {
    message("选择已变化，旧引用结果已丢弃。");
    return;
  }
  renderCitation(value, binding);
  report(value);
}

async function api(action, data) {
  const pending = fetch("/api/" + action, {
    method: "POST",
    headers: {"Content-Type": "application/json", "X-Byte-Token": token},
    body: JSON.stringify(data),
    cache: "no-store"
  });
  progress("已发起本机请求，等待服务响应");
  const response = await pending;
  progress("服务响应已返回，正在读取结果");
  if (!response.ok) throw new Error("本地请求被拒绝或服务不可用；不会自动重试。");
  const value = await response.json();
  if (value.status === "unavailable") {
    clearReadPanels();
    await refresh();
  }
  return value;
}

function report(value) {
  const f = value.feedback;
  const isError = ["failed", "incomplete", "unavailable", "rejected", "blocked", "started"].includes(value.status);
  if ($("diagnostic-text")) {
    $("diagnostic-text").textContent = f
      ? `原因码：${f.reason}\n适配器入口：${f.adapter_entries}\n本次新预留：${f.reservation_created}\n传输状态：${f.outbound}\n供应商接收：${f.provider_received || "unknown"}`
      : `操作状态：${value.status}\n适配器入口（不是外发次数）：${value.model_calls === undefined ? "无此项" : value.model_calls}`;
    if ($("diagnostics")) $("diagnostics").hidden = !isError;
  }
  if (f && isError) {
    const errMsg = `${f.summary} ${f.suggestion}`.trim();
    message(errMsg);
    showFloatingPill(f.summary, "error");
    return;
  }
  const okMsg = (value.reason === "context_char_limit"
    ? "完整上下文超过上限，未调用模型；请明确作为新问题"
    : labels[value.status] || (value.status === "ready" ? "估算已更新，未预留或生成" : "操作状态：" + value.status))
    + (value.needs_new_attempt ? "。需本人另外选择新尝试。" : "");
  message(okMsg);
}

function estimateStale() {
  estimateRevision++;
  if ($("input-estimate")) $("input-estimate").textContent = "输入用量待更新：问题、项目、选择或资料状态可能变化。可显式重新估算；提交时服务端会重新授权并组装，不截断、不压缩。";
}

function requestButtons() {
  const exhausted = state.mode === "gateway" && (state.budget ? state.budget.remaining : state.remaining) === 0;
  ["ask", "continue-ask", "retry"].forEach(id => { if ($(id)) $(id).disabled = busy || exhausted; });
  const issue = state.issues.find(i => i.issue_id === $("issues").value);
  if ($("resume")) $("resume").disabled = busy || (exhausted && (!issue || issue.attempt_status !== "completed"));
}

/* Sync Custom Tactile Paper Popover Picker & Project Segmented Pill (#1) */
function syncProjectSeg() {
  const seg = $("project-seg");
  if (!seg || !projectControl) return;
  seg.replaceChildren();
  const opts = Array.from(projectControl.children || []).filter(c => c.value);
  opts.forEach(opt => {
    const btn = node("button", `项目 ${opt.value}`);
    btn.type = "button";
    btn.className = "seg-btn" + (projectControl.value === opt.value ? " active" : "");
    btn.addEventListener("click", () => {
      if (busy || projectControl.value === opt.value) return;
      projectControl.value = opt.value;
      syncProjectSeg();
      handleProjectSwitched();
    });
    seg.append(btn);
  });
}

function syncPaperPicker(id) {
  const cfg = PICKER_MAP[id];
  if (!cfg) return;
  const select = $(id), trigger = $(cfg.trigger), menu = $(cfg.menu);
  if (!select || !trigger || !menu) return;
  const items = Array.from(select.children || []).filter(c => c.value);
  const activeOpt = items.find(c => c.value === select.value);
  const labelSpan = node("span", activeOpt ? activeOpt.textContent.replace(/^\d+\.\s*/, "") : cfg.empty);
  labelSpan.className = "picker-trigger-label";
  trigger.replaceChildren(labelSpan);

  menu.replaceChildren();
  if (!items.length) {
    const emptyNote = node("p", "暂无可选记录");
    emptyNote.className = "hint";
    menu.append(emptyNote);
    return;
  }
  items.forEach((opt, idx) => {
    const row = node("button", "");
    row.type = "button";
    row.className = "picker-option" + (opt.value === select.value ? " is-selected" : "");
    const dot = node("span", "");
    dot.className = "picker-dot";
    const txt = node("span", `${idx + 1} · ${opt.textContent.replace(/^\d+\.\s*/, "")}`);
    row.append(dot, txt);
    row.addEventListener("click", async () => {
      select.value = opt.value;
      menu.hidden = true;
      syncPaperPicker(id);
      if (id === "records") {
        estimateStale();
        $("answer").replaceChildren();
        clearCitation();
        if (typeof teamClear === "function") teamClear();
        if (typeof teamFollowInfo === "function") teamFollowInfo();
        await run(async () => {
          const val = await api("answer", {record_id: opt.value});
          $("citation").replaceChildren();
          renderAnswer("answer", val);
          report(val);
        });
      } else if (id === "verification-tasks" && typeof teamSelectTask === "function") {
        teamSelectTask();
      }
    });
    menu.append(row);
  });
}

Object.entries(PICKER_MAP).forEach(([id, cfg]) => {
  const trigger = $(cfg.trigger), menu = $(cfg.menu);
  if (trigger && menu) {
    trigger.addEventListener("click", () => {
      const willOpen = menu.hidden;
      closeAllPickers();
      menu.hidden = !willOpen;
      if (willOpen) syncPaperPicker(id);
    });
  }
});

if (typeof document.addEventListener === "function") {
  document.addEventListener("click", event => {
    const target = event.target;
    if (target && typeof target.closest === "function" && !target.closest(".paper-picker")) {
      closeAllPickers();
    }
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape") {
      closeAllPickers();
      closeFloatingDrawer();
    }
  });
}

function options(id, items, key, describe, empty) {
  const target = $(id);
  if (!target) return;
  const prior = target.value;
  target.replaceChildren();
  const none = node("option", empty);
  none.value = "";
  target.append(none);
  items.forEach((item, index) => {
    const option = node("option", `${index + 1}. ${describe(item)}`);
    option.value = item[key];
    target.append(option);
  });
  if (items.some(item => item[key] === prior)) target.value = prior;
  if (id === "projects") syncProjectSeg();
  if (PICKER_MAP[id]) syncPaperPicker(id);
}

function issueInfo() {
  const issue = state.issues.find(item => item.issue_id === $("issues").value);
  if ($("issue-origin")) $("issue-origin").textContent = issue ? "原问题：" + issue.question : "可从当前可读回答进入，或选择已有事项继续。";
  const phase = value => ({not_recorded: "尚未输入", not_published: "尚未发布", not_started: "尚未开始", intent_recorded: "发布意图已记录"}[value] || labels[value] || "待核对");
  if ($("issue-state")) $("issue-state").textContent = issue ? `缺口：${issue.gap}；事项仍为待确认。输入：${phase(issue.input_status)}；发布：${phase(issue.publication_status)}；恢复：${phase(issue.attempt_status)}` : "请选择当前有权读取的事项。";
  if ($("next-step")) $("next-step").textContent = !issue ? "选择已有事项，或从具体回答创建事项。" : issue.input_status !== "available" ? "下一步 1：记录本人明确输入。这一步不会发布来源。" : issue.publication_status !== "publication_linked" ? "下一步 2：填写完整补充正文，独立确认发布。输入回执不是发布。" : issue.attempt_status === "completed" ? "下一步 4：核对新旧回答及原文。新答已保存，不代表采用或业务解决。" : "下一步 3：恢复原问题。失败或未知不自动重试，新增尝试须另行确认。";
  requestButtons();
}

async function refresh() {
  clearReadPanels();
  estimateStale();
  progress("正在读取工作区状态", "正在同步工作区状态");
  const response = await fetch("/api/state", {cache: "no-store"});
  if (!response.ok) throw new Error("工作区暂不可读取。");
  const value = await response.json();
  token = value.token;
  state = {...value, records: value.records || [], issues: value.issues || []};
  $("workspace").textContent = value.workspace
    ? `工作区：${value.workspace} · ${value.mode === "stub" ? "离线模拟（不判断业务结论）" : "真实模式（仅合成资料）"} · 保守预留 ${value.reserved} 次${value.remaining === null ? "" : " / 剩余 " + value.remaining + " 次"}`
    : "当前授权或工作区不可用";
  if (value.workspace && value.budget) {
    $("workspace").textContent = `工作区：${value.workspace} · ${value.mode === "stub" ? "离线演示模式" : "真实模型模式"} · 真实请求总上限 ${value.budget.limit} / 已预留 ${value.budget.reserved} / 剩余 ${value.budget.remaining}`;
  }
  if (projectControl) {
    const projects = state.projects || (value.status === "available" ? ["A"] : []);
    const previous = projectControl.value;
    options("projects", projects.map(project => ({project})), "project", r => r.project, "选择已授权项目");
    projectControl.value = projects.includes(previous) ? previous : projects[0] || "";
    syncProjectSeg();
  }
  projectLists();
  if (!$("records").value) { $("answer").replaceChildren(); $("citation").replaceChildren(); }
  if (!$("issues").value) { $("old-answer").replaceChildren(); $("new-answer").replaceChildren(); $("comparison-note").textContent = ""; }
  issueInfo();
  if (typeof teamRefresh === "function") await teamRefresh();
}

function projectLists() {
  options("records", state.records.filter(r => (r.project || "A") === currentProject()), "record_id", r => r.question, "选择历史记录");
  options("issues", state.issues.filter(r => (r.project || "A") === currentProject()), "issue_id", r => r.gap, "选择待确认事项");
}

function handleProjectSwitched() {
  clearReadPanels();
  cancelImport();
  cancelPublish();
  $("records").value = "";
  $("issues").value = "";
  syncPaperPicker("records");
  estimateStale();
  ["question", "gap", "statement", "import-title", "import-text", "publish-title", "publish-text"].forEach(id => { if ($(id)) $(id).value = ""; });
  Object.values(titleState).forEach(item => { item.manual = false; item.last = ""; });
  if ($("panel-handover") && !$("panel-handover").hidden && typeof teamLoadHandover === "function") {
    run(() => teamLoadHandover(false));
  } else {
    showPanel("qa");
  }
  projectLists();
  issueInfo();
  if (typeof teamRenderUpdates === "function") teamRenderUpdates();
  if (typeof teamFollowInfo === "function") teamFollowInfo();
  message(`已切换至项目 ${currentProject()}，上下文已隔离重置。`);
}

if (projectControl) projectControl.addEventListener("change", () => {
  syncProjectSeg();
  handleProjectSwitched();
});

async function run(fn) {
  if (busy) return;
  closeAllPickers();
  busy = true;
  document.querySelectorAll("button,select").forEach(el => { if (el && ["BUTTON", "SELECT"].includes(el.tagName)) el.disabled = true; });
  message("正在处理中…");
  progressStarted = Date.now();
  progress("正在处理本次操作", "正在准备上下文");
  const timer = typeof setInterval === "function" && $("operation-progress") ? setInterval(() => { if (busy) progress(progressPhase); }, 200) : null;
  let failed = false;
  try { await fn(); }
  catch (error) {
    failed = true;
    const errText = error.message || "操作未完成；请保留输入并核对服务和历史。";
    message(errText);
    showFloatingPill(errText, "error");
    if ($("diagnostic-text")) $("diagnostic-text").textContent = "当前请求结果未确认；不要将等待失败当作零消耗，请核对历史和额度。";
    if ($("diagnostics")) $("diagnostics").hidden = false;
  }
  finally {
    if (timer !== null && typeof clearInterval === "function") clearInterval(timer);
    const totalSec = Math.max(0, (Date.now() - progressStarted) / 1000).toFixed(1);
    progress("本次页面操作已结束");
    if ($("operation-progress")) $("operation-progress").textContent = `本次页面操作已结束 · 耗时 ${totalSec} 秒`;
    busy = false;
    if (!failed && $("floating-progress-pill") && !$("floating-progress-pill").className.includes("is-error")) {
      showFloatingPill(`已完成 · ${totalSec}s`, "done");
    }
    document.querySelectorAll("button,select").forEach(el => { if (el && ["BUTTON", "SELECT"].includes(el.tagName)) el.disabled = false; });
    requestButtons();
  }
}

function bind(id, fn) { if ($(id)) $(id).addEventListener("click", () => run(fn)); }
function cancelImport() { importDraft = null; if ($("import-preview-text")) $("import-preview-text").hidden = true; if ($("import-confirm")) $("import-confirm").hidden = !$("panel-materials"); }
function cancelPublish() { publishDraft = null; if ($("publish-preview-text")) $("publish-preview-text").hidden = true; if ($("publish-confirm")) $("publish-confirm").hidden = !$("panel-issues"); }

function resetIssueDrafts() {
  ["statement", "gap", "publish-title", "publish-text"].forEach(id => { if ($(id)) $(id).value = ""; });
  titleState.publish.manual = false;
  titleState.publish.last = "";
  cancelPublish();
  clearReadPanels();
}

/* Open Checked Scope Drawer for 'No Mention Found' Gap Blocks (#3A) */
function openCheckedScopeDrawer(titles, gapText) {
  clearCitation();
  const box = $("citation");
  if ($("knock-drawer-body")) $("knock-drawer-body").hidden = true;
  if ($("drawer-eyebrow")) $("drawer-eyebrow").textContent = "CHECKED SCOPE · 已排查文档范围";
  if ($("shared-citation")) $("shared-citation").hidden = false;
  if ($("citation-close")) $("citation-close").hidden = false;
  const card = node("div", "");
  card.className = "source-quote-card";
  card.append(
    node("h3", "查无此证 · 已核查范围清单"),
    node("p", gapText),
    node("p", `系统已完整检索当前项目授权范围内的 ${titles.length} 篇生效资料，确认其中均未记载该信息（未编造无关段落引用）：`)
  );
  card.children[2].className = "hint";
  const list = node("div", "");
  list.className = "checked-doc-list";
  titles.forEach(t => {
    const chip = node("span", `《${t}》`);
    chip.className = "checked-doc-chip";
    list.append(chip);
  });
  card.append(list);
  box.append(card);
}

/* Inline Relevant Span Highlighter (#3B - replaces broken block-bottom gradient!) */
function findHighlightRange(fullText, quoteHint, contextHint) {
  if (!fullText) return null;
  if (quoteHint && typeof quoteHint === "string") {
    const cleanQ = quoteHint.trim();
    if (cleanQ.length >= 4) {
      const direct = fullText.indexOf(cleanQ);
      if (direct !== -1) return [direct, direct + cleanQ.length];
      const parts = cleanQ.split(/[，。；：！？…\n]+/).map(s => s.trim()).filter(s => s.length >= 5).sort((a, b) => b.length - a.length);
      for (const part of parts) {
        const idx = fullText.indexOf(part);
        if (idx !== -1) return [idx, idx + part.length];
      }
    }
  }
  if (contextHint && typeof contextHint === "string") {
    const cleanCtx = contextHint.replace(/[^\u4e00-\u9fa5a-zA-Z0-9]/g, "");
    const grams = new Set();
    for (let i = 0; i < cleanCtx.length - 1; i++) grams.add(cleanCtx.slice(i, i + 2));
    if (grams.size > 0) {
      const clauses = [];
      let cursor = 0;
      for (const chunk of fullText.split(/([。！？；\n]+)/)) {
        if (!chunk) continue;
        if (/^[。！？；\n]+$/.test(chunk) && clauses.length) {
          clauses[clauses.length - 1].end += chunk.length;
          clauses[clauses.length - 1].text += chunk;
        } else {
          clauses.push({start: cursor, end: cursor + chunk.length, text: chunk});
        }
        cursor += chunk.length;
      }
      let best = null, bestScore = 0;
      for (const c of clauses) {
        const stripped = c.text.replace(/[^\u4e00-\u9fa5a-zA-Z0-9]/g, "");
        let hits = 0;
        for (let i = 0; i < stripped.length - 1; i++) {
          if (grams.has(stripped.slice(i, i + 2))) hits++;
        }
        if (hits > bestScore) { bestScore = hits; best = [c.start, c.end]; }
      }
      if (best && bestScore >= 2) return best;
    }
  }
  return [0, fullText.length];
}

function renderHighlightedParagraph(fullText, quoteHint = "", contextHint = "") {
  const p = node("p", "");
  p.className = "source-paragraph-body";
  const range = findHighlightRange(fullText, quoteHint, contextHint);
  if (!range) {
    p.textContent = fullText;
    return p;
  }
  const [start, end] = range;
  if (start > 0) p.append(node("span", fullText.slice(0, start)));
  const mark = node("mark", fullText.slice(start, end));
  mark.className = "quote-mark";
  p.append(mark);
  if (end < fullText.length) p.append(node("span", fullText.slice(end)));
  return p;
}

function renderAnswer(target, value, heading = "回答") {
  const box = $(target);
  if (!box) return;
  box.replaceChildren();
  if (target === "answer" && typeof teamRenderCandidates === "function") teamRenderCandidates(value);
  clearCitation();
  if (value.status !== "available" && value.status !== "saved") {
    box.append(node("p", labels[value.status] || "当前不可读取"));
    return;
  }
  const topicLine = node("p", heading === "回答" ? value.question : `${heading} · ${value.question}`);
  topicLine.className = "answer-topic-label";
  box.append(topicLine);

  if (Array.isArray(value.blocks) && value.blocks.length) {
    value.blocks.forEach((block, index) => {
      const section = node("div", "");
      section.className = "answer-block";
      const bodyP = node("p", block.text);
      bodyP.className = "kind-" + block.kind;
      section.append(bodyP);
      if (block.citation_indices.length > 0) {
        block.citation_indices.forEach(number => {
          const button = node("button", `[${number}]`);
          button.className = "cite-sup";
          const quoteHint = block.quotes?.[String(number)] || "";
          button.addEventListener("click", () => run(() => openCitation(value.record_id, number - 1, {section, number: index + 1, text: block.text, reference: number, quote: quoteHint})));
          section.append(button);
        });
      } else if (Array.isArray(value.checked_titles) && value.checked_titles.length) {
        const scopeBtn = node("button", `已排查 ${value.checked_titles.length} 篇文档未见记载`);
        scopeBtn.className = "cite-scope-tag";
        scopeBtn.addEventListener("click", () => {
          if (selectedBlock) selectedBlock.className = "answer-block";
          selectedBlock = section;
          section.className = "answer-block selected";
          openCheckedScopeDrawer(value.checked_titles, block.text);
        });
        section.append(scopeBtn);
      }
      box.append(section);
    });
    if (target === "answer" && typeof teamDecorateAnswer === "function") teamDecorateAnswer(value);
    return;
  }

  box.append(node("p", value.answer), node("p", "本记录仅保留全局引用，未推断结论与引用对应。"));
  (value.citations || []).forEach((ref, index) => {
    const button = node("button", `[${index + 1}] ${ref.paragraph_id}`);
    button.className = "cite-sup";
    button.addEventListener("click", () => run(() => openCitation(value.record_id, index)));
    box.append(button);
  });
  if (target === "answer" && typeof teamDecorateAnswer === "function") teamDecorateAnswer(value);
}

const PUB_CLASS_LABELS = {
  official: "正式归档文档",
  official_project_doc: "正式项目文档",
  authorized_project_decision: "负责人核验裁决",
  provisional_knock_reply: "临时口头回执（待正式归档）",
  team_contribution: "成员补充资料",
  discussion: "会议讨论纪要（非正式规则）",
  observation: "案例观察记录",
  unverified: "待核实资料线索",
  personal_input: "个人工作区资料"
};

function renderCitation(value, binding = null) {
  clearCitation();
  const box = $("citation");
  if ($("knock-drawer-body")) $("knock-drawer-body").hidden = true;
  if ($("drawer-eyebrow")) $("drawer-eyebrow").textContent = "SOURCE MAGNIFIER · 依据原文";
  if (value.status !== "available") {
    box.append(node("p", "当前无权展开引用"));
    return;
  }
  if ($("shared-citation")) $("shared-citation").hidden = false;
  if (binding) {
    if (binding.section) {
      selectedBlock = binding.section;
      selectedBlock.className = "answer-block selected";
    }
    const anchor = node("p", binding.number
      ? `正在核对结论 ${binding.number} 的引用 [${binding.reference}]：${binding.text}`
      : `对应结论：${binding.text}`);
    anchor.className = "hint";
    box.append(anchor);
  }
  const s = value.source, identity = value.current_identity;
  const card = node("div", "");
  card.className = "source-quote-card";
  const classLabel = PUB_CLASS_LABELS[identity.publication_class] || identity.publication_class;
  card.append(
    node("h3", value.current_title),
    node("p", `效力等级：${classLabel} · 发布主体：${identity.publisher_id || "未知"}`),
    renderHighlightedParagraph(s.paragraph.text, binding?.quote || "", binding?.text || "")
  );
  const meta = node("p", `段落 ${s.paragraph.id} · 生效时间：${s.effective_from || "未定（讨论态）"} · 版本 ${String(s.version_id).slice(0, 8)}`);
  meta.className = "hint";
  card.append(meta);
  box.append(card);
  box.scrollIntoView({behavior: "smooth", block: "nearest"});
  if ($("citation-close")) $("citation-close").hidden = false;
}

if ($("citation-close")) $("citation-close").addEventListener("click", closeFloatingDrawer);
if ($("linked-mode")) $("linked-mode").addEventListener("change", () => { estimateStale(); clearReadPanels(); });

bind("import-preview", async () => {
  importDraft = importPayload();
  $("import-preview-text").textContent = importDraft.title + "\n\n" + importDraft.text;
  $("import-preview-text").hidden = false;
  $("import-confirm").hidden = false;
  message("已生成正文预览，点击发布即可入库。");
});
if ($("import-cancel")) $("import-cancel").addEventListener("click", () => { cancelImport(); message("已取消预览，没有发送导入请求。"); });
["import-title", "import-text"].forEach(id => { if ($(id)) $(id).addEventListener("input", cancelImport); });

bind("import-confirm", async () => {
  const payload = importDraft || importPayload();
  if (state.team_session && typeof teamImport === "function") { await teamImport(payload); return; }
  if (!window.confirm("确认将当前完整正文导入本人工作区？这不是组织批准。")) { message("已取消导入，没有写入资料。"); return; }
  const value = await api("import", payload);
  cancelImport();
  await refresh();
  report(value);
  if (value.status === "published") showPanel("qa");
});

async function ask(continuing) {
  if (state.team_session && typeof teamAsk === "function") return teamAsk(continuing);
  const payload = {question: needed($("question").value, "请填写问题"), ...(projectControl ? {project: needed(currentProject(), "请选择授权项目")} : {})};
  if (linkedRequested()) payload.answer_mode = "linked";
  if (continuing) { payload.project = currentProject(); payload.continue_record_id = needed($("records").value, "请选择要继续的问答"); }
  const value = await api("ask", payload);
  await refresh();
  if (value.status === "saved" && state.records.some(r => r.record_id === value.record_id && (r.project || "A") === currentProject())) {
    $("records").value = value.record_id;
    syncPaperPicker("records");
    renderAnswer("answer", value);
    $("citation").replaceChildren();
  }
  report(value);
}

async function estimate(continuing) {
  if (state.team_session && typeof teamEstimate === "function") return teamEstimate(continuing);
  const payload = {question: needed($("question").value, "请填写问题"), ...(projectControl ? {project: needed(currentProject(), "请选择授权项目")} : {})};
  const linked = linkedRequested();
  if (linked) payload.answer_mode = "linked";
  if (continuing) { payload.project = currentProject(); payload.continue_record_id = needed($("records").value, "请选择要继续的问答"); }
  const revision = estimateRevision;
  const value = await api("estimate", payload);
  const changed = revision !== estimateRevision || linked !== linkedRequested() || payload.question !== $("question").value || (payload.project !== undefined && payload.project !== currentProject()) || (continuing && payload.continue_record_id !== $("records").value);
  if (value.character_count !== undefined && changed) {
    estimateStale();
    message("输入或选择已变化，旧估算已丢弃；请明确重新估算。未新增生成或额度预留。");
    return;
  }
  if (value.character_count !== undefined) $("input-estimate").textContent = `本次完整消息序列化字符数 ${value.character_count} / 应用阈值 ${value.character_limit}；未预留额度、未调用模型。`;
  else estimateStale();
  report(value);
}

if ($("estimate-new")) bind("estimate-new", () => estimate(false));
if ($("estimate-follow")) bind("estimate-follow", () => estimate(true));
$("question").addEventListener("input", estimateStale);
$("records").addEventListener("change", () => { syncPaperPicker("records"); estimateStale(); $("answer").replaceChildren(); clearCitation(); });
bind("ask", () => ask(false));
if ($("continue-ask")) bind("continue-ask", () => ask(true));
bind("view", async () => {
  const value = await api("answer", {record_id: needed($("records").value, "请选择历史")});
  syncPaperPicker("records");
  $("citation").replaceChildren();
  renderAnswer("answer", value);
  report(value);
});

bind("create", async () => {
  const value = await api("create", {record_id: needed($("records").value, "请选择原回答"), gap: needed($("gap").value, "请填写明确缺口")});
  await refresh();
  if (value.issue_id) { $("issues").value = value.issue_id; showPanel("issues"); if ($("create-issue")) $("create-issue").open = false; }
  issueInfo();
  report(value);
});
$("issues").addEventListener("change", () => { resetIssueDrafts(); issueInfo(); });
bind("confirm", async () => {
  const value = await api("confirm", {issue_id: needed($("issues").value, "请选择事项"), statement: needed($("statement").value, "请填写本人显式输入")});
  await refresh();
  report(value);
});
bind("publish-preview", async () => {
  publishDraft = publishPayload();
  $("publish-preview-text").textContent = publishDraft.title + "\n\n" + publishDraft.text;
  $("publish-preview-text").hidden = false;
  $("publish-confirm").hidden = false;
  message("完整补充尚未发布；核对后另行明确点击发布。");
});
if ($("publish-cancel")) $("publish-cancel").addEventListener("click", () => { cancelPublish(); message("已取消预览，没有发送发布请求。"); });
["publish-title", "publish-text"].forEach(id => { if ($(id)) $(id).addEventListener("input", cancelPublish); });
bind("publish-confirm", async () => {
  const payload = publishDraft || publishPayload();
  if (!window.confirm("确认独立发布当前完整补充正文？输入与发布分别保存，不代表组织批准。")) { message("已取消发布，没有写入补充来源。"); return; }
  const value = await api("publish", payload);
  cancelPublish();
  await refresh();
  report(value);
});

async function resume(newAttempt) {
  if (newAttempt && !window.confirm("这是明确的新模型尝试，会消耗预算；不会替代未知尝试。确认继续？")) { message("已取消，没有发送恢复请求。"); return; }
  const value = await api("resume", {issue_id: needed($("issues").value, "请选择事项"), new_attempt: newAttempt});
  await refresh();
  if (value.answer && state.records.some(r => r.record_id === value.answer.record_id)) {
    $("records").value = value.answer.record_id;
    syncPaperPicker("records");
    renderAnswer("answer", value.answer, "恢复后的新回答");
  }
  if (value.status === "completed" && value.answer && state.records.some(r => r.record_id === value.answer.record_id)) {
    await showComparison();
    showPanel("issues");
  }
  report(value);
}
bind("resume", () => resume(false));
bind("retry", () => resume(true));

async function showComparison() {
  const value = await api("compare", {issue_id: needed($("issues").value, "请选择事项")});
  $("old-answer").replaceChildren();
  $("new-answer").replaceChildren();
  $("comparison-note").textContent = "";
  if (value.status === "available") {
    renderAnswer("old-answer", value.old, "原回答（保留原文）");
    renderAnswer("new-answer", value.new, "新回答");
    $("comparison-note").textContent = `新增引用绑定 ${value.added_citations.length} 条。原记录与新记录已关联；引用变化不证明语义结论改变，仍需核对范围与未决条件，事项仍待确认。`;
  }
  report(value);
}
bind("compare", showComparison);

for (const kind of ["import", "publish"]) {
  if ($(kind + "-text")) $(kind + "-text").addEventListener("input", () => suggestTitle(kind));
  if ($(kind + "-title")) $(kind + "-title").addEventListener("input", () => { titleState[kind].manual = true; });
}

for (const name of ["qa", "materials", "issues"]) {
  if ($("nav-" + name)) bind("nav-" + name, async () => {
    await refresh();
    showPanel(name);
    if (name === "qa" && $("records").value) {
      const value = await api("answer", {record_id: $("records").value});
      renderAnswer("answer", value);
    }
    if (name === "materials" && typeof teamLoadMaterials === "function") await teamLoadMaterials();
    message("已切换至" + {qa: "问答", materials: "资料", issues: "待确认事项"}[name] + "视图。");
  });
}

if ($("open-issue")) bind("open-issue", async () => {
  if (state.team_session) {
    showPanel("materials");
    if (typeof teamLoadMaterials === "function") await teamLoadMaterials();
    message("在资料页发布即可由模型语义评估影响并唤醒相关钩子。");
    return;
  }
  const value = await api("answer", {record_id: needed($("records").value, "请选择具体原回答")});
  if (value.status !== "available") { report(value); return; }
  $("issues").value = "";
  resetIssueDrafts();
  issueInfo();
  showPanel("issues");
  if ($("issue-origin")) $("issue-origin").textContent = "原问题：" + value.question;
  if ($("create-issue")) $("create-issue").open = true;
  message("请填写明确缺口并建立新事项，或明确选择已有事项后继续；尚未记录输入或发布。");
});

showPanel("qa");
run(async () => { await refresh(); message("工作台已就绪。"); });
