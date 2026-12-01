"use strict";
let teamRevision = 0, teamPolling = false, teamTimer = null;
let teamData = {subscriptions: [], results: [], knocks: [], circuit_broken_record_ids: [], inbox_count: 0};
let teamDisplayed = null, teamTasks = [], teamDecision = null, teamImportDraft = null, lastHandover = null;

const teamId = () => globalThis.crypto?.randomUUID ? crypto.randomUUID() : Date.now().toString(36) + Math.random().toString(36).slice(2);

const PERSONA_CHIPS = {
  requester: "小王 · 运营",
  contributor: "陈默 · 维护",
  verifier_a: "林岚 · 负责人",
  verifier_b: "周澄 · B负责人",
  handover: "林新 · 交接"
};

const teamLabels = {
  active: "7天熔断保护中",
  completed: "缺口已归档结案",
  cancelled: "已取消关注",
  expired: "保护期已满",
  alert_ready: "已收到新知识预警",
  new_answer_saved: "已按新规更新回答",
  pending_verification: "存在冲突线索，待核实裁决",
  conflict_unresolved: "冲突仍未解除",
  gap_incomplete: "原缺口仍未完全补齐",
  generation_failed: "重算失败（未自动重试）",
  result_unknown: "检查结果未知",
  incomplete: "结果不完整",
  deferred_budget: "超出单批上限待处理"
};

const SEV_TITLES = {
  breaking: "高危颠覆熔断",
  adjustment: "核心条件变更",
  supplement: "知识补充 / 归档确认"
};

function teamButton(label, fn, primary = false) {
  const b = node("button", label);
  if (!primary) b.className = "secondary compact-btn";
  else b.className = "compact-btn";
  b.addEventListener("click", () => run(fn));
  return b;
}

function teamClear() {
  teamRevision++;
  teamDisplayed = null;
  ["team-old", "team-new", "team-candidates", "circuit-banner", "gap-knock-note"].forEach(id => {
    const el = $(id);
    if (el) {
      el.replaceChildren();
      if (id === "circuit-banner" || id === "gap-knock-note") el.hidden = true;
    }
  });
  if ($("answer")) $("answer").className = "answer-stage result";
  if ($("team-original")) $("team-original").hidden = true;
  clearCitation();
}

function teamSubscription() {
  return teamData.subscriptions.find(s => s.record_id === $("records")?.value || s.latest_record_id === $("records")?.value);
}

function teamFollowInfo() {
  if (!$("follow-state")) return;
  const s = teamSubscription();
  if (!s) {
    $("follow-state").textContent = "新提问自动开启 7 天高危颠覆熔断保护；边缘补充静默不打扰。";
    return;
  }
  const modeTitle = {recent: "7天被动熔断保护", gap: "等答案缺口钩子", change: "条件变更盯防", continuous: "长期重点盯防"}[s.mode] || s.mode;
  const officialWait = s.awaiting_official ? " · 正在监听正式归档文件" : "";
  $("follow-state").textContent = `${modeTitle}（${teamLabels[s.status] || s.status}${officialWait}）· ${s.expires_at ? "有效期至 " + s.expires_at.slice(0, 16).replace("T", " ") : "持续生效至取消"}`;
}

async function teamRequest(action, data) {
  const response = await fetch("/api/" + action, {
    method: "POST",
    headers: {"Content-Type": "application/json", "X-Byte-Token": token},
    body: JSON.stringify(data),
    cache: "no-store"
  });
  if (!response.ok) throw new Error("团队请求不可用，请检查本地服务。");
  return response.json();
}

