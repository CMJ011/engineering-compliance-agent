/* 基线 · 工程资料合规问答 — 纯白封面问答控制器
   所有状态都来自本机 /api/*；前端只展示真实 Agent/LLM 字段，不展示数据库统计。 */
(() => {
  'use strict';

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const SAMPLES = [
    '检验批容量是 100 时，最小抽样数量是多少',
    '甲方要求只验收一般项目可以吗',
  ];
  const PLATFORM_REF_RE = /^(GB50300-2013(?:-exp)?|GB55032-2022|GF-2017-0201)#/;

  function sessionKey() {
    return 'baseline.messages.v3.' + state.tenant;
  }

  function loadSessionMessages() {
    try {
      const raw = sessionStorage.getItem(sessionKey());
      if (!raw) return [];
      const arr = JSON.parse(raw);
      if (!Array.isArray(arr)) return [];
      return arr.filter((m) => m && (m.role === 'user' || m.role === 'assistant') && !m.loading);
    } catch (e) {
      return [];
    }
  }

  function saveSessionMessages() {
    try {
      sessionStorage.setItem(sessionKey(), JSON.stringify(state.messages.filter((m) => !m.loading)));
    } catch (e) { /* ignore */ }
  }

  function isStandardRef(ref) {
    return PLATFORM_REF_RE.test(String(ref || ''));
  }

  const state = {
    bootstrap: null,
    tenants: [],
    tenant: 'platform',
    messages: [],
    sessions: [],
    sessionId: null,
    auth: { enabled: false, authenticated: false, username: '' },
    busy: false,
    uploading: false,
    pendingChoice: null,
    sampleIndex: 0,
  };

  const BRAND_MARK = `<svg viewBox="0 0 40 40" fill="none" aria-hidden="true">
    <rect width="40" height="40" rx="11" fill="#2563eb"/>
    <path d="M12 20.5l5.2 5.2L28 14.8" stroke="#ffffff" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
    <path d="M12 28.5h16" stroke="#ffffff" stroke-width="2" stroke-linecap="round" opacity=".55"/>
  </svg>`;

  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, (ch) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[ch]));
  }

  function normalizeErrors(errors) {
    return (errors || []).map((e) => Array.isArray(e) ? e.filter(Boolean).join(' · ') : String(e)).filter(Boolean);
  }

  /* ---------- 真实 Agent / LLM / 隐私状态 ---------- */
  function agentBootstrapInfo() {
    const app = (state.bootstrap && state.bootstrap.app) || {};
    const agent = app.agent || {};
    const privacy = app.privacy || {};
    const enabled = agent.enabled !== undefined ? Boolean(agent.enabled) : Boolean(privacy.agent_enabled);
    const configured = Boolean(agent.llm_configured);
    const model = String(agent.model || '');
    const local = Boolean(agent.local_model);
    const externalAllowed = agent.external_allowed_for_private !== undefined
      ? Boolean(agent.external_allowed_for_private)
      : Boolean(privacy.private_external_allowed);
    return { enabled, configured, model, local, externalAllowed };
  }

  function currentTenant() {
    return state.tenants.find((t) => t.id === state.tenant) || null;
  }

  function roleText(roles) {
    const list = Array.isArray(roles) ? roles.filter(Boolean) : [];
    return list.length ? list.join(' + ') : '—';
  }

  function agentMetaText(result) {
    if (!result) return '基线';
    const fallback = result.fallback || result.llm_fallback || '';
    if (result.llm_used) {
      let text = `LLM · ${result.model || '未配置'} · ${roleText(result.llm_roles)}`;
      if (result.answer_llm_used === false) text += ' · 回答未由 LLM 合成';
      if (fallback) text += ` · 回退 ${fallback}`;
      return text;
    }
    return fallback ? `规则回退 · ${fallback}` : '规则回退';
  }

  function agentStepText(step) {
    if (!step || typeof step !== 'object') return '';
    const name = step.step || 'step';
    const chunks = [name];
    if (name === 'plan') {
      const mode = step.mode === 'llm' ? 'LLM Planner'
        : step.mode === 'skipped' ? '跳过'
          : step.mode === 'deterministic' ? '确定性' : (step.mode || '确定性');
      chunks.push(mode);
      if (step.action) chunks.push(`action=${step.action}`);
      if (step.intent) chunks.push(`intent=${step.intent}`);
      if (Array.isArray(step.sub_queries)) chunks.push(`子问题 ${step.sub_queries.length}`);
      if (step.ok === false && step.reason) chunks.push(step.reason);
    } else if (name === 'plan_fallback') {
      chunks.push('规则回退');
      if (step.action) chunks.push(`action=${step.action}`);
    } else if (name === 'tool') {
      chunks.push(step.tool || 'tool');
      if (step.forced) chunks.push('显式入口');
      if (step.gate) chunks.push(`gate=${step.gate}`);
      if (step.citations != null) chunks.push(`引用 ${step.citations}`);
      if (step.conflict) chunks.push('冲突并列');
    } else if (name === 'verify') {
      if (step.attempt) chunks.push(`第 ${step.attempt} 次`);
      if (Array.isArray(step.errors) && step.errors.length) chunks.push(`错误 ${step.errors.join('、')}`);
    } else if (name === 'synthesizer') {
      if (step.skipped) chunks.push(step.reason || '已跳过');
      else if (step.attempt) chunks.push(`第 ${step.attempt} 次`);
    } else if (name === 'synthesize_fallback') {
      chunks.push('确定性回退');
      if (step.reason) chunks.push(step.reason);
    }
    if (step.latency_ms != null) chunks.push(`${Math.round(Number(step.latency_ms))} ms`);
    if (step.skipped) chunks.push('跳过');
    else if (step.ok === true) chunks.push('成功');
    else if (step.ok === false) chunks.push('失败');
    return chunks.filter(Boolean).join(' · ');
  }

  function agentStepsBlock(result) {
    const steps = result && Array.isArray(result.tool_trace) ? result.tool_trace : [];
    if (!steps.length) return '';
    const items = steps.map((step) => `<li class="agent-step">${esc(agentStepText(step))}</li>`).join('');
    return `<details class="agent-steps"><summary>查看步骤（${steps.length}）</summary><ol class="agent-step-list">${items}</ol></details>`;
  }

  function renderAgentStatus() {
    if (!state.bootstrap) return;
    const info = currentTenant();
    const isPrivate = Boolean(info && !info.is_platform);
    const agent = agentBootstrapInfo();

    const sw = $('#agentSwitch');
    if (sw) {
      sw.textContent = agent.enabled ? 'ON' : 'OFF';
      sw.classList.toggle('is-on', agent.enabled);
      sw.classList.toggle('is-off', !agent.enabled);
    }
    const llm = $('#llmConfig');
    if (llm) {
      llm.textContent = agent.configured
        ? `${agent.model || '已配置'}${agent.local ? ' · 本地' : ' · 外部'}`
        : '未配置';
      llm.classList.toggle('is-on', agent.configured && !agent.local);
    }

    const uploadSection = $('#uploadSection');
    if (uploadSection) uploadSection.hidden = !isPrivate;
    const uploadBtn = $('#uploadBtn');
    if (uploadBtn) uploadBtn.disabled = !isPrivate || state.uploading;
  }

  /* ---------- 布局与消息 ---------- */
  function renderLayout() {
    const hasConversation = state.messages.length > 0;
    const cover = $('#coverView');
    const chat = $('#chatView');
    if (cover) cover.hidden = hasConversation;
    if (chat) chat.hidden = !hasConversation;
    const title = $('#topbarTitle');
    if (title) title.textContent = hasConversation ? '合规问答' : '新会话';
    const slot = hasConversation ? $('#chatComposerSlot') : $('#coverComposerSlot');
    const unit = $('#composerUnit');
    if (slot && unit && unit.parentElement !== slot) slot.appendChild(unit);
  }

  function gateBadge(result) {
    const gate = result.gate;
    const requirement = result.gate_hint === 'requirement_check' || Boolean(result.requirement_check);
    let label = '已形成回答';
    let cls = 'gate-ok';
    if (requirement) {
      label = '要求判断'; cls = 'gate-info';
    } else if (gate === 'conflict') {
      label = '冲突未决'; cls = 'gate-danger';
    } else if (gate === 'clarify') {
      label = '需确认'; cls = 'gate-warn';
    } else if (gate === 'fallback') {
      label = '无足够依据'; cls = 'gate-muted';
    } else if (result.resolved) {
      label = '已形成结论'; cls = 'gate-ok';
    }
    return `<span class="gate-badge ${cls}">${esc(label)}</span>`;
  }

  function verdictSummary(result) {
    const rc = result.requirement_check || {};
    const executable = rc.executable !== undefined ? rc.executable : result.executable;
    const reason = rc.reason || result.reason || '';
    const label = executable === true ? '可执行' : executable === false ? '不可执行' : '无法判断';
    const cls = executable === true ? 'ok' : executable === false ? 'no' : 'unknown';
    const reasons = {
      below_mandatory_floor: '低于强制规范底线',
      no_mandatory_baseline: '未找到适用的强制规范基线',
      missing_structure: '要求缺少结构化信息',
      unparsed_requirement: '要求无法解析为可比对的事项',
      qualitative_unrecognized: '识别到要求结构，但无法映射到已知义务',
      qualitative_incomplete: '定性要求未完整覆盖必需组件',
      no_qualitative_obligation: '该事项暂无结构化定性义务',
      incomparable_cross_system: '跨标准体系 / 口径不可直接比较',
      baseline_missing_strictness: '基线条文缺少结构化严格度',
      no_comparable_baseline: '没有可比较的基线条文',
      ok: '满足强制规范底线',
    };
    const contractStatus = result.contract_status || rc.contract_status || '';
    const contractLabel = {
      not_provided: '未提供合同',
      provided_no_match: '已提供合同 · 未匹配',
      provided_match: '已提供合同 · 已匹配',
      provided_incomplete: '已提供合同 · 完整性未声明',
    }[contractStatus] || '';
    return `<div class="verdict-row">
      <span class="verdict-pill ${cls}">${esc(label)}</span>
      <span class="verdict-note">${esc(reasons[reason] || reason || '规则判定')}</span>
    </div>${contractLabel ? `<p class="contract-status">合同状态：${esc(contractLabel)}</p>` : ''}`;
  }

  function sourcesBlock(result) {
    const clauses = Array.isArray(result.clauses) ? result.clauses : [];
    if (!clauses.length) return '';
    const primary = new Set(Array.isArray(result.primary_citations) ? result.primary_citations : []);
    const supporting = new Set(Array.isArray(result.supporting_citations) ? result.supporting_citations : []);
    const items = [];
    const seen = new Set();
    clauses.forEach((c) => {
      const ref = c.chunk_id || c.ref || '';
      if (!ref || seen.has(ref)) return;
      seen.add(ref);
      items.push({
        ref,
        title: c.doc_title || c.doc_id || ref,
        clause: c.clause_no || '',
        text: c.text || '',
      });
    });
    if (!items.length) return '';
    const markFirst = primary.size === 0 && supporting.size === 0;
    let standardCount = 0;
    let userCount = 0;
    const marked = items.map((item, index) => {
      const standard = isStandardRef(item.ref);
      if (standard) standardCount += 1; else userCount += 1;
      return { item, standard, isPrimary: primary.has(item.ref) || (markFirst && index === 0) };
    });
    // 资料员先要答案：默认只展开 1~2 条主依据的出处标题，其余依据折叠，条文原文按需展开
    let primaryItems = marked.filter((x) => x.isPrimary).slice(0, 2);
    const restItems = marked.filter((x) => !primaryItems.includes(x));
    const card = (x) => `<article class="source-card">
        <div class="source-top">
          <span class="source-role ${x.isPrimary ? 'is-primary' : ''}">${x.isPrimary ? '主依据' : '辅助依据'}</span>
          <span class="source-origin ${x.standard ? 'is-standard' : 'is-user'}">${x.standard ? '标准库' : '你提供的文件'}</span>
          <span class="source-title">${esc(x.item.title)}${x.item.clause ? ` · 第 ${esc(x.item.clause)} 条` : ''}</span>
        </div>
        <div class="source-meta">${esc(x.item.ref)}</div>
        ${x.item.text ? `<details class="source-detail"><summary>查看原文</summary><p class="source-text">${esc(x.item.text)}</p></details>` : ''}
      </article>`;
    const primaryHtml = primaryItems.map(card).join('');
    const moreHtml = restItems.length
      ? `<details class="sources-more"><summary>其余依据 ${restItems.length} 条 · 点击展开</summary><div class="source-list">${restItems.map(card).join('')}</div></details>`
      : '';
    return `<div class="sources-block">
      <div class="sources-head">
        <span>引用依据</span>
        <span class="sources-count">${items.length}</span>
        ${standardCount ? `<span class="origin-summary">标准库 ${standardCount}</span>` : ''}
        ${userCount ? `<span class="origin-summary">你提供的文件 ${userCount}</span>` : ''}
      </div>
      <div class="source-list">${primaryHtml}</div>
      ${moreHtml}
    </div>`;
  }

  function answerContent(result, index) {
    const parts = [];
    if (result.requirement_check || result.gate_hint === 'requirement_check') parts.push(verdictSummary(result));
    parts.push(`<div class="answer-text">${esc(result.answer || '未返回可展示的答案。')}</div>`);
    const reminders = result.standard_reminders || result.reminders
      || (result.requirement_check && result.requirement_check.reminders) || [];
    if (Array.isArray(reminders) && reminders.length) {
      const items = reminders.map((item) => {
        const text = typeof item === 'string' ? item : (item.note || item.code || '');
        return text ? `<div class="reminder">${esc(text)}</div>` : '';
      }).join('');
      if (items) parts.push(`<div class="reminder-list">${items}</div>`);
    }
    if (result.resolved) {
      parts.push(`<div class="resolved-line">
        ${result.chosen_by ? `<span>选择人 <b>${esc(result.chosen_by)}</b></span>` : ''}
        ${result.decision_id ? `<span>决策 <b>${esc(result.decision_id)}</b></span>` : ''}
        <span>已按客户选择形成结论</span>
      </div>`);
    }
    parts.push(sourcesBlock(result));
    return parts.filter(Boolean).join('');
  }

  function renderOption(option, optionIndex, msgIndex) {
    const inadmissible = option.admissible === false;
    const pending = state.pendingChoice
      && state.pendingChoice.msgIndex === msgIndex
      && state.pendingChoice.optionId === option.option_id;
    let operator = '';
    try { operator = localStorage.getItem('baseline.operator') || ''; } catch (e) { /* ignore */ }
    const title = option.doc_title || option.doc_id || '未命名依据';
    const meta = [option.doc_id, option.version, option.issuer, option.ref || option.chunk_id]
      .filter(Boolean).map((x) => `<span>${esc(x)}</span>`).join('');
    return `<div class="option-card ${inadmissible ? 'inadmissible' : ''}">
      <div class="source-top">
        <span class="source-role">OPTION ${String(optionIndex + 1).padStart(2, '0')}</span>
        <span class="option-title">${esc(title)}${option.clause_no ? ` · 第 ${esc(option.clause_no)} 条` : ''}</span>
      </div>
      <div class="option-meta">${meta}</div>
      <p class="option-text">${esc(option.text || '')}</p>
      ${option.relation ? `<div class="option-note">严格度：${esc(option.relation)}</div>` : ''}
      ${inadmissible ? `<div class="option-note bad">不可采用：${esc(option.admissibleReason || option.admissible_reason || '缺少可比对的信息')}</div>` : ''}
      ${pending ? `<form class="choice-form" data-choice-form data-msg-index="${msgIndex}" data-option-id="${esc(option.option_id)}">
        <input name="chosen_by" type="text" maxlength="80" placeholder="选择人，例如：张工" value="${esc(operator)}" aria-label="选择人">
        <input name="reason" type="text" maxlength="500" placeholder="理由（可选）" aria-label="理由">
        <div class="choice-actions">
          <button class="choice-cancel" type="button" data-action="cancel-choice">取消</button>
          <button class="choice-confirm" type="submit">确认选择并形成结论</button>
        </div>
        <div class="choice-error" data-choice-error></div>
      </form>` : (!inadmissible ? `<button class="option-button" type="button" data-action="choose-option"
        data-msg-index="${msgIndex}" data-option-id="${esc(option.option_id)}">选择此项 →</button>` : '')}
    </div>`;
  }

  function conflictContent(result, index) {
    const options = Array.isArray(result.options) ? result.options : [];
    return `<div class="answer-text">${esc(result.answer || '检测到条款冲突，请选择。')}</div>
      ${result.decision_id ? `<div class="decision-line">决策编号 <code>${esc(result.decision_id)}</code> · 选择后写入本机决策日志</div>` : ''}
      <div class="option-list">${options.map((option, i) => renderOption(option, i, index)).join('')}</div>`;
  }

  function assistantContent(result, index) {
    if (result.gate === 'conflict' && !result.resolved) return conflictContent(result, index);
    return answerContent(result, index);
  }

  function renderAssistantMessage(msg, index) {
    let body;
    if (msg.loading) {
      body = '<div class="loading-block"><span class="loading-dots"><i></i><i></i><i></i></span>正在检索与核对依据</div>';
    } else if (msg.error) {
      body = `<div class="error-message">${esc(msg.error)}</div>`;
    } else if (msg.result) {
      body = assistantContent(msg.result, index);
      const errors = normalizeErrors(msg.errors || []);
      if (errors.length) body += `<div class="reminder bad" style="margin-top:10px">校验提示：${esc(errors.join('；'))}</div>`;
      body += agentStepsBlock(msg.result);
    } else {
      body = '<div class="error-message">没有返回结果。</div>';
    }
    const badge = msg.result ? gateBadge(msg.result) : '';
    const metaText = msg.result
      ? agentMetaText(msg.result)
      : (msg.loading ? '处理中' : (msg.error ? '请求失败' : '基线'));
    const metaCls = msg.result ? (msg.result.llm_used ? 'agent-meta is-on' : 'agent-meta is-off') : 'agent-meta';
    return `<div class="turn turn-assistant">
      <div class="assistant-avatar">${BRAND_MARK}</div>
      <div class="assistant-body">
        <div class="assistant-meta">
          <span class="assistant-name">基线</span>
          <span class="${metaCls}" data-agent-meta>${esc(metaText)}</span>
          ${badge}
        </div>
        <div class="assistant-content">${body}</div>
      </div>
    </div>`;
  }

  function renderMessages() {
    const root = $('#messages');
    if (!root) return;
    root.innerHTML = state.messages.map((msg, index) => {
      if (msg.role === 'user') {
        return `<div class="turn turn-user"><div class="user-bubble">${esc(msg.text)}</div></div>`;
      }
      return renderAssistantMessage(msg, index);
    }).join('');
    saveSessionMessages();
  }

  /* ---------- API / toast ---------- */
  function toast(message, tone = 'info') {
    const root = $('#toastRoot');
    if (!root) return;
    const item = document.createElement('div');
    item.className = 'toast' + (tone === 'warn' ? ' warn' : tone === 'error' ? ' error' : '');
    item.textContent = message;
    root.appendChild(item);
    window.setTimeout(() => {
      item.style.opacity = '0';
      item.style.transform = 'translateY(6px)';
      window.setTimeout(() => item.remove(), 220);
    }, 3600);
  }

  async function api(path, options = {}) {
    const init = {
      method: options.method || 'GET',
      headers: { 'Content-Type': 'application/json' },
      cache: 'no-store',
      body: options.body ? JSON.stringify(options.body) : undefined,
    };
    let response;
    try {
      response = await fetch(path, init);
    } catch (e) {
      throw new Error('无法连接本机服务，请确认 web/server.py 已启动。');
    }
    let data = null;
    try { data = await response.json(); } catch (e) { data = null; }
    if (!response.ok || !data || data.ok === false) {
      const message = (data && (data.error || data.message)) || `请求失败 (${response.status})`;
      throw new Error(message);
    }
    return data;
  }

  function setBusy(value) {
    state.busy = value;
    const btn = $('#askBtn');
    if (btn) btn.disabled = value;
  }

  /* ---------- 本地账号（可选）与历史会话 ---------- */
  function showAuth(mode) {
    const overlay = $('#authOverlay');
    if (!overlay) return;
    const setup = mode === 'setup';
    const title = $('#authTitle');
    const desc = $('#authDesc');
    const submit = $('#authSubmit');
    const skip = $('#authSkip');
    const err = $('#authError');
    if (title) title.textContent = setup ? '创建本地账号' : '登录本地账号';
    if (desc) desc.textContent = setup
      ? '账号与密码只保存在本机；也可以跳过，直接本地使用。'
      : '登录后继续你的历史会话与使用记录（仅保存在本机）。';
    if (submit) submit.textContent = setup ? '创建并登录' : '登录';
    if (skip) skip.hidden = !setup;
    if (err) err.textContent = '';
    overlay.dataset.mode = mode;
    overlay.hidden = false;
    const userInput = $('#authUser');
    if (userInput) userInput.focus();
  }

  function hideAuth() {
    const overlay = $('#authOverlay');
    if (overlay) overlay.hidden = true;
  }

  function updateAuthUI() {
    const user = $('#sideUser');
    const logoutBtn = $('#logoutBtn');
    const loggedIn = state.auth.enabled && state.auth.authenticated;
    if (user) user.textContent = loggedIn ? state.auth.username : '本地使用';
    if (logoutBtn) logoutBtn.hidden = !loggedIn;
  }

  async function submitAuth() {
    const overlay = $('#authOverlay');
    const mode = (overlay && overlay.dataset.mode) || 'login';
    const username = ($('#authUser') && $('#authUser').value || '').trim();
    const password = ($('#authPass') && $('#authPass').value) || '';
    const err = $('#authError');
    const submit = $('#authSubmit');
    if (err) err.textContent = '';
    if (!username || !password) {
      if (err) err.textContent = '请填写账号和密码。';
      return;
    }
    if (submit) submit.disabled = true;
    try {
      const path = mode === 'setup' ? '/api/auth/register' : '/api/auth/login';
      const data = await api(path, { method: 'POST', body: { username, password } });
      state.auth = { enabled: true, authenticated: true, username: data.username || username };
      try { localStorage.setItem('baseline.localMode', '1'); } catch (e) { /* ignore */ }
      hideAuth();
      await startApp();
    } catch (e) {
      if (err) err.textContent = e.message;
    } finally {
      if (submit) submit.disabled = false;
    }
  }

  async function logoutLocal() {
    try { await api('/api/auth/logout', { method: 'POST', body: {} }); } catch (e) { /* ignore */ }
    try { localStorage.removeItem('baseline.localMode'); } catch (e) { /* ignore */ }
    window.location.reload();
  }

  function renderSessions() {
    const root = $('#sessionList');
    if (!root) return;
    if (!state.sessions.length) {
      root.innerHTML = '<div class="session-empty">暂无历史会话</div>';
      return;
    }
    root.innerHTML = state.sessions.map((item) => {
      const sid = item.session_id || '';
      const active = sid && sid === state.sessionId;
      const title = item.title || item.last_question || '新会话';
      const count = Number(item.message_count || 0);
      return `<button class="session-item ${active ? 'is-active' : ''}" type="button"
        data-action="open-session" data-session-id="${esc(sid)}" title="${esc(title)}">
        <span class="session-item-title">${esc(title)}</span>
        <span class="session-item-meta">${count} 条消息</span>
      </button>`;
    }).join('');
  }

  async function refreshSessions() {
    try {
      const data = await api('/api/sessions?tenant_id=' + encodeURIComponent(state.tenant));
      state.sessions = Array.isArray(data.sessions) ? data.sessions : [];
    } catch (e) {
      return;
    }
    renderSessions();
  }

  async function openSession(sid) {
    if (!sid) return;
    try {
      const data = await api('/api/session?tenant_id=' + encodeURIComponent(state.tenant)
        + '&session_id=' + encodeURIComponent(sid));
      if (!data.session) return;
      state.sessionId = sid;
      state.pendingChoice = null;
      state.messages = (Array.isArray(data.session.messages) ? data.session.messages : [])
        .filter((m) => m && (m.role === 'user' || m.role === 'assistant') && !m.loading);
      try { localStorage.setItem('baseline.sessionId', sid); } catch (e) { /* ignore */ }
      renderSessions();
      renderLayout();
      renderMessages();
      scrollChat();
    } catch (e) {
      toast(e.message, 'error');
    }
  }

  async function restoreSessions() {
    try {
      const data = await api('/api/sessions?tenant_id=' + encodeURIComponent(state.tenant));
      state.sessions = Array.isArray(data.sessions) ? data.sessions : [];
    } catch (e) {
      state.sessions = [];
    }
    renderSessions();
    let saved = '';
    try { saved = localStorage.getItem('baseline.sessionId') || ''; } catch (e) { /* ignore */ }
    if (!state.sessions.some((item) => item.session_id === saved)) {
      saved = state.sessions.length ? state.sessions[0].session_id : '';
    }
    if (saved) {
      await openSession(saved);
    } else {
      state.sessionId = null;
      state.messages = loadSessionMessages();
    }
  }

  async function saveCurrentSession() {
    if (!state.sessionId) return;
    try {
      await api('/api/session/save', {
        method: 'POST',
        body: {
          tenant_id: state.tenant,
          session_id: state.sessionId,
          messages: state.messages.filter((m) => !m.loading),
        },
      });
      await refreshSessions();
    } catch (e) { /* 保存失败不阻断当前对话 */ }
  }

  async function startApp() {
    const data = await api('/api/bootstrap');
    state.bootstrap = data;
    state.tenants = Array.isArray(data.tenants) ? data.tenants : [];
    state.tenant = data.workspace_tenant || data.default_tenant
      || (state.tenants.find((t) => !t.is_platform) || {}).id
      || (state.tenants[0] && state.tenants[0].id) || 'platform';
    if (!state.tenants.some((t) => t.id === state.tenant)) state.tenant = 'platform';
    updateAuthUI();
    await restoreSessions();
    renderAgentStatus();
    renderLayout();
    renderMessages();
  }

  function autoGrow(el) {
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = Math.min(el.scrollHeight, 180) + 'px';
  }

  function scrollChat() {
    const scroller = $('#chatScroll');
    if (scroller) scroller.scrollTop = scroller.scrollHeight;
  }

  async function sendAsk(textOverride = null) {
    const input = $('#askInput');
    if (!input || state.busy) return;
    const query = String(textOverride != null ? textOverride : input.value).trim();
    if (!query) {
      toast('先写一个具体问题。', 'warn');
      input.focus();
      return;
    }
    if (query.length > 4000) {
      toast('问题太长（上限 4000 字）。', 'warn');
      return;
    }
    const requestTenant = state.tenant;
    setBusy(true);
    input.value = '';
    autoGrow(input);
    state.pendingChoice = null;
    state.messages.push({ role: 'user', text: query, tenant: requestTenant });
    const pending = { role: 'assistant', loading: true, query, tenant: requestTenant };
    state.messages.push(pending);
    renderLayout();
    renderMessages();
    scrollChat();
    try {
      const data = await api('/api/ask', {
        method: 'POST',
        body: { tenant_id: requestTenant, query, session_id: state.sessionId || null },
      });
      if (requestTenant !== state.tenant || !state.messages.includes(pending)) return;
      pending.loading = false;
      pending.result = data.result;
      pending.errors = [...(data.schema_errors || []), ...(data.check_errors || [])];
      if (data.session_id) {
        state.sessionId = data.session_id;
        try { localStorage.setItem('baseline.sessionId', data.session_id); } catch (e) { /* ignore */ }
      }
      renderMessages();
      scrollChat();
      await refreshSessions();
    } catch (e) {
      if (requestTenant !== state.tenant || !state.messages.includes(pending)) return;
      pending.loading = false;
      pending.error = e.message;
      renderMessages();
      scrollChat();
      toast(e.message, 'error');
    } finally {
      if (requestTenant === state.tenant && state.messages.includes(pending)) {
        setBusy(false);
        if (input && !input.value) input.focus({ preventScroll: true });
      }
    }
  }

  async function confirmChoice(form) {
    const msgIndex = Number(form.dataset.msgIndex);
    const optionId = form.dataset.optionId;
    const msg = state.messages[msgIndex];
    if (!msg || !msg.result) return;
    const byInput = form.querySelector('[name="chosen_by"]');
    const reasonInput = form.querySelector('[name="reason"]');
    const errorEl = form.querySelector('[data-choice-error]');
    const by = (byInput && byInput.value || '').trim();
    const reason = (reasonInput && reasonInput.value || '').trim();
    if (!by) {
      if (errorEl) errorEl.textContent = '请填写选择人。';
      if (byInput) byInput.focus();
      return;
    }
    const button = form.querySelector('.choice-confirm');
    if (button) {
      button.disabled = true;
      button.textContent = '正在生成结论…';
    }
    if (errorEl) errorEl.textContent = '';
    const tenant = msg.tenant || state.tenant;
    try {
      const data = await api('/api/choice', {
        method: 'POST',
        body: {
          tenant_id: tenant,
          decision_id: msg.result.decision_id,
          option_id: optionId,
          chosen_by: by,
          reason,
        },
      });
      if (tenant !== state.tenant) return;
      msg.result = data.result;
      msg.resolved = true;
      state.pendingChoice = null;
      try { localStorage.setItem('baseline.operator', by); } catch (e) { /* ignore */ }
      renderMessages();
      scrollChat();
      await saveCurrentSession();
      toast('已写入决策记录，并形成最终结论。');
    } catch (e) {
      if (errorEl) errorEl.textContent = e.message;
      if (button) {
        button.disabled = false;
        button.textContent = '确认选择并形成结论';
      }
    }
  }

  function clearConversation() {
    state.messages = [];
    state.pendingChoice = null;
    state.sessionId = null;
    setBusy(false);
    try { sessionStorage.removeItem(sessionKey()); } catch (e) { /* ignore */ }
    try { localStorage.removeItem('baseline.sessionId'); } catch (e) { /* ignore */ }
    renderSessions();
    renderLayout();
    renderMessages();
    const input = $('#askInput');
    if (input) {
      input.value = '';
      autoGrow(input);
      input.focus({ preventScroll: true });
    }
  }

  function fileToBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const s = String(reader.result || '');
        resolve(s.slice(s.indexOf(',') + 1));
      };
      reader.onerror = () => reject(new Error('读取文件失败'));
      reader.readAsDataURL(file);
    });
  }

  async function uploadFile(file) {
    if (!file || state.uploading) return;
    const name = file.name || '';
    if (!/\.(pdf|docx|txt|md)$/i.test(name)) {
      toast('仅支持 PDF / DOCX / TXT / MD 文件。', 'warn');
      return;
    }
    if (file.size > 8 * 1024 * 1024) {
      toast('文件过大（上限 8 MB）。', 'warn');
      return;
    }
    const tenant = state.tenant;
    if (tenant === 'platform') {
      toast('当前工作区不能上传；请检查后端配置。', 'warn');
      return;
    }
    const mark = Boolean($('#uploadAsReq') && $('#uploadAsReq').checked);
    const btn = $('#uploadBtn');
    const label = btn ? btn.querySelector('span') : null;
    const oldText = label ? label.textContent : '';
    state.uploading = true;
    if (btn) btn.disabled = true;
    if (label) label.textContent = '正在解析上传…';
    try {
      const b64 = await fileToBase64(file);
      const data = await api('/api/upload', {
        method: 'POST',
        body: {
          tenant_id: tenant,
          filename: name,
          content_base64: b64,
          mark_requirement: mark,
        },
      });
      if (tenant !== state.tenant) return;
      const r = data.result || {};
      toast(`已上传：${r.filename || name}（${r.chunks || 0} 条片段${r.marked ? '，已标记为项目明确要求' : '，参考资料'}）`);
      state.bootstrap = await api('/api/bootstrap');
      renderAgentStatus();
    } catch (e) {
      toast(`上传失败：${e.message}`, 'error');
    } finally {
      state.uploading = false;
      if (btn) btn.disabled = false;
      if (label) label.textContent = oldText || '上传私有文件';
    }
  }

  function bindEvents() {
    const newChatBtn = $('#newChatBtn');
    if (newChatBtn) newChatBtn.addEventListener('click', clearConversation);
    const logoutBtn = $('#logoutBtn');
    if (logoutBtn) logoutBtn.addEventListener('click', logoutLocal);
    const authForm = $('#authForm');
    if (authForm) authForm.addEventListener('submit', (e) => {
      e.preventDefault();
      submitAuth();
    });
    const authSkip = $('#authSkip');
    if (authSkip) authSkip.addEventListener('click', async () => {
      try { localStorage.setItem('baseline.localMode', '1'); } catch (e) { /* ignore */ }
      hideAuth();
      try { await startApp(); } catch (e) { toast(e.message, 'error'); }
    });

    const askForm = $('#askForm');
    if (askForm) askForm.addEventListener('submit', (e) => {
      e.preventDefault();
      sendAsk();
    });
    const askInput = $('#askInput');
    if (askInput) {
      askInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
          e.preventDefault();
          askForm.requestSubmit();
        }
      });
      askInput.addEventListener('input', () => autoGrow(askInput));
    }
    const exampleBtn = $('#exampleBtn');
    if (exampleBtn) {
      exampleBtn.addEventListener('click', () => {
        if (!askInput) return;
        askInput.value = SAMPLES[state.sampleIndex % SAMPLES.length];
        state.sampleIndex += 1;
        autoGrow(askInput);
        askInput.focus();
      });
    }
    const uploadBtn = $('#uploadBtn');
    if (uploadBtn) uploadBtn.addEventListener('click', () => {
      const fi = $('#fileInput');
      if (fi) fi.click();
    });
    const fileInput = $('#fileInput');
    if (fileInput) fileInput.addEventListener('change', () => {
      const file = fileInput.files && fileInput.files[0];
      fileInput.value = '';
      if (file) uploadFile(file);
    });

    document.addEventListener('click', (event) => {
      const target = event.target;
      if (!(target instanceof Element)) return;
      const el = target.closest('[data-action]');
      if (!el) return;
      const action = el.dataset.action;
      if (action === 'ask-sample') {
        sendAsk(el.dataset.query || '');
      } else if (action === 'open-session') {
        openSession(el.dataset.sessionId || '');
      } else if (action === 'choose-option') {
        state.pendingChoice = {
          msgIndex: Number(el.dataset.msgIndex),
          optionId: el.dataset.optionId || '',
        };
        renderMessages();
        const by = document.querySelector('.choice-form [name="chosen_by"]');
        if (by) by.focus();
      } else if (action === 'cancel-choice') {
        state.pendingChoice = null;
        renderMessages();
      }
    });

    document.addEventListener('submit', (event) => {
      const form = event.target;
      if (form && form.classList && form.classList.contains('choice-form')) {
        event.preventDefault();
        confirmChoice(form);
      }
    });

    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && state.pendingChoice) {
        state.pendingChoice = null;
        renderMessages();
      }
    });
  }

  async function init() {
    bindEvents();
    try {
      const st = await api('/api/auth/status');
      state.auth = {
        enabled: Boolean(st.enabled),
        authenticated: Boolean(st.authenticated),
        username: st.username || '',
      };
      let localMode = false;
      try { localMode = localStorage.getItem('baseline.localMode') === '1'; } catch (e) { /* ignore */ }
      if (state.auth.enabled && !state.auth.authenticated) {
        showAuth('login');
        return;
      }
      if (!state.auth.enabled && !localMode) {
        showAuth('setup');
        return;
      }
      await startApp();
    } catch (e) {
      toast(e.message, 'error');
    }
  }

  document.addEventListener('DOMContentLoaded', init);
})();
