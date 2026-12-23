import {
  App,
  applyDocumentTheme,
  applyHostFonts,
  applyHostStyleVariables,
} from "@modelcontextprotocol/ext-apps/app-with-deps";
import {
  BANNED_BUZZWORDS,
  DOMAINS,
  PERSONAL_FILE,
  PERSONAL_SLUG,
  QUICK_MODES,
  STEERING_VERBS,
} from "../domains.mjs";

const TIER_LABELS = {
  exact: "精准",
  stem: "词干",
  fuzzy: "模糊",
  personal: "个人",
  browse: "",
};

const state = {
  query: "",
  domain: "",
  mode: "ai", // ai | human | both
  domains: [
    { slug: PERSONAL_SLUG, file: PERSONAL_FILE, label: "个人词典", shortLabel: "个人词典" },
    ...DOMAINS,
  ],
  verbs: STEERING_VERBS,
  quickModes: QUICK_MODES,
  selectedQuickModeId: "",
  bannedBuzzwords: BANNED_BUZZWORDS,
  totalMappings: 0,
  ambiguityHint: "none",
  editingTarget: null,
  savingPersonal: false,
  editorSessionId: 0,
  hits: [],
  hitMap: new Map(),
  selectedHitIds: new Set(),
  selectedVerbIds: new Set(),
  personalCount: 0,
  canContext: false,
  pillAttached: false,
  drawerOpen: false,
  loading: false,
  searchSeq: 0,
};

const el = {
  metaCount: document.getElementById("meta-count"),
  statusPill: document.getElementById("status-pill"),
  searchInput: document.getElementById("search-input"),
  searchClear: document.getElementById("search-clear"),
  domainStrip: document.getElementById("domain-strip"),
  quickModesGrid: document.getElementById("quick-modes-grid"),
  verbsGrid: document.getElementById("verbs-grid"),
  resultsMeta: document.getElementById("results-meta"),
  resultsList: document.getElementById("results-list"),
  selectionCount: document.getElementById("selection-count"),
  clearSelection: document.getElementById("clear-selection"),
  attachBtn: document.getElementById("attach-btn"),
  copyBtn: document.getElementById("copy-btn"),
  drawerToggle: document.getElementById("drawer-toggle"),
  drawer: document.getElementById("personal-drawer"),
  drawerClose: document.getElementById("drawer-close"),
  drawerSave: document.getElementById("drawer-save"),
  drawerMsg: document.getElementById("drawer-msg"),
  pGoblin: document.getElementById("p-goblin"),
  pTerm: document.getElementById("p-term"),
  pDomain: document.getElementById("p-domain"),
  pNote: document.getElementById("p-note"),
  capHint: document.getElementById("cap-hint"),
  modeBtns: Array.from(document.querySelectorAll(".seg-btn")),
};

const app = new App({ name: "哥布林语翻译器", version: "1.1.0" }, {});
let statusTimer = null;
let debounceTimer = null;

function showStatus(text, tone = "success") {
  clearTimeout(statusTimer);
  el.statusPill.textContent = text;
  el.statusPill.dataset.tone = tone;
  el.statusPill.hidden = false;
  statusTimer = setTimeout(() => {
    el.statusPill.hidden = true;
  }, 2400);
}

function applyHostContext(ctx) {
  if (!ctx) return;
  if (ctx.theme) applyDocumentTheme(ctx.theme);
  if (ctx.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
  if (ctx.styles?.css?.fonts) applyHostFonts(ctx.styles.css.fonts);
}

function populateDomainSelect() {
  el.pDomain.textContent = "";
  for (const d of state.domains) {
    if (d.slug === PERSONAL_SLUG) continue;
    const opt = document.createElement("option");
    opt.value = d.slug;
    opt.textContent = d.label;
    el.pDomain.appendChild(opt);
  }
  const generalOpt = document.createElement("option");
  generalOpt.value = "general";
  generalOpt.textContent = "通用 / 跨领域 (general)";
  el.pDomain.appendChild(generalOpt);
}

function renderDomains() {
  el.domainStrip.textContent = "";
  const allItems = [
    { slug: "", shortLabel: "全部" },
    ...state.domains,
  ];
  for (const item of allItems) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "domain-chip";
    if (item.slug === PERSONAL_SLUG) btn.classList.add("personal");
    if (state.domain === item.slug) btn.classList.add("active");
    btn.textContent =
      item.slug === PERSONAL_SLUG && state.personalCount > 0
        ? `${item.shortLabel} (${state.personalCount})`
        : item.shortLabel;
    btn.addEventListener("click", () => {
      state.domain = item.slug;
      renderDomains();
      void runSearch();
    });
    el.domainStrip.appendChild(btn);
  }
}