function renderPersonaBar() {
  const bar = $("persona-bar");
  if (!bar) return;
  bar.replaceChildren();
  if (!state.team_session) { bar.hidden = true; return; }
  bar.hidden = false;

  const roles = state.allow_role_switch && Array.isArray(state.available_roles) && state.available_roles.length
    ? state.available_roles
    : [{session: state.team_session, role: state.team_role, label: state.team_label || PERSONA_CHIPS[state.team_session] || state.team_session}];

  const openKnocksForRole = sessionKey => {
    const targetMap = {contributor: "team-contributor", verifier_a: "team-verifier-A", verifier_b: "team-verifier-B"};
    const p = targetMap[sessionKey];
    if (!p) return 0;
    const knockHits = (teamData.knocks || []).filter(k => k.status === "open" && k.target_principal === p).length;
    const verifyHits = sessionKey.startsWith("verifier") && state.team_session === sessionKey
      ? (teamTasks || []).filter(t => t.state === "pending_verification").length
      : 0;
    return knockHits + verifyHits;
  };

  roles.forEach(item => {
    const chipLabel = PERSONA_CHIPS[item.session] || item.label;
    const btn = node("button", chipLabel);
    btn.className = "persona-card" + (item.session === state.team_session ? " active" : "");
    const count = item.session === "requester"
      ? (teamData.results || []).filter(r => r.unread).length
      : openKnocksForRole(item.session);
    if (count > 0) {
      const badge = node("span", String(count));
      badge.className = "persona-badge";
      btn.append(badge);
    }
    if (state.allow_role_switch && item.session !== state.team_session) {
      btn.addEventListener("click", () => run(async () => {
        closeFloatingDrawer();
        await api("switch_role", {role: item.session});
        await refresh();
        if (item.session === "handover") {
          showPanel("handover");
          await teamLoadHandover(false);
          message(`已切换为「${chipLabel}」，自动展开交接排雷透视。`);
        } else if (item.role === "verifier") {
          showPanel("verification");
          await teamLoadTasks();
          message(`已切换为「${chipLabel}」，可裁决本项目冲突事项。`);
        } else if (item.session === "contributor" && (teamData.inbox_count || 0) > 0) {
          showPanel("qa");
          openKnockDrawer();
          message(`已切换为「${chipLabel}」，已展开待回复敲门卡。`);
        } else {
          showPanel("qa");
          if (state.records.length) {
            const firstRec = state.records.find(r => (r.project || "A") === currentProject());
            if (firstRec) {
              $("records").value = firstRec.record_id;
              syncPaperPicker("records");
              const ans = await api("answer", {record_id: firstRec.record_id});
              if (ans.status === "available") renderAnswer("answer", ans);
            }
          }
          message(`已切换为「${chipLabel}」视角。`);
        }
      }));
    } else if (item.session === state.team_session && item.session === "contributor") {
      btn.addEventListener("click", () => run(async () => { await teamRefresh(); openKnockDrawer(); }));
    }
    bar.append(btn);
  });
}

async function teamPoll() {
  if (!state.team_session || busy || teamPolling) return;
  teamPolling = true;
  const revision = teamRevision;
  try {
    const value = await teamRequest("follow_list", {});
    if (revision !== teamRevision) return;
    if (value.status !== "available") {
      teamData = {subscriptions: [], results: [], knocks: [], circuit_broken_record_ids: [], inbox_count: 0};
      teamClear();
      clearReadPanels();
      $("team-updates")?.replaceChildren();
      if ($("team-poll-state")) $("team-poll-state").textContent = "当前授权已变更，旧视图已清空";
      return;
    }
    teamData = {
      subscriptions: value.subscriptions || [],
      results: value.results || [],
      knocks: value.knocks || [],
      circuit_broken_record_ids: value.circuit_broken_record_ids || [],
      inbox_count: value.inbox_count || 0
    };
    if (teamDisplayed && !teamData.results.some(r => r.result_id === teamDisplayed.result_id)) {
      teamClear();
      clearReadPanels();
    }
    const selected = $("records")?.value;
    if (!selected || !teamData.subscriptions.some(s => s.record_id === selected || s.latest_record_id === selected) && !state.records.some(r => r.record_id === selected)) {
      if ($("team-candidates")?.children?.length) teamClear();
    }
    if (state.team_role === "verifier") {
      const current = $("verification-tasks")?.value;
      const tasks = await teamRequest("verify_tasks", {});
      if (revision !== teamRevision) return;
      teamTasks = tasks.tasks || [];
      if (current && !teamTasks.some(t => t.task_id === current)) {
        options("verification-tasks", teamTasks, "task_id", t => t.question, "选择待裁决冲突事项");
        teamSelectTask();
      }
    }
    renderPersonaBar();
    teamUpdateTopControls();
    teamRenderUpdates();
    teamFollowInfo();
    if ($("team-poll-state")) $("team-poll-state").textContent = "实时监听中 · " + new Date().toLocaleTimeString();
  } catch (error) {
    if (revision === teamRevision) {
      teamData = {subscriptions: [], results: [], knocks: [], circuit_broken_record_ids: [], inbox_count: 0};
      teamClear();
      clearReadPanels();
      $("team-updates")?.replaceChildren();
      if ($("team-poll-state")) $("team-poll-state").textContent = "服务暂不可读，旧内容已隐藏";
    }
  } finally {
    teamPolling = false;
  }
}

/* Knock Inbox Trigger with Warm Amber Active State & Vermilion Bubble (#4) */
function teamUpdateTopControls() {
  if ($("nav-issues")) $("nav-issues").hidden = Boolean(state.team_session);
  if ($("nav-handover")) $("nav-handover").hidden = !state.team_session;
  if ($("nav-verification-pill")) $("nav-verification-pill").hidden = state.team_role !== "verifier";
  if ($("open-verification")) $("open-verification").hidden = state.team_role !== "verifier";
  const knockBtn = $("open-knock-drawer");
  if (knockBtn) {
    const openCount = (teamData.knocks || []).filter(k => k.status === "open").length;
    knockBtn.hidden = !state.team_session;
    knockBtn.replaceChildren(node("span", "敲门信箱"));
    if (openCount > 0) {
      knockBtn.className = "pill-ghost knock-trigger-btn has-mail";
      const bubble = node("span", String(openCount));
      bubble.className = "persona-badge";
      knockBtn.append(bubble);
    } else {
      knockBtn.className = "pill-ghost knock-trigger-btn";
    }
  }
  if ($("seed-demo-btn")) {
    $("seed-demo-btn").hidden = !(state.allow_role_switch && (state.sources_count || 0) === 0);
  }
}

