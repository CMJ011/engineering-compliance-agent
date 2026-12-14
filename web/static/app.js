/* 基线 · 工程资料合规问答 — local UI controller
   所有数据都来自本机 /api/*；不引入外部字体、图表或前端框架。 */
(() => {
  'use strict';

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const VIEW_META = {
    dashboard: { title: '工作台', eyebrow: 'OVERVIEW' },
    ask: { title: '合规问答', eyebrow: 'COMPLIANCE CHAT' },
    check: { title: '要求判断', eyebrow: 'REQUIREMENT CHECK' },
    decisions: { title: '决策日志', eyebrow: 'DECISION LOG' },
  };

  const state = {
    bootstrap: null,
    tenant: 'platform',
    view: 'dashboard',
    messages: [],
    busy: false,
    checkResult: null,
    checkErrors: [],
    checkLoading: false,
    checkError: null,
    decisions: [],
    decisionsLoading: false,
    evidence: { title: '引用依据', items: [], active: null },
    pendingChoice: null,
  };

  const ICONS = {
    send: '<path d="M5 12h14M13 6l6 6-6 6"/>',
    close: '<path d="M6 6l12 12M18 6L6 18"/>',
    check: '<path d="M5 12l4 4L19 6"/>',
    quote: '<path d="M6 17h4V9H6v8ZM14 17h4V9h-4v8Z"/>',
    lock: '<rect x="5" y="10" width="14" height="10" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
    refresh: '<path d="M20 11a8 8 0 1 0-2.3 6.7"/><path d="M20 4v7h-7"/>',
  };

  function icon(name, cls = 'icon') {
    return `<svg class="${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ''}</svg>`;
  }
  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, (ch) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[ch]));
  }
  function pretty(value) {
    if (value == null || value === '') return '';
    const text = String(value);
    return text.length > 100 ? text.slice(0, 100) + '…' : text;
  }
  function formatTime(value) {
    if (!value) return '';
    const d = new Date(value);
    if (Number.isNaN(d.getTime())) return String(value).replace('T', ' ').slice(0, 16);
    return d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
  }
  function normalizeErrors(errors) {
    return (errors || []).map((e) => Array.isArray(e) ? e.filter(Boolean).join(' · ') : String(e)).filter(Boolean);
  }

  /* ---------- V3 Agent / LLM real-field display ---------- */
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

  function agentVerdictText(result) {
    if (result && result.llm_used) {
      const extra = result.answer_llm_used === false ? ' · 回答未由 LLM 合成' : '';
      return `已参与（${result.model || '未配置'} · ${roleText(result.llm_roles)}${extra}）`;
    }
    const fallback = result && (result.fallback || result.llm_fallback);
    return `未调用（规则回退${fallback ? '：' + fallback : ''}）`;
  }

  function privacyNotice(result) {
    if (!result || result.fallback !== 'privacy_blocked_external_llm') return '';
    return `<div class="agent-privacy-note"><b>私有内容未外发</b>当前资料域为私有租户，外部 LLM 已被 P4 隐私策略阻止，已回退规则回答（不会假装调用了 LLM）。切到“平台基准库”或使用本地模型即可看到 LLM 参与。</div>`;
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
      if (step.requirement_executable !== undefined && step.requirement_executable !== null) {
        chunks.push(`executable=${step.requirement_executable}`);
      }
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
    return `<details class="agent-steps"><summary>查看 Agent 步骤（${steps.length}）</summary><ol class="agent-step-list">${items}</ol></details>`;
  }

  function renderAgentStatus() {
    if (!state.bootstrap) return;
    const info = tenantInfo();
    const isPrivate = Boolean(info && !info.is_platform);
    const agent = agentBootstrapInfo();
    const sw = $('#agentSwitch');
    if (sw) {
      sw.textContent = agent.enabled ? 'ON' : 'OFF';
      const row = $('#agentSwitchRow');
      if (row) {
        row.classList.toggle('on', agent.enabled);
        row.classList.toggle('off', !agent.enabled);
      }
    }
    const llm = $('#llmConfig');
    if (llm) {
      llm.textContent = agent.configured
        ? `${agent.model || '已配置'}${agent.local ? '（本地）' : '（外部）'}`
        : '未配置';
    }
    const dom = $('#agentDomain');
    if (dom) dom.textContent = info ? (info.is_platform ? '平台基准库（公开）' : `${info.id}（私有租户）`) : state.tenant;
    const limit = $('#agentPrivacyLimit');
    if (limit) {
      if (isPrivate) {
        if (agent.local) limit.textContent = '私有内容：本地模型允许直接处理；外部 LLM 默认禁止。';
        else if (agent.externalAllowed) limit.textContent = '私有内容：已显式授权外部 LLM（仅最小必要内容）。';
        else limit.textContent = '私有内容未外发：外部 LLM 已按 P4 阻止，将回退规则。切到平台基准库或使用本地模型即可看到 LLM 参与。';
      } else if (!agent.enabled) {
        limit.textContent = 'Agent 已关闭（AGENT_ENABLED=false），将回退规则回答。';
      } else if (!agent.configured) {
        limit.textContent = 'LLM 未配置（缺少 key / 模型），将回退规则回答。';
      } else {
        limit.textContent = '平台公开内容可经 Agent 主链路调用 LLM；私有资料域仍受 P4 限制。';
      }
    }
    const blockedPrivate = isPrivate && !agent.local && !agent.externalAllowed;
    const sidePrivacy = $('#sidePrivacy');
    const privacyChip = $('#privacyChip');
    if (sidePrivacy) {
      sidePrivacy.classList.toggle('warn', blockedPrivate || (isPrivate && agent.externalAllowed));
      sidePrivacy.innerHTML = `<span class="privacy-dot"></span><span>${blockedPrivate ? '私有内容未外发（外部 LLM 已阻止）' : (isPrivate && agent.local ? '私有内容：本地模型允许' : (agent.externalAllowed ? '外部 LLM 已显式授权' : '私有内容默认不外发'))}</span>`;
    }
    if (privacyChip) {
      privacyChip.classList.toggle('warn', blockedPrivate || (isPrivate && agent.externalAllowed));
      privacyChip.textContent = blockedPrivate ? '私有内容未外发' : (isPrivate && agent.local ? '本地模型' : (agent.externalAllowed ? '外部 LLM 已授权' : '私有内容默认不外发'));
    }
    const cn = $('#composerNote');
    if (cn) {
      const agentLabel = !agent.enabled
        ? 'Agent: OFF（规则回退）'
        : (!agent.configured ? 'Agent: ON · LLM 未配置（规则回退）'
          : `Agent: ON · LLM 主链路（${agent.model || '已配置'}${agent.local ? ' · 本地' : ''}）`);
      const privateWarn = blockedPrivate ? '　/　当前私有资料域：LLM 调用将被隐私阻止' : '';
      cn.textContent = `Enter 发送 · Shift + Enter 换行　/　${agentLabel}${privateWarn}`;
    }
    const ch = $('#checkAgentHint');
    if (ch) {
      const base = !agent.enabled
        ? 'Agent: OFF · 规则判定'
        : (!agent.configured ? 'Agent: ON · LLM 未配置 → 规则判定' : `Agent: ON · 规则判定 + LLM（${agent.model || '已配置'}）`);
      ch.textContent = blockedPrivate ? `${base} · 私有资料域将回退规则` : base;
    }
  }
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

  /* ---------- bootstrap / shell ---------- */
  async function init() {
    bindEvents();
    try {
      state.bootstrap = await api('/api/bootstrap');
      state.tenant = state.bootstrap.default_tenant || 'platform';
      renderTenantSelect();
      applyBootstrap();
      await loadDecisions();
      switchView('dashboard', false);
    } catch (e) {
      const stat = $('#statRow');
      if (stat) stat.innerHTML = `<div class="error-message">${esc(e.message)}</div>`;
      toast(e.message, 'error');
    }
  }

  function renderTenantSelect() {
    const select = $('#tenantSelect');
    if (!select || !state.bootstrap) return;
    select.innerHTML = state.bootstrap.tenants.map((t) => {
      const label = t.is_platform ? '平台基准库' : (t.id === 'demo-acme' ? 'demo-acme（演示）' : t.id);
      return `<option value="${esc(t.id)}">${esc(label)}</option>`;
    }).join('');
    select.value = state.tenant;
  }

  function tenantInfo() {
    if (!state.bootstrap) return null;
    return state.bootstrap.tenants.find((t) => t.id === state.tenant) || null;
  }

  function applyBootstrap() {
    if (!state.bootstrap) return;
    const app = state.bootstrap.app || {};
    const stats = state.bootstrap.stats || {};
    const privacy = app.privacy || {};
    const tests = app.tests || stats.tests;
    const index = stats.index_chunks;
    const annotations = stats.annotations;
    const external = Boolean(privacy.private_external_allowed);

    const statRow = $('#statRow');
    if (statRow) {
      statRow.innerHTML = [
        ['INDEXED CLAUSES', index == null ? '—' : index, '条', '平台基准库 · 可检索条文'],
        ['HUMAN ANNOTATIONS', annotations == null ? '—' : annotations, '条', '已结构化 · 其余不硬判'],
        ['TEST SUITE', tests == null ? '—' : tests, 'tests', 'V3 Agent 与隐私回归'],
        ['PRIVATE OUTBOUND', external ? 'ON' : '0', '', '默认外部 LLM 外发'],
      ].map(([label, value, unit, foot]) => `
        <div class="stat">
          <span class="stat-label">${esc(label)}</span>
          <span class="stat-value">${esc(value)}${unit ? `<small>${esc(unit)}</small>` : ''}</span>
          <p class="stat-foot">${esc(foot)}</p>
        </div>`).join('');
    }

    const sidePrivacy = $('#sidePrivacy');
    const privacyChip = $('#privacyChip');
    if (sidePrivacy) {
      sidePrivacy.classList.toggle('warn', external);
      sidePrivacy.innerHTML = `<span class="privacy-dot"></span><span>${external ? '外部 LLM 已显式授权' : '私有内容默认不外发'}</span>`;
    }
    if (privacyChip) {
      privacyChip.classList.toggle('warn', external);
      privacyChip.textContent = external ? '外部 LLM 已授权' : '私有内容默认不外发';
    }
    const sideTests = $('#sideTests');
    if (sideTests) sideTests.textContent = tests ? `${tests} TESTS` : 'RULES';
    const boundary = $('#boundaryText');
    if (boundary && app.boundary) boundary.textContent = app.boundary;

    updateTenantUI();
    renderQuickPrompts();
    renderAskSuggestions();
    renderCheckSuggestions();
    renderRecentDecisions();
  }

  function updateTenantUI() {
    const info = tenantInfo();
    const chip = $('#tenantChip');
    const select = $('#tenantSelect');
    const hint = $('#tenantHint');
    if (chip) chip.textContent = info ? (info.is_platform ? '平台基准库' : info.id) : state.tenant;
    if (select) select.value = state.tenant;
    if (hint) {
      if (!info) hint.textContent = '';
      else if (info.is_platform) hint.textContent = '公开基准库 · 平台标准与合同示范文本';
      else if (info.id === 'demo-acme') hint.textContent = '演示租户 · synthetic 文件 · 合同完整性已声明';
      else hint.textContent = `私有资料域 · ${info.docs || 0} 条索引 · ${info.client_requirements || 0} 条甲方要求`;
    }
    renderAgentStatus();
  }

  function switchView(view, scroll = true) {
    if (!VIEW_META[view]) return;
    state.view = view;
    $$('.nav-item').forEach((btn) => {
      const active = btn.dataset.view === view;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-current', active ? 'page' : 'false');
    });
    $$('.view').forEach((el) => el.classList.toggle('is-hidden', el.id !== `view-${view}`));
    const workspace = $('#workspace');
    if (workspace) workspace.classList.toggle('no-evidence', !['ask', 'check'].includes(view));
    $('#viewTitle').textContent = VIEW_META[view].title;
    $('#viewEyebrow').textContent = VIEW_META[view].eyebrow;
    document.title = `${VIEW_META[view].title} · 基线`;
    if (view === 'dashboard') renderDashboard();
    if (view === 'ask') {
      renderMessages();
      renderEvidence();
    }
    if (view === 'check') {
      renderCheckSuggestions();
      renderCheck();
      renderEvidence();
    }
    if (view === 'decisions') {
      if (!state.decisionsLoading) loadDecisions();
      renderDecisions();
    }
    if (scroll) window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function renderDashboard() {
    renderQuickPrompts();
    renderRecentDecisions();
  }

  /* ---------- sample prompts ---------- */
  function samplePrompts() {
    const demo = state.tenant === 'demo-acme';
    return {
      ask: [
        { label: '冲突求决', query: '检验批质量应按主控项目和一般项目验收，甲方另有要求怎么执行', desc: '不硬判，列出并列依据' },
        { label: '甲方要求', query: demo ? '检验批容量 91~150 的最小抽样数量按哪个要求执行' : '检验批容量 91~150 的最小抽样数量是多少', desc: '平台与项目文件同时检索' },
        { label: '强制底线', query: '甲方要求只验收一般项目可以吗', desc: '低于底线时明确拒绝' },
      ],
      check: [
        { label: '定性要求', query: '甲方要求只验收一般项目可以吗' },
        { label: '取消主控', query: '甲方要求取消主控项目验收可以吗' },
        { label: '合同状态', query: '缺陷责任期不超过 18 个月' },
      ],
    };
  }

  function renderQuickPrompts() {
    const root = $('#quickPrompts');
    if (!root) return;
    const items = samplePrompts();
    const demo = state.tenant === 'demo-acme';
    const cards = [
      ...items.ask.slice(0, 2).map((q) => ({ action: 'ask-sample', label: q.label, query: q.query, desc: q.desc })),
      { action: 'check-sample', label: '强制底线', query: '甲方要求只验收一般项目可以吗', desc: '不可执行时引用 GB55032 4.2.2' },
    ];
    if (!demo) cards[1].desc = '当前资料域：平台基准库';
    root.innerHTML = cards.map((c) => `
      <button class="quick-prompt" type="button" data-action="${c.action}" data-query="${esc(c.query)}">
        <span class="quick-copy">
          <span class="quick-label">${esc(c.label)}</span>
          <span class="quick-query">${esc(c.query)}</span>
          <span class="quick-desc">${esc(c.desc)}</span>
        </span>
        <span class="quick-arrow">→</span>
      </button>`).join('');
  }

  function renderAskSuggestions() {
    const root = $('#askSuggestions');
    if (!root) return;
    root.innerHTML = samplePrompts().ask.map((q) =>
      `<button class="suggestion" type="button" data-action="ask-sample" data-query="${esc(q.query)}">${esc(q.label)} · ${esc(pretty(q.query))}</button>`
    ).join('');
  }

  function renderCheckSuggestions() {
    const root = $('#checkSuggestions');
    if (!root) return;
    root.innerHTML = samplePrompts().check.map((q) =>
      `<button class="suggestion" type="button" data-action="check-sample" data-query="${esc(q.query)}">${esc(q.label)} · ${esc(pretty(q.query))}</button>`
    ).join('');
  }

  /* ---------- gateway / tenant ---------- */
  async function onTenantChange() {
    const select = $('#tenantSelect');
    if (!select) return;
    const next = select.value;
    if (next === state.tenant) return;
    state.tenant = next;
    state.messages = [];
    state.checkResult = null;
    state.checkErrors = [];
    state.checkError = null;
    state.checkLoading = false;
    state.decisions = [];
    state.evidence = { title: '引用依据', items: [], active: null };
    closeModal();
    updateTenantUI();
    renderMessages();
    renderCheck();
    renderEvidence();
    renderQuickPrompts();
    renderAskSuggestions();
    renderCheckSuggestions();
    renderRecentDecisions();
    await loadDecisions();
    if (state.view === 'dashboard') renderDashboard();
    if (state.view === 'decisions') renderDecisions();
    toast(`已切换到 ${tenantInfo() ? tenantInfo().name : next}`);
  }

  async function refreshAll() {
    try {
      state.bootstrap = await api('/api/bootstrap');
      if (!state.bootstrap.tenants.some((t) => t.id === state.tenant)) {
        state.tenant = state.bootstrap.default_tenant || 'platform';
      }
      renderTenantSelect();
      applyBootstrap();
      await loadDecisions();
      switchView(state.view, false);
      toast('已刷新资料域与决策记录');
    } catch (e) {
      toast(e.message, 'error');
    }
  }

  /* ---------- dashboard decisions ---------- */
  async function loadDecisions() {
    if (!state.tenant) return;
    state.decisionsLoading = true;
    try {
      const data = await api(`/api/decisions?tenant_id=${encodeURIComponent(state.tenant)}&limit=40`);
      state.decisions = data.records || [];
    } catch (e) {
      state.decisions = [];
    } finally {
      state.decisionsLoading = false;
      renderRecentDecisions();
      if (state.view === 'decisions') renderDecisions();
    }
  }

  function decisionStatus(rec) {
    if (rec.resolved) return { label: '已形成结论', cls: 'resolved' };
    if (rec.chosen_option_id) return { label: '已选择', cls: 'chosen' };
    return { label: '待选择', cls: '' };
  }

  function renderRecentDecisions() {
    const root = $('#recentDecisions');
    if (!root) return;
    if (state.decisionsLoading) {
      root.innerHTML = '<div class="loading-block"><span class="loading-dots"><i></i><i></i><i></i></span>正在读取决策日志</div>';
      return;
    }
    if (!state.decisions.length) {
      root.innerHTML = '<div class="empty-mini">还没有冲突留痕。遇到判不了的冲突，系统会停下来让客户选择，并写入本机 JSONL。</div>';
      return;
    }
    root.innerHTML = state.decisions.slice(0, 3).map((rec, index) => {
      const status = decisionStatus(rec);
      return `
        <button class="recent-decision" type="button" data-action="decision-open" data-index="${index}">
          <span>
            <span class="recent-query">${esc(pretty(rec.query || '（无 query）'))}</span>
            <span class="recent-meta">${esc(rec.decision_id)}${rec.chosen_by ? ' · ' + esc(rec.chosen_by) : ''}${rec.ts ? ' · ' + esc(formatTime(rec.ts)) : ''}</span>
          </span>
          <span class="recent-side"><span class="decision-pill ${status.cls}">${esc(status.label)}</span></span>
        </button>`;
    }).join('');
  }

  function renderDecisions() {
    const root = $('#decisionsList');
    if (!root) return;
    if (state.decisionsLoading) {
      root.innerHTML = '<div class="loading-block"><span class="loading-dots"><i></i><i></i><i></i></span>正在读取决策日志</div>';
      return;
    }
    if (!state.decisions.length) {
      root.innerHTML = '<div class="decision-empty"><b>还没有决策记录</b>冲突只有在判不了时才会停下；客户选择或形成结论后，会按 decision_id 记录在本机 JSONL 中。</div>';
      return;
    }
    root.innerHTML = state.decisions.map((rec, index) => {
      const status = decisionStatus(rec);
      const chosen = rec.chosen_option_id ? ` · 选择 ${esc(rec.chosen_option_id)}` : '';
      return `
        <button class="decision-row" type="button" data-action="decision-open" data-index="${index}">
          <span>
            <span class="decision-row-top">
              <span class="decision-id">${esc(rec.decision_id)}</span>
              <span class="decision-pill ${status.cls}">${esc(status.label)}</span>
            </span>
            <span class="decision-query">${esc(rec.query || '（无 query）')}</span>
            <span class="decision-meta">
              <span>${esc(rec.tenant_id || state.tenant)}</span>
              ${rec.gate ? `<span>${esc(rec.gate)}</span>` : ''}
              ${rec.chosen_by ? `<span>${esc(rec.chosen_by)}</span>` : ''}
              ${rec.reason ? `<span>${esc(pretty(rec.reason))}</span>` : ''}
              ${chosen ? `<span>${chosen}</span>` : ''}
            </span>
          </span>
          <span class="decision-side">
            <small>${rec.ts ? esc(formatTime(rec.ts)) : ''}</small>
            <span class="decision-pill ${status.cls}">打开回放 →</span>
          </span>
        </button>`;
    }).join('');
  }

  /* ---------- ask / chat ---------- */
  function emptyChatHTML() {
    return `
      <div class="empty-chat">
        <div class="empty-chat-mark">§</div>
        <h3>一问，一据。</h3>
        <p>问一个具体事项。系统会同时检索${state.tenant === 'demo-acme' ? '平台与演示租户' : '平台基准库'}，回答只引用命中的条文；遇到底线与项目要求冲突，会停下来等你判断。</p>
      </div>`;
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

  function renderMessages() {
    const root = $('#chatMessages');
    if (!root) return;
    if (!state.messages.length) {
      root.innerHTML = emptyChatHTML();
      return;
    }
    root.innerHTML = state.messages.map((msg, index) => {
      if (msg.role === 'user') {
        return `
          <div class="message message-user">
            <div class="message-rail"><div class="user-rail">你</div></div>
            <div class="message-main">
              <div class="message-meta">你 · 问题</div>
              <div class="user-bubble">${esc(msg.text)}</div>
            </div>
          </div>`;
      }
      return renderAssistantMessage(msg, index);
    }).join('');
  }

  function renderAssistantMessage(msg, index) {
    let body;
    if (msg.loading) {
      body = '<div class="loading-block"><span class="loading-dots"><i></i><i></i><i></i></span>正在检索与核对依据</div>';
    } else if (msg.error) {
      body = `<div class="error-message">${esc(msg.error)}</div>`;
    } else if (msg.result) {
      body = assistantContent(msg.result, { msgIndex: index });
      const errors = normalizeErrors(msg.errors || []);
      if (errors.length) {
        body += `<div class="reminder bad">校验提示：${esc(errors.join('；'))}</div>`;
      }
      body += privacyNotice(msg.result) + agentStepsBlock(msg.result);
    } else {
      body = '<div class="error-message">没有返回结果。</div>';
    }
    const badge = msg.result ? gateBadge(msg.result) : '';
    const metaText = msg.result
      ? agentMetaText(msg.result)
      : (msg.loading ? '处理中' : (msg.error ? '请求失败' : '基线'));
    const metaCls = msg.result ? (msg.result.llm_used ? 'agent-meta is-on' : 'agent-meta is-off') : 'agent-meta';
    return `
      <div class="message message-assistant">
        <div class="message-rail"><div class="brand-mini">基</div></div>
        <div class="message-main">
          <div class="message-meta">基线 · <span class="${metaCls}" data-agent-meta>${esc(metaText)}</span> ${badge}</div>
          ${body}
        </div>
      </div>`;
  }

  function assistantContent(result, source) {
    if (result.requirement_check || result.gate_hint === 'requirement_check') {
      return requirementContent(result, source);
    }
    if (result.gate === 'conflict' && !result.resolved) {
      return conflictContent(result, source);
    }
    return answerContent(result, source);
  }

  function citationChips(result, source) {
    const items = evidenceFromResult(result);
    if (!items.length) return '';
    return `<div class="citations">
      <div class="citations-label">引用条文 / CLICK TO INSPECT</div>
      ${items.map((item) => {
        const label = `${item.title}${item.clause ? ' · ' + item.clause : ''}`;
        const attrs = source && source.msgIndex != null
          ? `data-msg-index="${source.msgIndex}"`
          : (source && source.check ? 'data-source="check"' : '');
        return `<button class="cite-chip" type="button" data-action="show-evidence" data-ref="${esc(item.ref)}" ${attrs}>${esc(pretty(label))}</button>`;
      }).join('')}
    </div>`;
  }

  function reminderList(items, cls = '') {
    const list = (items || []).map((item) => {
      if (typeof item === 'string') return item;
      return item.note || item.code || '';
    }).filter(Boolean);
    if (!list.length) return '';
    return `<div class="standard-reminders">${list.map((text) =>
      `<div class="reminder ${cls}">${esc(text)}</div>`).join('')}</div>`;
  }

  function contractBlock(result) {
    const note = result.contract_note || (result.requirement_check && result.requirement_check.contract_note);
    if (!note) return '';
    return `<div class="contract-block"><b>合同状态 / CONTRACT</b>${esc(note)}</div>`;
  }

  function answerTextBlock(text, allowClamp = true) {
    const long = allowClamp && String(text || '').length > 520;
    return `<div class="answer-text ${long ? 'is-clamped' : ''}">${esc(text)}</div>
      ${long ? '<button class="answer-expand text-link" type="button" data-action="toggle-answer">展开全文 <span>↓</span></button>' : ''}`;
  }

  function answerContent(result, source) {
    const resolved = Boolean(result.resolved);
    const answer = result.answer || '未返回可展示的答案。';
    const body = `${answerTextBlock(answer)}
      ${contractBlock(result)}
      ${reminderList(result.standard_reminders || result.reminders || [], '')}
      ${citationChips(result, source)}`;
    if (resolved) {
      return `<div class="resolved-card">
        <div class="resolved-kicker">FINAL / 已按客户选择形成结论</div>
        ${body}
        <div class="verdict-meta"><span>选择人　<b>${esc(result.chosen_by || '未记录')}</b></span>${result.decision_id ? `<span>决策　<b>${esc(result.decision_id)}</b></span>` : ''}</div>
      </div>`;
    }
    return body;
  }

  function previousChoiceNote(result) {
    const prev = result.previous_choice;
    if (!prev) return '';
    return `<div class="previous-choice">上次选择：<b>${esc(prev.chosen_option_id || '—')}</b>${prev.chosen_by ? ' · ' + esc(prev.chosen_by) : ''}${prev.reason ? ' · ' + esc(prev.reason) : ''}。可重新选择，系统会追加记录。</div>`;
  }

  function conflictContent(result, source) {
    return `<div class="answer-text">${esc(result.answer || '检测到条款冲突，请选择。')}</div>
      ${previousChoiceNote(result)}
      ${renderOptionList(result.options || [], {
        msgIndex: source && source.msgIndex,
        previousChoice: result.previous_choice,
      })}
      ${result.decision_id ? `<div class="decision-meta" style="margin-top:12px"><span>决策 ${esc(result.decision_id)}</span><span>选择后写入本机 JSONL</span></div>` : ''}`;
  }

  function authorityTag(item) {
    const role = item.role || '';
    const auth = item.authority || item.authority_level || '';
    if (role === 'mandatory_floor' || auth === 'mandatory_engineering_code') {
      return '<span class="tag tag-mandatory">强制底线</span>';
    }
    if (role === 'contract_template' || item.sourceType === 'contract_template') {
      return '<span class="tag tag-template">示范文本</span>';
    }
    if (role === 'contract' || item.sourceType === 'client_contract') {
      return '<span class="tag tag-client">合同约定</span>';
    }
    if (role === 'recommended' || item.binding === 'recommended') {
      return '<span class="tag tag-recommended">推荐性</span>';
    }
    if (role === 'client_requirement' || item.clientRequirement || item.client_requirement
        || String(item.sourceType || item.source_type || '').startsWith('client_')) {
      return '<span class="tag tag-client">甲方要求</span>';
    }
    return '<span class="tag tag-neutral">依据</span>';
  }

  function admissibleNote(option) {
    if (option.admissible !== false) return '';
    return `<div class="option-note bad">不可采用：${esc(option.admissibleReason || '缺少可比对的信息')}</div>`;
  }

  function renderOptionList(options, settings = {}) {
    const { msgIndex, previousChoice, readOnly = false } = settings;
    const chosenId = previousChoice && (previousChoice.chosen_option_id || previousChoice.chosenOptionId);
    if (!options.length) return '<div class="empty-mini">没有可并列的选项。</div>';
    return `<div class="option-list">${options.map((option, index) => {
      const isPrevious = Boolean(option.previously_chosen || (chosenId && option.option_id === chosenId));
      const inadmissible = option.admissible === false;
      const canChoose = !readOnly && !inadmissible && msgIndex != null;
      return `
        <div class="option-card ${inadmissible ? 'inadmissible' : ''} ${isPrevious ? 'is-previous' : ''}">
          ${isPrevious ? '<span class="option-previous">上次选择</span>' : ''}
          <div class="option-top">
            <div>
              <p class="option-kicker">OPTION ${String(index + 1).padStart(2, '0')} · ${inadmissible ? '不可采用' : '可选择'}</p>
              <h4 class="option-title">${esc(option.doc_title || option.doc_id || '未命名依据')}${option.clause_no ? ' · 第 ' + esc(option.clause_no) + ' 条' : ''}</h4>
              <div class="option-meta">
                <span>${esc(option.doc_id || '')}</span>
                ${option.version ? `<span>${esc(option.version)}</span>` : ''}
                ${option.issuer ? `<span>${esc(option.issuer)}</span>` : ''}
                <span>${esc(option.ref || option.chunk_id || '')}</span>
              </div>
            </div>
            <div class="option-tags">${authorityTag(option)}${option.binding === 'recommended' ? '<span class="tag tag-recommended">参考</span>' : ''}</div>
          </div>
          <p class="option-text">${esc(option.text || '')}</p>
          <div class="option-bottom">
            <div>
              ${admissibleNote(option)}
              ${option.relation ? `<span class="option-note">严格度：${esc(option.relation)}</span>` : ''}
            </div>
            ${canChoose ? `<button class="option-button" type="button" data-action="choose-option" data-msg-index="${msgIndex}" data-option-id="${esc(option.option_id)}">选择此项并形成结论 →</button>` : ''}
          </div>
        </div>`;
    }).join('')}</div>`;
  }

  /* ---------- requirement result ---------- */
  function verdictLabel(executable) {
    if (executable === true) return '可执行';
    if (executable === false) return '不可执行';
    return '无法判断';
  }
  function verdictClass(executable) {
    if (executable === true) return 'verdict-ok';
    if (executable === false) return 'verdict-no';
    return 'verdict-unknown';
  }
  function verdictReason(reason) {
    const map = {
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
    return map[reason] || reason || '规则判定';
  }
  function contractStatusLabel(status) {
    return {
      not_provided: '未提供合同',
      provided_no_match: '已提供合同 · 未匹配',
      provided_match: '已提供合同 · 已匹配',
      provided_incomplete: '已提供合同 · 完整性未声明',
    }[status] || status || '未提供合同';
  }

  function requirementContent(result, source) {
    const rc = result.requirement_check || {};
    const executable = rc.executable !== undefined ? rc.executable : result.executable;
    const reason = rc.reason || result.reason || '';
    const answer = result.answer || '';
    const minimum = rc.minimum_standards || [];
    const related = rc.related_standards || [];
    const differences = rc.differences || [];
    const reminders = rc.reminders || result.standard_reminders || [];
    const warnings = rc.warnings || result.requirements_warnings || [];
    const contractNote = rc.contract_note || result.contract_note || '';
    const contractStatus = rc.contract_status || result.contract_status || '';
    const needManual = Boolean(rc.need_manual_review || result.need_manual_review);
    const parsed = rc.parsed || null;

    const basis = (items, kind) => items.length ? `<div class="basis-list">${items.map((item) => basisCard(item, kind)).join('')}</div>` : '<div class="empty-mini">未找到对应条文。</div>';
    const answerBlock = answer ? `<div class="verdict-answer">${esc(answer)}</div>` : '';
    return `
      <div class="verdict-card ${verdictClass(executable)}">
        <div class="verdict-head">
          <div>
            <p class="kicker">EXECUTABILITY / A RULE</p>
            <div class="verdict-label">${esc(verdictLabel(executable))}</div>
            <div class="verdict-reason">${esc(verdictReason(reason))}</div>
          </div>
          <div class="verdict-tags">
            ${needManual ? '<span class="tag tag-recommended">需人工复核</span>' : ''}
            <span class="tag tag-neutral">规则判定</span>
            <span class="tag tag-neutral">${esc(contractStatusLabel(contractStatus))}</span>
          </div>
        </div>
        ${answerBlock}
        <div class="verdict-meta">
          <span>合同状态　<b>${esc(contractStatusLabel(contractStatus))}</b></span>
          <span>判定来源　<b>确定性规则</b></span>
          <span>LLM　<b>${esc(agentVerdictText(result))}</b></span>
        </div>
      </div>
      <div class="basis-section">
        <div class="section-label">最低依据 / MINIMUM BASIS</div>
        ${basis(minimum, 'minimum')}
      </div>
      <div class="basis-section">
        <div class="section-label">相关标准 / RELATED</div>
        ${basis(related, 'related')}
      </div>
      ${reminderList(reminders, '')}
      ${warnings.length ? reminderList(warnings, '') : ''}
      ${differences.length ? `<div class="standard-reminders">${differences.map((d) => `<div class="reminder">${esc(d.detail || d.reason || '')}</div>`).join('')}</div>` : ''}
      ${contractNote ? `<div class="contract-block"><b>合同说明 / CONTRACT NOTE</b>${esc(contractNote)}</div>` : ''}
      ${citationChips(result, source)}
      ${parsed ? `<details class="requirement-details"><summary>查看解析结果 / parsed requirement</summary><pre>${esc(JSON.stringify(parsed, null, 2))}</pre></details>` : ''}`;
  }

  function basisCard(item, kind) {
    const title = item.doc_title || item.doc_id || item.ref || '未命名依据';
    const clause = item.clause_no ? `第 ${item.clause_no} 条` : '';
    return `<div class="basis-card ${kind}">
      <div class="basis-meta">${authorityTag(item)}${clause ? `<span>${esc(clause)}</span>` : ''}${item.ref ? `<span>${esc(item.ref)}</span>` : ''}</div>
      <span class="basis-title">${esc(title)}</span>
      <div class="basis-meta">${item.relation ? `<span>严格度：${esc(item.relation)}</span>` : ''}${item.admissible === false ? `<span>不可采用</span>` : ''}</div>
      <p class="basis-text">${esc(pretty(item.text || ''))}</p>
    </div>`;
  }

  /* ---------- evidence normalisation ---------- */
  function evidenceFromResult(result) {
    const items = [];
    const seen = new Set();
    const push = (o, kind) => {
      if (!o) return;
      const ref = o.ref || o.chunk_id;
      if (!ref || seen.has(ref)) return;
      seen.add(ref);
      items.push({
        ref,
        title: o.doc_title || o.doc || o.doc_id || ref,
        docId: o.doc_id || o.doc || '',
        clause: o.clause_no || '',
        version: o.version || o.doc_version || '',
        text: o.text || '',
        role: o.role || '',
        authority: o.authority_level || '',
        binding: o.binding_status || '',
        relation: o.relation || '',
        admissible: o.admissible,
        admissibleReason: o.admissible_reason || '',
        sourceType: o.source_type || o.source || '',
        clientRequirement: Boolean(o.client_requirement),
        kind,
      });
    };
    const rc = result.requirement_check;
    if (rc) {
      (rc.minimum_standards || []).forEach((x) => push(x, 'minimum'));
      (rc.related_standards || []).forEach((x) => push(x, 'related'));
    }
    if (result.options && result.options.length) {
      result.options.forEach((x) => push(x, 'option'));
    }
    (result.clauses || []).forEach((x) => push(x, 'clause'));
    if (rc) {
      (rc.citations || []).forEach((ref) => push({ ref }, 'citation'));
    }
    (result.citations || []).forEach((ref) => push({ ref }, 'citation'));
    return items;
  }

  function setEvidenceFromResult(result, activeRef = null) {
    if (!result) {
      state.evidence = { title: '引用依据', items: [], active: null };
      renderEvidence();
      return;
    }
    const items = evidenceFromResult(result);
    let title = '引用依据';
    if (result.requirement_check || result.gate_hint === 'requirement_check') title = '判定依据';
    else if (result.options && result.options.length) title = '冲突依据';
    state.evidence = { title, items, active: activeRef };
    renderEvidence();
  }

  function renderEvidence() {
    const list = $('#evidenceList');
    const count = $('#evidenceCount');
    const title = $('#evidenceTitle');
    if (!list || !count || !title) return;
    const items = state.evidence.items || [];
    count.textContent = String(items.length);
    title.textContent = state.evidence.title || '引用依据';
    if (!items.length) {
      list.innerHTML = `<div class="empty-evidence">
        <div class="empty-mark">§</div>
        <p>引用条文会在这里展开。</p>
        <small>标准号 · 条款 · 发布机关 · 效力层级</small>
      </div>`;
      return;
    }
    list.innerHTML = items.map((item) => {
      const active = state.evidence.active === item.ref;
      const title = item.title || item.ref;
      return `<article class="evidence-card ${active ? 'is-active' : ''} kind-${esc(item.kind || 'clause')}">
        <div class="evidence-card-head">
          ${authorityTag(item)}
          <span class="evidence-ref">${esc(item.ref)}</span>
        </div>
        <span class="evidence-title">${esc(title)}${item.clause ? ' · 第 ' + esc(item.clause) + ' 条' : ''}</span>
        <div class="evidence-meta">
          ${item.docId ? `<span>${esc(item.docId)}</span>` : ''}
          ${item.version ? `<span>${esc(item.version)}</span>` : ''}
          ${item.relation ? `<span>${esc(item.relation)}</span>` : ''}
          ${item.admissible === false ? '<span>不可采用</span>' : ''}
        </div>
        ${item.text ? `<p class="evidence-text">${esc(item.text)}</p>` : ''}
        ${item.admissible === false ? `<div class="reminder bad">${esc(item.admissibleReason || '缺少可比对信息')}</div>` : ''}
      </article>`;
    }).join('');
  }

  function showEvidenceFor(source, ref) {
    if (source === 'check') {
      setEvidenceFromResult(state.checkResult, ref);
      return;
    }
    const msg = state.messages[Number(source)];
    if (msg && msg.result) setEvidenceFromResult(msg.result, ref);
  }

  /* ---------- ask actions ---------- */
  async function sendAsk(textOverride = null) {
    const input = $('#askInput');
    if (!input || state.busy) return;
    const query = String(textOverride != null ? textOverride : input.value).trim();
    if (!query) {
      toast('先写一个具体问题。', 'warn');
      return;
    }
    if (query.length > 4000) {
      toast('问题太长（上限 4000 字）。', 'warn');
      return;
    }
    const requestTenant = state.tenant;
    state.busy = true;
    const sendButton = $('#askForm button[type="submit"]');
    if (sendButton) sendButton.disabled = true;
    input.value = '';
    autoGrow(input);
    state.messages.push({ role: 'user', text: query });
    const pending = { role: 'assistant', loading: true, query };
    state.messages.push(pending);
    renderMessages();
    scrollChat();
    try {
      const data = await api('/api/ask', {
        method: 'POST',
        body: { tenant_id: requestTenant, query },
      });
      if (requestTenant !== state.tenant) return;
      pending.loading = false;
      pending.result = data.result;
      pending.errors = [...(data.schema_errors || []), ...(data.check_errors || [])];
      setEvidenceFromResult(data.result);
      renderMessages();
      scrollToLastMessage();
    } catch (e) {
      if (requestTenant !== state.tenant) return;
      pending.loading = false;
      pending.error = e.message;
      renderMessages();
      scrollChat();
      toast(e.message, 'error');
    } finally {
      state.busy = false;
      if (sendButton) sendButton.disabled = false;
      input.focus({ preventScroll: true });
    }
  }

  function autoGrow(el) {
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = Math.min(el.scrollHeight, 150) + 'px';
  }

  function scrollChat() {
    const scroller = $('#chatScroll');
    if (scroller) scroller.scrollTop = scroller.scrollHeight;
  }

  function scrollToLastMessage() {
    const scroller = $('#chatScroll');
    if (!scroller) return;
    const messages = scroller.querySelectorAll('.message');
    if (!messages.length) return;
    const last = messages[messages.length - 1];
    const top = last.getBoundingClientRect().top - scroller.getBoundingClientRect().top
      + scroller.scrollTop - 18;
    scroller.scrollTop = Math.max(0, top);
  }

  /* ---------- requirement actions ---------- */
  function renderCheck() {
    const root = $('#checkResult');
    if (!root) return;
    if (state.checkLoading) {
      root.innerHTML = `<div class="check-empty"><div class="loading-block"><span class="loading-dots"><i></i><i></i><i></i></span>正在核对强制底线与合同状态</div></div>`;
      return;
    }
    if (state.checkError) {
      root.innerHTML = `<div class="check-empty"><div class="error-message">${esc(state.checkError)}</div></div>`;
      return;
    }
    if (!state.checkResult) {
      root.innerHTML = `<div class="check-empty">
        输入一条要求，系统会先判断它是否低于现行强制性规范，再给出【可执行 / 不可执行 / 无法判断】以及对应条文。<br>
        合同未约定不会被直接拒绝——那只说明它是额外项目要求。
      </div>`;
      return;
    }
    const errors = normalizeErrors(state.checkErrors);
    const metaCls = state.checkResult.llm_used ? 'agent-meta is-on' : 'agent-meta is-off';
    root.innerHTML = `<div class="check-result">
      <div class="message-meta">基线 · <span class="${metaCls}" data-agent-meta>${esc(agentMetaText(state.checkResult))}</span> ${gateBadge(state.checkResult)}</div>
      ${privacyNotice(state.checkResult)}
      ${requirementContent(state.checkResult, { check: true })}
      ${errors.length ? `<div class="reminder bad">校验提示：${esc(errors.join('；'))}</div>` : ''}
      ${agentStepsBlock(state.checkResult)}
    </div>`;
  }

  async function sendCheck(textOverride = null) {
    const input = $('#checkInput');
    if (!input || state.checkLoading) return;
    const text = String(textOverride != null ? textOverride : input.value).trim();
    if (!text) {
      toast('先输入一条要求。', 'warn');
      return;
    }
    if (text.length > 4000) {
      toast('要求太长（上限 4000 字）。', 'warn');
      return;
    }
    const requestTenant = state.tenant;
    state.checkLoading = true;
    state.checkResult = null;
    state.checkErrors = [];
    state.checkError = null;
    setEvidenceFromResult(null);
    renderCheck();
    try {
      const data = await api('/api/requirement', {
        method: 'POST',
        body: { tenant_id: requestTenant, text },
      });
      if (requestTenant !== state.tenant) return;
      state.checkResult = data.result;
      state.checkErrors = [...(data.schema_errors || []), ...(data.check_errors || [])];
      state.checkLoading = false;
      setEvidenceFromResult(data.result);
      renderCheck();
      renderEvidence();
    } catch (e) {
      if (requestTenant !== state.tenant) return;
      state.checkLoading = false;
      state.checkError = e.message;
      renderCheck();
      toast(e.message, 'error');
    }
  }

  /* ---------- modal / choice ---------- */
  function openModal(html) {
    const root = $('#modalRoot');
    if (!root) return;
    root.innerHTML = `<div class="modal-backdrop" data-dismiss="modal">${html}</div>`;
    const close = root.querySelector('.modal-close');
    if (close) close.focus();
  }
  function closeModal() {
    const root = $('#modalRoot');
    if (root) root.innerHTML = '';
    state.pendingChoice = null;
  }

  function openChoiceModal(msgIndex, optionId) {
    const msg = state.messages[Number(msgIndex)];
    if (!msg || !msg.result) return;
    const option = (msg.result.options || []).find((o) => o.option_id === optionId);
    if (!option) {
      toast('找不到这个选项。', 'error');
      return;
    }
    if (option.admissible === false) {
      toast('这个选项不可采用。', 'warn');
      return;
    }
    state.pendingChoice = { msgIndex: Number(msgIndex), optionId, option, tenant: state.tenant };
    const lastOperator = (() => { try { return localStorage.getItem('baseline.operator') || ''; } catch (e) { return ''; } })();
    openModal(`
      <div class="modal" role="dialog" aria-modal="true" aria-labelledby="choiceTitle">
        <div class="modal-head">
          <div>
            <p class="kicker">CUSTOMER CHOICE</p>
            <h2 id="choiceTitle">你来定，<br>这一条依据。</h2>
          </div>
          <button class="modal-close" type="button" data-action="close-modal" aria-label="关闭">${icon('close')}</button>
        </div>
        <div class="modal-body">
          <div class="modal-option option-card">
            <div class="option-top">
              <div>
                <p class="option-kicker">SELECTED OPTION · ${esc(option.option_id)}</p>
                <h4 class="option-title">${esc(option.doc_title || option.doc_id || '')}${option.clause_no ? ' · 第 ' + esc(option.clause_no) + ' 条' : ''}</h4>
                <div class="option-meta">${esc(option.doc_id || '')}${option.version ? ' · ' + esc(option.version) : ''}</div>
              </div>
              <div class="option-tags">${authorityTag(option)}</div>
            </div>
            <p class="option-text">${esc(option.text || '')}</p>
          </div>
          <form class="modal-form" id="choiceForm">
            <label class="form-field"><span>选择人</span>
              <input class="input" id="choiceBy" type="text" maxlength="80" required value="${esc(lastOperator)}" placeholder="例如：张工">
            </label>
            <label class="form-field"><span>理由（可选）</span>
              <textarea class="textarea" id="choiceReason" maxlength="500" placeholder="例如：按甲方书面确认执行"></textarea>
            </label>
            <p class="modal-note">选择会写入本机决策日志；系统只生成这条依据的最终结论。强制底线不可用选择覆盖。</p>
            <div class="modal-error is-hidden" id="choiceError"></div>
            <div class="modal-actions">
              <button class="btn btn-ghost" type="button" data-action="close-modal">取消</button>
              <button class="btn btn-primary" type="submit">确认选择并生成结论 <span class="arrow">→</span></button>
            </div>
          </form>
        </div>
      </div>`);
    const form = $('#choiceForm');
    if (form) {
      form.addEventListener('submit', submitChoice);
      const by = $('#choiceBy');
      if (by) by.focus();
      const reason = $('#choiceReason');
      if (reason) reason.addEventListener('keydown', (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
          e.preventDefault();
          form.requestSubmit();
        }
      });
    }
  }

  async function submitChoice(event) {
    event.preventDefault();
    if (!state.pendingChoice) return;
    const by = ($('#choiceBy')?.value || '').trim();
    const reason = ($('#choiceReason')?.value || '').trim();
    const error = $('#choiceError');
    if (!by) {
      if (error) {
        error.textContent = '请填写选择人。';
        error.classList.remove('is-hidden');
      }
      return;
    }
    const form = $('#choiceForm');
    const button = form ? form.querySelector('button[type="submit"]') : null;
    if (button) {
      button.disabled = true;
      button.textContent = '正在生成结论…';
    }
    if (error) error.classList.add('is-hidden');
    try {
      const data = await api('/api/choice', {
        method: 'POST',
        body: {
          tenant_id: state.tenant,
          decision_id: state.messages[state.pendingChoice.msgIndex].result.decision_id,
          option_id: state.pendingChoice.optionId,
          chosen_by: by,
          reason,
        },
      });
      if (state.tenant !== state.pendingChoice.tenant) {
        closeModal();
        return;
      }
      const msg = state.messages[state.pendingChoice.msgIndex];
      if (msg) {
        msg.result = data.result;
        msg.resolved = true;
      }
      try { localStorage.setItem('baseline.operator', by); } catch (e) { /* ignore */ }
      closeModal();
      setEvidenceFromResult(data.result);
      renderMessages();
      scrollToLastMessage();
      loadDecisions();
      toast('已写入决策记录，并生成最终结论。');
    } catch (e) {
      if (button) {
        button.disabled = false;
        button.innerHTML = '确认选择并生成结论 <span class="arrow">→</span>';
      }
      if (error) {
        error.textContent = e.message;
        error.classList.remove('is-hidden');
      } else {
        toast(e.message, 'error');
      }
    }
  }

  function openDecisionModal(index) {
    const rec = state.decisions[Number(index)];
    if (!rec) return;
    const status = decisionStatus(rec);
    const options = rec.conflict_options || [];
    const optionsHtml = options.length ? renderOptionList(options, {
      readOnly: true,
      previousChoice: { chosen_option_id: rec.chosen_option_id },
    }) : '<div class="empty-mini">没有并列选项记录。</div>';
    openModal(`
      <div class="modal" role="dialog" aria-modal="true" aria-labelledby="decisionTitle">
        <div class="modal-head">
          <div>
            <p class="kicker">DECISION REPLAY</p>
            <h2 id="decisionTitle">决策回放</h2>
          </div>
          <button class="modal-close" type="button" data-action="close-modal" aria-label="关闭">${icon('close')}</button>
        </div>
        <div class="modal-body">
          <div class="decision-meta" style="margin-top:0">
            <span>${esc(rec.decision_id || '')}</span>
            <span class="decision-pill ${status.cls}">${esc(status.label)}</span>
            ${rec.ts ? `<span>${esc(formatTime(rec.ts))}</span>` : ''}
          </div>
          <div class="answer-text answer-lead" style="margin-top:15px">${esc(rec.query || '（无 query）')}</div>
          ${rec.chosen_option_id ? `<div class="contract-block"><b>客户选择 / CHOICE</b>${esc(rec.chosen_option_id)}${rec.chosen_by ? ' · ' + esc(rec.chosen_by) : ''}${rec.reason ? ' · ' + esc(rec.reason) : ''}</div>` : ''}
          ${rec.answer ? `<div class="resolved-card" style="margin-top:15px"><div class="resolved-kicker">最终结论 / RESOLVED</div><div class="answer-text">${esc(rec.answer)}</div></div>` : ''}
          <div class="section-label" style="margin-top:22px">并列依据 / OPTIONS</div>
          <div class="decision-modal-options">${optionsHtml}</div>
          <p class="modal-note">只读回放；原决策仍在 <span class="mono">data/runtime/decisions/${esc(state.tenant)}/</span> 的 JSONL 中。</p>
        </div>
      </div>`);
  }

  /* ---------- event wiring ---------- */
  function bindEvents() {
    const tenantSelect = $('#tenantSelect');
    if (tenantSelect) tenantSelect.addEventListener('change', onTenantChange);

    const askForm = $('#askForm');
    if (askForm) askForm.addEventListener('submit', (e) => { e.preventDefault(); sendAsk(); });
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

    const checkForm = $('#checkForm');
    if (checkForm) checkForm.addEventListener('submit', (e) => { e.preventDefault(); sendCheck(); });
    const checkInput = $('#checkInput');
    if (checkInput) {
      checkInput.addEventListener('keydown', (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
          e.preventDefault();
          checkForm.requestSubmit();
        }
      });
    }

    document.addEventListener('click', (event) => {
      const target = event.target;
      if (!(target instanceof Element)) return;
      if (target.matches('[data-dismiss="modal"]')) {
        closeModal();
        return;
      }
      const nav = target.closest('.nav-item[data-view]');
      if (nav) {
        switchView(nav.dataset.view);
        return;
      }
      const el = target.closest('[data-action]');
      if (!el) return;
      const action = el.dataset.action;
      if (action === 'go-ask') {
        switchView('ask');
        window.setTimeout(() => { const input = $('#askInput'); if (input) input.focus({ preventScroll: true }); }, 120);
      } else if (action === 'go-check') {
        switchView('check');
        window.setTimeout(() => { const input = $('#checkInput'); if (input) input.focus({ preventScroll: true }); }, 120);
      } else if (action === 'go-decisions') {
        switchView('decisions');
      } else if (action === 'ask-sample') {
        switchView('ask');
        sendAsk(el.dataset.query || '');
      } else if (action === 'check-sample') {
        switchView('check');
        const input = $('#checkInput');
        if (input) input.value = el.dataset.query || '';
        sendCheck(el.dataset.query || '');
      } else if (action === 'clear-ask') {
        state.messages = [];
        state.evidence = { title: '引用依据', items: [], active: null };
        renderMessages();
        renderEvidence();
      } else if (action === 'refresh') {
        refreshAll();
      } else if (action === 'reload-decisions') {
        loadDecisions();
      } else if (action === 'show-evidence') {
        showEvidenceFor(el.dataset.source === 'check' ? 'check' : el.dataset.msgIndex, el.dataset.ref);
      } else if (action === 'toggle-answer') {
        const scope = el.closest('.message-main') || el.closest('.resolved-card');
        const text = scope ? scope.querySelector('.answer-text.is-clamped, .answer-text') : null;
        if (text) {
          const nowClamped = text.classList.toggle('is-clamped');
          el.innerHTML = nowClamped ? '展开全文 <span>↓</span>' : '收起 <span>↑</span>';
        }
      } else if (action === 'choose-option') {
        openChoiceModal(Number(el.dataset.msgIndex), el.dataset.optionId);
      } else if (action === 'close-modal') {
        closeModal();
      } else if (action === 'decision-open') {
        openDecisionModal(Number(el.dataset.index));
      }
    });

    document.addEventListener('keydown', (event) => {
      const target = event.target;
      if (event.key === 'Escape' && $('#modalRoot')?.firstChild) closeModal();
      if (event.key === 'Enter' && target instanceof Element && target.matches('.decision-row, .recent-decision')) {
        event.preventDefault();
        target.click();
      }
    });
  }

  document.addEventListener('DOMContentLoaded', init);
})();