function renderQuickModes() {
  if (!el.quickModesGrid) return;
  el.quickModesGrid.textContent = "";
  for (const qm of state.quickModes) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.setAttribute("role", "radio");
    const active = state.selectedQuickModeId === qm.id;
    btn.setAttribute("aria-checked", String(active));
    btn.className = active ? "quick-mode-chip active" : "quick-mode-chip";
    btn.textContent = qm.label;
    btn.title = qm.hint;
    btn.addEventListener("click", () => {
      state.selectedQuickModeId = active ? "" : qm.id;
      renderQuickModes();
      renderDock();
    });
    el.quickModesGrid.appendChild(btn);
  }
}

function renderVerbs() {
  el.verbsGrid.textContent = "";
  for (const v of state.verbs) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "verb-chip";
    if (state.selectedVerbIds.has(v.id)) btn.classList.add("active");
    btn.textContent = v.verb;
    btn.title = `${v.group}：${v.action}`;
    btn.addEventListener("click", () => {
      if (state.selectedVerbIds.has(v.id)) state.selectedVerbIds.delete(v.id);
      else state.selectedVerbIds.add(v.id);
      renderVerbs();
      renderDock();
    });
    el.verbsGrid.appendChild(btn);
  }
}

function createBadge(text, isPersonal = false) {
  const span = document.createElement("span");
  span.className = isPersonal ? "badge personal" : "badge";
  span.textContent = text;
  return span;
}

function renderResults() {
  el.resultsList.textContent = "";
  const q = state.query.trim();
  if (state.loading) {
    el.resultsMeta.textContent = "检索中…";
  } else if (q) {
    const ambText = state.ambiguityHint === "high" ? " · 跨领域高歧义，建议先认领方向" : "";
    el.resultsMeta.textContent = `「${q}」命中 ${state.hits.length} 条映射${ambText}`;
  } else if (state.domain === PERSONAL_SLUG) {
    el.resultsMeta.textContent = `个人词典共 ${state.hits.length} 条`;
  } else if (state.domain) {
    const d = state.domains.find((x) => x.slug === state.domain);
    el.resultsMeta.textContent = `${d?.label || state.domain} · ${state.hits.length} 条`;
  } else {
    const countLabel = state.totalMappings > 0 ? ` ${state.totalMappings}` : "";
    el.resultsMeta.textContent = `跨领域精选（输入关键词可检索全部${countLabel} 条映射）`;
  }

  if (!state.hits.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = q
      ? "未命中词条。可换更短的体感词，或点右下角「+ 个人词典」沉淀这条表达。"
      : state.domain === PERSONAL_SLUG
        ? "个人词典还是空的。点右下角「+ 个人词典」记录你的第一条「原话 ↔ 精准术语」。"
        : "暂无词条。";
    el.resultsList.appendChild(empty);
    return;
  }

  for (const hit of state.hits) {
    const card = document.createElement("label");
    card.className = "axis-card";
    if (state.selectedHitIds.has(hit.id)) card.classList.add("selected");

    const check = document.createElement("input");
    check.type = "checkbox";
    check.className = "axis-check";
    check.checked = state.selectedHitIds.has(hit.id);
    check.addEventListener("change", () => {
      if (check.checked) state.selectedHitIds.add(hit.id);
      else state.selectedHitIds.delete(hit.id);
      card.classList.toggle("selected", check.checked);
      renderDock();
    });

    const body = document.createElement("div");
    body.className = "axis-body";

    const head = document.createElement("div");
    head.className = "axis-head";

    const terms = document.createElement("div");
    terms.className = "axis-terms";
    terms.textContent = hit.terms;

    const badges = document.createElement("div");
    badges.className = "axis-badges";
    badges.appendChild(createBadge(hit.domainLabel, hit.isPersonal));
    const tierText = TIER_LABELS[hit.tier];
    if (tierText && !hit.isPersonal) badges.appendChild(createBadge(tierText));

    head.append(terms, badges);

    const goblin = document.createElement("div");
    goblin.className = "axis-goblin";
    goblin.textContent = `原话：${hit.goblin}`;

    const anchor = document.createElement("div");
    anchor.className = "axis-anchor";
    anchor.textContent = hit.anchor;

    const preview = document.createElement("div");
    preview.className = "axis-preview";
    preview.textContent =
      state.mode === "human"
        ? `给人：${hit.humanPhrase || hit.anchor}`
        : `给 AI：${hit.aiPhrase || hit.anchor}`;

    body.append(head, goblin, anchor, preview);
    if (hit.isPersonal) {
      const actions = document.createElement("div");
      actions.className = "axis-actions";

      const editBtn = document.createElement("button");
      editBtn.type = "button";
      editBtn.className = "axis-action-btn";
      editBtn.textContent = "编辑";
      editBtn.addEventListener("click", (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        if (state.savingPersonal) {
          showStatus("正在保存中，请稍候", "error");
          return;
        }
        state.editorSessionId += 1;
        state.editingTarget = {
          id: hit.id,
          line: hit.line,
          goblin: hit.goblin,
          term: hit.terms,
        };
        el.pGoblin.value = hit.goblin;
        el.pTerm.value = hit.terms;
        el.pDomain.value = hit.domainRaw || "general";
        el.pNote.value = hit.anchor && !hit.anchor.startsWith("已沉淀的个人表达") ? hit.anchor : "";
        setDrawerOpen(true, { keepPrefill: true });
      });

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "axis-action-btn danger";
      delBtn.textContent = "删除";
      delBtn.addEventListener("click", (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        delBtn.disabled = true;
        void deletePersonalEntry(hit).finally(() => {
          delBtn.disabled = false;
        });
      });

      actions.append(editBtn, delBtn);
      body.appendChild(actions);
    }
    card.append(check, body);
    el.resultsList.appendChild(card);
  }
}