async function teamRefresh() {
  if (!$("team-work")) return;
  $("team-work").hidden = !state.team_session;
  teamUpdateTopControls();
  if (!state.team_session) {
    renderPersonaBar();
    return;
  }
  if ($("page-heading")) $("page-heading").textContent = "团队知识工作台";
  if ($("team-role")) $("team-role").textContent = `当前角色：${state.team_label || state.team_role}`;
  const isMaintainer = ["contributor", "verifier"].includes(state.team_role);
  if ($("import-confirm")) $("import-confirm").textContent = isMaintainer ? "发布正式归档资料" : "提交待核实资料线索";
  if ($("materials-heading")) $("materials-heading").textContent = isMaintainer ? "发布与归档正式项目资料" : "提交待核实资料线索";
  if ($("materials-hint")) $("materials-hint").textContent = isMaintainer
    ? "作为知识维护人/负责人发布正式项目资料。入库后将由大模型语义分析颠覆度，自动归档或熔断纠偏此前临时回执与旧回答。"
    : "作为业务成员提交外部或群聊资料线索（标为待核实来源）。若与现行口径矛盾将触发核实提醒，不会越权直接覆盖正式规则。";
  if ($("open-issue")) $("open-issue").textContent = isMaintainer ? "去资料页归档" : "提交资料线索";
  if ($("linked-label")) $("linked-label").hidden = true;

  const revision = teamRevision;
  const value = await teamRequest("follow_list", {});
  if (revision !== teamRevision) return;
  teamData = value.status === "available"
    ? {
        subscriptions: value.subscriptions || [],
        results: value.results || [],
        knocks: value.knocks || [],
        circuit_broken_record_ids: value.circuit_broken_record_ids || [],
        inbox_count: value.inbox_count || 0
      }
    : {subscriptions: [], results: [], knocks: [], circuit_broken_record_ids: [], inbox_count: 0};

  if (state.team_role === "verifier") {
    const tasks = await teamRequest("verify_tasks", {});
    if (revision !== teamRevision) return;
    teamTasks = tasks.tasks || [];
  } else {
    teamTasks = [];
  }

  const selected = $("records")?.value;
  if (!selected || !state.records.some(r => r.record_id === selected)) {
    teamClear();
  }
  if (teamDisplayed && !teamData.results.some(r => r.result_id === teamDisplayed.result_id)) {
    teamClear();
    clearReadPanels();
  }

  renderPersonaBar();
  teamUpdateTopControls();
  teamRenderUpdates();
  teamFollowInfo();
  if (teamTimer === null && typeof setInterval === "function") teamTimer = setInterval(teamPoll, 4000);
}

function teamDecorateAnswer(value) {
  const banner = $("circuit-banner");
  const gapCard = $("gap-knock-note");
  const stage = $("answer");
  if (!state.team_session || !banner || !gapCard) return;

  banner.replaceChildren();
  banner.hidden = true;
  gapCard.replaceChildren();
  gapCard.hidden = true;
  if (stage) stage.className = "answer-stage result";

  const breakingAlert = (teamData.results || []).find(
    r => (r.original_record_id === value.record_id || teamSubscription()?.latest_record_id === value.record_id)
      && r.severity === "breaking" && !r.new_record_id
  );
  if (breakingAlert || (teamData.circuit_broken_record_ids || []).includes(value.record_id)) {
    if (stage) stage.className = "answer-stage result is-frozen";
    const infoWrap = node("div", "");
    const titleSpan = node("span", `高危颠覆熔断：${breakingAlert?.before_after || "原回答核心前提已被最新入库规则推翻"}`);
    titleSpan.className = "circuit-banner-text";
    infoWrap.append(titleSpan);
    if (breakingAlert?.source_title) {
      const subSpan = node("span", `触发依据：《${breakingAlert.source_title}》 · 原结论已冻结引用`);
      subSpan.className = "circuit-banner-sub";
      infoWrap.append(subSpan);
    }
    banner.append(infoWrap);
    if (breakingAlert && breakingAlert.status === "alert_ready") {
      const btn = node("button", "按新规更新回答");
      btn.addEventListener("click", () => run(() => teamReanswer(breakingAlert.result_id)));
      banner.append(btn);
    }
    banner.hidden = false;
  }

  const sub = (teamData.subscriptions || []).find(s => s.record_id === value.record_id || s.latest_record_id === value.record_id);
  const linkedKnock = sub?.provisional_knock_id
    ? (teamData.knocks || []).find(k => k.knock_id === sub.provisional_knock_id)
    : null;
  const gapText = value.follow_candidate?.gap || (sub?.mode === "gap" ? sub?.focus?.gap : "");

  if (linkedKnock && linkedKnock.status === "open") {
    const left = node("div", `待补缺口：${linkedKnock.gap} · 已有 ${linkedKnock.waiter_count} 人同问（已敲门 ${linkedKnock.target_label}）`);
    left.className = "gap-knock-text";
    if (linkedKnock.safe_fallback) {
      const fb = node("span", `未确认前兜底：${linkedKnock.safe_fallback}`);
      fb.className = "gap-knock-fallback";
      left.append(fb);
    }
    gapCard.append(left, teamButton("查看敲门进度", async () => openKnockDrawer(), true));
    gapCard.hidden = false;
  } else if (linkedKnock && linkedKnock.status === "provisional_replied" && linkedKnock.provisional_reply) {
    const pr = linkedKnock.provisional_reply;
    const left = node("div", `临时回执已到（${pr.replied_by_label}）：${pr.text}`);
    left.className = "gap-knock-text";
    const fb = node("span", "当前为应急口头回执，钩子继续监听正式文件归档");
    fb.className = "gap-knock-fallback";
    left.append(fb);
    gapCard.append(left);
    gapCard.hidden = false;
  } else if (gapText && gapText.trim()) {
    const existingOpen = (teamData.knocks || []).find(k => k.project === value.project && k.status === "open" && k.gap === gapText);
    const waiterHint = existingOpen ? ` · 已有 ${existingOpen.waiter_count} 人同问` : "";
    const left = node("div", `待补缺口：${gapText}${waiterHint}`);
    left.className = "gap-knock-text";
    if (value.follow_candidate?.safe_fallback) {
      const fb = node("span", `未确认前保守口径：${value.follow_candidate.safe_fallback}`);
      fb.className = "gap-knock-fallback";
      left.append(fb);
    }
    const knockBtn = node("button", existingOpen ? "附议同问 (+1)" : "向陈默敲门催办");
    knockBtn.addEventListener("click", () => run(async () => {
      const res = await api("knock_create", {record_id: value.record_id});
      await teamRefresh();
      teamDecorateAnswer(value);
      message(res.status === "merged_existing_knock"
        ? `已归并至同缺口敲门单（当前共 ${res.knock.waiter_count} 人等待），不重复打扰维护者。`
        : `已向 ${res.knock?.target_label || "维护者"} 发送极简敲门卡。`);
    }));
    gapCard.append(left, knockBtn);
    gapCard.hidden = false;
  }
}

function teamRenderUpdates() {
  const box = $("team-updates");
  if (!box) return;
  box.replaceChildren();
  const ids = new Set(teamData.subscriptions.filter(s => s.project === currentProject()).map(s => s.subscription_id));
  const results = teamData.results.filter(r => ids.has(r.subscription_id));
  if (!results.length) {
    const emptyP = node("p", "当前项目暂无待处理知识变动。");
    emptyP.className = "hint";
    box.append(emptyP);
    return;
  }
  for (const result of results) {
    const sub = teamData.subscriptions.find(s => s.subscription_id === result.subscription_id);
    const sev = result.severity || "adjustment";
    const card = node("article", "");
    card.className = `team-update sev-${sev}` + (result.unread ? " unread" : "");

    const top = node("div", "");
    top.className = "update-top";
    const pill = node("span", (result.unread ? "未读 · " : "已查看 · ") + (SEV_TITLES[sev] || teamLabels[result.status] || result.status));
    pill.className = `sev-pill ${sev}`;
    const meta = node("span", result.source_title ? `来源：《${result.source_title}》` : `版本 ${String(result.version_id).slice(0, 8)}`);
    meta.className = "hint";
    top.append(pill, meta);
    card.append(top);

    card.append(node("h4", "原问题：" + (sub ? sub.question : "")));
    if (result.before_after) {
      const diffP = node("p", result.before_after);
      diffP.className = "diff-highlight";
      card.append(diffP);
    }
    card.append(node("p", result.reason));

    if (result.status === "alert_ready" && !result.new_record_id) {
      card.append(teamButton("按最新规则更新回答", () => teamReanswer(result.result_id), true));
    }
    card.append(teamButton(result.new_record_id ? "查看原问与新旧引用" : "定位原回答", () => teamOpenResult(result.result_id)));
    if (result.unread) {
      card.append(teamButton("标记已查看", async () => {
        const value = await api("follow_read", {result_id: result.result_id});
        await teamRefresh();
        message(value.status === "viewed" ? "已标记为已查看。" : "当前无权标记此更新。");
      }));
    }
    box.append(card);
  }
}

async function teamReanswer(resultId) {
  const value = await api("follow_reanswer", {result_id: resultId});
  await refresh();
  if (value.status === "new_answer_saved") {
    await teamOpenResult(resultId);
    message("已按最新生效依据重新生成分块引用回答，并保留旧回答供对照。");
  } else {
    report(value);
  }
}