function getSelectedItems() {
  const hits = [];
  for (const id of state.selectedHitIds) {
    const h = state.hitMap.get(id);
    if (h) hits.push(h);
  }
  const verbs = state.verbs.filter((v) => state.selectedVerbIds.has(v.id));
  const quickMode = state.quickModes.find((q) => q.id === state.selectedQuickModeId) || null;
  return { hits, verbs, quickMode };
}

function buildAssembledPayload() {
  const { hits, verbs, quickMode } = getSelectedItems();
  if (!hits.length && !verbs.length && !quickMode) return { text: "", label: "" };
  if (quickMode && !hits.length && !verbs.length) {
    return { text: quickMode.prompt, label: quickMode.pill_label };
  }

  const lines = [];
  const labelParts = [];

  const buzzLabel = state.bannedBuzzwords.slice(0, 4).join("/");
  if (state.mode === "human") {
    lines.push("【哥布林语翻译器 · 精准表达】");
    if (verbs.length) {
      lines.push(`方向：${verbs.map((v) => `${v.verb}（${v.action}）`).join("；")}`);
      labelParts.push(...verbs.map((v) => v.verb));
    }
    for (const h of hits) {
      lines.push(`- ${h.terms}：${h.humanPhrase || h.anchor}`);
      labelParts.push(h.terms.split(/[；;（(]/)[0].trim());
    }
  } else if (state.mode === "both") {
    lines.push("【哥布林语翻译器 · 已认领表达与约束】");
    if (hits.length) {
      lines.push("核心概念：");
      for (const h of hits) {
        lines.push(`- ${h.terms} — ${h.anchor}`);
        labelParts.push(h.terms.split(/[；;（(]/)[0].trim());
      }
      lines.push("给人的精准表达：");
      for (const h of hits) {
        if (h.humanPhrase) lines.push(`- ${h.humanPhrase}`);
      }
    }
    lines.push("给 AI 的执行约束：");
    for (const v of verbs) {
      lines.push(`- [${v.verb}] ${v.action}`);
      labelParts.push(v.verb);
    }
    for (const h of hits) {
      if (h.aiPhrase) lines.push(`- ${h.aiPhrase}`);
    }
    const avoids = verbs.map((v) => v.avoid).filter(Boolean);
    if (avoids.length) {
      lines.push(`Avoid：${avoids.join("；")}；严禁空洞职场黑话（${buzzLabel}）。`);
    } else {
      lines.push(`Avoid：严禁空洞职场黑话（${buzzLabel}）及未经要求的大范围改动。`);
    }
    lines.push("验收：修改后提供可复现的真实产物/运行证据，不以口头判断替代实测。");
  } else {
    lines.push("【哥布林语翻译器 · 已认领 AI 执行约束】");
    for (const v of verbs) {
      lines.push(`- [${v.verb}] ${v.action}`);
      labelParts.push(v.verb);
    }
    for (const h of hits) {
      lines.push(`- [${h.terms}] ${h.aiPhrase || h.anchor}`);
      labelParts.push(h.terms.split(/[；;（(]/)[0].trim());
    }
    const avoids = verbs.map((v) => v.avoid).filter(Boolean);
    avoids.push(`严禁空洞职场黑话（${buzzLabel}）`);
    lines.push(`Avoid：${avoids.join("；")}。`);
    lines.push("验收：修改后提供可复现的真实产物/运行证据，不以口头判断替代实测。");
  }

  const compactLabel = labelParts.slice(0, 3).join(" · ");
  let assembledText = lines.join("\n");
  let pillLabel =
    compactLabel.length > 26
      ? `哥布林译：${compactLabel.slice(0, 24)}…`
      : `哥布林译：${compactLabel || "已选约束"}`;

  if (quickMode) {
    assembledText = `${quickMode.prompt}\n\n${assembledText}`;
    const combined = `${quickMode.label} + ${compactLabel}`;
    pillLabel =
      combined.length > 24
        ? `哥布林译：${combined.slice(0, 22)}…`
        : `哥布林译：${combined}`;
  }

  return { text: assembledText, label: pillLabel };
}

function renderDock() {
  const count =
    state.selectedHitIds.size +
    state.selectedVerbIds.size +
    (state.selectedQuickModeId ? 1 : 0);
  el.selectionCount.textContent = `已选 ${count} 项`;
  el.clearSelection.hidden = count === 0;
  el.copyBtn.disabled = count === 0;
  el.attachBtn.disabled = count === 0 || !state.canContext;
  el.capHint.hidden = state.canContext;

  for (const btn of el.modeBtns) {
    btn.classList.toggle("active", btn.dataset.mode === state.mode);
  }
}

function ingestHits(hits) {
  state.hits = Array.isArray(hits) ? hits : [];
  for (const h of state.hits) {
    state.hitMap.set(h.id, h);
  }
}

function applyStructuredPayload(sc) {
  if (!sc) return;
  if (Array.isArray(sc.domains)) {
    state.domains = sc.domains;
    populateDomainSelect();
  }
  if (Array.isArray(sc.verbs)) {
    state.verbs = sc.verbs;
  }
  if (Array.isArray(sc.quickModes)) {
    state.quickModes = sc.quickModes;
  }
  if (Array.isArray(sc.personalEntries)) {
    state.personalCount = sc.personalEntries.length;
  }
  if (Array.isArray(sc.bannedBuzzwords)) {
    state.bannedBuzzwords = sc.bannedBuzzwords;
  }
  if (typeof sc.totalMappings === "number") {
    state.totalMappings = sc.totalMappings;
  }
  if (typeof sc.ambiguityHint === "string") {
    state.ambiguityHint = sc.ambiguityHint;
  }
  if (typeof sc.initialQuery === "string") {
    state.query = sc.initialQuery;
    el.searchInput.value = state.query;
    el.searchClear.hidden = !state.query;
  }
  if (typeof sc.initialDomain === "string") {
    state.domain = sc.initialDomain;
  }
  if (Array.isArray(sc.hits)) {
    ingestHits(sc.hits);
  }
  const mapPart = state.totalMappings > 0 ? ` · ${state.totalMappings} 条` : "";
  el.metaCount.textContent = `${Math.max(0, state.domains.length - 1)} 领域${mapPart} · ${state.verbs.length} 短动词`;
  renderDomains();
  renderQuickModes();
  renderVerbs();
  renderResults();
  renderDock();
}

async function runSearch() {
  const seq = ++state.searchSeq;
  state.loading = true;
  renderResults();
  try {
    const res = await app.callServerTool({
      name: "goblin_translator_search",
      arguments: {
        query: state.query,
        domain: state.domain,
        limit: state.query.trim() ? 16 : 24,
      },
    });
    if (seq !== state.searchSeq) return;
    state.loading = false;
    const sc = res?.structuredContent;
    if (typeof sc?.totalMappings === "number") state.totalMappings = sc.totalMappings;
    state.ambiguityHint = typeof sc?.ambiguityHint === "string" ? sc.ambiguityHint : "none";
    ingestHits(sc?.hits || []);
    renderResults();
  } catch (err) {
    if (seq !== state.searchSeq) return;
    state.loading = false;
    showStatus("检索失败", "error");
    renderResults();
  }
}

async function copyTextSafe(text) {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Fall through to execCommand fallback inside sandboxed iframe.
  }
  const ta = document.createElement("textarea");
  ta.value = text;
  ta.style.position = "fixed";
  ta.style.opacity = "0";
  document.body.appendChild(ta);
  ta.select();
  const ok = document.execCommand("copy");
  document.body.removeChild(ta);
  return ok;
}

function setDrawerOpen(open, { keepPrefill = false } = {}) {
  state.drawerOpen = open;
  el.drawer.hidden = !open;
  el.drawerMsg.hidden = true;
  if (!open) {
    state.editorSessionId += 1;
    state.editingTarget = null;
    el.pGoblin.value = "";
    el.pTerm.value = "";
    el.pNote.value = "";
    return;
  }
  if (!keepPrefill && state.query.trim() && !el.pGoblin.value.trim()) {
    el.pGoblin.value = state.query.trim();
  }
  if (!keepPrefill && state.domain && state.domain !== PERSONAL_SLUG) {
    el.pDomain.value = state.domain;
  }
}

async function deletePersonalEntry(hit) {
  try {
    const res = await app.callServerTool({
      name: "goblin_translator_delete_personal",
      arguments: { line: hit.line, goblin: hit.goblin, term: hit.terms },
    });
    const sc = res?.structuredContent;
    if (Array.isArray(sc?.personalEntries)) {
      state.personalCount = sc.personalEntries.length;
    }
    if (sc?.ok) {
      state.selectedHitIds.delete(hit.id);
      state.hitMap.delete(hit.id);
      showStatus("已删除个人词条");
      renderDomains();
      renderDock();
      void runSearch();
    } else {
      showStatus(sc?.message || "删除失败", "error");
    }
  } catch {
    showStatus("调用服务端删除失败", "error");
  }
}

function bindEvents() {
  el.searchInput.addEventListener("input", () => {
    state.query = el.searchInput.value;
    el.searchClear.hidden = !state.query;
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => void runSearch(), 120);
  });

  el.searchClear.addEventListener("click", () => {
    state.query = "";
    el.searchInput.value = "";
    el.searchClear.hidden = true;
    void runSearch();
    el.searchInput.focus();
  });

  for (const btn of el.modeBtns) {
    btn.addEventListener("click", () => {
      state.mode = btn.dataset.mode;
      renderDock();
      renderResults();
    });
  }

  el.clearSelection.addEventListener("click", async () => {
    state.selectedHitIds.clear();
    state.selectedVerbIds.clear();
    state.selectedQuickModeId = "";
    renderQuickModes();
    renderVerbs();
    renderResults();
    renderDock();
    if (state.canContext && state.pillAttached) {
      try {
        await app.updateModelContext({ content: [] });
        state.pillAttached = false;
        showStatus("已清空胶囊");
      } catch {
        // Ignore clear failure.
      }
    }
  });

  el.attachBtn.addEventListener("click", async () => {
    const { text, label } = buildAssembledPayload();
    if (!text || !state.canContext) return;
    el.attachBtn.disabled = true;
    try {
      await app.updateModelContext({
        content: [
          {
            type: "text",
            text,
            _meta: { "com.google.antigravity/ui": { label } },
          },
        ],
      });
      state.pillAttached = true;
      showStatus("已挂到下一条消息");
    } catch {
      showStatus("挂载失败", "error");
    } finally {
      renderDock();
    }
  });

  el.copyBtn.addEventListener("click", async () => {
    const { text } = buildAssembledPayload();
    if (!text) return;
    const ok = await copyTextSafe(text);
    showStatus(ok ? "已复制" : "复制失败", ok ? "success" : "error");
  });

  el.drawerToggle.addEventListener("click", () => setDrawerOpen(!state.drawerOpen));
  el.drawerClose.addEventListener("click", () => setDrawerOpen(false));

  el.drawerSave.addEventListener("click", async () => {
    const goblin = el.pGoblin.value.trim();
    const term = el.pTerm.value.trim();
    const domain = el.pDomain.value;
    const note = el.pNote.value.trim() || "-";

    if (!goblin || !term) {
      el.drawerMsg.dataset.tone = "error";
      el.drawerMsg.textContent = "请填写「我的原话」和「精准术语」。";
      el.drawerMsg.hidden = false;
      return;
    }

    const sessionId = state.editorSessionId;
    const editingTarget = state.editingTarget;
    const payload = {
      goblin,
      term,
      domain,
      note,
      upsert: Boolean(editingTarget),
    };
    if (editingTarget) {
      payload.originalLine = editingTarget.line;
      payload.originalGoblin = editingTarget.goblin;
      payload.originalTerm = editingTarget.term;
    }

    state.savingPersonal = true;
    el.drawerSave.disabled = true;
    el.drawerMsg.hidden = true;
    try {
      const res = await app.callServerTool({
        name: "goblin_translator_append_personal",
        arguments: payload,
      });
      const sc = res?.structuredContent;
      if (Array.isArray(sc?.personalEntries)) {
        state.personalCount = sc.personalEntries.length;
      }
      if (sc?.ok) {
        if (editingTarget?.id && state.selectedHitIds.has(editingTarget.id)) {
          state.selectedHitIds.delete(editingTarget.id);
          state.hitMap.delete(editingTarget.id);
          if (sc.entry?.id) {
            state.hitMap.set(sc.entry.id, sc.entry);
            state.selectedHitIds.add(sc.entry.id);
          }
        }
        if (sessionId === state.editorSessionId) {
          state.editingTarget = null;
          el.pGoblin.value = "";
          el.pTerm.value = "";
          el.pNote.value = "";
          el.drawerMsg.dataset.tone = "success";
          el.drawerMsg.textContent = sc.message || "已收入个人词典";
          el.drawerMsg.hidden = false;
        }
        showStatus(sc.updated ? "已更新个人词典" : "已收入个人词典");
        renderDomains();
        renderDock();
        void runSearch();
      } else if (sessionId === state.editorSessionId) {
        el.drawerMsg.dataset.tone = "error";
        el.drawerMsg.textContent = sc?.message || "写入失败";
        el.drawerMsg.hidden = false;
      }
    } catch {
      if (sessionId === state.editorSessionId) {
        el.drawerMsg.dataset.tone = "error";
        el.drawerMsg.textContent = "调用服务端写入失败";
        el.drawerMsg.hidden = false;
      }
    } finally {
      state.savingPersonal = false;
      el.drawerSave.disabled = false;
    }
  });
}

// Register MCP App handlers BEFORE connect() so no notification is missed.
app.ontoolinput = ({ arguments: args }) => {
  if (args && typeof args.query === "string") {
    state.query = args.query;
    el.searchInput.value = args.query;
    el.searchClear.hidden = !args.query;
  }
  if (args && typeof args.domain === "string") {
    state.domain = args.domain;
  }
};

app.ontoolresult = (result) => {
  applyStructuredPayload(result?.structuredContent);
};

app.onhostcontextchanged = (ctx) => applyHostContext(ctx);

async function init() {
  populateDomainSelect();
  renderDomains();
  renderQuickModes();
  renderVerbs();
  renderResults();
  renderDock();
  bindEvents();

  await app.connect();
  const caps = app.getHostCapabilities();
  state.canContext = Boolean(caps?.updateModelContext);
  applyHostContext(app.getHostContext());
  renderDock();
}

init().catch(() => {
  el.resultsMeta.textContent = "无法连接宿主环境";
});