async function teamOpenResult(id) {
  const revision = teamRevision;
  const value = await teamRequest("follow_list", {});
  if (revision !== teamRevision) return;
  const result = value.results?.find(r => r.result_id === id);
  if (!result) {
    teamClear();
    clearReadPanels();
    message("该更新记录已不可读，旧详情已清除。");
    return;
  }
  const old = await api("answer", {record_id: result.original_record_id});
  if (revision !== teamRevision || old.status !== "available") return;
  const fresh = result.new_record_id ? await api("answer", {record_id: result.new_record_id}) : null;
  if (revision !== teamRevision || (fresh && fresh.status !== "available")) return;
  teamDisplayed = result;
  if (!fresh) {
    $("records").value = result.original_record_id;
    syncPaperPicker("records");
    renderAnswer("answer", old);
    showPanel("qa");
    return;
  }
  renderAnswer("team-old", old, "更新前原回答");
  $("team-new").replaceChildren();
  renderAnswer("team-new", fresh, "按新依据更新后");
  $("team-original").hidden = false;
  showPanel("qa");
  $("team-comparison").scrollIntoView?.({behavior: "smooth", block: "nearest"});
}

function openKnockDrawer() {
  const drawer = $("shared-citation");
  const body = $("knock-drawer-body");
  if (!drawer || !body) return;
  if (!drawer.hidden && !body.hidden) {
    closeFloatingDrawer();
    return;
  }
  $("citation")?.replaceChildren();
  body.replaceChildren();
  body.hidden = false;
  if ($("drawer-eyebrow")) $("drawer-eyebrow").textContent = "KNOCK INBOX · 极简敲门信箱";
  drawer.hidden = false;
  if ($("citation-close")) $("citation-close").hidden = false;

  const knocks = (teamData.knocks || []).filter(k => k.project === currentProject());
  if (!knocks.length) {
    body.append(node("p", "当前项目暂无挂起的敲门事项。"));
    return;
  }
  const canReply = ["contributor", "verifier"].includes(state.team_role);
  knocks.forEach(k => {
    const card = node("div", "");
    card.className = "knock-inbox-card";
    const statusLabel = {
      open: `待响应 · ${k.waiter_count} 人同问等待`,
      provisional_replied: "已回临时口头口径 · 待正式文件归档",
      archived_official: "已由正式文件归档闭环",
      corrected_by_official: "已被正式文件纠偏更新"
    }[k.status] || k.status;
    const pill = node("span", statusLabel);
    pill.className = "sev-pill " + (k.status === "open" ? "adjustment" : k.status === "corrected_by_official" ? "breaking" : "supplement");
    card.append(pill, node("h3", k.gap), node("p", `代表提问：${k.question_summary}（责任接口：${k.target_label}）`));
    if (k.checked_sources?.length) {
      const checked = node("p", `已核查无果文档：${k.checked_sources.join("、")}`);
      checked.className = "hint";
      card.append(checked);
    }
    if (k.provisional_reply) {
      card.append(node("p", `临时口头回执（${k.provisional_reply.replied_by_label}）：${k.provisional_reply.text}`));
    }
    if (k.status === "open" && canReply) {
      const input = node("textarea", "");
      input.rows = 2;
      input.placeholder = "直接回一句大白话结论（10秒自动封装入库并喂给等待成员）…";
      const act = node("div", "");
      act.className = "actions";
      const sendBtn = node("button", "发送临时回执");
      sendBtn.className = "compact-btn";
      sendBtn.addEventListener("click", () => run(async () => {
        const res = await api("knock_reply", {knock_id: k.knock_id, reply_text: needed(input.value, "请填写一句话回复")});
        await teamRefresh();
        body.hidden = true;
        openKnockDrawer();
        message(res.status === "provisional_replied" ? `临时回执已入库，已即时唤醒 ${res.woken_count} 位等待成员！` : "回复未完成。");
      }));
      const forwardRole = state.team_role === "contributor" ? (currentProject() === "B" ? "verifier_b" : "verifier_a") : "contributor";
      const forwardBtn = teamButton(state.team_role === "contributor" ? "转交项目负责人" : "转交资料维护人", async () => {
        await api("knock_forward", {knock_id: k.knock_id, target_session: forwardRole});
        await teamRefresh();
        body.hidden = true;
        openKnockDrawer();
        message("已转交敲门单。");
      });
      act.append(sendBtn, forwardBtn);
      card.append(input, act);
    }
    body.append(card);
  });
}

/* Concept C: Redline-First Handover Bridge Renderer (Unified Vermilion Redline Tags #6 + Context Highlight #3B) */
async function teamLoadHandover(forceRefresh = false) {
  const project = currentProject();
  if ($("handover-title")) $("handover-title").textContent = `项目 ${project} · 交接排雷透视`;
  const value = await api("handover_view", {project, refresh: Boolean(forceRefresh)});
  if (value.status !== "available") {
    report(value);
    return;
  }
  lastHandover = value;
  const redBox = $("handover-redlines");
  const infBox = $("handover-inflight");
  const baseBox = $("handover-baseline");
  const baseSummary = $("handover-baseline-summary");
  redBox.replaceChildren();
  infBox.replaceChildren();
  baseBox.replaceChildren();

  const openHandoverRef = (idx, contextText) => {
    const item = value.citations?.[idx - 1];
    if (!item) return;
    run(async () => {
      const para = await api("source_paragraph", item.reference);
      renderCitation(para, {text: contextText, quote: ""});
    });
  };

  if (!value.redlines.length) {
    redBox.append(node("p", "当前项目暂无已推翻旧口径或未生效议题红线。"));
  } else {
    const heroItem = value.redlines.find(r => r.category === "superseded") || value.redlines[0];
    const sideItems = value.redlines.filter(r => r !== heroItem);

    const hero = node("article", "");
    hero.className = "redline-hero";
    const heroTop = node("div", "");
    heroTop.append(node("h4", heroItem.warning), node("p", heroItem.detail));
    hero.append(heroTop);

    const pills = node("div", "");
    pills.className = "before-after-pills";
    if (heroItem.category === "superseded") {
      const parts = heroItem.detail.split(/→|；/);
      const bPill = node("span", "Before · 旧口径已作废");
      bPill.className = "pill-before";
      const aPill = node("span", "After · " + (parts[0] || heroItem.warning).slice(0, 26));
      aPill.className = "pill-after";
      pills.append(bPill, aPill);
    } else {
      const aPill = node("span", heroItem.category === "cross_project_trap" ? "严禁混用" : "尚未批准生效");
      aPill.className = "pill-after";
      pills.append(aPill);
    }
    (heroItem.citation_indices || []).forEach(idx => {
      const cBtn = node("button", `[${idx}]`);
      cBtn.className = "cite-sup";
      cBtn.addEventListener("click", () => openHandoverRef(idx, heroItem.warning + " " + heroItem.detail));
      pills.append(cBtn);
    });
    hero.append(pills);
    redBox.append(hero);

    sideItems.forEach(item => {
      const card = node("article", "");
      card.className = "redline-side-card";
      const left = node("div", "");
      left.className = "redline-side-body";
      const h = node("h4", item.warning);
      const p = node("p", item.detail);
      left.append(h, p);
      (item.citation_indices || []).forEach(idx => {
        const cBtn = node("button", `[${idx}]`);
        cBtn.className = "cite-sup";
        cBtn.addEventListener("click", () => openHandoverRef(idx, item.warning + " " + item.detail));
        h.append(cBtn);
      });
      const tagLabel = item.category === "cross_project_trap" ? "严禁混用" : item.category === "superseded" ? "已废止" : "未立项/待生效";
      const tag = node("span", tagLabel);
      tag.className = (item.category === "cross_project_trap" || item.category === "superseded") ? "tag-redline-solid" : "tag-redline-soft";
      card.append(left, tag);
      redBox.append(card);
    });
  }

  if (!value.in_flight.length) {
    const calm = node("div", "");
    calm.className = "inflight-bar secondary-bar";
    calm.append(node("span", "当前无悬而未决的冲突或待归档临时回执。"));
    infBox.append(calm);
  } else {
    value.in_flight.forEach((item, idx) => {
      const bar = node("div", "");
      bar.className = "inflight-bar" + (idx > 0 ? " secondary-bar" : "");
      const left = node("div", "");
      left.className = "inflight-left";
      const badge = node("span", item.badge);
      badge.className = "badge-amber-solid";
      const title = node("span", item.title);
      title.className = "inflight-title";
      const sub = node("span", item.action_needed);
      sub.className = "inflight-sub";
      left.append(badge, title, sub);

      const adoptBtn = node("button", item.my_watching ? "已接手盯防" : "一键接手盯防");
      adoptBtn.className = item.my_watching ? "secondary compact-btn" : "compact-btn";
      if (!item.my_watching) {
        adoptBtn.addEventListener("click", () => run(async () => {
          const res = await api("handover_adopt", {item_type: item.item_type, item_id: item.item_id});
          await refresh();
          await teamLoadHandover(false);
          message(res.status === "adopted" ? "已接手该在途钩子！后续正式文档入库或负责人拍板将自动唤醒你。" : "接手已完成。");
        }));
      }
      bar.append(left, adoptBtn);
      infBox.append(bar);
    });
  }

  baseSummary.textContent = `现行安全铁律（${value.baseline_rules.length} 条稳定规则默认收起，按需展开）`;
  value.baseline_rules.forEach(item => {
    const row = node("div", "");
    row.className = "baseline-row";
    row.append(node("span", item.rule));
    const refsWrap = node("div", "");
    (item.citation_indices || []).forEach(idx => {
      const cBtn = node("button", `[${idx}]`);
      cBtn.className = "cite-sup";
      cBtn.addEventListener("click", () => openHandoverRef(idx, item.rule));
      refsWrap.append(cBtn);
    });
    row.append(refsWrap);
    baseBox.append(row);
  });
}

async function teamLoadMaterials() {
  const box = $("materials-library");
  if (!box || !state.team_session) return;
  box.replaceChildren();
  const value = await api("sources", {project: currentProject()});
  if (value.status !== "available") return;
  (value.sources || []).forEach(src => {
    const item = node("div", "");
    item.className = "library-item";
    const badgeText = PUB_CLASS_LABELS[src.publication_class] || src.publication_class;
    const tag = node("span", `[${src.project}] ${badgeText}`);
    tag.className = "hint";
    item.append(tag, node("h4", src.title), node("p", (src.paragraphs?.[0]?.text || "").slice(0, 90) + "…"));
    box.append(item);
  });
}

async function teamAsk(continuing = false) {
  const payload = {question: needed($("question").value, "请填写问题"), project: currentProject()};
  if (continuing) payload.continue_record_id = needed($("records").value, "请选择要继续的历史记录");
  const value = await api("follow_ask", payload);
  await refresh();
  if (value.status === "saved") {
    $("records").value = value.record_id;
    syncPaperPicker("records");
    renderAnswer("answer", value);
    teamFollowInfo();
  }
  report(value);
}

async function teamEstimate(continuing = false) {
  const revision = estimateRevision, question = $("question").value, project = currentProject();
  const payload = {question: needed(question, "请填写问题"), project};
  if (continuing) payload.continue_record_id = needed($("records").value, "请选择要继续的历史记录");
  const value = await api("follow_estimate", payload);
  if (revision !== estimateRevision || question !== $("question").value || project !== currentProject()) {
    estimateStale();
    return;
  }
  if (value.character_count !== undefined) {
    $("input-estimate").textContent = `当前上下文 ${value.character_count} / ${value.character_limit} 字符（未调用模型）`;
  }
  report(value);
}

async function teamImport(payload) {
  const fingerprint = JSON.stringify(payload);
  if (!teamImportDraft || teamImportDraft.fingerprint !== fingerprint) teamImportDraft = {fingerprint, id: teamId()};
  const value = await api("contribute", {publication_id: teamImportDraft.id, ...payload, project: payload.project || currentProject()});
  cancelImport();
  if ($("import-effective")) $("import-effective").value = "";
  await refresh();
  report(value);
  if (value.status === "published") {
    teamImportDraft = null;
    showPanel("qa");
    message("资料已入库，已完成活跃钩子语义颠覆度评估与临时回执核对。");
  }
}

function teamRenderCandidates(value) {
  const box = $("team-candidates");
  if (!box) return;
  box.replaceChildren();
  if (!state.team_session || !["saved", "available"].includes(value.status)) return;
  (value.conflict_candidates || []).forEach((candidate, index) => {
    const card = node("div", "");
    card.className = "conflict-row";
    card.append(node("p", "发现正式口径冲突：" + candidate.summary));
    if ((candidate.status || "unresolved") === "unresolved") {
      card.append(teamButton("升级负责人裁决", async () => {
        const result = await api("verify_start", {record_id: value.record_id, candidate_index: index});
        await teamRefresh();
        message(result.status === "pending_verification" ? `已推送至 ${result.target_label || "项目负责人"} 待裁决队列。` : (labels[result.status] || result.status));
      }, true));
    } else {
      const done = node("span", "已由核验决议处置");
      done.className = "hint";
      card.append(done);
    }
    box.append(card);
  });
}

async function teamConfigure(mode) {
  const payload = {record_id: needed($("records").value, "请选择具体回答"), mode};
  if ($("follow-until")?.value && mode !== "continuous") payload.expires_at = new Date($("follow-until").value).toISOString();
  const value = await api("follow_set", payload);
  await teamRefresh();
  report(value);
}

async function teamLoadTasks() {
  const value = await api("verify_tasks", {});
  teamTasks = value.tasks || [];
  options("verification-tasks", teamTasks, "task_id", t => t.question, "选择待裁决冲突事项");
  if (!($("verification-tasks").value) && teamTasks.length) {
    $("verification-tasks").value = teamTasks[0].task_id;
    syncPaperPicker("verification-tasks");
  }
  teamSelectTask();
}

function teamSelectTask() {
  teamDecision = null;
  ["verification-conclusion", "verification-reason", "verification-from", "verification-until"].forEach(id => { if ($(id)) $(id).value = ""; });
  $("verification-evidence")?.replaceChildren();
  if ($("verification-result")) $("verification-result").textContent = "";
  const task = teamTasks.find(t => t.task_id === $("verification-tasks")?.value);
  if (!task) return;
  $("verification-evidence").append(node("p", `项目 ${task.project} · 责任域 ${task.scope} · ${task.candidate.summary}`));
  task.evidence.forEach((e, index) => {
    const item = node("div", "");
    item.className = "team-evidence";
    item.append(
      node("h4", `冲突依据 ${index + 1}：《${e.title || "来源文档"}》`),
      node("p", e.source.paragraph?.text || "当前不可读")
    );
    const label = node("label", "效力裁决");
    const select = node("select", "");
    select.id = "disposition-" + index;
    select.className = "sr-select";
    const seg = node("div", "");
    seg.className = "seg-group";
    const dispChoices = [["current", "维持现行有效"], ["limited", "限定条件适用"], ["superseded", "本范围内已被取代"]];
    for (const [key, title] of [["", "请选择处置方式"], ...dispChoices]) {
      const opt = node("option", title);
      opt.value = key;
      select.append(opt);
    }
    dispChoices.forEach(([key, title]) => {
      const chip = node("button", title);
      chip.type = "button";
      chip.className = "seg-btn";
      chip.addEventListener("click", () => {
        select.value = key;
        Array.from(seg.children || []).forEach(c => { c.className = "seg-btn"; });
        chip.className = "seg-btn active";
      });
      seg.append(chip);
    });
    label.append(select, seg);
    item.append(label);
    const applies = node("label", "适用边界说明");
    const input = node("textarea", "");
    input.id = "applicability-" + index;
    input.rows = 2;
    input.value = `项目 ${task.project} · ${task.scope}`;
    applies.append(input);
    item.append(applies);
    $("verification-evidence").append(item);
  });
}

async function teamSubmitDecision() {
  const task = teamTasks.find(t => t.task_id === $("verification-tasks").value);
  if (!task) throw new Error("请先选择待裁决事项");
  const decision = {
    decision_id: teamDecision?.id || teamId(),
    task_id: task.task_id,
    scope: task.scope,
    conclusion: needed($("verification-conclusion").value, "请填写正式裁决结论"),
    reason: needed($("verification-reason").value, "请填写裁决依据理由"),
    dispositions: task.evidence.map((_, i) => ({
      evidence_index: i + 1,
      status: needed($("disposition-" + i).value, "请逐条选择冲突依据处置方式"),
      applicability: needed($("applicability-" + i).value, "请填写适用边界说明")
    })),
    effective_from: $("verification-from").value ? new Date($("verification-from").value).toISOString() : teamDecision?.from || new Date().toISOString(),
    effective_to: $("verification-until").value ? new Date($("verification-until").value).toISOString() : null
  };
  teamDecision = {id: decision.decision_id, from: decision.effective_from};
  const value = await api("verify_decide", {decision});
  $("verification-result").textContent = value.status === "decision_published"
    ? "正式裁决纪要已入库，并已完成关联钩子唤醒检查。"
    : (teamLabels[value.status] || labels[value.status] || value.status);
  await teamRefresh();
  report(value);
}

if ($("team-work")) {
  bind("follow-gap", () => teamConfigure("gap"));
  bind("follow-change", () => teamConfigure("change"));
  bind("follow-continuous", () => teamConfigure("continuous"));
  bind("follow-stop", async () => {
    const sub = teamSubscription();
    if (!sub) throw new Error("请先选择一条回答记录");
    report(await api("follow_cancel", {subscription_id: sub.subscription_id}));
    await teamRefresh();
  });
  bind("team-original", async () => {
    if (!teamDisplayed) return;
    const value = await api("answer", {record_id: teamDisplayed.original_record_id});
    if (value.status === "available") {
      $("records").value = value.record_id;
      syncPaperPicker("records");
      renderAnswer("answer", value);
      teamFollowInfo();
      $("answer").scrollIntoView?.({block: "nearest"});
    }
  });
  bind("open-verification", async () => { showPanel("verification"); await teamLoadTasks(); });
  if ($("nav-verification-pill")) bind("nav-verification-pill", async () => { showPanel("verification"); await teamLoadTasks(); });
  if ($("nav-handover")) bind("nav-handover", async () => { showPanel("handover"); await teamLoadHandover(false); message("已打开项目交接排雷透视。"); });
  if ($("handover-refresh")) bind("handover-refresh", async () => { await teamLoadHandover(true); message("已刷新交接排雷快照。"); });
  if ($("open-knock-drawer")) bind("open-knock-drawer", async () => { await teamRefresh(); openKnockDrawer(); });
  if ($("seed-demo-btn")) bind("seed-demo-btn", async () => {
    const res = await api("seed_demo", {});
    await refresh();
    message(res.status === "published" ? `已载入 ${res.seeded_count} 篇双项目（A/B/通用）基准资料，可直接体验提问、敲门与交接桥！` : "样例资料已在工作区中。");
  });
  bind("verification-refresh", teamLoadTasks);
  bind("verification-submit", teamSubmitDecision);
  $("verification-tasks")?.addEventListener("change", () => { syncPaperPicker("verification-tasks"); teamSelectTask(); });
  $("records")?.addEventListener("change", () => { teamClear(); teamFollowInfo(); });
}
