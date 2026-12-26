/* Basalt 启动器 · 前端 */
(() => {
  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));
  /** 读当前主题的 CSS 变量，供 canvas 画图用 */
  function cssVar(name, fallback) {
    const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return v || fallback;
  }

  const store = {
    settings: {},
    engine: null,
    machine: null,
    models: [],
    engines: {},
    detect: null,
    logLines: [],
    logCursor: 0,
    page: "overview",
    gpuPickerSig: "",
    lastPing: 0,
    chat: { messages: [], decode: [], last: null, busy: false },
  };

  const PAGE_TITLES = { overview: "概览", engines: "引擎管理", models: "模型管理", run: "运行", chat: "对话测试", monitor: "监测", settings: "设置" };

  /* ---------------- 基础 ---------------- */
  /** 绑定事件；元素不存在时安静跳过，避免一个缺失把后面所有绑定拖死。 */
  function on(selector, event, handler) {
    const el = $(selector);
    if (el) el.addEventListener(event, handler);
    return el;
  }

  /** 复制文本：Clipboard API → execCommand → 选中后提示手动复制 */
  async function copyText(text, okMessage, sourceEl) {
    const msg = okMessage || "已复制";
    const value = String(text || "");
    if (!value || value.includes("未设置") || value.startsWith("（")) {
      toast("没有可复制的内容", true);
      return false;
    }
    // 本机界面：让启动器直接写 Windows 剪贴板，绕开浏览器权限
    try {
      const res = await api("/api/clipboard", { text: value });
      if (res && res.ok) {
        toast(msg);
        return true;
      }
    } catch (e) { /* 远端或失败，继续 */ }
    try {
      if (navigator.clipboard && window.isSecureContext) {
        window.focus();
        await navigator.clipboard.writeText(value);
        toast(msg);
        return true;
      }
    } catch (e) { /* 走退路 */ }
    try {
      const ta = document.createElement("textarea");
      ta.value = value;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.top = "-1000px";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      ta.setSelectionRange(0, value.length);
      const ok = document.execCommand("copy");
      ta.remove();
      if (ok) {
        toast(msg);
        return true;
      }
    } catch (e) { /* 继续 */ }
    if (sourceEl) {
      try {
        if (sourceEl.select) {
          sourceEl.focus();
          sourceEl.select();
        } else {
          const range = document.createRange();
          range.selectNodeContents(sourceEl);
          const sel = window.getSelection();
          sel.removeAllRanges();
          sel.addRange(range);
        }
      } catch (e) { /* 忽略 */ }
    }
    toast("浏览器拦住了自动复制，已选中文本，按 Ctrl+C 复制", true);
    return false;
  }

  async function api(path, body) {
    const headers = {};
    const opts = { headers, credentials: "same-origin" };
    const url = String(path).replace(/^\/+/, "");   // 走相对路径：支持 /<访问码>/ 前缀
    if (body !== undefined) {
      opts.method = "POST";
      headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    const resp = await fetch(url, opts);
    if (resp.status === 401) {
      let data = {};
      try { data = await resp.json(); } catch { /* 忽略 */ }
      // 页面本身会被服务端挡住，这里只兜底会话过期的情况
      if (data.auth_required && !location.pathname.endsWith("/login")) {
        const next = encodeURIComponent(location.pathname + location.search);
        location.replace("login?next=" + next);
      }
      return { ok: false, auth: true, error: data.error || "需要登录" };
    }
    let data = {};
    try { data = await resp.json(); } catch { /* 空响应 */ }
    return data;
  }

  let toastTimer = null;
  function toast(message, bad = false) {
    const el = $("#toast");
    el.textContent = message;
    el.classList.toggle("bad", !!bad);
    el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), 2600);
  }

  function fmtBytes(n) {
    if (!n) return "—";
    const g = n / 1024 ** 3;
    if (g >= 1) return g.toFixed(2) + " GiB";
    return (n / 1024 ** 2).toFixed(1) + " MiB";
  }
  function fmtUptime(sec) {
    if (!sec) return "—";
    sec = Math.floor(sec);
    const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    return h ? `${h} 时 ${m} 分` : (m ? `${m} 分 ${s} 秒` : `${s} 秒`);
  }
  function fmtNum(n, digits = 1) {
    if (n === null || n === undefined || Number.isNaN(n)) return "—";
    return Number(n).toFixed(digits).replace(/\.0+$/, "");
  }
  const STATE_TEXT = {
    idle: "未运行", starting: "加载中", ready: "启动中", loaded: "运行中",
    stopping: "停止中", error: "出错", external: "运行中",
  };

  // 上下文常用值；KV 按引擎的 int8 存储估算（1,056 字节/token）
  const CONTEXT_PRESETS = [8192, 16384, 32768, 65536, 131072, 262144, 524288, 1048576];
  const CONTEXT_LABELS = {
    8192: "8,192（默认）",
    16384: "16,384",
    32768: "32,768",
    65536: "65,536（64K）",
    131072: "131,072（128K）",
    262144: "262,144（256K）",
    524288: "524,288（512K）",
    1048576: "1,048,576（1M，模型上限）",
  };

  function fillContextSelect(sel, current) {
    if (!sel) return;
    const value = Number(current) || 131072;
    const values = new Set(CONTEXT_PRESETS);
    values.add(value);
    sel.innerHTML = "";
    [...values].sort((a, b) => a - b).forEach((v) => {
      const opt = document.createElement("option");
      opt.value = String(v);
      opt.textContent = CONTEXT_LABELS[v] || Number(v).toLocaleString();
      sel.appendChild(opt);
    });
    sel.value = String(value);
  }

  function ctxNote(tokens) {
    const n = Number(tokens) || 0;
    const plan = store.plan;
    if (plan && plan.model && plan.tiers) {
      const gpu = plan.tiers.find((t) => t.key === "gpu");
      const kvPart = gpu && gpu.parts.find((p) => p.label.startsWith("KV"));
      if (kvPart) {
        const perSlot = kvPart.gib;                       // 规划里就是「单槽 @ 规划上下文」
        const scaled = n / (plan.knobs.ctx || 1);
        const gib = perSlot * scaled;
        return `${plan.knobs.kv} KV 约 ${gib >= 1 ? gib.toFixed(2) + " GiB" : (gib * 1024).toFixed(0) + " MB"} / 槽`
          + `（${(plan.knobs.max_running || 8)} 槽弹性增长）`;
      }
    }
    const mb = (n * 1056) / 1024 / 1024;
    return `KV 约占 ${mb >= 1024 ? (mb / 1024).toFixed(2) + " GB" : mb.toFixed(0) + " MB"} / 槽 · 越大越吃显存`;
  }


  /* ---------------- 主题（白天 / 夜间 / 跟随系统） ---------------- */
  const THEME_MQ = window.matchMedia("(prefers-color-scheme: dark)");

  function themeMode() {
    return (store.settings && store.settings.theme) || "auto";
  }

  function applyTheme() {
    const mode = themeMode();
    const dark = mode === "dark" || (mode === "auto" && THEME_MQ.matches);
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    try { localStorage.setItem("basalt.theme", mode); } catch (e) {}
    renderThemePicker();
    const label = $("#st-theme-state");
    if (label) {
      const now = dark ? "夜间" : "白天";
      label.textContent = mode === "auto" ? `跟随系统 · 当前${now}` : now;
    }
    applyAccentColor();
  }

  /* ---------------- 自定义主题色与监测卡片自定义 ---------------- */
  function darkenHex(hex, f) {
    const n = parseInt(hex.slice(1), 16);
    const ch = [(n >> 16) & 255, (n >> 8) & 255, n & 255]
      .map((x) => Math.max(0, Math.min(255, Math.round(x * f))));
    return "#" + ch.map((x) => x.toString(16).padStart(2, "0")).join("");
  }

  function applyAccentColor() {
    const c = String((store.settings || {}).accent_color || "").trim();
    const root = document.documentElement;
    if (/^#[0-9a-fA-F]{6}$/.test(c)) {
      root.style.setProperty("--btn-bg", c);
      root.style.setProperty("--btn-line", c);
      root.style.setProperty("--btn-bg-hover", darkenHex(c, 0.82));
      root.style.setProperty("--btn-fg", "#ffffff");
    } else {
      ["--btn-bg", "--btn-line", "--btn-bg-hover", "--btn-fg"].forEach((v) => root.style.removeProperty(v));
    }
  }

  const ACCENT_PRESETS = ["#2563eb", "#16a34a", "#9333ea", "#ea580c", "#db2777"];

  function ensureAccentUI() {
    const sec = $("#page-settings");
    if (!sec || $("#accent-row")) return;
    const row = document.createElement("div");
    row.className = "accent-row";
    row.id = "accent-row";
    const sw = ACCENT_PRESETS.map((c) => "<button class=\"mc-swatch\" data-c=\"" + c + "\" style=\"background:" + c + "\"></button>").join("");
    row.innerHTML = "<span class=\"mc-name\">按钮颜色</span><input type=\"color\" id=\"accent-color\" value=\"#2563eb\">" + sw + "<button class=\"mini\" id=\"accent-reset\">主题默认</button><span class=\"hint\" id=\"accent-state\"></span>";
    const themeRow = sec.querySelector("[data-theme-opt]");
    if (themeRow && themeRow.parentElement) themeRow.parentElement.after(row);
    else sec.appendChild(row);
    const picker = $("#accent-color");
    const state = $("#accent-state");
    const cur = String((store.settings || {}).accent_color || "");
    if (/^#[0-9a-fA-F]{6}$/.test(cur)) picker.value = cur;
    if (state) state.textContent = cur ? "自定义 " + cur : "主题默认蓝";
    picker.addEventListener("input", async () => {
      const res = await api("/api/settings", { settings: { accent_color: picker.value } });
      if (res && res.ok) store.settings = res.settings;
      applyAccentColor();
      if (state) state.textContent = "自定义 " + picker.value;
    });
    row.querySelectorAll(".mc-swatch").forEach((b) => b.addEventListener("click", async () => {
      const c = b.dataset.c;
      picker.value = c;
      const res = await api("/api/settings", { settings: { accent_color: c } });
      if (res && res.ok) store.settings = res.settings;
      applyAccentColor();
      if (state) state.textContent = "自定义 " + c;
    }));
    $("#accent-reset").addEventListener("click", async () => {
      const res = await api("/api/settings", { settings: { accent_color: "" } });
      if (res && res.ok) store.settings = res.settings;
      applyAccentColor();
      if (state) state.textContent = "主题默认蓝";
    });
  }

  const MONITOR_CARDS = [
    { id: "cpu", name: "CPU 占用" },
    { id: "temp", name: "温度" },
    { id: "mem", name: "内存" },
    { id: "disk", name: "磁盘" },
    { id: "gpuload", name: "GPU 负载" },
    { id: "vram", name: "GPU 显存" },
    { id: "pcie", name: "PCIe 链路" },
    { id: "net", name: "网络" },
    { id: "power", name: "功耗" },
    { id: "engine", name: "Basalt 引擎" },
    { id: "kv", name: "KV 缓存与抢占" },
    { id: "lat", name: "延迟与完成质量" },
    { id: "expert", name: "专家分层与 PCIe" },
    { id: "expmap", name: "专家图" },
  ];

  function monitorCardEl(id) {
    const sel = {
      cpu: ".cpu-card", temp: "#hw-temp-card", mem: "#hw-mem", disk: "#hw-disk-foot",
      gpuload: "#hw-gpu-load-list", vram: "#hw-gpu-vram-list", pcie: "#hw-pcie-card",
      net: "#hw-net-foot", power: "#hw-power-card",
      engine: "#mc-engine-card", kv: "#ens-kv-card", lat: "#ens-latency-card",
      expert: "#ens-expert-card", expmap: "#mc-expmap-card",
    }[id];
    const el = sel ? document.querySelector(sel) : null;
    return el ? (el.classList.contains("card") ? el : el.closest(".card")) : null;
  }

  let mcEditing = false;

  function initMonitorCustom() {
    const page = $("#page-monitor");
    if (!page || page.dataset.mcBound === "1") return;
    page.dataset.mcBound = "1";
    const first = page.querySelector(".grid4");
    /* 整行/半行卡片并入 grid4 后用跨列规则保持原形态:功耗/引擎/专家分层/专家图整行,KV/延迟半行 */
    const spanCls = { power: "mc-span-all", engine: "mc-span-all", expert: "mc-span-all", expmap: "mc-span-all", kv: "mc-span-half", lat: "mc-span-half" };
    MONITOR_CARDS.forEach((c) => {
      const el = monitorCardEl(c.id);
      if (!el || !first) return;
      el.dataset.mc = c.id;
      if (spanCls[c.id]) el.classList.add(spanCls[c.id]);
      first.appendChild(el);
    });
    page.querySelectorAll(".grid4, .grid2").forEach((g) => { if (!g.querySelector(".card")) g.remove(); });
    if (!$("#mc-toggle")) {
      const bar = document.createElement("div");
      bar.className = "mc-bar";
      bar.innerHTML = "<button class=\"mini\" id=\"mc-toggle\" type=\"button\">自定义卡片</button>";
      page.insertBefore(bar, page.firstChild);
      $("#mc-toggle").addEventListener("click", () => setMcEditing(!mcEditing));
    }
    if (!$("#mc-drawer")) {
      const d = document.createElement("div");
      d.className = "mc-drawer"; d.id = "mc-drawer";
      d.innerHTML = "<div class=\"mc-drawer-head\"><span>隐藏的卡片</span><span class=\"hint\">点击恢复</span></div>"
        + "<div class=\"mc-drawer-list\" id=\"mc-drawer-list\"></div>";
      document.body.appendChild(d);
      d.addEventListener("click", (ev) => {
        const item = ev.target.closest(".mc-drawer-item");
        if (!item) return;
        const id = item.dataset.mc;
        saveMonitorLayout((order, hidden) => ({ order, hidden: hidden.filter((x) => x !== id) }));
      });
    }
    MONITOR_CARDS.forEach((c) => {
      const el = monitorCardEl(c.id);
      if (!el || el.querySelector(":scope > .mc-hide")) return;
      const b = document.createElement("button");
      b.className = "mc-hide"; b.type = "button"; b.textContent = "×"; b.title = "隐藏此卡片";
      b.addEventListener("click", (ev) => {
        ev.stopPropagation();
        saveMonitorLayout((order, hidden) => ({ order, hidden: hidden.includes(c.id) ? hidden : hidden.concat([c.id]) }));
      });
      el.insertBefore(b, el.firstChild);
    });
    bindMcDrag();
    applyMonitorLayout();
  }

  function monitorOrderNow() {
    const order = ((store.settings || {}).monitor_order || []).filter((id) => MONITOR_CARDS.some((c) => c.id === id));
    MONITOR_CARDS.forEach((c) => { if (!order.includes(c.id)) order.push(c.id); });
    return order;
  }

  function applyMonitorLayout() {
    const page = $("#page-monitor");
    if (!page) return;
    const order = monitorOrderNow();
    const hidden = new Set((store.settings || {}).monitor_hidden || []);
    order.forEach((id, i) => {
      const el = page.querySelector("[data-mc=\"" + id + "\"]");
      if (el) { el.style.order = String(i); el.style.display = hidden.has(id) ? "none" : ""; }
    });
  }

  function setMcEditing(on) {
    mcEditing = on;
    const page = $("#page-monitor");
    if (page) page.classList.toggle("mc-editing", on);
    const btn = $("#mc-toggle");
    if (btn) { btn.textContent = on ? "完成" : "自定义卡片"; btn.classList.toggle("on", on); }
    const d = $("#mc-drawer");
    if (!d) return;
    if (on) { renderMcDrawer(); d.classList.add("open"); }
    else d.classList.remove("open");
  }

  function renderMcDrawer() {
    const list = $("#mc-drawer-list");
    if (!list) return;
    const hidden = (store.settings || {}).monitor_hidden || [];
    const names = new Map(MONITOR_CARDS.map((c) => [c.id, c.name]));
    list.innerHTML = "";
    if (!hidden.length) {
      const e = document.createElement("div");
      e.className = "mc-drawer-empty";
      e.textContent = "没有隐藏的卡片";
      list.appendChild(e);
      return;
    }
    hidden.forEach((id) => {
      const item = document.createElement("div");
      item.className = "mc-drawer-item";
      item.dataset.mc = id;
      const nm = document.createElement("span");
      nm.textContent = names.get(id) || id;
      item.appendChild(nm);
      list.appendChild(item);
    });
  }

  /* 编辑模式下的拖拽排序:按住卡片约 0.4s 拾起,或按下后移动超 8px 立即拾起
     (旧逻辑在计时器触发前移动即取消,导致「按下即移」永远拖不动);
     松开时落在目标卡片左/右半侧决定插到其前/其后;松点在空隙或抽屉上时,
     回退到拖拽过程中最后悬停的卡片。拖拽期间 pointer-events 关闭以便命中检测。 */
  let mcDragSession = null;
  let mcSuppressClick = false;
  function bindMcDrag() {
    const page = $("#page-monitor");
    page.addEventListener("dragstart", (ev) => { if (mcEditing) ev.preventDefault(); });
    page.addEventListener("pointerdown", (ev) => {
      if (!mcEditing || mcDragSession) return;
      if (ev.pointerType === "mouse" && ev.button !== 0) return;
      if (ev.target.closest("button")) return;
      const card = ev.target.closest(".card[data-mc]");
      if (!card || card.style.display === "none") return;
      const st = { id: card.dataset.mc, el: card, x0: ev.clientX, y0: ev.clientY, active: false, timer: 0, hover: null };
      const activate = () => {
        if (st.active) return;
        st.active = true;
        mcDragSession = st;
        card.classList.add("mc-dragging");
        card.style.transform = "scale(1.03)";
      };
      st.timer = setTimeout(activate, 400);
      const findTarget = (x, y) => {
        const under = document.elementFromPoint(x, y);
        const t = under && under.closest ? under.closest(".card[data-mc]") : null;
        return t && t !== card ? t : null;
      };
      const setHint = (t) => {
        if (st.hover && st.hover !== t) st.hover.classList.remove("mc-drop-hint");
        if (t) t.classList.add("mc-drop-hint");
      };
      const move = (e2) => {
        if (!st.active) {
          if (Math.abs(e2.clientX - st.x0) > 8 || Math.abs(e2.clientY - st.y0) > 8) activate();
          else return;
        }
        const dx = e2.clientX - st.x0, dy = e2.clientY - st.y0;
        st.el.style.transform = "translate(" + dx + "px," + dy + "px) scale(1.03)";
        const t = findTarget(e2.clientX, e2.clientY);
        if (t !== st.hover) { st.hover = t; setHint(t); }
      };
      const up = (e2) => {
        clearTimeout(st.timer);
        detach();
        const hover = st.hover;
        if (hover) hover.classList.remove("mc-drop-hint");
        st.hover = null;
        if (!st.active) return;
        st.el.classList.remove("mc-dragging");
        st.el.style.transform = "";
        mcDragSession = null;
        mcSuppressClick = true;
        setTimeout(() => { mcSuppressClick = false; }, 250);
        mcDrop(st, e2, hover);
      };
      const detach = () => {
        window.removeEventListener("pointermove", move);
        window.removeEventListener("pointerup", up);
        window.removeEventListener("pointercancel", up);
      };
      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", up);
      window.addEventListener("pointercancel", up);
    });
    page.addEventListener("click", (ev) => {
      if (!mcSuppressClick) return;
      ev.stopPropagation();
      ev.preventDefault();
    }, true);
  }

  function mcDrop(st, ev, hoverFallback) {
    const under = document.elementFromPoint(ev.clientX, ev.clientY);
    let target = under && under.closest ? under.closest(".card[data-mc]") : null;
    if (!target || target === st.el) target = (hoverFallback && hoverFallback !== st.el) ? hoverFallback : null;
    if (!target) return;
    const targetId = target.dataset.mc;
    const tr = target.getBoundingClientRect();
    const after = ev.clientX > tr.left + tr.width / 2;
    saveMonitorLayout((order, hidden) => {
      const from = order.indexOf(st.id);
      const ti = order.indexOf(targetId);
      if (from < 0 || ti < 0) return { order, hidden };
      const next = order.filter((x) => x !== st.id);
      let insertAt = next.indexOf(targetId);
      if (after) insertAt += 1;
      next.splice(insertAt, 0, st.id);
      return { order: next, hidden };
    });
  }

  /* 保存串行化:两次操作间隔小于一个请求往返时,后一个会基于旧 settings 计算而互相覆盖。
     mutate 回调在轮到执行时基于最新 store.settings 计算 order/hidden */
  let mcSaveQueue = Promise.resolve();
  function saveMonitorLayout(mutate) {
    const job = mcSaveQueue.then(async () => {
      const out = mutate(monitorOrderNow(), Array.from((store.settings || {}).monitor_hidden || []));
      const res = await api("/api/settings", { settings: { monitor_order: out.order, monitor_hidden: out.hidden } });
      if (res && res.ok) store.settings = res.settings;
      applyMonitorLayout();
      renderMcDrawer();
    });
    mcSaveQueue = job.catch(() => {});
    return job;
  }


  /** 侧栏快捷配置与当前设置保持一致 */
  function syncQuickControls() {
    const s = store.settings || {};
    const qTheme = $("#q-theme");
    if (qTheme) {
      const v = s.theme || "auto";
      if (qTheme.value !== v) qTheme.value = v;
    }
    const qLocale = $("#q-locale");
    if (qLocale) {
      const v = s.locale || "auto";
      if (qLocale.value !== v) qLocale.value = v;
    }
  }

  /** 设置页里的外观按钮高亮 */
  function renderThemePicker() {
    const mode = themeMode();
    $$("[data-theme-opt]").forEach((btn) => {
      btn.classList.toggle("on", btn.dataset.themeOpt === mode);
    });
  }

  async function setTheme(mode) {
    const res = await api("/api/settings", { settings: { theme: mode } });
    if (!res.ok) { toast(res.error || "保存失败", true); return; }
    store.settings = res.settings;
    applyTheme();
  }

  /* ---------------- 导航 ---------------- */
  function go(page) {
    if (!PAGE_TITLES[page]) page = "overview";
    store.page = page;
    $$(".nav-item").forEach((btn) => btn.classList.toggle("active", btn.dataset.page === page));
    $$(".page").forEach((el) => { el.hidden = el.id !== "page-" + page; });
    $("#page-title").textContent = PAGE_TITLES[page];
    if (page === "engines") loadEngines();
    if (page === "models") { loadModels(); if (!store.hot) loadHot(false); loadHarnessStatus(); loadPresetEligibility(); bindModelDownload(); }
    if (page === "monitor") { startMonitorLoop(); initMonitorCustom(); applyMonitorLayout(); } else { stopMonitorLoop(); if (mcEditing) setMcEditing(false); }
    if (page === "settings") { fillSettings(); loadDetect(); ensureAccentUI(); applyAccentColor(); }
    if (page === "run") fillRun();
    if (page === "chat") renderChatPage();
    if (page === "overview") renderOverview();
  }
  $$(".nav-item").forEach((btn) => btn.addEventListener("click", () => { go(btn.dataset.page); location.hash = btn.dataset.page; }));

  /* ---------------- 状态轮询 ---------------- */
  async function poll() {
    window.__pollN = (window.__pollN || 0) + 1;
    if (window.__pollN <= 6) console.log("[app] poll " + window.__pollN);
    const data = await api("/api/state");
    if (!data || !data.ok) return;
    store.settings = data.settings || store.settings;
    store.engine = data.engine || null;
    store.machine = data.machine || null;
    store.engineVersion = data.engine_version || store.engineVersion || "";
    store.launcherVersion = data.launcher_version || store.launcherVersion || "";
    store.pythonEnv = data.python_env || store.pythonEnv || {};
    store.dataDir = data.data_dir || store.dataDir || "";
    store.modelMeta = data.model_meta || store.modelMeta || {};
    store.autostartInfo = data.autostart || store.autostartInfo || {};
    store.web = data.web || store.web || {};
    const phase = (data.engine || {}).phase;
    if (phase !== store.lastPhase) {
      store.lastPhase = phase;
      store.phaseSince = Date.now();
    }
    applyTheme();
    syncQuickControls();
    if (window.I18N) window.I18N.apply();   // 兜底:轮询渲染可能产生未翻译/混合态节点,每轮补一次
    if (window.I18N) {
      // 只在「设置里的语言」发生变化时同步，避免每次轮询把用户刚切的语言顶回去
      const setting = (store.settings || {}).locale || "auto";
      if (setting !== store.localeSetting) {
        store.localeSetting = setting;
        const want = window.I18N.resolve(setting);
        if (want !== window.I18N.locale) window.I18N.setLocale(want);
      }
    }
    renderHeader();
    if (store.page === "overview") renderOverview();
    if (store.page === "run") { renderRunAddresses(); updateRunLock(); }
    if (store.page === "chat") updateChatHeader();
    if (store.page === "settings" && !store.settingsFilled) fillSettings();
  }

  function renderAbout() {
    const set = (id, text) => { const el = $(id); if (el) el.textContent = text || "—"; };
    set("#about-app", store.launcherVersion ? "v" + store.launcherVersion : "—");
    set("#about-engine", store.engineVersion ? "Basalt " + store.engineVersion : "—");
    const py = store.pythonEnv || {};
    set("#about-python", py.version ? `${py.version}（${py.source || "自动"}）` : "—");
    set("#about-data", store.dataDir || "—");
  }

  function renderHeader() {
    const e = store.engine || {};
    const names = { idle: "未运行", starting: "加载中", ready: "启动中", loaded: "运行中", stopping: "停止中", error: "出错", external: "运行中" };
    const phase = e.phase || "idle";
    $("#top-state").innerHTML = `<span class="dot dot-${phase}"></span>${names[phase] || phase}`;
    const ver = store.engineVersion ? ` ${store.engineVersion}` : "";
    $("#top-engine").textContent = "Basalt" + ver;
    const brandVer = $("#brand-app-ver");
    if (brandVer) brandVer.textContent = store.launcherVersion || "—";
    renderAbout();
    $("#top-model").textContent = e.model || (store.modelMeta && store.modelMeta.name)
      || (store.settings.last_model ? store.settings.last_model.split("\\").pop().replace(/\.basalt$/i, "") : "未选择模型");
    const dot = $("#side-dot");
    dot.className = "dot dot-" + (phase === "external" ? "loaded" : phase);
    $("#side-status-main").textContent = names[phase] || phase;
    let sub = `Basalt${ver} · 等待启动`;
    if (phase === "loaded") sub = `Basalt${ver} · 端口 ${e.port}`;
    else if (phase === "starting" || phase === "ready") sub = `Basalt${ver} · 正在加载权重…`;
    else if (phase === "error") sub = (e.error || "启动失败").slice(0, 40);
    else if (phase === "external") sub = `Basalt${ver} · 端口 ${e.port}`;
    $("#side-status-sub").textContent = sub;
  }

  /* ---------------- 概览 ---------------- */
  /** 指令集标签：支持=绿色，不支持=灰色；AVX2 为 Basalt-Ada 必需。数据不变时不重写 DOM。 */
  function renderIsaTags(box, features) {
    if (!box) return;
    const list = features || [];
    const sig = list.map((f) => `${f.name}:${f.ok ? 1 : 0}:${f.required ? 1 : 0}`).join("|");
    if (box.dataset.sig === sig) return;
    box.dataset.sig = sig;
    box.innerHTML = list.map((f) => {
      const cls = `isa-tag ${f.ok ? "on" : "off"}${f.required ? " req" : ""}`;
      const tip = f.required
        ? `${f.name}：Basalt-Ada 运行必需指令集（${f.ok ? "支持" : "不支持"}）`
        : `${f.name}：${f.ok ? "支持" : "不支持"}`;
      return `<span class="${cls}" title="${escapeHtml(tip)}">${escapeHtml(f.name)}</span>`;
    }).join("");
  }

  function renderOverview() {
    const e = store.engine || {};
    const live = e.live || {};
    const last = live.last || {};
    const m = store.machine || {};
    const hwGpus = ((store.hw || {}).gpus || []).slice()
      .sort((a, b) => Number(a.index ?? 0) - Number(b.index ?? 0));
    const machineGpus = (m.gpus || []).slice()
      .sort((a, b) => Number(a.index ?? 0) - Number(b.index ?? 0));
    const gpus = hwGpus.length ? hwGpus : machineGpus;
    const phase = e.phase || "idle";
    const settings = store.settings || {};
    const port = e.port || settings.port || 8080;
    const ctx = live.context || {};

    // —— 引擎（Basalt）：版本、进程、端口、运行时长
    $("#ov-engine-name").textContent = "Basalt";
    $("#ov-engine-ver").textContent = store.engineVersion ? `v${store.engineVersion}` : "版本未知";
    const pid = e.pid ? `pid ${e.pid}` : "pid —";
    // 自己启动的引擎用启动器记录的时长；外部引擎才问 /v1/status
    const up = fmtUptime(e.uptime || live.uptime_s);
    let engineMeta;
    if (phase === "loaded") engineMeta = `运行中 · ${pid} · 端口 ${port} · 已运行 ${up}`;
    else if (phase === "starting" || phase === "ready") {
      const secs = store.phaseSince ? Math.round((Date.now() - store.phaseSince) / 1000) : 0;
      const prog = loadProgress();
      engineMeta = `加载权重中${prog ? ` · ${prog}` : ""} · ${pid} · 端口 ${port} · 已等待 ${secs} 秒`;
      if (secs > 180) engineMeta += "（偏久：看下面日志，内存/显存不足时会慢）";
    }
    else if (phase === "stopping") engineMeta = "正在停止…";
    else if (phase === "external") engineMeta = `运行中 · 端口 ${port}`
      + ((e.uptime || live.uptime_s) ? ` · 已运行 ${up}` : "");
    else if (phase === "error") engineMeta = `出错：${e.error || "启动失败"}`;
    else engineMeta = `未启动 · 默认端口 ${port} · ${settings.lan ? "已配置局域网访问" : "仅本机"}`;
    $("#ov-engine-meta").textContent = engineMeta;

    // —— 模型（Qwen）：体积、格式、上下文、量化、文件
    const meta = store.modelMeta || {};
    const modelName = e.model || meta.name || "";
    $("#ov-model").textContent = modelName || "未选择模型";
    const bits = [];
    if (modelName) {
      if (meta.exists) {
        if (meta.size) bits.push(fmtBytes(meta.size));
        if (meta.version) bits.push(`格式 v${meta.version}`);
        const ctxN = ctx.max_positions || settings.max_context;
        if (ctxN) bits.push(`上下文 ${Number(ctxN).toLocaleString()}`);
        if (settings.kv) bits.push(`KV ${settings.kv}`);
        if (settings.vision && settings.vision !== "off") bits.push(`视觉 ${settings.vision}`);
        bits.push(phase === "loaded" && e.model === modelName ? "已加载" : "未加载");
      } else {
        bits.push("文件不存在");
      }
    } else {
      bits.push("到「模型管理」导入 .basalt");
    }
    $("#ov-model-meta").textContent = bits.join(" · ");
    $("#ov-model-path").textContent = meta.path || "";

    const running = phase === "loaded" || phase === "ready" || phase === "starting" || phase === "external";
    $("#ov-start").disabled = running;
    $("#ov-stop").disabled = phase !== "loaded" && phase !== "ready";
    $("#ov-restart").disabled = !running;

    $("#ov-dec").textContent = last.decode_tps ? fmtNum(last.decode_tps, 0) : "—";
    $("#ov-dec-hint").textContent = last.decode_tps ? "最近一次请求" : "等待请求";
    $("#ov-pre").textContent = last.prompt_tps ? fmtNum(last.prompt_tps, 0) : "—";
    $("#ov-pre-foot").textContent = last.ttft_ms ? `预填充 ${fmtNum(last.ttft_ms, 0)} ms` : "—";
    const acc = last.drafts ? (last.drafts_ok / last.drafts) * 100 : null;
    $("#ov-acc").textContent = acc === null ? "—" : fmtNum(acc, 0);
    $("#ov-acc-unit").style.visibility = acc === null ? "hidden" : "visible";
    $("#ov-acc-foot").textContent = last.drafts ? `草稿 ${last.drafts_ok}/${last.drafts}` : "—";

    const isaFeats = ((store.hw || {}).cpu || {}).features || [];
    renderIsaTags($("#ov-cpu-flags"), isaFeats);
    const isaText = $("#ov-isa-text");
    if (isaText) {
      if (!isaFeats.length) {
        isaText.textContent = "—";
      } else {
        const okN = isaFeats.filter((f) => f.ok).length;
        const req = isaFeats.find((f) => f.required);
        isaText.textContent = req && !req.ok
          ? t("缺少 {name}（Basalt-Ada 必需）", { name: req.name })
          : t("{ok}/{n} 支持 · {name} 必需", { ok: okN, n: isaFeats.length, name: req ? req.name : "AVX2" });
      }
    }

    const vTotal = gpus.reduce((sum, g) => sum + (Number(g.vram_total_mib) || 0), 0);
    const vUsed = gpus.reduce((sum, g) => sum + (Number(g.vram_used_mib) || 0), 0);
    $("#ov-vram-text").textContent = vTotal
      ? `${Math.round(vUsed).toLocaleString()} / ${Math.round(vTotal).toLocaleString()} MiB`
        + (gpus.length > 1 ? t("· {n} 卡合计", { n: gpus.length }) : "")
      : "—";
    $("#ov-vram-bar").style.width = vTotal ? Math.min(100, (vUsed / vTotal) * 100) + "%" : "0%";
    const ramTotal = (live.ram && live.ram.total_gib) || (m.ram_total ? m.ram_total / 1024 ** 3 : 0);
    const ramUsed = (live.ram && live.ram.used_gib) || (m.ram_total ? (m.ram_total - m.ram_available) / 1024 ** 3 : 0);
    $("#ov-ram-text").textContent = ramTotal ? `${fmtNum(ramUsed, 1)} / ${fmtNum(ramTotal, 1)} GiB` : "—";
    $("#ov-ram-bar").style.width = ramTotal ? Math.min(100, (ramUsed / ramTotal) * 100) + "%" : "0%";
    // 概览页的逐卡 GPU 行与「显存」卡片信息重复（单卡时数字完全一样），已移除；
    // 显卡温度/功耗/占用率在「监测」页完整展示。
    drawSpark(e.samples || []);
    renderLogPreview();
    renderMachine();
  }

  /* ---------------- 热门 .basalt 模型（魔搭） ---------------- */
  /* ---------------- 模型直接下载 ---------------- */
  let mdlDlTimer = null;

  async function pollModelDownload() {
    if (mdlDlTimer) clearInterval(mdlDlTimer);
    const tick = async () => {
      let st = null;
      try { st = await api("/api/models/download/status"); } catch (e) { return; }
      const el = $("#mdl-dl-state");
      const cancel = $("#mdl-dl-cancel");
      const go = $("#mdl-dl-go");
      if (el) {
        if (st.total) {
          el.textContent = `${st.message || st.phase} ${((st.bytes / st.total) * 100).toFixed(1)}% · ${(st.bytes / 1e6).toFixed(1)}/${(st.total / 1e6).toFixed(1)} MB`;
        } else {
          el.textContent = (st.message || st.phase || "") + (st.bytes ? ` · ${(st.bytes / 1e6).toFixed(1)} MB` : "");
        }
      }
      if (cancel) cancel.hidden = !st.running;
      if (go) go.disabled = !!st.running;
      if (!st.running) {
        clearInterval(mdlDlTimer);
        mdlDlTimer = null;
        if (st.error) toast(st.error, true);
        if (st.phase === "done") {
          toast(st.message || "下载完成");
          await loadModels();
        }
      }
    };
    await tick();
    mdlDlTimer = setInterval(tick, 2000);
  }

  function bindModelDownload() {
    const go = $("#mdl-dl-go");
    if (!go || go.dataset.bound) return;
    go.dataset.bound = "1";
    go.addEventListener("click", async () => {
      const res = await api("/api/models/download", {
        repo: ($("#mdl-dl-repo") || {}).value || "",
        file: ($("#mdl-dl-file") || {}).value || "",
      });
      toast(res.message || res.error, !res.ok);
      if (res.ok) await pollModelDownload();
    });
    const cancel = $("#mdl-dl-cancel");
    if (cancel) cancel.addEventListener("click", async () => { await api("/api/models/download/cancel", {}); });
    pollModelDownload();
  }

  async function loadHot(force) {
    const data = await api("/api/hot-models" + (force ? "?refresh=1" : ""));
    store.hot = data;
    renderHot();
  }

  function renderHot() {
    const list = $("#hot-list");
    const state = $("#hot-state");
    const source = $("#hot-source");
    const note = $("#hot-note");
    if (!list) return;
    const data = store.hot || {};
    const requested = data.requested || data.source || "huggingface";
    source.textContent = requested === "modelscope" ? "魔搭" : "HuggingFace";

    const notes = [];
    if (data.note) notes.push(data.note);
    if (requested === "modelscope" && data.token_set === false) notes.push("还没填魔搭访问令牌，在「设置 → 模型榜单来源」里填一次");
    if (notes.length) {
      note.hidden = false;
      note.textContent = notes.join("；");
    } else {
      note.hidden = true;
    }

    if (!data.ok || data.reason === "error") {
      state.textContent = "拉取失败";
      list.innerHTML = `<div class="empty-sub">${escapeHtml(data.error || "接口暂时不可用，稍后再试")}</div>`;
      return;
    }

    const items = data.items || [];
    if (!items.length) {
      state.textContent = "没有结果";
      list.innerHTML = `<div class="empty-sub">这个来源上没搜到 .basalt 模型。</div>`;
      return;
    }

    state.textContent = data.cached ? "缓存" : "按下载量";
    list.innerHTML = items.map((it, i) => `
      <a class="hot-row" href="${escapeHtml(it.url)}" target="_blank" rel="noreferrer" title="${escapeHtml(it.id)}">
        <span class="hot-rank">${i + 1}</span>
        <span class="hot-main">
          <span class="hot-name">${escapeHtml(it.name)}</span>
          <span class="hot-sub">${escapeHtml(it.namespace)}${it.size ? " · " + fmtBytes(it.size) : ""}${it.hot ? " · 热门" : ""}</span>
        </span>
        <span class="hot-stat">↓ ${Number(it.downloads || 0).toLocaleString()} · ★ ${it.stars || 0}</span>
      </a>`).join("");
  }

  function drawSpark(samples) {
    const cv = $("#ov-spark");
    if (!cv || !cv.getContext) return;
    const dpr = window.devicePixelRatio || 1;
    const w = cv.clientWidth || 300, h = 56;
    cv.width = w * dpr; cv.height = h * dpr;
    const ctx = cv.getContext("2d");
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, w, h);
    const vals = samples.map((s) => s.v).filter((v) => v > 0).slice(-60);
    ctx.strokeStyle = cssVar("--line", "#e7dfd3");
    ctx.lineWidth = 1;
    for (let i = 1; i <= 2; i++) {
      const y = (h / 3) * i;
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
    }
    if (!vals.length) {
      ctx.fillStyle = cssVar("--muted-2", "#b3a89c");
      ctx.font = "11px system-ui";
      ctx.fillText(window.I18N ? window.I18N.t("还没有解码采样") : "还没有解码采样", 4, h / 2 + 4);
      return;
    }
    const max = Math.max(...vals, 1) * 1.15;
    const step = w / Math.max(vals.length - 1, 1);
    ctx.beginPath();
    vals.forEach((v, i) => {
      const x = i * step;
      const y = h - (v / max) * (h - 6) - 3;
      i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
    });
    ctx.strokeStyle = cssVar("--accent", "#4176e6");
    ctx.lineWidth = 1.8;
    ctx.lineJoin = "round";
    ctx.stroke();
    ctx.lineTo(w, h); ctx.lineTo(0, h); ctx.closePath();
    const grad = ctx.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, cssVar("--accent-soft", "rgba(65,118,230,.18)"));
    grad.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = grad;
    ctx.fill();
  }

  /* ---------------- 日志 ---------------- */
  async function pollLogs() {
    const data = await api(`/api/logs?after=${store.logCursor}`);
    if (!data || !data.ok) return;
    if (data.lines && data.lines.length) {
      store.logLines.push(...data.lines);
      if (store.logLines.length > 1200) store.logLines = store.logLines.slice(-900);
      store.logCursor = data.next;
      renderConsole();
      if (store.page === "overview") renderLogPreview();
    }
  }

  function renderConsole() {
    const el = $("#run-log");
    if (!el) return;
    if (!store.logLines.length) { el.textContent = "（启动后这里显示引擎输出）"; return; }
    const nearBottom = el.scrollTop + el.clientHeight >= el.scrollHeight - 60;
    el.innerHTML = store.logLines.slice(-600).map((line) => {
      const cls = line.kind && line.kind !== "out" ? ` class="l-${line.kind}"` : "";
      return `<span${cls}>${escapeHtml(line.text)}</span>`;
    }).join("\n");
    if (nearBottom) el.scrollTop = el.scrollHeight;
    const phase = (store.engine || {}).phase || "idle";
    $("#run-log-state").textContent = STATE_TEXT[phase] || phase;
  }

  function renderLogPreview() {
    const el = $("#ov-log");
    if (!el) return;
    const lines = store.logLines.slice(-10);
    el.textContent = lines.length ? lines.map((l) => l.text).join("\n") : "（暂无日志）";
  }

  function escapeHtml(text) {
    return String(text).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
  }

  function configLanUrl(port) {
    const ip = (store.ips && store.ips[0]) || "<本机IP>";
    return `http://${ip}:${port}/v1`;
  }

  /** 从最近的日志里找引擎的“loading model weights [====>   ] 13.4/19.6 GiB”进度。 */
  function loadProgress() {
    const lines = store.logLines.slice(-80);
    for (let i = lines.length - 1; i >= 0; i--) {
      const m = /loading model weights.*?\]\s*([\d.]+)\/([\d.]+)\s*GiB/.exec(lines[i].text || "");
      if (m) return `${m[1]} / ${m[2]} GiB`;
    }
    return "";
  }

  /* ---------------- 模型管理 ---------------- */
  async function loadModels() {
    const data = await api("/api/models");
    if (!data.ok) return;
    store.models = data.models || [];
    const body = $("#md-body");
    const empty = $("#md-empty");
    body.innerHTML = "";
    empty.hidden = store.models.length > 0;

    store.models.forEach((row) => {
      const tr = document.createElement("tr");
      const tags = row.valid
        ? `<span class="tag ok">v${row.version}</span>`
        : `<span class="tag bad">无效</span>`;
      tr.innerHTML = `
        <td><div class="name">${escapeHtml(row.name)}</div>${row.valid ? "" : `<div class="path" style="color:var(--fail)">${escapeHtml(row.error || "")}</div>`}</td>
        <td>${fmtBytes(row.size)}</td>
        <td>${tags}</td>
        <td><div class="path" title="${escapeHtml(row.path)}">${escapeHtml(row.path)}</div></td>
        <td class="right"><div class="row-actions">
          <button class="mini" data-act="use" data-id="${row.id}">在运行页使用</button>
          <button class="mini" data-act="reveal" data-path="${escapeHtml(row.path)}">打开位置</button>
          <button class="mini" data-act="remove" data-id="${row.id}">移除</button>
        </div></td>`;
      body.appendChild(tr);
    });

    body.querySelectorAll("button[data-act]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const act = btn.dataset.act;
        if (act === "use") {
          await useModel(btn.dataset.id);
        } else if (act === "reveal") {
          await api("/api/models/reveal", { path: btn.dataset.path });
        } else if (act === "remove") {
          if (!confirm("从列表移除这个模型？文件不会被删除。")) return;
          const res = await api("/api/models/remove", { id: btn.dataset.id, delete_file: false });
          toast(res.message || res.error, !res.ok);
          await loadModels();
        }
      });
    });
    fillRunModelOptions();
    if (store.page === "settings") fillAutoModelSelect(store.settings.auto_model || "");
  }

  async function persistCurrentModel(path) {
    if (!path) return;
    const res = await api("/api/settings", { settings: { last_model: path } });
    if (!res.ok) { toast(res.error || "切换模型失败", true); return; }
    store.settings = res.settings;
    renderHeader();
  }

  async function useModel(id) {
    const m = store.models.find((x) => x.id === id);
    if (!m) return;
    go("run");
    if (engineBusy()) {      // 运行中参数锁定，改了也不会保存
      toast("模型运行中，停止后才能在运行页切换模型");
      return;
    }
    const sel = $("#run-model");
    if (sel) sel.value = m.path;
    await persistCurrentModel(m.path);
    schedulePlan();
    toast(`已在运行页选择：${m.name}`);
  }

  async function importModel() {
    const picked = await api("/api/models/pick", { mode: "file" });
    if (!picked.ok) return;
    if (!picked.path) return;
    const res = await api("/api/models/import", { path: picked.path });
    toast(res.message || res.error, !res.ok);
    if (res.ok) { await loadModels(); await poll(); }
  }

  async function loadHarnessStatus() {
    const detect = $("#md-dsh-detect");
    const state = $("#md-dsh-state");
    const btn = $("#md-dsh-config");
    if (!detect || !state) return;
    let res;
    try {
      res = await api("/api/harness/status");
    } catch (e) {
      res = { ok: false };
    }
    if (!res || !res.ok) {
      detect.textContent = "检测失败";
      state.textContent = "读取 DeepSeek Harness 状态失败；仍可点「复制配置 YAML」手动粘贴。";
      if (btn) btn.disabled = false;
      return;
    }
    store.harness = res;
    if (!res.installed) {
      detect.textContent = "未检测到";
      if (btn) btn.disabled = true;
      state.textContent = `未检测到 DeepSeek Harness（${res.home} 与默认安装目录都不存在）；装好后重新进入本页，或点「复制配置 YAML」手动粘贴到 cordis.patch.yml。`;
      return;
    }
    if (btn) btn.disabled = false;
    detect.textContent = `已检测到 · profile ${res.profile}`;
    state.textContent = res.configured
      ? `已配置提供商 ${res.provider_id} · ${res.config_path}`
      : `尚未配置 · 将写入 ${res.config_path}`;
  }

  /* 4070 Ti Super 推荐参数：仅在本机硬件匹配时显示独立设置卡 */
  async function loadPresetEligibility() {
    const card = $("#preset-4070-card");
    if (!card) return;
    let res;
    try {
      res = await api("/api/preset/eligible");
    } catch (e) {
      res = { ok: false };
    }
    const ok = !!(res && res.ok && res.eligible);
    card.hidden = !ok;
    const hint = $("#preset-4070-match");
    if (hint) hint.textContent = ok ? (res.reason || "已匹配目标硬件") : "";
  }

  /* ---------------- 运行 ---------------- */
  /* ---------------- 运行页：引擎在跑时锁参数 ---------------- */
  const RUN_FIELDS = [
    "#run-model", "#run-port", "#run-ctx", "#run-kv", "#run-running", "#run-vision",
    "#run-ple", "#run-spec", "#run-cache", "#run-vram", "#run-ram", "#run-extra", "#run-lan",
    "#run-kvres", "#run-gpu-mode", "#run-peer-reserve", "#run-resident",
  ];
  const BUSY_PHASES = ["starting", "ready", "loaded", "stopping", "external"];

  function engineBusy() {
    return BUSY_PHASES.includes((store.engine || {}).phase || "idle");
  }

  function gpuListFromSpec(spec) {
    return String(spec || "").split(",").map((s) => s.trim())
      .filter((s, i, arr) => /^\d+$/.test(s) && arr.indexOf(s) === i)
      .sort((a, b) => Number(a) - Number(b));
  }

  function selectedGpuIds() {
    const inputs = $$("#run-gpus input[type=checkbox]");
    if (!inputs.length) return gpuListFromSpec((store.settings || {}).gpu || "0");
    return inputs.filter((x) => x.checked).map((x) => x.value)
      .sort((a, b) => Number(a) - Number(b));
  }

  /** 按检测到的显卡重建勾选项；force=true 时按已保存的 gpu 设置重新勾选 */
  function renderGpuPicker(force) {
    const box = $("#run-gpus");
    if (!box) return;
    const gpus = ((store.hw || {}).gpus || []).slice()
      .sort((a, b) => Number(a.index ?? 0) - Number(b.index ?? 0));
    const sig = gpus.map((g) => `${g.index}|${g.name}|${g.vram_total_mib}`).join(";");
    if (!force && sig === store.gpuPickerSig && box.querySelector("input")) {
      syncGpuMode();
      return;
    }
    store.gpuPickerSig = sig;
    if (!gpus.length) {
      box.innerHTML = '<span class="field-note">未检测到 NVIDIA 显卡（等待硬件检测…）</span>';
      return;
    }
    const chosen = new Set(gpuListFromSpec((store.settings || {}).gpu || "0"));
    box.innerHTML = "";
    gpus.forEach((g) => {
      const idx = String(g.index ?? 0);
      const label = document.createElement("label");
      const input = document.createElement("input");
      input.type = "checkbox";
      input.value = idx;
      input.checked = chosen.has(idx);
      const name = document.createElement("span");
      const vram = Math.round((Number(g.vram_total_mib) || 0) / 1024);
      name.textContent = `GPU ${idx} · ${g.name || "未知显卡"} · ${vram} GB`;
      label.append(input, name);
      box.append(label);
    });
    syncGpuMode();
  }

  function setGpuPicker(spec) {
    const chosen = new Set(gpuListFromSpec(spec || "0"));
    $$("#run-gpus input[type=checkbox]").forEach((el) => { el.checked = chosen.has(el.value); });
    syncGpuMode();
  }

  /** 多卡模式只在勾选 2 张及以上时可用；单卡时清空 gpu_mode，避免引擎报错 */
  function syncGpuMode() {
    const locked = engineBusy();
    const multi = selectedGpuIds().length > 1;
    const sel = $("#run-gpu-mode");
    if (sel) {
      if (!multi) sel.value = "";
      else if (!sel.value) sel.value = "peer";
      sel.disabled = locked || !multi;
    }
    const peer = $("#run-peer-reserve");
    if (peer) peer.disabled = locked || !multi || !sel || sel.value !== "peer";
    const resident = $("#run-resident");
    if (resident) resident.disabled = locked;
    $$("#run-gpus input[type=checkbox]").forEach((el) => { el.disabled = locked; });
  }

  function updateRunLock() {
    const locked = engineBusy();
    RUN_FIELDS.forEach((sel) => {
      const el = $(sel);
      if (el) el.disabled = locked;
    });
    const start = $("#run-start");
    if (start) start.disabled = locked;
    const badge = $("#run-saved");
    if (badge) {
      badge.textContent = locked
        ? "模型运行中 · 参数已锁定，停止后可改"
        : "改动会自动保存";
    }
    const hint = $("#run-lock-note");
    if (hint) hint.hidden = !locked;
    syncGpuMode();
  }

  function fillRunModelOptions() {
    const sel = $("#run-model");
    if (!sel) return;
    const current = store.settings.last_model || "";
    sel.innerHTML = "";
    const valid = store.models.filter((m) => m.valid || !m.exists ? true : false);
    if (!store.models.length) {
      sel.innerHTML = `<option value="">（还没有模型，请先导入）</option>`;
      return;
    }
    store.models.forEach((m) => {
      const opt = document.createElement("option");
      opt.value = m.path;
      opt.textContent = `${m.name}${m.valid ? "" : "（无效）"}`;
      if (m.path === current) opt.selected = true;
      sel.appendChild(opt);
    });
  }

  function fillRun() {
    fillRunModelOptions();
    const s = store.settings;
    $("#run-port").value = s.port ?? 8080;
    fillContextSelect($("#run-ctx"), s.max_context ?? 131072);
    $("#run-ctx-note").textContent = ctxNote($("#run-ctx").value);
    $("#run-kv").value = s.kv || "int8";
    $("#run-kvres").value = s.kv_resident || 0;
    $("#run-running").value = s.max_running ?? 1;
    $("#run-vision").value = s.vision || "dynamic";
    $("#run-ple").value = s.ple_io || "direct";
    $("#run-spec").value = s.spec ?? 8;
    $("#run-vram").value = s.vram_reserve_mib ?? 700;
    $("#run-ram").value = s.ram_reserve_mib ?? 2048;
    $("#run-cache").value = s.expert_cache || "auto";
    $("#run-extra").value = s.extra_args || "";
    $("#run-gpu-mode").value = s.gpu_mode || "";
    $("#run-peer-reserve").value = s.peer_reserve_mib ?? 0;
    $("#run-resident").value = s.resident_budget_gib ?? 0;
    renderGpuPicker(true);
    $("#run-lan").checked = !!s.lan;
    renderRunAddresses();
    renderConsole();
    updateRunLock();
    loadRunPlan();
  }

  function collectRunSettings() {
    const gpuIds = selectedGpuIds();
    const multiGpu = gpuIds.length > 1;
    return {
      port: Number($("#run-port").value) || 8080,
      max_context: Number($("#run-ctx").value) || 131072,
      kv: $("#run-kv").value,
      max_running: Number($("#run-running").value) || 1,
      kv_resident: Number($("#run-kvres").value) || 0,
      vision: $("#run-vision").value,
      ple_io: $("#run-ple").value,
      vram_reserve_mib: Number($("#run-vram").value) || 700,
      ram_reserve_mib: Number($("#run-ram").value) || 2048,
      expert_cache: ($("#run-cache").value || "").trim() || "auto",
      spec: Number($("#run-spec").value) || 0,
      extra_args: $("#run-extra").value || "",
      lan: $("#run-lan").checked,
      gpu: gpuIds.join(",") || "0",
      gpu_mode: multiGpu ? ($("#run-gpu-mode").value || "peer") : "",
      peer_reserve_mib: Number($("#run-peer-reserve").value) || 0,
      resident_budget_gib: Number($("#run-resident").value) || 0,
    };
  }

  function renderRunAddresses() {
    const e = store.engine || {};
    const s = store.settings;
    const port = e.port || s.port || 8080;
    const host = e.host || "127.0.0.1";
    $("#run-openai").textContent = `http://127.0.0.1:${port}/v1`;
    $("#run-api-port").textContent = String(port);
    $("#run-anthropic").textContent = `http://127.0.0.1:${port}/v1/messages`;
    $("#run-model-name").textContent = e.model || (s.last_model || "").split("\\").pop().replace(/\.basalt$/i, "") || "—";
    const lanOn = e.lan || s.lan;
    const urls = (e.lan_urls || []).length ? e.lan_urls : [configLanUrl(port)];
    $("#run-lan-url").textContent = lanOn ? urls.join("  ") : "（未开启）";
    // 显示「已保存」的 Key；引擎在跑时它可能还是启动时的旧值，不覆盖用户输入
    const key = s.api_key || e.api_key || "";
    const keyInput = $("#run-key");
    if (keyInput && document.activeElement !== keyInput && keyInput.value !== key) {
      keyInput.value = key;
    }
    const keyNote = $("#run-key-note");
    if (keyNote) {
      const stale = Boolean(e.api_key && s.api_key && e.api_key !== s.api_key);
      keyNote.hidden = !stale;
      keyNote.textContent = stale ? "引擎正在使用启动时的 Key，保存后重启引擎生效" : "";
    }
    $("#run-log-state").textContent = STATE_TEXT[e.phase || "idle"] || "";
  }

  async function startEngine() {
    let path = $("#run-model").value;
    if (!path) path = store.settings.last_model || "";
    if (!path) { toast("先到「模型管理」导入一个 .basalt", true); return; }
    // 只有停在「运行」页时才把表单值当作本轮参数，避免概览页的启动把表单默认值写回去
    let settings = store.settings;
    if (store.page === "run") settings = collectRunSettings();
    const saved = await api("/api/settings", { settings });
    if (saved.ok) store.settings = saved.settings;
    const phase = (store.engine || {}).phase;
    const running = phase === "loaded" || phase === "ready" || phase === "starting" || phase === "external";
    const res = running ? await api("/api/engine/restart", { path }) : await api("/api/engine/start", { path });
    toast(res.message || res.error, !res.ok);
    if (res.ok) { store.logLines = []; store.logCursor = 0; await poll(); }
  }

  async function stopEngine() {
    const res = await api("/api/engine/stop", {});
    toast(res.message || res.error, !res.ok);
    await poll();
  }

  async function restartEngine() {
    const path = $("#run-model").value || store.settings.last_model;
    const res = await api("/api/engine/restart", { path });
    toast(res.message || res.error, !res.ok);
    store.logLines = []; store.logCursor = 0;
    await poll();
  }

  /* ---------------- 对话（性能自测） ---------------- */
  /** 极简 Markdown：先转义再处理粗体/行内代码/标题行，够看就行。 */
  function mdLite(text) {
    return escapeHtml(text)
      .replace(/^#{1,6}\s+(.+)$/gm, '<div class="md-h">$1</div>')
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");
  }

  /** 对话内容放 sessionStorage：刷新窗口不丢上下文，关掉窗口自然清掉。 */
  function persistChat() {
    try {
      sessionStorage.setItem("basalt.chat", JSON.stringify({
        messages: store.chat.messages, decode: store.chat.decode, last: store.chat.last,
      }));
    } catch { /* 忽略 */ }
  }

  function restoreChat() {
    try {
      const raw = sessionStorage.getItem("basalt.chat");
      if (!raw) return;
      const saved = JSON.parse(raw);
      if (saved && Array.isArray(saved.messages)) {
        store.chat = {
          messages: saved.messages,
          decode: Array.isArray(saved.decode) ? saved.decode : [],
          last: saved.last || null,
          busy: false,
        };
      }
    } catch { /* 忽略 */ }
  }

  /** 采样参数的偏好记在 localStorage，刷新不用每次重设。 */
  function saveChatOpts() {
    try {
      localStorage.setItem("basalt.chatOpts", JSON.stringify({
        temp: $("#chat-temp").value,
        maxtok: $("#chat-maxtok").value,
        effort: $("#chat-effort").value,
      }));
    } catch { /* 忽略 */ }
  }

  function restoreChatOpts() {
    try {
      const raw = localStorage.getItem("basalt.chatOpts");
      if (!raw) return;
      const opts = JSON.parse(raw);
      if (opts.temp !== undefined) $("#chat-temp").value = opts.temp;
      if (opts.maxtok !== undefined) $("#chat-maxtok").value = opts.maxtok;
      if (opts.effort !== undefined) $("#chat-effort").value = opts.effort;
    } catch { /* 忽略 */ }
  }

  function updateChatHeader() {    const e = store.engine || {};
    const loaded = e.phase === "loaded";
    $("#chat-model").textContent = loaded ? `${e.model} · 端口 ${e.port}` : "引擎未运行";
    $("#chat-hint").textContent = loaded ? "每条回复下面给出引擎自己测的速度" : "引擎没在运行，先到「运行」启动模型";
    if (!store.chat.busy) $("#chat-send").disabled = !loaded;
  }

  function renderChatPage() {
    updateChatHeader();
    renderChat();
    renderChatStats();
    if ((store.engine || {}).phase === "loaded") $("#chat-text").focus();
  }

  function renderChat() {
    const log = $("#chat-log");
    if (!log) return;
    const messages = store.chat.messages;
    log.innerHTML = "";
    if (!messages.length) {
      log.innerHTML = `<div class="chat-empty">发一条消息试试。每条回复下面会写明首字延迟、解码速度、预填充速度和草稿命中率，下方的统计条是本次会话的汇总。</div>`;
      return;
    }
    messages.forEach((m) => {
      const div = document.createElement("div");
      div.className = "msg " + (m.role === "user" ? "user" : (m.error ? "err" : "bot"));
      if (m.role === "assistant" && !m.error) div.innerHTML = mdLite(m.content.trim());
      else div.textContent = m.content.trim();
      if (m.meta) {
        const meta = document.createElement("div");
        meta.className = "msg-meta";
        meta.textContent = m.meta;
        div.appendChild(meta);
      }
      log.appendChild(div);
    });
    log.scrollTop = log.scrollHeight;
  }

  function renderChatStats() {
    const strip = $("#chat-stats");
    if (!strip) return;
    const last = store.chat.last;
    if (!last) {
      strip.hidden = true;
      $("#chat-ctx").hidden = true;
      return;
    }
    strip.hidden = false;
    const t = last.timings || {};
    const u = last.usage || {};
    $("#cs-ttft").textContent = t.ttft_ms ? `${Math.round(t.ttft_ms)} ms` : "—";
    $("#cs-decode").textContent = t.decode_tps ? `${t.decode_tps.toFixed(0)} tok/s` : "—";
    $("#cs-prefill").textContent = t.prompt_tps ? `${Math.round(t.prompt_tps)} tok/s` : "—";
    $("#cs-draft").textContent = t.drafts ? `${Math.round((100 * t.drafts_ok) / t.drafts)}%（${t.drafts_ok}/${t.drafts}）` : "—";
    $("#cs-tokens").textContent = u.completion_tokens ? String(u.completion_tokens) : "—";
    const vals = store.chat.decode.filter((v) => v > 0);
    $("#cs-avg").textContent = vals.length
      ? `${(vals.reduce((a, b) => a + b, 0) / vals.length).toFixed(0)} / ${Math.max(...vals).toFixed(0)} tok/s`
      : "—";

    // 上下文用量：让“长对话”看得见
    const live = (store.engine || {}).live || {};
    const maxCtx = (live.context || {}).max_positions || store.settings.max_context || 131072;
    const used = (u.prompt_tokens || 0) + (u.completion_tokens || 0);
    const pct = maxCtx ? (used / maxCtx) * 100 : 0;
    const ctxEl = $("#chat-ctx");
    if (used) {
      ctxEl.hidden = false;
      ctxEl.innerHTML = `上下文 ${used.toLocaleString()} / ${Number(maxCtx).toLocaleString()}（${pct.toFixed(1)}%）`
        + (last.truncated ? ` · <span class="warn">⚠ 输出被 max_tokens 截断</span>` : "");
    } else {
      ctxEl.hidden = true;
    }
  }

  async function sendChat() {
    if (store.chat.busy) return;
    const text = $("#chat-text").value.trim();
    if (!text) return;
    const e = store.engine || {};
    if (e.phase !== "loaded") { toast("引擎没在运行，先到「运行」启动模型", true); return; }

    store.chat.messages.push({ role: "user", content: text });
    $("#chat-text").value = "";
    store.chat.busy = true;
    $("#chat-send").disabled = true;
    persistChat();
    renderChat();

    const log = $("#chat-log");
    const pending = document.createElement("div");
    pending.className = "msg bot pending";
    pending.textContent = "生成中…";
    log.appendChild(pending);
    log.scrollTop = log.scrollHeight;

    const body = {
      messages: store.chat.messages.filter((m) => !m.error).map((m) => ({ role: m.role, content: m.content })),
      max_tokens: Number($("#chat-maxtok").value) || 2048,
      temperature: Number($("#chat-temp").value),
      effort: $("#chat-effort").value,
    };
    try {
      const res = await api("/api/chat", body);
      pending.remove();
      if (!res.ok) {
        store.chat.messages.push({ role: "assistant", content: res.error || "请求失败", error: true });
        toast(res.error || "请求失败", true);
        return;
      }
      const t = res.timings || {};
      const u = res.usage || {};
      const meta = [
        t.ttft_ms ? `首字 ${Math.round(t.ttft_ms)} ms` : "",
        t.decode_tps ? `解码 ${t.decode_tps.toFixed(0)} tok/s` : "",
        t.prompt_tps ? `预填充 ${Math.round(t.prompt_tps)} tok/s` : "",
        u.prompt_tokens ? `输入 ${u.prompt_tokens}` : "",
        u.completion_tokens ? `输出 ${u.completion_tokens}` : "",
        res.seconds ? `总 ${res.seconds}s` : "",
        t.drafts ? `草稿 ${t.drafts_ok}/${t.drafts}` : "",
        res.truncated ? "⚠ 输出被 max_tokens 截断" : "",
      ].filter(Boolean).join(" · ");
      store.chat.messages.push({
        role: "assistant",
        content: res.text || "（这次只有思考内容，没有正文）",
        meta,
      });
      store.chat.last = res;
      if (res.truncated) {
        toast(`输出被 ${body.max_tokens} tokens 截断：把「最大输出」调大，或补一句「继续」`, true);
      }
      if (t.decode_tps) store.chat.decode.push(t.decode_tps);
      if (store.chat.decode.length > 50) store.chat.decode.shift();
    } catch (err) {
      pending.remove();
      store.chat.messages.push({ role: "assistant", content: "请求失败：" + err, error: true });
      toast("请求失败", true);
    } finally {
      store.chat.busy = false;
      $("#chat-send").disabled = (store.engine || {}).phase !== "loaded";
      persistChat();
      renderChat();
      renderChatStats();
    }
  }

  /* ---------------- 检测 ---------------- */
  /* ---------------- 占用预估（运行页顶部） ---------------- */
  const SEG_CLASSES = {
    gpu: ["seg-fixed", "seg-experts", "seg-kv", "seg-other"],
    ram: ["seg-ramexp", "seg-reserve", "seg-other"],
    disk: ["seg-experts", "seg-kv"],
  };
  let planTimer = null;

  function runPlanKnobs() {
    const gpuIds = selectedGpuIds();
    const multiGpu = gpuIds.length > 1;
    return {
      ctx: Number($("#run-ctx").value) || 131072,
      kv: $("#run-kv").value || "int8",
      max_running: Number($("#run-running").value) || 1,
      kv_resident: Number($("#run-kvres").value) || 0,
      vram_reserve_mib: Number($("#run-vram").value) || 700,
      ram_reserve_mib: Number($("#run-ram").value) || 2048,
      expert_cache: ($("#run-cache").value || "").trim() || "auto",
      gpu: gpuIds.join(",") || "0",
      gpu_mode: multiGpu ? ($("#run-gpu-mode").value || "peer") : "",
      peer_reserve_mib: Number($("#run-peer-reserve").value) || 0,
      resident_budget_gib: Number($("#run-resident").value) || 0,
    };
  }

  function schedulePlan() {
    if (planTimer) clearTimeout(planTimer);
    planTimer = setTimeout(() => { saveRunNow(); }, 700);
  }

  async function saveRunNow() {
    const s = store.settings || {};
    if (store.page !== "run" || !s.engine_dir) return;   // 还没拿到状态就先别写
    if (engineBusy()) return;                             // 运行中参数锁死，不写
    const badge = $("#run-saved");
    const settings = collectRunSettings();
    const res = await api("/api/settings", { settings });
    if (!res.ok) {
      if (badge) badge.textContent = "自动保存失败";
      toast(res.error || "自动保存失败", true);
      return;
    }
    store.settings = res.settings;
    if (badge) badge.textContent = "已自动保存 " + new Date().toLocaleTimeString("zh-CN", { hour12: false });
    await loadRunPlan();
  }

  async function loadRunPlan() {
    const model = $("#run-model").value || (store.settings || {}).last_model || "";
    if (!model) { $("#plan-summary").textContent = "先选一个模型"; return; }
    const query = new URLSearchParams({ model });
    Object.entries(runPlanKnobs()).forEach(([k, v]) => query.set(k, String(v)));
    const data = await api("/api/plan?" + query.toString());
    if (!data.ok) { toast(data.error || "规划失败", true); return; }
    if (!data.plan.ok) {
      store.plan = null;
      $("#plan-summary").textContent = data.plan.error || "读不到模型文件";
      return;
    }
    store.plan = data.plan;
    $("#plan-updated").textContent = new Date().toLocaleTimeString("zh-CN", { hour12: false });
    renderPlan();
    const note = $("#run-ctx-note");
    if (note) note.textContent = ctxNote($("#run-ctx").value);
  }

  function renderPlan() {
    const p = store.plan;
    if (!p) return;
    const m = p.model;
    $("#plan-summary").textContent =
      `${m.name} · ${m.size_gib} GiB（常驻权重 ${m.fixed_gib} GiB · 专家 ${m.experts_gib} GiB = `
      + `${m.expert_count} 个 × ${m.per_expert_mib} MiB · 文件侧 n-gram 表 ${m.ple_gib} GiB）`;

    const cards = p.cards || [];
    const gpuName = ((store.hw || {}).gpus || [])[0];
    const gpuCount = Number((p.hw || {}).gpu_count) || 1;
    const gpuLabel = $("#plan-gpu-label");
    if (gpuLabel) {
      gpuLabel.textContent = gpuCount > 1
        ? `显卡 × ${gpuCount}（${(p.hw || {}).gpu_mode || "peer"}）`
        : "显卡";
    }
    const cardNames = [...new Set(cards.map((c) => c.name).filter(Boolean))];
    $("#plan-gpu-name").textContent = cards.length > 1
      ? (cardNames.length === 1 ? `${cardNames[0]} × ${cards.length}` : cardNames.join(" + "))
      : ((cards[0] && cards[0].name) || (gpuName && gpuName.name) || "GPU");

    p.tiers.forEach((tier) => {
      const total = tier.total_gib || tier.used_gib || 1;
      const bar = $(`#tier-${tier.key}-bar`);
      const partsBox = $(`#tier-${tier.key}-parts`);
      const num = $(`#tier-${tier.key}-num`);
      num.textContent = tier.total_gib
        ? `${tier.used_gib.toFixed(2)} / ${tier.total_gib.toFixed(1)} GiB`
        : `${tier.used_gib.toFixed(2)} GiB`;
      if (tier.key === "disk") num.textContent += "（不占内存/显存）";
      const classes = SEG_CLASSES[tier.key] || [];
      bar.innerHTML = tier.parts.map((part, i) => {
        const pct = Math.max(0, Math.min(100, (part.gib / total) * 100));
        if (pct < 0.3) return "";
        return `<i class="${classes[i] || "seg-other"}" style="width:${pct}%" title="${escapeHtml(part.label)}"></i>`;
      }).join("");
      partsBox.innerHTML = tier.parts
        .filter((part) => part.gib > 0.004)
        .map((part) => {
          const idx = tier.parts.indexOf(part);
          const cls = classes[idx] || "seg-other";
          return `<span><em class="${cls}"></em>${escapeHtml(part.label)} · ${part.gib.toFixed(2)} GiB</span>`;
        }).join("")
        + (tier.note ? `<span class="tier-note">${escapeHtml(tier.note)}</span>` : "");
    });

    const cardBox = $("#tier-gpu-cards");
    if (cardBox) {
      if (cards.length > 1) {
        cardBox.hidden = false;
        cardBox.innerHTML = cards.map((c) => {
          const used = (c.used_gib === null || c.used_gib === undefined)
            ? `${Number(c.total_gib || 0).toFixed(1)} GiB`
            : `${Number(c.used_gib).toFixed(1)} / ${Number(c.total_gib).toFixed(1)} GiB`;
          const role = c.role_label || (c.role === "main" ? "主卡" : c.role) || "";
          return `<div class="gpu-card-row"><span class="gpu-card-name">GPU ${escapeHtml(String(c.index))}`
            + ` · ${escapeHtml(role)} · ${escapeHtml(c.name || "GPU")}</span><b>${escapeHtml(used)}</b></div>`;
        }).join("");
      } else {
        cardBox.hidden = true;
        cardBox.innerHTML = "";
      }
    }

    const v = p.verdict;
    const box = $("#plan-verdict");
    box.hidden = false;
    box.className = "plan-verdict " + v.level;
    box.innerHTML = `<b>${escapeHtml(v.title)}</b><div>${escapeHtml(v.message)}</div>`
      + (v.tips && v.tips.length
        ? `<ul>${v.tips.map((tip) => `<li>${escapeHtml(tip)}</li>`).join("")}</ul>` : "");
  }

  /* ---------------- 监测（硬件 + 引擎） ---------------- */
  let monitorTimer = null;
  const ensHistory = [];
  /* 六个硬件指标的折线图历史（后台每 3 秒采一次，切到监测页就有曲线） */
  const hwHistory = { cpu: [], mem: [], cpufreq: [], diskio: [], net: [], power: [], gpu: [], vram: [], pcie: [], gpuById: {} };

  // 温度单位:false=摄氏,true=华氏(localStorage 记忆)
  let tempUnitF = false;
  try { tempUnitF = localStorage.getItem("basalt.tempUnitF") === "1"; } catch (e) { /* 隐私模式等忽略 */ }

  // GPU 三项温度的前端会话峰值(兜底跟踪;后端遥测峰值字段在启动器重启后优先)
  const hwTempPeaks = { core: 0, hotspot: 0, mem: 0 };
  // 温度数字自适应:窗口变窄放不下时逐级缩小字号(配合 CSS white-space:nowrap,避免换行)
  function fitTempValues() {
    document.querySelectorAll("#hw-temp-card .temp-grid .power-box").forEach((box) => {
      const mv = box.querySelector(".meter-value");
      const b = mv && mv.querySelector("b");
      if (!mv || !b) return;
      const boxCS = getComputedStyle(box);
      const avail = box.clientWidth - parseFloat(boxCS.paddingLeft) - parseFloat(boxCS.paddingRight);
      if (!(avail > 0)) return; // 卡片不可见
      b.style.fontSize = "";
      let size = parseFloat(getComputedStyle(b).fontSize) || 24;
      b.style.fontSize = size + "px";
      let guard = 0;
      while (guard < 24 && mv.scrollWidth > avail && size > 13) {
        size -= 1;
        b.style.fontSize = size + "px";
        guard += 1;
      }
    });
  }
  window.addEventListener("resize", fitTempValues);

  // 常见桌面 CPU 额定功率(TDP,PBP,瓦)——与 telemetry._CPU_TDP_W 保持一致;
  // 查不到返回 0,此时 CPU 功耗盒回退显示会话观测峰值。
  const CPU_TDP_W = {
    "i5-10400": 65, "i5-10400F": 65,
    "i7-10700": 65, "i7-10700F": 65, "i7-10700K": 125, "i7-10700KF": 125,
    "i9-10900": 65, "i9-10900K": 125, "i9-10900KF": 125,
    "i5-11400": 65, "i5-11400F": 65,
    "i7-11700": 65, "i7-11700F": 65, "i7-11700K": 125, "i7-11700KF": 125,
    "i9-11900": 65, "i9-11900K": 125, "i9-11900KF": 125,
    "i5-12400": 65, "i5-12400F": 65,
    "i5-12600K": 125, "i5-12600KF": 125,
    "i7-12700": 65, "i7-12700F": 65, "i7-12700K": 125, "i7-12700KF": 125,
    "i9-12900K": 125, "i9-12900KF": 125,
    "i5-13400": 65, "i5-13400F": 65,
    "i5-13600K": 125, "i5-13600KF": 125,
    "i7-13700": 65, "i7-13700F": 65, "i7-13700K": 125, "i7-13700KF": 125,
    "i9-13900K": 125, "i9-13900KF": 125,
    "i5-14400": 65, "i5-14400F": 65,
    "i5-14600K": 125, "i5-14600KF": 125,
    "i7-14700": 65, "i7-14700F": 65, "i7-14700K": 125, "i7-14700KF": 125,
    "i9-14900K": 125, "i9-14900KF": 125,
    "Ryzen 5 5500": 65, "Ryzen 5 5600": 65, "Ryzen 5 5600X": 65,
    "Ryzen 7 5700X": 65, "Ryzen 7 5800X": 105, "Ryzen 7 5800X3D": 105,
    "Ryzen 9 5900X": 65, "Ryzen 9 5950X": 105,
    "Ryzen 5 7600X": 105, "Ryzen 7 7700X": 105, "Ryzen 7 7800X3D": 120,
    "Ryzen 9 7900X": 170, "Ryzen 9 7950X": 170,
    "Ryzen 5 9600X": 65, "Ryzen 7 9800X3D": 120, "Ryzen 9 9950X": 170,
  };
  function cpuTdpW(name) {
    const s = String(name || "");
    let m = s.match(/i[3579]-\d{4,5}(?:KF|KS|K|F|S|T|TF)?/);
    if (m && CPU_TDP_W[m[0]]) return CPU_TDP_W[m[0]];
    m = s.match(/Ryzen\s+\d\s+\d{4}\w*/);
    if (m && CPU_TDP_W[m[0]]) return CPU_TDP_W[m[0]];
    return 0;
  }
  let hwSampleAt = 0;
  const HW_SAMPLES = 120;

  function pushSample(key, value) {
    const arr = hwHistory[key];
    arr.push(Number.isFinite(value) ? value : 0);
    while (arr.length > HW_SAMPLES) arr.shift();
  }

  const HW_GPU_COLORS = ["--accent", "--warn", "--ok", "--seg-ram"];

  function gpuChartColor(i) {
    return cssVar(HW_GPU_COLORS[i % HW_GPU_COLORS.length], "#4176e6");
  }

  function gpuHistory(id) {
    const key = String(id);
    if (!hwHistory.gpuById[key]) hwHistory.gpuById[key] = { load: [], vram: [], clock: [] };
    return hwHistory.gpuById[key];
  }

  function sampleHw(hw) {
    if (!hw) return;
    const now = Date.now();
    if (now - hwSampleAt < 900) return;
    hwSampleAt = now;
    pushSample("cpu", Number((hw.cpu || {}).usage) || 0);
    pushSample("cpufreq", Number((hw.cpu || {}).freq_mhz) || 0);
    pushSample("mem", Number((hw.memory || {}).percent) || 0);
    const disk = hw.disk || {};
    pushSample("diskio", (Number(disk.read_mbps) || 0) + (Number(disk.write_mbps) || 0));
    const net = hw.net || {};
    pushSample("net", (Number(net.down_mbps) || 0) + (Number(net.up_mbps) || 0));
    pushSample("power", Number((hw.power || {}).total_w) || 0);
    const gpus = (hw.gpus || []).slice()
      .sort((a, b) => Number(a.index ?? 0) - Number(b.index ?? 0));
    const seen = new Set();
    gpus.forEach((g, i) => {
      const key = String(g.index ?? i);
      seen.add(key);
      const h = gpuHistory(key);
      h.load.push(Math.max(0, Math.min(100, Number(g.util) || 0)));
      h.vram.push((Number(g.vram_used_mib) || 0) / 1024);
      h.clock.push(Number(g.clock_mhz) || 0);
      while (h.load.length > HW_SAMPLES) h.load.shift();
      while (h.vram.length > HW_SAMPLES) h.vram.shift();
      while (h.clock.length > HW_SAMPLES) h.clock.shift();
    });
    Object.keys(hwHistory.gpuById).forEach((k) => {
      if (!seen.has(k)) delete hwHistory.gpuById[k];
    });
    // PCIe 链路速率（理论单向带宽 GB/s）：折线图展示空闲省电降速/负载恢复的链路速率变化
    const g0 = gpus[0];
    if (g0 && Number(g0.pcie_gen) > 0 && Number(g0.pcie_width) > 0) {
      pushSample("pcie", pcieBW(Number(g0.pcie_gen), Number(g0.pcie_width)));
    }
  }

  /* CPU 传感器提示：区分「没提权 / 没装 PawnIO / 真没传感器」三种情况 */
  function cpuTempHint(cs) {
    if (!cs || cs.pending) return "正在检测 CPU 温度传感器…";
    if (!cs.elevated) return "需以管理员身份运行启动器（点卡片里的「以管理员身份重启」）";
    if (cs.driver === false) return "需安装 PawnIO 驱动（点卡片里的「安装 PawnIO 驱动」）后再以管理员身份运行";
    return "未检测到 CPU 温度传感器";
  }

  function cpuPowerHint(cs) {
    if (!cs || cs.pending) return "正在检测…";
    if (!cs.elevated) return "需管理员权限（点「以管理员身份重启」自动提权）";
    if (cs.driver === false) return "需安装 PawnIO 驱动（点「安装 PawnIO 驱动」）";
    return "未检测到传感器";
  }

  function tempColor(temp, limits) {
    const v = Number(temp);
    if (!Number.isFinite(v)) return "";
    const warnAt = (limits && limits.warn) || 80;
    const failAt = (limits && limits.fail) || 90;
    if (v >= failAt) return cssVar("--fail", "#ef4444");
    if (v >= warnAt) return cssVar("--warn", "#f59e0b");
    return cssVar("--ok", "#22c55e");
  }

  // PCIe 链路：每通道传输速率（GT/s）与理论单向带宽（GB/s，含 8b/10b 或 128b/130b 编码开销）
  function pcieGTs(gen) {
    const table = { 1: 2.5, 2: 5, 3: 8, 4: 16, 5: 32, 6: 64 };
    return table[Number(gen)] || 0;
  }

  function pcieLaneGBps(gen) {
    const table = { 1: 0.25, 2: 0.5, 3: 0.985, 4: 1.969, 5: 3.938, 6: 8.0 };
    return table[Number(gen)] || 0;
  }

  function pcieBW(gen, width) {
    const lane = pcieLaneGBps(gen);
    const w = Number(width) || 0;
    return lane > 0 && w > 0 ? lane * w : 0;
  }

  // DDR 代数的速度回退推断：DDR5 的 JEDEC 起步 4800 MT/s，DDR4 至多 ~4600；
  // 后端提供 memory.ddr（插槽丝印名优先）时以后端为准。
  function ddrFromSpeed(modules) {
    const speeds = (modules || []).map((m) => Number(m.speed) || 0).filter((v) => v > 0);
    if (!speeds.length) return "";
    const s = Math.max(...speeds);
    if (s >= 4800) return "DDR5";
    if (s <= 4600) return "DDR4";
    return "";
  }

  async function refreshHw() {
    const hw = await api("/api/hw");
    if (!hw || !hw.ok) return;
    store.hw = hw;
    (hw.gpus || []).forEach((g) => {
      [["temp_c", "core"], ["hotspot_c", "hotspot"], ["mem_temp_c", "mem"]].forEach(([key, field]) => {
        const v = Number(g[key]);
        if (Number.isFinite(v) && v > hwTempPeaks[field]) hwTempPeaks[field] = v;
      });
    });
    sampleHw(hw);
    if (store.page === "overview") renderOverview();
    if (store.page === "monitor") renderMonitor();
    if (store.page === "run") renderGpuPicker(false);
  }

  function startMonitorLoop() {
    stopMonitorLoop();
    loadMonitor();
    monitorTimer = setInterval(() => {
      if (!document.hidden && store.page === "monitor") loadMonitor();
    }, 2000);
  }

  function stopMonitorLoop() {
    if (monitorTimer) clearInterval(monitorTimer);
    monitorTimer = null;
  }

  async function loadMonitor() {
    if (!store.hw) await refreshHw();
    const ens = await api("/api/engine-stats");
    if (ens && ens.ok) {
      store.ens = ens;
      const tps = (ens.metrics || {}).decode_tps || 0;
      if (tps > 0) {
        ensHistory.push(tps);
        if (ensHistory.length > 60) ensHistory.shift();
      }
    }
    renderMonitor();
  }

  /** 取翻译并替换 {name} 占位符 */
  function t(key, vars) {
    let out = key;
    try {
      if (window.I18N && typeof window.I18N.t === "function") {
        out = window.I18N.t(key) || key;
      }
    } catch (e) {
      out = key;
    }
    if (vars) {
      Object.keys(vars).forEach((name) => {
        out = out.split("{" + name + "}").join(String(vars[name]));
      });
    }
    return out;
  }

  /* ---------------- 监测页：说明文字改为悬停查看 ---------------- */
  let hwTipEl = null;
  let hwTipCard = null;

  function hwTipFoot(card) {
    if (!card) return null;
    for (const el of card.children) {
      if (el.classList && el.classList.contains("meter-foot")) return el;
    }
    return null;
  }

  function hideHwTip() {
    if (hwTipEl) hwTipEl.classList.remove("show");
    if (hwTipCard) hwTipCard.classList.remove("tip-open");
    hwTipCard = null;
  }

  function showHwTip(card) {
    const foot = hwTipFoot(card);
    if (!foot) return;
    const text = String(foot.textContent || "").trim();
    if (!text || text === "—") return;
    if (!hwTipEl) {
      hwTipEl = document.createElement("div");
      hwTipEl.className = "hw-tip-pop";
      hwTipEl.setAttribute("role", "tooltip");
      document.body.appendChild(hwTipEl);
    }
    hwTipCard = card;
    hwTipEl.textContent = text;
    hwTipEl.classList.add("show");
    card.classList.add("tip-open");

    // 先归零再测量，避免上一次的位置影响尺寸
    hwTipEl.style.left = "0px";
    hwTipEl.style.top = "0px";
    const tw = hwTipEl.offsetWidth;
    const th = hwTipEl.offsetHeight;
    const r = card.getBoundingClientRect();
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const left = Math.min(Math.max(8, r.left + 10), Math.max(8, vw - tw - 10));
    const below = r.bottom + 8;
    let top = below + th <= vh - 8 ? below : r.top - th - 8;
    top = Math.max(8, Math.min(top, vh - th - 8));
    hwTipEl.style.left = `${left}px`;
    hwTipEl.style.top = `${top}px`;
  }

  /* 传感器条件不足（非管理员 / 缺 PawnIO 驱动）时，在温度与功耗卡片里给就地操作。
     Windows 不允许静默提权：点按钮走系统 UAC 弹窗，同意后启动器以管理员身份重启。
     PawnIO 驱动：官方安装程序已内置在 vendor/pawnio，点按钮提权静默安装并轮询结果。 */
  let hwFixSig = "";
  let hwFixBusy = false;
  let hwElevatePending = false;
  let hwPawnioBusy = false;
  let hwPawnioTimer = null;

  function hwFixActionsHtml(cs) {
    if (!cs || cs.pending) return "";
    const needElevate = cs.elevated === false;
    const needPawnio = cs.driver === false;
    if (!needElevate && !needPawnio) return "";
    const busy = hwFixBusy || hwElevatePending;
    const parts = [];
    if (needElevate) {
      const label = busy
        ? t(hwElevatePending ? "等待管理员授权…" : "正在请求管理员权限…")
        : t("以管理员身份重启");
      parts.push(`<button class="btn small hw-fix-elevate" type="button"${busy ? " disabled" : ""}>${escapeHtml(label)}</button>`);
    }
    if (needPawnio) {
      const pLabel = hwPawnioBusy ? t("正在安装 PawnIO 驱动…") : t("安装 PawnIO 驱动");
      parts.push(`<button class="btn small ghost hw-fix-pawnio" type="button"${hwPawnioBusy ? " disabled" : ""}>${escapeHtml(pLabel)}</button>`);
    }
    parts.push(`<span class="hw-fix-tip">${escapeHtml(t("CPU 核心温度与封装功耗需要管理员权限 + PawnIO 驱动"))}</span>`);
    return parts.join("");
  }

  function renderHwFix() {
    const cs = ((store.hw || {}).cpu_sensors) || {};
    const html = hwFixActionsHtml(cs);
    if (html === hwFixSig) return;
    hwFixSig = html;
    ["#hw-temp-fix", "#hw-power-fix"].forEach((sel) => {
      const box = $(sel);
      if (!box) return;
      box.innerHTML = html;
      box.hidden = !html;
    });
  }

  async function requestElevate() {
    if (hwFixBusy || hwElevatePending) return;
    hwFixBusy = true;
    hwFixSig = "";
    renderHwFix();
    let res = null;
    try {
      res = await api("/api/elevate", {});
    } catch (err) {
      // 请求已送达但旧实例随后退出时，fetch 可能直接断掉：按已发出处理
      res = { ok: true, message: "已发出管理员授权请求：若没有出现系统弹窗，请刷新页面重试" };
    }
    hwFixBusy = false;
    hwFixSig = "";
    if (res && res.ok) {
      hwElevatePending = true;
      toast(res.message || "已请求管理员权限，请在系统弹窗中点击「是」");
      renderHwFix();
      return;
    }
    hwElevatePending = false;
    renderHwFix();
    toast((res && (res.error || res.message)) || "请求管理员权限失败", true);
  }

  async function openPawnioDownload() {
    const res = await api("/api/elevate/pawnio", {});
    if (res && res.ok) toast(t("已在浏览器打开 PawnIO 下载页"));
    else toast((res && res.error) || "打开 PawnIO 下载页失败", true);
  }

  function setPawnioBusy(busy) {
    hwPawnioBusy = !!busy;
    hwFixSig = "";
    renderHwFix();
  }

  function stopPawnioPoll() {
    if (hwPawnioTimer) clearTimeout(hwPawnioTimer);
    hwPawnioTimer = null;
  }

  async function pollPawnioInstall() {
    stopPawnioPoll();
    let res = null;
    try {
      res = await api("/api/elevate/pawnio/status");
    } catch (err) {
      res = null;
    }
    if (!res || !res.ok) {
      hwPawnioTimer = setTimeout(pollPawnioInstall, 1500);
      return;
    }
    const st = res.state || "idle";
    if (st === "installing") {
      hwPawnioTimer = setTimeout(pollPawnioInstall, 800);
      return;
    }
    if (st === "installed" || st === "reboot") {
      setPawnioBusy(false);
      if (st === "installed") toast(t("PawnIO 驱动已安装"));
      else toast(t("PawnIO 已安装，需重启 Windows 后生效"));
      try { await refreshHw(); } catch (err) { /* 下一轮轮询会再刷 */ }
      hwFixSig = "";
      renderHwFix();
      // LHM 重载与首次采样要几秒，再刷新一次让读数与按钮状态稳定
      setTimeout(() => { refreshHw().then(renderHwFix).catch(() => {}); }, 2600);
      return;
    }
    setPawnioBusy(false);
    if (st === "cancelled") toast(t("已取消 PawnIO 驱动安装（未同意 UAC 弹窗）"), true);
    else if (st === "error") toast(res.message || t("PawnIO 驱动安装失败"), true);
  }

  async function installPawnio() {
    if (hwPawnioBusy) return;
    setPawnioBusy(true);
    let res = null;
    try {
      res = await api("/api/elevate/pawnio/install", {});
    } catch (err) {
      res = { ok: false, error: "请求安装 PawnIO 驱动失败" };
    }
    if (res && res.ok) {
      if (res.state !== "installed") toast(t("正在安装 PawnIO 驱动…如出现系统弹窗请点「是」"));
      stopPawnioPoll();
      hwPawnioTimer = setTimeout(pollPawnioInstall, res.state === "installed" ? 200 : 600);
      return;
    }
    setPawnioBusy(false);
    if (res && res.fallback) {
      toast(t("内置安装程序不可用，已改为打开下载页"), true);
      openPawnioDownload();
      return;
    }
    toast((res && (res.error || res.message)) || "PawnIO 驱动安装失败", true);
  }

  function ensureHwTips() {
    const page = $("#page-monitor");
    if (!page) return;
    if (page.dataset.fixBound !== "1") {
      page.dataset.fixBound = "1";
      page.addEventListener("click", (ev) => {
        const btn = ev.target && ev.target.closest
          ? ev.target.closest(".hw-fix-elevate, .hw-fix-pawnio") : null;
        if (!btn) return;
        if (btn.classList.contains("hw-fix-elevate")) requestElevate();
        else installPawnio();
      });
    }
    page.querySelectorAll(".card.meter").forEach((card) => {
      if (card.dataset.tipBound === "1") return;
      if (!hwTipFoot(card)) return;
      card.dataset.tipBound = "1";
      card.classList.add("has-tip");
      card.addEventListener("mouseenter", () => showHwTip(card));
      card.addEventListener("mouseleave", hideHwTip);
    });
  }

  function renderMonitor() {
    ensureHwTips();
    const hw = store.hw || {};
    const cpu = hw.cpu || {};
    const mem = hw.memory || {};
    const disk = hw.disk || {};
    const net = hw.net || {};
    const gpus = (hw.gpus || []).slice()
      .sort((a, b) => Number(a.index ?? 0) - Number(b.index ?? 0));

    const power = hw.power || {};
    const cs = hw.cpu_sensors || {};
    if ($("#hw-power-card")) {
      const gpuAvail = power.gpu_available !== undefined ? !!power.gpu_available : !!power.available;
      const cpuAvail = power.cpu_available === true;
      const gpuW = Number(gpuAvail ? (power.gpu_w ?? power.total_w) : 0) || 0;
      const cpuW = Number(cpuAvail ? power.cpu_w : 0) || 0;
      const pwTotal = Number(power.total_w) || 0;
      const pwLimit = Number(power.limit_w) || 0;
      const pwKwh = Number(power.kwh) || 0;
      const gpuLimitW = Number(power.gpu_limit_w) || pwLimit || 0;
      $("#hw-power").textContent = gpuAvail
        ? (gpuLimitW > 0
            ? fmtNum(gpuW, gpuW >= 100 ? 0 : 1) + " / " + fmtNum(gpuLimitW, 0)
            : (gpuW >= 100 ? fmtNum(gpuW, 0) : fmtNum(gpuW, 1)))
        : "—";
      if ($("#hw-power-cpu")) {
        const cpuLimitW = Number(power.cpu_limit_w) || cpuTdpW(cpu.name) || 0;
        const cpuPeakW = Number(cs.power_peak_w) || 0;
        const cpuMaxW = cpuLimitW > 0 ? cpuLimitW : cpuPeakW;
        $("#hw-power-cpu").textContent = cpuAvail
          ? (cpuMaxW > 0
              ? fmtNum(cpuW, cpuW >= 100 ? 0 : 1) + " / " + fmtNum(cpuMaxW, cpuMaxW >= 100 ? 0 : 1)
              : (cpuW >= 100 ? fmtNum(cpuW, 0) : fmtNum(cpuW, 1)))
          : "—";
        $("#hw-power-cpu").style.color = cpuAvail ? "" : "var(--muted)";
      }
      $("#hw-power-kwh").textContent = power.available ? (pwKwh >= 0.1 ? pwKwh.toFixed(3) : pwKwh.toFixed(4)) : "0.000";
      if (power.available) {
        $("#hw-power-bar").style.width = Math.min(100, (gpuAvail && pwLimit > 0 ? (gpuW / pwLimit) * 100 : 0)) + "%";
        const parts = [];
        if (gpuAvail) parts.push(`GPU ${fmtNum(gpuW, 1)} W`);
        if (cpuAvail) parts.push(`CPU ${fmtNum(cpuW, 1)} W`);
        parts.push(`合计 ${fmtNum(pwTotal, 1)} W`);
        parts.push(`峰值 ${fmtNum(power.peak_w, 1)} W`);
        parts.push(`累计 ${fmtNum(power.wh, 2)} Wh`);
        parts.push(`自监测起 ${Math.floor((Number(power.elapsed_s) || 0) / 60)} 分钟`);
        // 右上角改为 GPU 风扇转速实时百分比(功率上限已在显卡功耗盒内以「当前 / 上限」显示)
        // 含 0%(风扇停转是真实读数);仅当字段缺失/无效时排除
        const fanVals = gpus.map((g) => g.fan_pct)
          .filter((v) => v !== null && v !== undefined && Number.isFinite(Number(v)))
          .map(Number);
        let meta = "";
        if (fanVals.length) {
          const fanAvg = fanVals.reduce((a, b) => a + b, 0) / fanVals.length;
          meta = gpus.length > 1
            ? "GPU 风扇均 " + fmtNum(fanAvg, 0) + "%"
            : "GPU 风扇 " + fmtNum(fanVals[0], 0) + "%";
        } else if (gpuAvail) {
          meta = "GPU 风扇 —";
        } else if (cpuAvail) {
          meta = "CPU " + fmtNum(cpuW, 0) + " W";
        } else {
          meta = "实时采样中";
        }
        $("#hw-power-meta").textContent = meta;
        let foot = parts.join(" · ");
        foot += "。按采样时间积分，统计 GPU 与 CPU 封装功耗（CPU Package），不含主板/风扇/电源损耗。";
        if (!cpuAvail) foot += ` CPU 功耗不可用：${cpuPowerHint(cs)}。`;
        const cardText = (power.cards || []).map((c) => `GPU ${c.index} ${fmtNum(c.power_w, 1)} W`).join(" · ");
        if (cardText && (power.cards || []).length > 1) foot += ` ${cardText}。`;
        $("#hw-power-foot").textContent = foot;
      } else {
        $("#hw-power").textContent = "—";
        if ($("#hw-power-cpu")) $("#hw-power-cpu").textContent = "—";
        $("#hw-power-kwh").textContent = "0.000";
        $("#hw-power-bar").style.width = "0%";
        $("#hw-power-meta").textContent = "未检测到功耗传感器";
        $("#hw-power-foot").textContent =
          `未检测到 GPU 功耗（需要 NVIDIA 显卡，经 nvidia-smi 读取）。CPU 功耗不可用：${cpuPowerHint(cs)}。`;
      }
    }

    if (cpu.usage !== undefined) {
      $("#hw-cpu").textContent = fmtNum(cpu.usage, 0);
      $("#hw-cpu-bar").style.width = Math.min(100, cpu.usage) + "%";
      $("#hw-cpu-meta").textContent = t("{c} 核 / {t} 线程", { c: cpu.cores || "?", t: cpu.threads || "?" });

      const lines = [];
      lines.push(`${cpu.name || "CPU"}${cpu.freq_mhz ? ` · 当前 ${cpu.freq_mhz} MHz` : ""}`);
      lines.push("AVX2 为 Basalt-Ada 运行必需指令集，指令集支持情况见概览页「显存 / 内存」栏顶部。温度读数见右侧温度卡片。");
      $("#hw-cpu-foot").textContent = lines.join("\n");
    }

    // 温度卡片（原 CPU 的温度框拆出）：CPU 温度 + GPU 温度 + GPU 热点 + 显存结温
    if ($("#hw-temp-card")) {
      const tempOk = !cs.pending && cs.temp_c !== null && cs.temp_c !== undefined;
      const peakOk = !cs.pending && cs.temp_peak_c !== null && cs.temp_peak_c !== undefined;
      const gpuTemps = gpus.map((g) => Number(g.temp_c) || 0).filter((v) => v > 0);
      const gpuTemp = gpuTemps.length ? Math.max(...gpuTemps) : null;
      const hotspotTemps = gpus.map((g) => Number(g.hotspot_c) || 0).filter((v) => v > 0);
      const hotspot = hotspotTemps.length ? Math.max(...hotspotTemps) : null;
      const memTemps = gpus.map((g) => Number(g.mem_temp_c) || 0).filter((v) => v > 0);
      const memTemp = memTemps.length ? Math.max(...memTemps) : null;

      // 标题统一为「温度」（CPU / GPU / 热点 / 显存都在这一张卡里）
      const tempTitle = $("#hw-temp-title");
      if (tempTitle) tempTitle.textContent = "温度";
      // 右上角改为摄氏/华氏切换按钮(状态记入 localStorage)
      const unitBtn = $("#hw-temp-unit");
      if (unitBtn) {
        unitBtn.textContent = tempUnitF ? "°F" : "°C";
        unitBtn.onclick = () => {
          tempUnitF = !tempUnitF;
          try { localStorage.setItem("basalt.tempUnitF", tempUnitF ? "1" : "0"); } catch (e) { /* 隐私模式等忽略 */ }
          renderMonitor();
        };
      }

      // 单位换算:°F = °C × 9/5 + 32;颜色阈值仍按摄氏判定
      const tempIsF = tempUnitF === true;
      const tempUnitLabel = tempIsF ? "°F" : "°C";
      const fmtT = (c) => {
        if (c === null || c === undefined || !Number.isFinite(Number(c))) return "—";
        const v = tempIsF ? Number(c) * 9 / 5 + 32 : Number(c);
        return fmtNum(v, 0);
      };
      const fmtTPair = (cur, peak) => {
        if (cur === null || cur === undefined || !Number.isFinite(Number(cur))) return "—";
        const p = (peak === null || peak === undefined || !Number.isFinite(Number(peak)) || Number(peak) <= 0) ? null : Number(peak);
        return p !== null ? fmtT(cur) + " / " + fmtT(p) : fmtT(cur);
      };
      document.querySelectorAll("#hw-temp-card .temp-grid .meter-value i").forEach((el) => {
        el.textContent = tempUnitLabel;
      });

      // GPU 三项峰值(遥测会话级跟踪;重启前无峰值字段时只显示当前值)
      const maxOfPos = (arr) => {
        const f = arr.map((v) => Number(v) || 0).filter((v) => v > 0);
        return f.length ? Math.max(...f) : null;
      };
      // 峰值优先取后端会话字段(重启后可用),否则用前端兜底跟踪(立即可用)
      const pickPeak = (backend, fb) => (backend !== null ? backend : (fb > 0 ? fb : null));
      const gpuPeak = pickPeak(maxOfPos(gpus.map((g) => g.temp_c_peak)), hwTempPeaks.core);
      const hotspotPeak = pickPeak(maxOfPos(gpus.map((g) => g.hotspot_c_peak)), hwTempPeaks.hotspot);
      const memPeak = pickPeak(maxOfPos(gpus.map((g) => g.mem_temp_c_peak)), hwTempPeaks.mem);

      const setTempPair = (sel, cur, peak, limits) => {
        const el = $(sel);
        if (!el) return;
        const ok = cur !== null && cur !== undefined && Number.isFinite(Number(cur));
        el.textContent = fmtTPair(cur, peak);
        el.style.color = ok ? tempColor(cur, limits) : "var(--muted)";
      };
      setTempPair("#hw-temp-cpu", tempOk ? cs.temp_c : null, peakOk ? cs.temp_peak_c : null);
      setTempPair("#hw-temp-gpu", gpuTemp, gpuPeak);
      setTempPair("#hw-temp-hotspot", hotspot, hotspotPeak, { warn: 90, fail: 100 });
      setTempPair("#hw-temp-mem", memTemp, memPeak, { warn: 95, fail: 105 });
      fitTempValues();

      const tempFoot = [];
      if (tempOk) {
        const src = cs.temp_source || "";
        let where = "";
        if (src === "LibreHardwareMonitor") {
          const coreNote = cs.core_max_c !== null && cs.core_max_c !== undefined
            && Number(cs.core_max_c) !== Number(cs.temp_c)
            ? "，核心最高 " + fmtT(cs.core_max_c) + tempUnitLabel : ""
          where = `${cs.temp_name || "CPU Package"}${coreNote} · ${src}`;
        } else if (src) {
          where = `来源 ${src}${cs.zone ? ` ${cs.zone}` : ""}（固件热区，非核心 DTS）`;
        }
        tempFoot.push("CPU：" + where + (peakOk ? " · 监测峰值 " + fmtT(cs.temp_peak_c) + tempUnitLabel : ""));
      } else {
        tempFoot.push(`CPU 温度不可用：${cpuTempHint(cs)}`);
      }
      if (gpuTemp !== null) {
        tempFoot.push(gpus.length > 1
          ? `GPU：${gpuTemps.length} 张卡取最高，来自 nvidia-smi（edge 传感器）`
          : "GPU：核心温度来自 nvidia-smi（edge 传感器）");
      } else if (!gpus.length) {
        tempFoot.push("GPU 温度不可用：未检测到 NVIDIA 显卡");
      } else {
        tempFoot.push("GPU 温度不可用：显卡未报告温度");
      }
      if (hotspot !== null || memTemp !== null) {
        const missing = [
          hotspot === null ? "本卡未提供热点" : "",
          memTemp === null ? "本卡未提供显存温度" : "",
        ].filter(Boolean).join("，");
        tempFoot.push(`热点 / 显存：来自 ${cs.gpu_temp_source || "LibreHardwareMonitor"}（NVAPI）${missing ? `，${missing}` : ""}`);
      } else {
        tempFoot.push("热点 / 显存温度不可用：GeForce 的 nvidia-smi 不暴露这两项，需经 NVAPI（LibreHardwareMonitor）读取；当前未读到，可能是显卡/驱动不提供该传感器。");
      }
      tempFoot.push("热点（Hot Spot）是 GPU 核心内最热探测点，显存（Memory Junction）是 GDDR 颗粒结温，两者是不同传感器，通常显存读数更高。");
      $("#hw-temp-foot").textContent = tempFoot.join("\n");
    }

    if (mem.total) {
      const memTotalGib = mem.total / 1024 ** 3;
      const memUsedGib = mem.used / 1024 ** 3;
      $("#hw-mem").textContent = fmtNum(memUsedGib, 1) + " / " + fmtNum(memTotalGib, 1);
      const memUnit = $("#hw-mem-unit");
      if (memUnit) memUnit.textContent = "GB";
      $("#hw-mem-bar").style.width = Math.min(100, mem.percent || 0) + "%";
      $("#hw-mem-meta").textContent = fmtBytes(mem.total);
      const memTitle = $("#hw-mem-title");
      if (memTitle) {
        const ddr = mem.ddr || ddrFromSpeed(mem.modules);
        memTitle.textContent = ddr ? "内存 · " + ddr : "内存 · DDR";
      }
      const mods = (mem.modules || [])
        .map((m) => `${m.size_gib} GiB${m.speed ? ` ${m.speed} MT/s` : ""}`)
        .join(" + ");
      $("#hw-mem-foot").textContent = t("已用 {u} · 可用 {f}", {
        u: fmtBytes(mem.used), f: fmtBytes(mem.available),
      }) + (mods ? ` · ${mods}` : ` · ${t("内存条信息读取中…")}`);
    }

    if (disk.total) {
      $("#hw-disk").textContent = fmtNum(disk.percent, 0);
      $("#hw-disk-bar").style.width = Math.min(100, disk.percent || 0) + "%";
      $("#hw-disk-meta").textContent = disk.drive || "C:";
      $("#hw-disk-foot").textContent = t(
        "{u} 已用 / {t} · 剩余 {f} · 读 {r} MB/s · 写 {w} MB/s", {
          u: fmtBytes(disk.used), t: fmtBytes(disk.total), f: fmtBytes(disk.free),
          r: fmtNum(disk.read_mbps, 1), w: fmtNum(disk.write_mbps, 1),
        });
    }

    if (net.available === false) {
      $("#hw-net").textContent = "—";
      $("#hw-net-meta").textContent = "需要 psutil";
      $("#hw-net-foot").textContent = "装好 psutil 后这里会显示网卡吞吐";
    } else {
      const down = Number(net.down_mbps) || 0;
      const up = Number(net.up_mbps) || 0;
      const total = down + up;
      const peak = Math.max(...hwHistory.net, 0.05) * 1.15;
      $("#hw-net").textContent = total >= 1 ? total.toFixed(1) : total.toFixed(2);
      $("#hw-net-bar").style.width = Math.min(100, (total / peak) * 100) + "%";
      $("#hw-net-meta").textContent = t("↓ {d} · ↑ {u} MB/s", {
        d: down.toFixed(2), u: up.toFixed(2),
      });
      $("#hw-net-foot").textContent = t("累计 ↓ {d} · ↑ {u} · 峰值 {p} MB/s", {
        d: fmtBytes(net.total_down), u: fmtBytes(net.total_up), p: peak.toFixed(1),
      });
    }

    const loadBox = $("#hw-gpu-load-list");
    const vramBox = $("#hw-gpu-vram-list");
    if (gpus.length) {
      const allTotalGiB = gpus.reduce((sum, g) => sum + (Number(g.vram_total_mib) || 0) / 1024, 0);
      // 卡片头不再显示显卡型号（型号在概览页与引擎管理页可见）
      $("#hw-gpu-meta").textContent = gpus.length > 1
        ? t("{n} 张卡", { n: gpus.length })
        : "GPU " + (gpus[0].index ?? 0);
      $("#hw-vram-meta").textContent = gpus.length > 1
        ? t("合计 {x} GiB", { x: allTotalGiB.toFixed(1) })
        : t("总共 {x} GiB", { x: allTotalGiB.toFixed(1) });
      if (gpus.length === 1) {
        // 单卡：与磁盘/内存卡片同款式——大百分比 + 进度条 + 脚注
        const g = gpus[0];
        const color = gpuChartColor(0);
        const util = Math.max(0, Math.min(100, Number(g.util) || 0));
        if (loadBox) {
          loadBox.innerHTML = '<div class="meter-value"><b>' + fmtNum(util, 0) + '</b><i>%</i></div>'
            + '<div class="bar"><i style="width:' + util + '%;background:' + color + '"></i></div>';
        }
        const totalGiB = (Number(g.vram_total_mib) || 0) / 1024;
        const usedGiB = (Number(g.vram_used_mib) || 0) / 1024;
        const vpct = totalGiB ? Math.min(100, (usedGiB / totalGiB) * 100) : 0;
        if (vramBox) {
          vramBox.innerHTML = '<div class="meter-value"><b>' + usedGiB.toFixed(1) + ' / ' + totalGiB.toFixed(1) + '</b><i>GB</i></div>'
            + '<div class="bar"><i style="width:' + vpct + '%;background:' + color + '"></i></div>';
        }
      } else {
        // 多卡：保留逐卡列表（编号 + 主/副卡角色，不显示型号）
        if (loadBox) {
          loadBox.innerHTML = gpus.map((g, i) => {
            const idx = g.index ?? i;
            const role = i === 0 ? "主卡" : (i === 1 ? "副卡" : t("卡 {n}", { n: i + 1 }));
            const cls = i === 0 ? "main" : (i === 1 ? "second" : "");
            const util = Math.max(0, Math.min(100, Number(g.util) || 0));
            return '<div class="hw-gpu-item ' + cls + '"><div class="hw-gpu-item-head">'
              + '<span class="hw-gpu-name"><i class="hw-gpu-dot" style="background:' + gpuChartColor(i) + '"></i>'
              + '<span class="ov-gpu-role">' + escapeHtml(role) + '</span>'
              + 'GPU ' + escapeHtml(String(idx)) + '</span>'
              + '<b class="hw-gpu-val">' + fmtNum(util, 0) + '<i>%</i></b></div>'
              + '<div class="bar"><i style="width:' + util + '%;background:' + gpuChartColor(i) + '"></i></div></div>';
          }).join("");
        }
        if (vramBox) {
          vramBox.innerHTML = gpus.map((g, i) => {
            const idx = g.index ?? i;
            const role = i === 0 ? "主卡" : (i === 1 ? "副卡" : t("卡 {n}", { n: i + 1 }));
            const cls = i === 0 ? "main" : (i === 1 ? "second" : "");
            const totalGiB = (Number(g.vram_total_mib) || 0) / 1024;
            const usedGiB = (Number(g.vram_used_mib) || 0) / 1024;
            const pct = totalGiB ? Math.min(100, (usedGiB / totalGiB) * 100) : 0;
            return '<div class="hw-gpu-item ' + cls + '"><div class="hw-gpu-item-head">'
              + '<span class="hw-gpu-name"><i class="hw-gpu-dot" style="background:' + gpuChartColor(i) + '"></i>'
              + '<span class="ov-gpu-role">' + escapeHtml(role) + '</span>'
              + 'GPU ' + escapeHtml(String(idx)) + '</span>'
              + '<b class="hw-gpu-val">' + usedGiB.toFixed(1) + '<i> / ' + totalGiB.toFixed(1) + ' GB</i></b></div>'
              + '<div class="bar"><i style="width:' + pct + '%;background:' + gpuChartColor(i) + '"></i></div></div>';
          }).join("");
        }
      }
    } else {
      $("#hw-gpu-meta").textContent = "未检测到 NVIDIA 显卡";
      $("#hw-vram-meta").textContent = "未检测到 NVIDIA 显卡";
      if (loadBox) loadBox.innerHTML = '<div class="meter-foot">—</div>';
      if (vramBox) vramBox.innerHTML = '<div class="meter-foot">—</div>';
    }

    // PCIe 链路卡片：单卡与磁盘/内存同款式——大 Gen×宽度 + 理论带宽 + 占比条 + 脚注；多卡保留逐卡列表
    const pcieBox = $("#hw-pcie-list");
    if (pcieBox) {
      const pcieMeta = $("#hw-pcie-meta");
      const pcieFoot = $("#hw-pcie-foot");
      const pcieGpus = gpus.filter((g) => Number(g.pcie_gen) > 0 && Number(g.pcie_width) > 0);
      if (!gpus.length) {
        pcieBox.innerHTML = '<div class="meter-foot">—</div>';
        if (pcieMeta) pcieMeta.textContent = "未检测到 NVIDIA 显卡";
        if (pcieFoot) pcieFoot.textContent = "需要 NVIDIA 显卡（经 nvidia-smi 读取当前链路代际与通道宽度）。";
      } else if (!pcieGpus.length) {
        pcieBox.innerHTML = '<div class="meter-foot">—</div>';
        if (pcieMeta) pcieMeta.textContent = "未提供 PCIe 字段";
        if (pcieFoot) pcieFoot.textContent = "该显卡或驱动没有返回 pcie.link.gen / pcie.link.width 字段。";
      } else {
        if (pcieMeta) {
          if (pcieGpus.length > 1) {
            pcieMeta.textContent = t("{n} 张卡", { n: pcieGpus.length });
          } else {
            const gm = Number(pcieGpus[0].pcie_gen_max) || 0;
            const wm = Number(pcieGpus[0].pcie_width_max) || 0;
            pcieMeta.textContent = gm > 0 && wm > 0 ? "最大 Gen" + gm + "×" + wm : "—";
          }
        }
        if (pcieGpus.length === 1) {
          const g = pcieGpus[0];
          const gen = Number(g.pcie_gen) || 0;
          const width = Number(g.pcie_width) || 0;
          const genMax = Number(g.pcie_gen_max) || gen;
          const widthMax = Number(g.pcie_width_max) || width;
          const curBW = pcieBW(gen, width);
          const maxBW = pcieBW(genMax, widthMax);
          const ratio = maxBW > 0 ? Math.min(100, (curBW / maxBW) * 100) : 0;
          pcieBox.innerHTML = '<div class="meter-value"><b>Gen' + gen + '×' + width + '</b>'
            + '<i>' + (curBW > 0 ? fmtNum(curBW, 1) + " GB/s" : "") + '</i></div>'
            + '<div class="bar"><i style="width:' + ratio + '%;background:' + gpuChartColor(0) + '"></i></div>';
        } else {
          pcieBox.innerHTML = pcieGpus.map((g, i) => {
            const idx = g.index ?? i;
            const gen = Number(g.pcie_gen) || 0;
            const width = Number(g.pcie_width) || 0;
            const genMax = Number(g.pcie_gen_max) || gen;
            const widthMax = Number(g.pcie_width_max) || width;
            const curBW = pcieBW(gen, width);
            const maxBW = pcieBW(genMax, widthMax);
            const ratio = maxBW > 0 ? Math.min(100, (curBW / maxBW) * 100) : 0;
            const gt = pcieGTs(gen);
            const cls = i === 0 ? "main" : (i === 1 ? "second" : "");
            const color = gpuChartColor(i);
            const atMax = gen >= genMax && width >= widthMax;
            const sub = [
              gt > 0 ? gt + " GT/s 每通道" : "",
              maxBW > 0 ? "最大支持 Gen " + genMax + " ×" + widthMax + "（" + fmtNum(maxBW, 1) + " GB/s）" : "",
              atMax ? "当前已跑满上限" : "当前低于上限：轻载省电降速，负载上来会自动恢复",
            ].filter(Boolean).join(" · ");
            return '<div class="hw-gpu-item ' + cls + '"><div class="hw-gpu-item-head">'
              + '<span class="hw-gpu-name"><i class="hw-gpu-dot" style="background:' + color + '"></i>'
              + 'GPU ' + escapeHtml(String(idx)) + ' · Gen ' + gen + ' · ×' + width + '</span>'
              + '<b class="hw-gpu-val">' + (curBW > 0 ? fmtNum(curBW, 1) : "—") + '<i>GB/s</i></b></div>'
              + '<div class="bar"><i style="width:' + ratio + '%;background:' + color + '"></i></div>'
              + '<div class="hw-gpu-sub">' + escapeHtml(sub) + '</div></div>';
          }).join("");
        }
        const degraded = pcieGpus.some((g) => (Number(g.pcie_gen) || 0) < (Number(g.pcie_gen_max) || 0)
          || (Number(g.pcie_width) || 0) < (Number(g.pcie_width_max) || 0));
        const footParts = [];
        if (pcieGpus.length === 1) {
          const g0 = pcieGpus[0];
          const genMax0 = Number(g0.pcie_gen_max) || 0;
          const widthMax0 = Number(g0.pcie_width_max) || 0;
          if (genMax0 > 0) {
            const maxBW0 = pcieBW(genMax0, widthMax0);
            const gt0 = pcieGTs(Number(g0.pcie_gen) || 0);
            footParts.push("最大支持 Gen " + genMax0 + " ×" + widthMax0
              + (maxBW0 > 0 ? "（" + fmtNum(maxBW0, 1) + " GB/s）" : "")
              + (gt0 > 0 ? " · " + gt0 + " GT/s 每通道" : ""));
          }
        }
        footParts.push("当前链路来自 nvidia-smi 的 pcie.link.gen/width.current；理论速度 = 每通道速率 × 通道数（已扣编码开销）。");
        if (degraded) {
          footParts.push("空闲或轻载时 NVIDIA 驱动会把链路降到 Gen1 等低速档省电，负载上来自动恢复；要判断是否插错槽位或通道被拆分，看「最大支持」那一项。");
        } else {
          footParts.push("当前链路等于最大能力，插槽与通道正常。");
        }
        if (pcieFoot) pcieFoot.textContent = footParts.join("\n");
      }
    }

    drawHwCharts(hw);
    renderHwFix();

    renderEngineStats();
    renderExpertMap();
  }


  /* ---------------- 专家图（引擎 /metrics 的 experts_map） ---------------- */
  const EXP_TIERS = [
    { key: "t0", name: "显存" },
    { key: "t1", name: "Peer" },
    { key: "t2", name: "内存" },
    { key: "t3", name: "SSD" },
  ];

  function expColor(key) {
    return cssVar(`--exp-${key}`, "#64748b");
  }

  function renderExpertMap() {
    const cv = $("#exp-map");
    if (!cv) return;
    const ens = store.ens || {};
    const map = ens.experts_map || {};
    const tier = map.tier || [];
    const routed = map.routed || [];
    const legend = $("#exp-legend");
    const meta = $("#exp-meta");
    const foot = $("#exp-foot");
    const ctx = cv.getContext("2d");

    if (!tier.length) {
      cv.width = cv.clientWidth || 600;
      cv.height = 220;
      ctx.clearRect(0, 0, cv.width, cv.height);
      if (legend) legend.innerHTML = "";
      if (meta) meta.textContent = "—";
      if (foot) {
        foot.textContent = ens.running
          ? t("引擎还没采样到专家位置，发一次请求后就有了。")
          : t("引擎没在运行：到「运行」里启动后这里会显示每个专家住在哪一层。");
      }
      return;
    }

    const counts = [0, 0, 0, 0];
    tier.forEach((v) => { counts[Math.min(3, Math.max(0, v | 0))] += 1; });
    const shown = tier.length;
    const total = map.total || shown;
    if (meta) meta.textContent = t("{s} / {t} 个专家", { s: shown.toLocaleString(), t: total.toLocaleString() });
    if (legend) {
      legend.innerHTML = EXP_TIERS
        .map((t, i) => (counts[i] ? `<span class="exp-leg"><i style="background:${expColor(t.key)}"></i>${t.name} <b>${counts[i].toLocaleString()}</b></span>` : ""))
        .join("");
    }

    const dpr = window.devicePixelRatio || 1;
    const w = cv.clientWidth || 900;
    const h = 220;
    cv.width = Math.round(w * dpr);
    cv.height = Math.round(h * dpr);
    cv.style.height = h + "px";
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    // 找一组列/行，让格子尽量大
    const n = shown;
    let cols = n, rows = 1, cell = 0;
    for (let r = 4; r <= 72; r += 1) {
      const c = Math.ceil(n / r);
      const size = Math.min(w / c, h / r);
      if (size > cell) { cols = c; rows = r; cell = size; }
    }
    cell = Math.min(cell, 26);                       // 专家少的时候别把格子画成大方块
    const gap = cell > 8 ? 1.5 : cell > 5 ? 1 : 0.5;
    const gridW = cols * cell;
    const gridH = rows * cell;
    const ox = (w - gridW) / 2;
    const oy = (h - gridH) / 2;

    const colors = EXP_TIERS.map((t) => expColor(t.key));
    for (let i = 0; i < n; i += 1) {
      const t = Math.min(3, Math.max(0, tier[i] | 0));
      const hot = (routed[i] || 0) > 0;
      const x = ox + (i % cols) * cell;
      const y = oy + Math.floor(i / cols) * cell;
      ctx.globalAlpha = hot ? 1 : t === 0 ? 0.85 : 0.5;
      ctx.fillStyle = colors[t];
      ctx.fillRect(x, y, cell - gap, cell - gap);
      if (hot && t >= 2) {                    // 最近落到了内存/SSD：标一圈
        ctx.globalAlpha = 1;
        ctx.strokeStyle = expColor("t3");
        ctx.lineWidth = 1;
        ctx.strokeRect(x + 0.5, y + 0.5, cell - gap - 1, cell - gap - 1);
      }
    }
    ctx.globalAlpha = 1;

    const hotCount = routed.reduce((a, v) => a + (v > 0 ? 1 : 0), 0);
    if (foot) {
      foot.textContent = t(
        "每个格子是一个专家；亮的是最近 {w} 秒被用到的（{hot} 个），橙色描边表示落在内存或 SSD 上。采样 {s} / {t}。",
        { w: map.window_s || 1, hot: hotCount, s: shown.toLocaleString(), t: total.toLocaleString() });
    }
  }

  const ENS_LIVE_STATE = {
    unloaded: "未加载", loading: "加载中", asleep: "休眠中", idle: "空闲",
    reading: "读取提示词", generating: "生成中",
  };
  const ENS_PHASE_TEXT = {
    thinking: "思考中", answering: "回答中", "tool call": "工具调用", tool_call: "工具调用",
    "reading the prompt": "读取提示词",
  };
  const FINISH_LABELS = {
    stop: "正常停止", length: "达到长度上限", cancelled: "已取消", cancel: "已取消",
    disconnect: "客户端断开", error: "错误", room: "KV 空间不足",
  };

  function ensStateLabel(state, phase, running) {
    if (!running) return t("未运行");
    const base = ENS_LIVE_STATE[state] || (state || t("运行中"));
    const ph = ENS_PHASE_TEXT[String(phase || "").toLowerCase()];
    if (ph && (state === "reading" || state === "generating")) return `${t(base)} · ${t(ph)}`;
    return t(base);
  }

  function fmtSeconds(v) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
    const s = Number(v);
    if (s < 1) return `${Math.max(0, Math.round(s * 1000))} ms`;
    if (s < 10) return `${s.toFixed(2)} s`;
    return `${s.toFixed(1)} s`;
  }

  function fmtSize0(n) {
    if (n === null || n === undefined || Number.isNaN(Number(n))) return "—";
    return Number(n) <= 0 ? "0 B" : fmtBytes(Number(n));
  }

  function setText(sel, value) {
    const el = $(sel);
    if (el) el.textContent = value;
  }

  function renderEngineStats() {
    const ens = store.ens || {};
    const m = ens.metrics || {};
    const live = ens.status || {};
    const running = !!ens.running;
    const state = m.state || "";
    setText("#ens-state", ensStateLabel(state, m.phase, running));

    const loadBox = $("#ens-load");
    const loadBar = $("#ens-load-bar");
    const loadMeta = $("#ens-load-meta");
    if (loadBox && loadBar) {
      const load = m.load || {};
      const pct = load.percent !== null && load.percent !== undefined && Number.isFinite(Number(load.percent))
        ? Math.max(0, Math.min(100, Number(load.percent))) : null;
      const gib = load.gib !== null && load.gib !== undefined ? Number(load.gib) : null;
      const showLoad = running && (state === "loading" || pct !== null || gib !== null);
      loadBox.hidden = !showLoad;
      if (showLoad) {
        if (pct !== null) {
          loadBar.classList.remove("indeterminate");
          loadBar.style.width = pct + "%";
        } else {
          loadBar.classList.add("indeterminate");
          loadBar.style.width = "35%";
        }
        const bits = [load.kind === "wake" ? t("唤醒权重") : t("加载权重")];
        if (pct !== null) bits.push(`${fmtNum(pct, 0)}%`);
        if (gib !== null) bits.push(t("已放置 {v} GiB", { v: fmtNum(gib, 2) }));
        if (loadMeta) loadMeta.textContent = bits.join(" · ");
      }
    }

    if (!running) {
      ["#ens-decode", "#ens-prefill", "#ens-draft", "#ens-prefix", "#ens-slots", "#ens-tokens"].forEach((sel) => {
        setText(sel, "—");
      });
      setText("#ens-foot", "引擎没在运行：到「运行」里启动。");
      drawEnsSpark([]);
      renderEngineKv(false, m);
      renderEngineExperts(false, m, ens);
      renderEngineLatency(false, m);
      return;
    }

    setText("#ens-decode", `${fmtNum(m.decode_tps, 0)} tok/s`);
    setText("#ens-prefill", `${fmtNum(m.prefill_tps, 0)} tok/s`);
    setText("#ens-draft", m.draft_total
      ? `${Math.round((100 * (m.draft_ok || 0)) / m.draft_total)}%（${m.draft_ok || 0}/${m.draft_total}）`
      : "—");
    setText("#ens-prefix", m.prefix_hit ? `${fmtNum(m.prefix_hit, 0)}%` : "—");
    setText("#ens-slots", `${m.running || 0} / ${m.waiting || 0}`);
    setText("#ens-tokens", (m.gen_tokens_total || 0).toLocaleString());

    const ctx = (live.context || {}).max_positions || m.max_context || 0;
    const uptime = (store.engine || {}).uptime || live.uptime_s || m.uptime_s || 0;
    const parts = [
      t("请求 {n} 次", { n: m.requests_total || 0 }),
      m.avg_latency_s ? t("平均 {v} s", { v: fmtNum(m.avg_latency_s, 2) }) : "",
      ctx ? t("上下文上限 {n}", { n: Number(ctx).toLocaleString() }) : "",
      m.expert_slots ? t("专家槽 {n}", { n: m.expert_slots }) : "",
      uptime ? t("已运行 {t}", { t: fmtUptime(uptime) }) : "",
      live.model ? t("模型 {m}", { m: live.model }) : "",
    ].filter(Boolean);
    setText("#ens-foot", parts.join(" · "));
    drawEnsSpark(ensHistory);
    renderEngineKv(true, m);
    renderEngineExperts(true, m, ens);
    renderEngineLatency(true, m);
  }

  /* ---------------- 监测页：KV / 专家分层 / 延迟与完成质量 ---------------- */
  function renderEngineKv(running, m) {
    const kv = m.kv || {};
    if (!running) {
      ["#kv-fill", "#kv-used", "#kv-cap", "#kv-refused", "#kv-preempt"].forEach((sel) => setText(sel, "—"));
      const bar = $("#kv-bar");
      if (bar) { bar.style.width = "0%"; bar.className = "kv"; }
      setText("#kv-meta", "—");
      setText("#kv-foot", "引擎没在运行：KV 占用、拒绝与抢占在启动后显示。");
      return;
    }
    const used = kv.used_tokens, cap = kv.capacity_tokens, fill = kv.fill_pct;
    const hasFill = fill !== null && fill !== undefined;
    setText("#kv-fill", hasFill ? `${fmtNum(fill, 1)}%` : "—");
    setText("#kv-used", used !== null && used !== undefined ? Number(used).toLocaleString() : "—");
    setText("#kv-cap", cap !== null && cap !== undefined ? Number(cap).toLocaleString() : "—");
    const bar = $("#kv-bar");
    if (bar) {
      const width = hasFill ? Math.max(0, Math.min(100, Number(fill))) : 0;
      bar.style.width = width + "%";
      bar.className = "kv" + (width >= 90 ? " full" : width >= 75 ? " warn" : "");
    }
    const admit = kv.refused_admit, grow = kv.refused_grow;
    setText("#kv-refused", (admit !== null && admit !== undefined) || (grow !== null && grow !== undefined)
      ? `${admit !== null && admit !== undefined ? admit : "—"} / ${grow !== null && grow !== undefined ? grow : "—"}`
      : "—");
    const pn = kv.preempted_now, pt = kv.preemptions_total;
    setText("#kv-preempt", (pn !== null && pn !== undefined) || (pt !== null && pt !== undefined)
      ? `${pn !== null && pn !== undefined ? pn : "—"} / ${pt !== null && pt !== undefined ? pt : "—"}`
      : "—");
    let meta = "—";
    if (hasFill) meta = t("已用 {p}%", { p: fmtNum(fill, 1) });
    else if (used !== null && used !== undefined) meta = t("已用 {n} tokens", { n: Number(used).toLocaleString() });
    setText("#kv-meta", meta);

    const parts = [];
    if (kv.used_peak_tokens !== null && kv.used_peak_tokens !== undefined) {
      parts.push(t("峰值 {n} tokens", { n: Number(kv.used_peak_tokens).toLocaleString() }));
    }
    if (kv.preemption_seconds !== null && kv.preemption_seconds !== undefined) {
      parts.push(t("抢占累计耗时 {v} s", { v: fmtNum(kv.preemption_seconds, 2) }));
    }
    if (kv.gpu_kv_bytes !== null && kv.gpu_kv_bytes !== undefined) {
      parts.push(t("KV 显存 {v}", { v: fmtSize0(kv.gpu_kv_bytes) }));
    }
    if (cap === null || cap === undefined) parts.push(t("该模型未报告弹性 KV 容量"));
    if (!parts.length) parts.push(t("KV 拒绝为引擎因 KV 池无空间拒绝请求的次数；抢占表示运行中请求的 KV 暂存到内存。"));
    setText("#kv-foot", parts.join(" · "));
  }

  function renderEngineExperts(running, m, ens) {
    const ex = m.experts || {};
    const bar = $("#exp-tier-bar");
    const legend = $("#exp-tier-legend");
    const meta = $("#exp-tier-meta");
    if (!running) {
      ["#exp-ram", "#exp-ssd", "#exp-last", "#exp-pcie"].forEach((sel) => setText(sel, "—"));
      if (bar) bar.innerHTML = "";
      if (legend) legend.textContent = "—";
      setText("#exp-tier-meta", "—");
      setText("#exp-tier-foot", "引擎没在运行：专家分层、内存/SSD 占用与 PCIe 流量在启动后显示。");
      return;
    }
    const keys = ["vram", "peer", "ram", "ssd"];
    const lt = ex.lookup_total;
    const lookups = ex.lookups || {};
    const pct = ex.lookup_pct || {};
    const mapPct = Array.isArray(ex.map_pct) && ex.map_pct.length === 4 ? ex.map_pct : null;
    const mapCounts = Array.isArray(ex.map_counts) && ex.map_counts.length === 4 ? ex.map_counts : null;
    const useLookups = lt !== null && lt !== undefined && lt > 0;
    const useMap = !useLookups && !!mapPct;
    if (bar && legend) {
      if (useLookups || useMap) {
        bar.innerHTML = "";
        legend.innerHTML = "";
        EXP_TIERS.forEach((tier, i) => {
          const p = Number(useLookups ? (pct[keys[i]] || 0) : mapPct[i]) || 0;
          if (p > 0) {
            const seg = document.createElement("i");
            seg.style.width = p + "%";
            seg.style.background = expColor(tier.key);
            bar.appendChild(seg);
          }
          const leg = document.createElement("span");
          leg.className = "exp-leg";
          const dot = document.createElement("i");
          dot.style.background = expColor(tier.key);
          leg.appendChild(dot);
          const count = useLookups ? Number(lookups[keys[i]] || 0).toLocaleString() : (mapCounts ? Number(mapCounts[i] || 0).toLocaleString() : "");
          leg.appendChild(document.createTextNode(`${t(tier.name)} ${fmtNum(p, 1)}%` + (count ? ` · ${count}` : "")));
          legend.appendChild(leg);
        });
      } else {
        bar.innerHTML = "";
        legend.textContent = "—";
      }
    }
    if (useLookups) {
      setText("#exp-tier-meta", t("累计 {n} 次专家查询", { n: Number(lt).toLocaleString() }));
    } else if (useMap) {
      setText("#exp-tier-meta", t("专家驻留分布 · 采样 {s} / {t}", {
        s: Number(ex.map_sampled || 0).toLocaleString(),
        t: Number(ex.map_total || ex.map_sampled || 0).toLocaleString(),
      }));
    } else {
      setText("#exp-tier-meta", t("等待引擎专家采样"));
    }

    const ram = ex.ram_experts_bytes, budget = ex.budget_bytes;
    setText("#exp-ram", ram !== null && ram !== undefined ? fmtSize0(ram) : "—");
    const sp = ex.spill_experts, sb = ex.spill_bytes;
    if (sp !== null && sp !== undefined) {
      setText("#exp-ssd", `${Number(sp).toLocaleString()} 个` + (sb !== null && sb !== undefined ? ` · ${fmtSize0(sb)}` : ""));
    } else {
      setText("#exp-ssd", "—");
    }
    const lr = ex.last_request || {};
    const hit = lr.hit_pct, pcieP = lr.pcie_pct, ssdP = lr.ssd_pct;
    setText("#exp-last", hit !== null && hit !== undefined ? `${fmtNum(hit, 0)}%` : "—");

    const pcie = ex.pcie || [];
    const withPcie = pcie.filter((g) => (g.rx_mb_s !== null && g.rx_mb_s !== undefined) || (g.tx_mb_s !== null && g.tx_mb_s !== undefined));
    if (withPcie.length) {
      const g = withPcie[0];
      setText("#exp-pcie", `↓${fmtNum(g.rx_mb_s ?? 0, 1)} ↑${fmtNum(g.tx_mb_s ?? 0, 1)} MB/s`);
    } else {
      setText("#exp-pcie", "—");
    }

    const parts = [];
    if (ex.expert_slots !== null && ex.expert_slots !== undefined && ex.expert_total !== null && ex.expert_total !== undefined) {
      parts.push(t("显存专家槽 {s} / 总专家 {t}", {
        s: Number(ex.expert_slots).toLocaleString(), t: Number(ex.expert_total).toLocaleString(),
      }));
    }
    if (budget !== null && budget !== undefined) parts.push(t("内存预算 {v}", { v: fmtSize0(budget) }));
    if (sp !== null && sp !== undefined) parts.push(t("SSD 溢出 {n} 个", { n: Number(sp).toLocaleString() }));
    const detail = [];
    if (hit !== null && hit !== undefined) detail.push(t("显存命中 {v}%", { v: fmtNum(hit, 1) }));
    if (pcieP !== null && pcieP !== undefined) detail.push(t("PCIe 读取 {v}%", { v: fmtNum(pcieP, 1) }));
    if (ssdP !== null && ssdP !== undefined) detail.push(t("SSD 回退 {v}%", { v: fmtNum(ssdP, 1) }));
    if (detail.length) parts.push(t("最近请求：{d}", { d: detail.join(" · ") }));
    pcie.forEach((g) => {
      const seg = [];
      if (g.rx_mb_s !== null && g.rx_mb_s !== undefined) seg.push(`↓${fmtNum(g.rx_mb_s, 1)}`);
      if (g.tx_mb_s !== null && g.tx_mb_s !== undefined) seg.push(`↑${fmtNum(g.tx_mb_s, 1)}`);
      const h2d = g.h2d_gbps !== null && g.h2d_gbps !== undefined ? ` · H2D ${fmtNum(g.h2d_gbps, 1)} GB/s` : "";
      if (seg.length || h2d) parts.push(t("GPU {i}：{v} MB/s{h}", { i: g.index, v: seg.join(" / "), h: h2d }));
    });
    if (!parts.length) parts.push(t("等待引擎硬件采样（PCIe 流量来自 NVML，H2D 为启动时实测带宽）。"));
    setText("#exp-tier-foot", parts.join(" · "));
  }

  function renderEngineLatency(running, m) {
    const lat = m.latency || {};
    if (!running) {
      ["#lat-ttft", "#lat-ttft-p95", "#lat-queue-p95", "#lat-err"].forEach((sel) => setText(sel, "—"));
      const chips = $("#lat-finish");
      if (chips) chips.innerHTML = '<span class="hint">—</span>';
      setText("#lat-meta", "—");
      setText("#lat-foot", "引擎没在运行：TTFT、排队等待与完成原因在启动后显示。");
      return;
    }
    setText("#lat-ttft", fmtSeconds(lat.ttft_last_s));
    setText("#lat-ttft-p95", fmtSeconds(lat.ttft_p95_s));
    setText("#lat-queue-p95", fmtSeconds(lat.queue_p95_s));
    setText("#lat-err", lat.error_rate_pct !== null && lat.error_rate_pct !== undefined
      ? `${fmtNum(lat.error_rate_pct, 1)}%` : "—");
    const total = lat.finished_total;
    if (lat.finish_source === "cumulative" && total !== null && total !== undefined) {
      setText("#lat-meta", t("累计 {n} 次请求", { n: Number(total).toLocaleString() }));
    } else if (lat.finish_source === "recent" && total) {
      setText("#lat-meta", t("最近 {n} 次请求", { n: Number(total).toLocaleString() }));
    } else if (lat.finish_source === "cumulative") {
      setText("#lat-meta", t("还没有完成的请求"));
    } else {
      setText("#lat-meta", t("等待请求样本"));
    }
    const chips = $("#lat-finish");
    if (chips) {
      const counts = lat.finish_counts || {};
      const order = ["stop", "length", "cancelled", "cancel", "disconnect", "error", "room"];
      const keys = Object.keys(counts).filter((k) => counts[k] > 0)
        .sort((a, b) => (order.indexOf(a) + 1 || 99) - (order.indexOf(b) + 1 || 99));
      if (!keys.length) {
        chips.innerHTML = '<span class="hint">—</span>';
      } else {
        chips.innerHTML = "";
        const sum = keys.reduce((a, k) => a + (counts[k] || 0), 0) || 1;
        keys.forEach((k) => {
          const chip = document.createElement("span");
          chip.className = "finish-chip" + (k === "error" || k === "room" ? " err"
            : k === "length" ? " warn" : k === "stop" ? " ok" : "");
          const pct = (counts[k] * 100) / sum;
          const label = FINISH_LABELS[k] ? t(FINISH_LABELS[k]) : k;
          chip.innerHTML = `${escapeHtml(label)} <b>${Number(counts[k]).toLocaleString()}</b><span>${fmtNum(pct, 1)}%</span>`;
          chips.appendChild(chip);
        });
      }
    }
    const parts = [];
    if (lat.ttft_p50_s !== null && lat.ttft_p50_s !== undefined) parts.push(t("TTFT P50 {v}", { v: fmtSeconds(lat.ttft_p50_s) }));
    if (lat.ttft_avg_s !== null && lat.ttft_avg_s !== undefined) parts.push(t("TTFT 平均 {v}", { v: fmtSeconds(lat.ttft_avg_s) }));
    if (lat.queue_avg_s !== null && lat.queue_avg_s !== undefined) parts.push(t("排队平均 {v}", { v: fmtSeconds(lat.queue_avg_s) }));
    if (lat.queue_p50_s !== null && lat.queue_p50_s !== undefined) parts.push(t("排队 P50 {v}", { v: fmtSeconds(lat.queue_p50_s) }));
    if (lat.queue_wait_now_s !== null && lat.queue_wait_now_s !== undefined) parts.push(t("当前排队最长 {v}", { v: fmtSeconds(lat.queue_wait_now_s) }));
    if (lat.elapsed_last_s !== null && lat.elapsed_last_s !== undefined) parts.push(t("最近请求耗时 {v}", { v: fmtSeconds(lat.elapsed_last_s) }));
    if (lat.length_rate_pct !== null && lat.length_rate_pct !== undefined) parts.push(t("截断率 {v}%", { v: fmtNum(lat.length_rate_pct, 1) }));
    if (lat.ttft_source === "histogram") parts.push(t("TTFT/排队分位数来自引擎直方图"));
    else if (lat.ttft_source === "recent") parts.push(t("分位数按最近请求估算"));
    if (lat.finish_source === "recent") parts.push(t("完成原因按最近请求统计"));
    if (!parts.length) parts.push(t("发一个请求后开始记录 TTFT、排队与完成原因。"));
    setText("#lat-foot", parts.join(" · "));
  }

  function drawEnsSpark(values) {
    const cv = $("#ens-spark");
    if (!cv || !cv.getContext) return;
    const dpr = window.devicePixelRatio || 1;
    const w = cv.clientWidth || 600;
    const h = 72;
    cv.width = w * dpr;
    cv.height = h * dpr;
    const ctx = cv.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    ctx.strokeStyle = cssVar("--line", "#e7dfd3");
    ctx.lineWidth = 1;
    for (let i = 1; i <= 2; i++) {
      const y = (h / 3) * i;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.stroke();
    }
    if (!values.length) {
      ctx.fillStyle = cssVar("--muted-2", "#b3a89c");
      ctx.font = "11px system-ui";
      ctx.fillText(window.I18N
      ? window.I18N.t("还没有解码采样（发一个请求后开始记录）")
      : "还没有解码采样（发一个请求后开始记录）", 4, h / 2 + 4);
      return;
    }
    const max = Math.max(...values, 1) * 1.15;
    const step = w / Math.max(values.length - 1, 1);
    ctx.beginPath();
    values.forEach((v, i) => {
      const x = i * step;
      const y = h - (v / max) * (h - 6) - 3;
      i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
    });
    ctx.strokeStyle = cssVar("--accent", "#4176e6");
    ctx.lineWidth = 1.8;
    ctx.lineJoin = "round";
    ctx.stroke();
    ctx.lineTo(w, h);
    ctx.lineTo(0, h);
    ctx.closePath();
    const grad = ctx.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, cssVar("--accent-soft", "rgba(65,118,230,.18)"));
    grad.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = grad;
    ctx.fill();
  }

  /** 通用折线图：网格 + 渐变填充 + 末值点 + 顶部刻度 */
  function drawLineChart(cv, values, opts) {
    if (!cv || !cv.getContext) return;
    const o = opts || {};
    const dpr = window.devicePixelRatio || 1;
    const w = cv.clientWidth || 600;
    const h = cv.clientHeight || 64;
    cv.width = w * dpr;
    cv.height = h * dpr;
    const ctx = cv.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const color = o.color || cssVar("--accent", "#4176e6");
    const max = o.max || Math.max(...values, 1) * 1.15;

    ctx.strokeStyle = cssVar("--line", "#e7dfd3");
    ctx.lineWidth = 1;
    for (let i = 1; i <= 3; i++) {
      const y = Math.round((h - 2) * (i / 4)) + 1;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.stroke();
    }

    if (!values.length) {
      ctx.fillStyle = cssVar("--muted-2", "#b3a89c");
      ctx.font = "11px system-ui";
      ctx.fillText(window.I18N ? window.I18N.t("等待采样…") : "等待采样…", 4, h / 2 + 4);
      return;
    }

    const step = w / Math.max(values.length - 1, 1);
    const pt = (v, i) => [i * step, h - 2 - Math.min(v / max, 1) * (h - 18)];
    ctx.beginPath();
    values.forEach((v, i) => {
      const [x, y] = pt(v, i);
      i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
    });
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.8;
    ctx.lineJoin = "round";
    ctx.stroke();

    const [lx, ly] = pt(values[values.length - 1], values.length - 1);
    ctx.lineTo(lx, h);
    ctx.lineTo(0, h);
    ctx.closePath();
    const grad = ctx.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, color + "22");
    grad.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = grad;
    ctx.fill();

    ctx.beginPath();
    ctx.arc(lx, ly, 2.6, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();

    ctx.fillStyle = cssVar("--muted-2", "#b3a89c");
    ctx.font = "10px system-ui";
    const label = o.maxLabel || (o.unit === "%" ? "100%" : `${Number(max).toFixed(1)}${o.unit || ""}`);
    ctx.fillText(label, 4, 10);
  }

  /** 多张 GPU 的叠加曲线：同一时间轴，每张卡一种颜色。 */
  function drawMultiLineChart(cv, seriesList, opts) {
    if (!cv || !cv.getContext) return;
    const list = (seriesList || []).filter((s) => s && Array.isArray(s.values));
    if (list.length === 1) {
      drawLineChart(cv, list[0].values, Object.assign({}, opts || {}, { color: list[0].color }));
      return;
    }
    const o = opts || {};
    const dpr = window.devicePixelRatio || 1;
    const w = cv.clientWidth || 600;
    const h = cv.clientHeight || 64;
    cv.width = w * dpr;
    cv.height = h * dpr;
    const ctx = cv.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const all = list.flatMap((s) => s.values);
    const max = o.max || Math.max(...all, 1) * 1.15;

    ctx.strokeStyle = cssVar("--line", "#e7dfd3");
    ctx.lineWidth = 1;
    for (let i = 1; i <= 3; i++) {
      const y = Math.round((h - 2) * (i / 4)) + 1;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.stroke();
    }
    if (!all.length) {
      ctx.fillStyle = cssVar("--muted-2", "#b3a89c");
      ctx.font = "11px system-ui";
      ctx.fillText(window.I18N ? window.I18N.t("等待采样…") : "等待采样…", 4, h / 2 + 4);
      return;
    }

    const n = Math.max(...list.map((s) => s.values.length), 1);
    const step = w / Math.max(n - 1, 1);
    list.forEach((s) => {
      if (!s.values.length) return;
      ctx.beginPath();
      s.values.forEach((v, i) => {
        const x = i * step;
        const y = h - 2 - Math.min(v / max, 1) * (h - 18);
        i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
      });
      ctx.strokeStyle = s.color;
      ctx.lineWidth = 1.8;
      ctx.lineJoin = "round";
      ctx.stroke();
      const last = s.values[s.values.length - 1];
      const lx = (s.values.length - 1) * step;
      const ly = h - 2 - Math.min(last / max, 1) * (h - 18);
      ctx.beginPath();
      ctx.arc(lx, ly, 2.6, 0, Math.PI * 2);
      ctx.fillStyle = s.color;
      ctx.fill();
    });

    ctx.font = "10px system-ui";
    const label = o.maxLabel || (o.unit === "%" ? "100%" : `${Number(max).toFixed(1)}${o.unit || ""}`);
    ctx.textAlign = "left";
    ctx.fillStyle = cssVar("--muted-2", "#b3a89c");
    ctx.fillText(label, 4, 10);
    let lx = w - 4;
    ctx.textAlign = "right";
    for (let i = list.length - 1; i >= 0; i -= 1) {
      const name = list[i].name || "";
      if (!name) continue;
      ctx.fillStyle = list[i].color;
      ctx.fillText(name, lx, 10);
      lx -= ctx.measureText(name).width + 10;
    }
    ctx.textAlign = "left";
  }

  function drawHwCharts(hw) {
    const gpus = ((hw || {}).gpus || []).slice()
      .sort((a, b) => Number(a.index ?? 0) - Number(b.index ?? 0));
    const totalGiB = Math.max(...gpus.map((g) => (Number(g.vram_total_mib) || 0) / 1024), 0);
    const netPeak = Math.max(Math.max(...hwHistory.net, 0.05) * 1.15, 0.1);
    const accent = cssVar("--accent", "#4176e6");
    const okColor = cssVar("--ok", "#22c55e");
    const warnColor = cssVar("--warn", "#f59e0b");

    let cpuFreqPeak = 1000;
    hwHistory.cpufreq.forEach((v) => { if (v > cpuFreqPeak) cpuFreqPeak = v; });
    cpuFreqPeak *= 1.15;
    drawLineChart($("#cpu-chart"), hwHistory.cpufreq, {
      max: cpuFreqPeak, unit: " MHz", color: accent,
      maxLabel: Math.round(cpuFreqPeak) + " MHz",
    });
    drawLineChart($("#mem-chart"), hwHistory.mem, {
      max: 100, unit: "%", color: okColor, maxLabel: "100%",
    });
    const diskPeak = Math.max(Math.max(...hwHistory.diskio, 0.2) * 1.15, 0.2);
    drawLineChart($("#disk-chart"), hwHistory.diskio, {
      max: diskPeak, unit: " MB/s", color: warnColor,
      maxLabel: `${diskPeak.toFixed(1)} MB/s`,
    });
    drawLineChart($("#net-chart"), hwHistory.net, {
      max: netPeak, unit: " MB/s", color: accent,
      maxLabel: `${netPeak.toFixed(1)} MB/s`,
    });
    const pw = (hw || {}).power || {};
    const pwLimit = Number(pw.limit_w) || 0;
    const pwMax = Math.max(...hwHistory.power, 0);
    const pwTop = Math.max(pwLimit, pwMax * 1.15, 1);
    drawLineChart($("#power-chart"), pw.available ? hwHistory.power : [], {
      max: pwTop, unit: " W", color: warnColor,
      maxLabel: `${pwTop.toFixed(0)} W`,
    });
    const clockSeries = gpus.map((g, i) => ({
      name: `GPU ${g.index ?? i}`, color: gpuChartColor(i),
      values: gpuHistory(g.index ?? i).clock,
    }));
    const vramSeries = gpus.map((g, i) => ({
      name: `GPU ${g.index ?? i}`, color: gpuChartColor(i),
      values: gpuHistory(g.index ?? i).vram,
    }));
    let clockPeak = 100;
    clockSeries.forEach((s) => s.values.forEach((v) => { if (v > clockPeak) clockPeak = v; }));
    clockPeak *= 1.15;
    drawMultiLineChart($("#gpu-load-chart"), clockSeries, {
      max: clockPeak, unit: " MHz", maxLabel: Math.round(clockPeak) + " MHz",
    });
    if (totalGiB > 0) {
      drawMultiLineChart($("#gpu-vram-chart"), vramSeries, {
        max: totalGiB, unit: " GiB",
        maxLabel: `${totalGiB.toFixed(1)} GiB`,
      });
    } else {
      drawMultiLineChart($("#gpu-vram-chart"), [], { max: 1, unit: " GiB", maxLabel: "—" });
    }
    const pciePeak = Math.max(Math.max(...hwHistory.pcie, 0.5) * 1.15, 1);
    drawLineChart($("#pcie-chart"), hwHistory.pcie, {
      max: pciePeak, unit: " GB/s", color: accent,
      maxLabel: pciePeak.toFixed(1) + " GB/s",
    });
  }

  function renderMachine() {
    const hw = store.hw || {};
    const cpu = hw.cpu || {};
    const mem = hw.memory || {};
    const gpus = (hw.gpus || []).slice()
      .sort((a, b) => Number(a.index ?? 0) - Number(b.index ?? 0));
    const mods = (mem.modules || []).map((m) => `${m.size_gib} GiB${m.speed ? ` / ${m.speed} MT/s` : ""}`).join("，");
    const gpuRows = gpus.length
      ? gpus.map((g, i) => {
        const role = gpus.length > 1 ? (i === 0 ? "主卡" : (i === 1 ? "副卡" : t("卡 {n}", { n: i + 1 }))) : "";
        return [
          gpus.length > 1 ? t("显卡 {n}", { n: g.index ?? i }) : "显卡",
          `${role ? role + " · " : ""}${g.name || "NVIDIA GPU"} · ${g.vram_total_mib} MiB`,
        ];
      })
      : [["显卡", "未检测到"]];
    const rows = [
      ["CPU", `${cpu.name || "—"} · ${cpu.cores || "?"} 核 ${cpu.threads || "?"} 线程`],
      ["内存", `${fmtBytes(mem.total)}${mods ? ` · ${mods}` : ""}`],
      ...gpuRows,
      ["磁盘", `${(hw.disk || {}).drive || "C:"} · ${fmtBytes((hw.disk || {}).total)}`],
    ];
    $("#dt-machine").innerHTML = rows
      .map(([k, v]) => `<div class="kv"><span>${k}</span><b>${escapeHtml(String(v))}</b></div>`)
      .join("");
  }

  async function scanPaths() {
    const btn = $("#st-scan");
    if (!btn) return;
    btn.disabled = true;
    btn.textContent = "扫描中…";
    try {
      const data = await api("/api/scan-paths");
      renderScanResult(data);
    } catch (err) {
      toast("扫描失败：" + err, true);
    } finally {
      btn.disabled = false;
      btn.textContent = "扫描路径";
    }
  }

  function renderScanResult(data) {
    const box = $("#scan-result");
    if (!box) return;
    const rows = (data && data.paths) || [];
    if (!rows.length) { box.hidden = true; return; }
    box.hidden = false;
    box.innerHTML = rows.map((r) => `
      <div class="scan-row">
        <span class="dot ${r.ok ? "dot-loaded" : (r.exists ? "dot-starting" : "dot-error")}" style="margin-top:5px"></span>
        <span class="scan-kind">${escapeHtml(r.kind)}</span>
        <span class="scan-main">
          <div class="scan-path">${escapeHtml(r.path || "")}</div>
          <div class="scan-detail">${escapeHtml(r.detail || "")}</div>
        </span>
      </div>`).join("");
  }

  async function loadDetect() {
    const model = store.settings.last_model || "";
    const data = await api("/api/detect?model=" + encodeURIComponent(model));
    if (!data.ok) return;
    store.detect = data;
    $("#dt-ok").textContent = data.summary.ok;
    $("#dt-warn").textContent = data.summary.warn;
    $("#dt-fail").textContent = data.summary.fail;
    $("#dt-at").textContent = new Date().toLocaleTimeString("zh-CN", { hour12: false });

    const wrap = $("#dt-items");
    wrap.innerHTML = "";
    data.items.forEach((item) => {
      const div = document.createElement("div");
      div.className = "item";
      const cls = { ok: "dot-loaded", warn: "dot-starting", fail: "dot-error", info: "dot-idle" }[item.status] || "dot-idle";
      div.innerHTML = `
        <span class="dot ${cls}"></span>
        <div class="item-main">
          <div class="item-title">${escapeHtml(item.title)}</div>
          <div class="item-detail">${escapeHtml(item.detail || "")}</div>
          ${item.hint && item.status !== "ok" && item.status !== "info"
            ? `<div class="item-hint">${escapeHtml(item.hint)}</div>` : ""}
        </div>`;
      if (item.action) {
        const actBtn = document.createElement("button");
        actBtn.className = "btn small primary item-action";
        actBtn.textContent = item.action.label || "修复";
        actBtn.addEventListener("click", () => runDetectAction(item.action, actBtn));
        div.appendChild(actBtn);
      }
      wrap.appendChild(div);
    });
  }

  let fixTimer = null;

  async function runDetectAction(action, btn) {
    if (!action) return;
    if (action.kind === "page") { go(action.page || "engines"); return; }
    if (action.target === "cuda") {
      if (!window.confirm("安装 CUDA 13 工具包约 3 GB，可能需要几分钟，继续？")) return;
    }
    if (btn) btn.disabled = true;
    const res = await api("/api/fix/run", { target: action.target });
    if (!res.ok) { toast(res.error || "启动修复失败", true); if (btn) btn.disabled = false; return; }
    const box = $("#fix-box");
    if (box) box.hidden = false;
    const title = $("#fix-title");
    if (title) title.textContent = action.target === "cuda" ? "正在修复 CUDA 环境" : "正在修复 Python 依赖";
    const bar = $("#fix-bar");
    if (bar) bar.style.width = "0%";
    const pct = $("#fix-pct");
    if (pct) pct.textContent = "0%";
    const status = $("#fix-status");
    if (status) status.textContent = "准备中";
    if (fixTimer) clearInterval(fixTimer);
    fixTimer = setInterval(pollFix, 1200);
    await pollFix();
  }

  async function pollFix() {
    const st = await api("/api/fix/status");
    if (!st || !st.ok) return;
    const log = $("#fix-log");
    if (log) log.textContent = (st.log || []).join("\n");
    const pctNum = Math.max(0, Math.min(100, Number(st.progress) || 0));
    const bar = $("#fix-bar");
    if (bar) bar.style.width = `${pctNum}%`;
    const pct = $("#fix-pct");
    if (pct) pct.textContent = `${pctNum}%`;
    const status = $("#fix-status");
    if (status) status.textContent = st.status || (st.phase === "done" ? "完成" : "进行中");
    const title = $("#fix-title");
    if (title) {
      title.textContent = st.phase === "done" ? "修复完成"
        : st.phase === "error" ? "修复失败"
        : "正在修复…";
    }
    if (!st.running) {
      if (fixTimer) { clearInterval(fixTimer); fixTimer = null; }
      toast(st.phase === "done" ? "修复完成" : (st.error || "修复失败"), st.phase !== "done");
      await loadDetect();
    }
  }

  async function testRequest() {
    const btn = $("#dt-test");
    btn.disabled = true;
    btn.textContent = "请求中…";
    try {
      const data = await api("/api/detect/test", {});
      const box = $("#dt-test-body");
      box.hidden = false;
      const r = data.result || {};
      box.innerHTML = r.ok
        ? `<div class="big">${fmtNum(r.tps, 1)} tok/s · ${r.seconds}s</div>
           <div class="hint">prompt ${r.prompt_tokens} tokens · 生成 ${r.completion_tokens} tokens · finish=${escapeHtml(r.finish || "-")}</div>
           <div class="quote">${escapeHtml(r.text || "（空回复）")}</div>`
        : `<div class="big" style="color:var(--fail)">失败</div><div class="hint">${escapeHtml(r.error || "未知错误")}</div>`;
    } finally {
      btn.disabled = false;
      btn.textContent = "测试请求";
    }
  }

  /* ---------------- 设置 ---------------- */
  function fillSettings() {
    const s = store.settings;
    // 只看「状态有没有拿到」，不能因为 engine_dir 为空就当成没加载完：
    // 没装引擎时其它设置也要能改、能保存
    if (!s || typeof s !== "object" || !Object.keys(s).length) {
      store.settingsFilled = false;
      return;
    }
    store.settingsFilled = true;
    $("#st-engine").value = s.engine_dir || "";
    const winSelect = $("#st-window-mode");
    if (winSelect) winSelect.value = s.window_mode || "webview";
    api("/api/window").then((info) => {
      const hint = $("#st-window-state");
      if (!hint) return;
      hint.textContent = info.available
        ? t("WebView2 {version} 已就绪", { version: info.webview2 })
        : t("未检测到 WebView2，将回退 Edge");
    }).catch(() => {});
    $("#st-watchdog").value = s.watchdog_seconds ?? 45;
    const closeSelect = $("#st-close-action");
    if (closeSelect) closeSelect.value = s.window_close_action || "ask";
    $("#st-autostart").checked = !!s.autostart;
    $("#st-autostart-hidden").checked = s.autostart_hidden !== false;
    $("#st-autostart-hidden").disabled = !s.autostart;
    $("#st-web-lan").checked = !!s.web_lan;
    $("#st-web-token").value = s.web_token || "";
    const engRootInput = $("#st-engine-root");
    if (engRootInput && !engRootInput.matches(":focus")) engRootInput.value = s.engine_root || "";
    const engRootHint = $("#st-eng-root-hint");
    if (engRootHint) engRootHint.textContent = s.engine_root || t("默认：工作区\\engines");
    $("#st-model-source").value = s.model_source || "huggingface";
    $("#st-ms-token").value = s.modelscope_token || "";
    $("#st-src-state").textContent = (s.model_source === "modelscope" ? "魔搭" : "HuggingFace")
      + (s.model_source === "modelscope" && !s.modelscope_token ? " · 缺令牌" : "");
    const authState = $("#st-auth-state");
    if (authState) {
      const fails = s.login_max_fails ?? 5;
      const lock = s.login_lock_minutes ?? 30;
      authState.textContent = (s.password_set ? "密码已设置" : "未设密码（外部访问会被拒绝）")
        + ` · 失败 ${fails} 次锁 ${lock} 分钟`;
    }
    const authUser = $("#st-auth-user");
    if (authUser && !authUser.matches(":focus")) authUser.value = s.auth_user || "admin";
    const localeSel = $("#st-locale");
    if (localeSel) localeSel.value = s.locale || "auto";
    const authFails = $("#st-auth-fails");
    if (authFails && !authFails.matches(":focus")) authFails.value = s.login_max_fails ?? 5;
    const authLock = $("#st-auth-lock");
    if (authLock && !authLock.matches(":focus")) authLock.value = s.login_lock_minutes ?? 30;
    applyTheme();
    renderWebState();
    fillAutoModelSelect(s.auto_model || "");
    renderAutostartState();
    renderDirs();
  }

  function fillAutoModelSelect(selected) {
    const sel = $("#st-auto-model");
    if (!sel) return;
    sel.innerHTML = "";
    const none = document.createElement("option");
    none.value = "";
    none.textContent = "不自动运行";
    sel.appendChild(none);
    (store.models || []).forEach((m) => {
      const opt = document.createElement("option");
      opt.value = m.path;
      opt.textContent = m.name + (m.valid ? "" : "（无效）");
      if (m.path === selected) opt.selected = true;
      sel.appendChild(opt);
    });
    if (selected && !store.models.some((m) => m.path === selected)) {
      const missing = document.createElement("option");
      missing.value = selected;
      missing.textContent = selected.split("\\").pop().replace(/\.basalt$/i, "") + "（已不在列表）";
      missing.selected = true;
      sel.appendChild(missing);
    }
    sel.value = selected || "";
  }

  function renderWebState() {
    const web = store.web || {};
    const el = $("#st-web-state");
    if (!el) return;
    el.textContent = web.lan ? "已开启" : "未开启";
    const uiPort = web.port || 8799;
    const local = $("#st-web-local");
    if (local) local.textContent = `http://127.0.0.1:${uiPort}/`;
    const urls = $("#st-web-urls");
    if (urls) {
      urls.textContent = web.lan && (web.urls || []).length
        ? web.urls.join("   ")
        : "（未开启：只有本机 127.0.0.1 能打开）";
    }
  }

  function renderAutostartState() {    const info = store.autostartInfo || {};
    const el = $("#st-autostart-state");
    if (!el) return;
    if (info.enabled) {
      el.textContent = "注册表已登记开机自启";
      el.title = info.command || "";
    } else {
      el.textContent = store.settings.autostart ? "设置里开了，注册表还没写入" : "未登记开机自启";
      el.title = "";
    }
  }

  function renderDirs() {
    const wrap = $("#st-dirs");
    wrap.innerHTML = "";
    (store.settings.models_dirs || []).forEach((dir, i) => {
      const div = document.createElement("div");
      div.className = "dir-item";
      div.innerHTML = `<code>${escapeHtml(dir)}</code><button class="mini" data-i="${i}">删除</button>`;
      div.querySelector("button").addEventListener("click", () => {
        store.settings.models_dirs.splice(i, 1);
        renderDirs();
      });
      wrap.appendChild(div);
    });
    if (!(store.settings.models_dirs || []).length) {
      wrap.innerHTML = `<div class="hint">（还没有模型目录）</div>`;
    }
  }

  async function saveSettings() {
    if (!store.settingsFilled) fillSettings();     // 可能是守卫错过了一次填充
    if (!store.settingsFilled) {
      toast("设置还没加载完，稍等一下再保存", true);
      return;
    }
    const settings = {
      engine_dir: $("#st-engine").value.trim(),
      window_mode: $("#st-window-mode") ? $("#st-window-mode").value : (store.settings || {}).window_mode || "webview",
      window_close_action: $("#st-close-action") ? $("#st-close-action").value : ((store.settings || {}).window_close_action || "ask"),
      watchdog_seconds: Number($("#st-watchdog").value) || 0,
      models_dirs: store.settings.models_dirs || [],
      autostart: $("#st-autostart").checked,
      autostart_hidden: $("#st-autostart-hidden").checked,
      auto_model: $("#st-auto-model").value || "",
      model_source: $("#st-model-source").value,
      modelscope_token: $("#st-ms-token").value.trim(),
    };
    const res = await api("/api/settings", { settings });
    if (res.ok) {
      store.settings = res.settings;
      store.autostartInfo = { enabled: !!res.autostart, command: (store.autostartInfo || {}).command || "" };
      toast("已保存");
      fillSettings();
      await poll();
    } else {
      toast(res.error || "保存失败", true);
    }
  }


  let settingsSaveTimer = null;
  function scheduleSettingsSave() {
    if (settingsSaveTimer) clearTimeout(settingsSaveTimer);
    settingsSaveTimer = setTimeout(() => saveSettings(), 500);
  }

  /* ---------------- 事件绑定 ---------------- */
  /* ---------------- 引擎管理 ---------------- */
  let engPollTimer = null;

  function engCmp(a, b) {
    const parse = (s) => {
      const m = String(s || "").match(/(\d+)\.(\d+)\.(\d+)(?:[-.]([0-9A-Za-z.]+))?/);
      return m ? [parseInt(m[1], 10), parseInt(m[2], 10), parseInt(m[3], 10), m[4] || ""] : [0, 0, 0, ""];
    };
    const pa = parse(a);
    const pb = parse(b);
    for (let i = 0; i < 3; i += 1) {
      if (pa[i] !== pb[i]) return pa[i] - pb[i];
    }
    const sa = pa[3];
    const sb = pb[3];
    if (sa === sb) return 0;
    if (!sa) return -1;
    if (!sb) return 1;
    const la = (sa.match(/^[A-Za-z]+/) || [""])[0].toLowerCase();
    const lb = (sb.match(/^[A-Za-z]+/) || [""])[0].toLowerCase();
    if (la !== lb) return la < lb ? -1 : 1;
    const na = parseInt((sa.match(/\d+/) || ["0"])[0], 10);
    const nb = parseInt((sb.match(/\d+/) || ["0"])[0], 10);
    if (na !== nb) return na - nb;
    return sa < sb ? -1 : sa > sb ? 1 : 0;
  }

  async function loadEngines() {
    const data = await api("/api/engines");
    if (!data.ok) return;
    store.engines = data;
    renderEngines();
    renderEngDownload();
  }

  function renderEngines() {
    const d = store.engines || {};
    const list = d.engines || [];
    const active = d.active || {};
    const upd = d.update || {};
    const s = store.settings || {};

    $("#eng-cur-name").textContent = active.valid ? active.name : "未选择引擎";
    $("#eng-cur-meta").textContent = active.valid
      ? `v${active.version} · ${active.size_mb} MB`
      : "到下面的列表里选一个，或下载一个新版本";
    $("#eng-cur-path").textContent = active.path || "";
    const phase = (store.engine || {}).phase || "idle";
    $("#eng-cur-badge").textContent = ["loaded", "external"].includes(phase) ? "运行中"
      : (phase === "starting" || phase === "ready" ? "加载中" : "");

    const body = $("#eng-body");
    body.innerHTML = "";
    $("#eng-empty").hidden = list.length > 0;
    $("#eng-count").textContent = list.length ? `${list.length} 个版本` : "—";
    const unhide = $("#eng-unhide");
    if (unhide) { unhide.hidden = !(d.hidden > 0); unhide.textContent = `恢复已移除的引擎（${d.hidden || 0}）`; }
    list.forEach((row) => {
      const tr = document.createElement("tr");
      const tags = [
        row.active ? '<span class="tag ok">当前</span>' : "",
        row.newest ? '<span class="tag">最新</span>' : "",
        row.valid ? "" : `<span class="tag bad">无效</span>`,
      ].join(" ");
      const canDelete = row.in_repo && !row.active;
      tr.innerHTML = `
        <td><div class="name">v${escapeHtml(row.version || "?")}</div>${row.valid ? "" : `<div class="path" style="color:var(--fail)">${escapeHtml(row.error || "")}</div>`}</td>
        <td><div class="path" title="${escapeHtml(row.path)}">${escapeHtml(row.path)}</div></td>
        <td>${row.size_mb ? row.size_mb + " MB" : "—"}</td>
        <td>${tags}</td>
        <td class="right"><div class="row-actions">
          ${row.active ? "" : `<button class="mini" data-act="activate" data-path="${escapeHtml(row.path)}">设为当前</button>`}
          <button class="mini" data-act="repair" data-path="${escapeHtml(row.path)}">修复环境</button>
          <button class="mini" data-act="reveal" data-path="${escapeHtml(row.path)}">打开目录</button>
          <button class="mini" data-act="remove" data-path="${escapeHtml(row.path)}">移除</button>
        </div></td>`;
      body.appendChild(tr);
    });
    body.querySelectorAll("button[data-act]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const act = btn.dataset.act;
        if (act === "activate") { await activateEngine(btn.dataset.path); }
        else if (act === "repair") { await repairEngine(btn.dataset.path, btn); }
        else if (act === "reveal") { await api("/api/engines/reveal", { path: btn.dataset.path }); }
        else if (act === "remove") { openRemoveDialog(btn.dataset.path); }
      });
    });

    const repoSel = $("#eng-repo");
    const repoCustom = $("#eng-repo-custom");
    const curRepo = d.repo || s.engine_repo || "";
    const knownRepo = (d.repos || []).some((r) => r.repo === curRepo);
    if (repoSel && !repoSel.options.length) {
      (d.repos || []).forEach((r) => {
        const opt = document.createElement("option");
        opt.value = r.repo;
        opt.textContent = r.label;
        repoSel.appendChild(opt);
      });
      const customOpt = document.createElement("option");
      customOpt.value = "custom";
      customOpt.textContent = "自定义…";
      repoSel.appendChild(customOpt);
    }
    if (repoSel) repoSel.value = knownRepo ? curRepo : "custom";
    if (repoCustom && curRepo && !knownRepo && !repoCustom.value) repoCustom.value = curRepo;

    const mirror = $("#eng-mirror");
    if (mirror && !mirror.options.length) {
      (d.mirrors || []).forEach((m) => {
        const opt = document.createElement("option");
        opt.value = m.id;
        opt.textContent = m.label;
        mirror.appendChild(opt);
      });
    }
    if (mirror) mirror.value = s.engine_mirror || "direct";
    $("#eng-auto").value = s.engine_auto_check === false ? "0" : "1";
    $("#eng-pre").value = s.engine_include_prerelease ? "1" : "0";

    const latest = upd.latest || {};
    const installedMax = list.reduce((acc, r) => (engCmp(r.version, acc) > 0 ? r.version : acc), "0");
    const newer = latest.version ? engCmp(latest.version, installedMax) > 0 : false;
    $("#eng-upd-at").textContent = upd.checked_at ? `上次检查 ${upd.checked_at}` : "—";
    const errNote = upd.error ? `（${upd.error}）` : "";
    if (!latest.version) {
      $("#eng-upd-text").textContent = upd.error || "还没有检查过更新。";
    } else if (newer) {
      $("#eng-upd-text").textContent =
        `发现新版本 v${latest.version}（${(latest.published_at || "").slice(0, 10)}），当前最高 v${installedMax === "0" ? "未安装" : installedMax}。${errNote}`;
    } else {
      $("#eng-upd-text").textContent = `已是最新版本 v${latest.version}。${errNote}`;
    }
    $("#eng-download").hidden = !newer;
    $("#eng-download").dataset.version = latest.version || "";
    $("#eng-release").hidden = !latest.html_url;
    $("#eng-release").dataset.url = latest.html_url || "";
  }

  function renderEngDownload() {
    const dl = (store.engines || {}).download || {};
    const wrap = $("#eng-dl-wrap");
    const bar = $("#eng-dl-bar");
    const text = $("#eng-dl-text");
    const show = dl.running || ["done", "error", "cancelled"].includes(dl.phase);
    wrap.hidden = !show;
    text.hidden = !show;
    const cancel = $("#eng-cancel");
    if (cancel) { cancel.hidden = !dl.running; cancel.disabled = dl.phase === "cancelling"; }
    if (!show) return;
    const pct = dl.total ? Math.min(100, Math.round((dl.done / dl.total) * 100)) : 0;
    bar.style.width = `${dl.running ? pct : 100}%`;
    if (dl.phase === "cancelling") {
      text.textContent = "正在取消…";
      bar.style.width = `${pct}%`;
    } else if (dl.phase === "download") {
      const mb = (n) => (n / 1024 / 1024).toFixed(1);
      text.textContent = `下载中 ${pct}% · ${mb(dl.done)} / ${mb(dl.total)} MB · ${mb(dl.speed)} MB/s`;
    } else if (dl.phase === "install") {
      text.textContent = "下载完成，正在解压安装…";
    } else if (dl.phase === "done") {
      text.textContent = dl.message || "已安装";
    } else if (dl.phase === "cancelled") {
      text.textContent = "已取消，可重新下载";
    } else if (dl.phase === "error") {
      text.textContent = dl.error || "下载失败";
    }
  }

  async function pollEngDownload() {
    const res = await api("/api/engines/download/status");
    if (res.ok) {
      store.engines = store.engines || {};
      store.engines.download = res.download;
      renderEngDownload();
      if (!res.download.running) {
        clearInterval(engPollTimer); engPollTimer = null;
        if (res.download.phase === "done") { toast(res.download.message || "已安装"); await loadEngines(); }
        else if (res.download.phase === "cancelled") { toast("已取消"); await loadEngines(); }
        else if (res.download.phase === "error") { toast(res.download.error || "下载失败", true); await loadEngines(); }
      }
    }
  }

  async function activateEngine(path) {
    let res = await api("/api/engines/activate", { path });
    if (!res.ok && /运行/.test(res.error || "")) {
      if (!confirm("引擎正在运行。停止引擎并切换版本？")) return;
      await api("/api/engine/stop", {});
      await new Promise((r) => setTimeout(r, 1200));
      res = await api("/api/engines/activate", { path });
    }
    toast(res.message || res.error, !res.ok);
    if (res.ok) { await poll(); await loadEngines(); }
  }

  async function repairEngine(path, btn) {
    const res = await api("/api/engines/repair", { path });
    if (!res.ok) { toast(res.error || "修复启动失败", true); return; }
    toast(res.message || "已开始修复环境");
    const label = btn ? btn.textContent : "";
    if (btn) btn.disabled = true;
    const t0 = Date.now();
    let st = null;
    for (;;) {
      await new Promise((r) => setTimeout(r, 2500));
      try { st = await api("/api/fix/status"); } catch (e) { st = null; }
      if (!st || !st.running) break;
      if (btn) btn.textContent = "修复中 " + (st.progress || 0) + "%";
      if (Date.now() - t0 > 1800000) break;
    }
    if (btn) { btn.disabled = false; btn.textContent = label; }
    if (st && st.error) toast("环境修复失败:" + st.error, true);
    else toast("环境修复完成");
    await loadEngines();
  }

  function openRemoveDialog(path) {
    const row = ((store.engines || {}).engines || []).find((e) => e.path === path);
    if (!row) return;
    if (row.active) { toast("当前引擎不能移除，先切换到别的版本", true); return; }
    const modal = $("#eng-modal");
    modal.dataset.path = path;
    $("#eng-modal-title").textContent = `移除引擎 v${row.version}`;
    $("#eng-modal-text").textContent = row.path;
    const del = $("#eng-modal-del");
    del.checked = false;
    $("#eng-modal-del-label").textContent =
      `同时删除引擎文件${row.size_mb ? `（${row.size_mb} MB）` : ""}`;
    $("#eng-modal-warn").hidden = true;
    const ok = $("#eng-modal-ok");
    ok.textContent = "移除";
    ok.className = "btn primary";
    modal.hidden = false;
    del.focus();
  }

  function closeRemoveDialog() {
    const modal = $("#eng-modal");
    if (modal) modal.hidden = true;
  }

  async function confirmRemoveEngine() {
    const modal = $("#eng-modal");
    const path = modal.dataset.path || "";
    const deleteFiles = $("#eng-modal-del").checked;
    closeRemoveDialog();
    const res = await api("/api/engines/remove", { path, delete_files: deleteFiles });
    toast(res.message || res.error, !res.ok);
    if (res.ok) await loadEngines();
  }

  async function checkEngineUpdate(force) {
    const res = await api(`/api/engines/check?force=${force ? 1 : 0}`);
    if (res.ok) {
      store.engines = store.engines || {};
      store.engines.update = res.update;
      renderEngines();
      toast(res.update.error || (res.update.latest ? `最新版本 v${res.update.latest.version}` : "已检查"),
            Boolean(res.update.error));
    } else {
      toast(res.error || "检查失败", true);
    }
  }

  function bindEngines() {
    // 委托到 document：即使绑定时机早于元素解析也不会失效
    document.addEventListener("click", (ev) => {
      const t = ev.target;
      if (!(t instanceof Element)) return;
      if (t.closest("#eng-modal-cancel")) { ev.preventDefault(); closeRemoveDialog(); return; }
      if (t.closest("#eng-modal-ok")) { ev.preventDefault(); confirmRemoveEngine(); return; }
      if (t.id === "eng-modal") { closeRemoveDialog(); }
    });
    document.addEventListener("change", (ev) => {
      if (ev.target && ev.target.id === "eng-modal-del") {
        const del = $("#eng-modal-del");
        $("#eng-modal-warn").hidden = !del.checked;
        $("#eng-modal-ok").textContent = del.checked ? "删除文件并移除" : "移除";
      }
    });
    document.addEventListener("keydown", (ev) => {
      const modal = $("#eng-modal");
      if (ev.key === "Escape" && modal && !modal.hidden) closeRemoveDialog();
    });
    on("#eng-unhide", "click", async () => {
      const res = await api("/api/engines/unhide", {});
      toast(res.message || res.error, !res.ok);
      if (res.ok) await loadEngines();
    });
    on("#eng-check", "click", () => checkEngineUpdate(true));
    on("#eng-rescan", "click", async () => { await loadEngines(); toast("已重新检测"); });
    on("#eng-open-cur", "click", async () => {
      const active = (store.engines || {}).active || {};
      if (!active.path) { toast("还没有选择引擎", true); return; }
      await api("/api/engines/reveal", { path: active.path });
    });
    on("#eng-release", "click", () => {
      const url = $("#eng-release").dataset.url;
      if (url) window.open(url, "_blank");
    });
    on("#eng-cancel", "click", async () => {
      const btn = $("#eng-cancel");
      if (btn) { btn.disabled = true; }
      const text = $("#eng-dl-text");
      if (text) text.textContent = "正在取消…";
      const res = await api("/api/engines/download/cancel", {});
      toast(res.message || res.error, !res.ok);
    });
    on("#eng-download", "click", async () => {
      const version = $("#eng-download").dataset.version || "";
      const res = await api("/api/engines/download", { version });
      toast(res.message || res.error, !res.ok);
      if (res.ok) {
        if (engPollTimer) clearInterval(engPollTimer);
        engPollTimer = setInterval(pollEngDownload, 900);
        await pollEngDownload();
      }
    });
    // 更新卡片里的选项改动即保存
    const saveEngSettings = async () => {
      const choice = $("#eng-repo").value;
      const repo = choice === "custom" ? $("#eng-repo-custom").value.trim() : choice;
      const settings = {
        engine_repo: repo,
        engine_mirror: $("#eng-mirror").value,
        engine_auto_check: $("#eng-auto").value === "1",
        engine_include_prerelease: $("#eng-pre").value === "1",
      };
      const res = await api("/api/settings", { settings });
      if (!res.ok) { toast(res.error || "保存失败", true); return; }
      store.settings = res.settings;
      toast("已保存");
    };
    ["#eng-repo", "#eng-repo-custom", "#eng-mirror", "#eng-auto", "#eng-pre"].forEach((sel) => {
      on(sel, "change", saveEngSettings);
    });
    on("#eng-import", "click", async () => {
      const picked = await api("/api/models/pick", { mode: "zip" });
      if (!picked.ok || !picked.path) return;
      const res = await api("/api/engines/import", { zip: picked.path });
      toast(res.message || res.error, !res.ok);
      if (res.ok) await loadEngines();
    });
  }

  function bind() {
    // 概览
    on("#ov-start", "click", async () => { await startEngine(); go("run"); });
    on("#ov-stop", "click", stopEngine);
    on("#ov-restart", "click", restartEngine);
    // 热门模型（来源在设置里选）
    on("#hot-refresh", "click", () => { loadHot(true); toast("正在刷新榜单…"); });
    on("#hot-source-btn", "click", () => { go("settings"); });
    on("#st-engine-root", "change", async () => {
      const value = $("#st-engine-root").value.trim();
      const res = await api("/api/settings", { settings: { engine_root: value } });
      toast(res.ok ? "已保存引擎仓库" : (res.error || "保存失败"), !res.ok);
      if (res.ok) {
        store.settings = res.settings;
        const hint = $("#st-eng-root-hint");
        if (hint) hint.textContent = value || t("默认：工作区\\engines");
      }
    });
    on("#st-engine-root-reset", "click", async () => {
      $("#st-engine-root").value = "";
      const res = await api("/api/settings", { settings: { engine_root: "" } });
      toast(res.ok ? "已恢复默认引擎仓库" : (res.error || "保存失败"), !res.ok);
      if (res.ok) {
        store.settings = res.settings;
        const hint = $("#st-eng-root-hint");
        if (hint) hint.textContent = t("默认：工作区\\engines");
      }
    });

    async function saveSource() {
      const settings = {
        model_source: $("#st-model-source").value,
        modelscope_token: $("#st-ms-token").value.trim(),
      };
      const res = await api("/api/settings", { settings });
      if (!res.ok) { toast(res.error || "保存失败", true); return; }
      store.settings = res.settings;
      toast("来源已保存");
      await poll();
      fillSettings();
      await loadHot(true);
    }
    on("#st-src-test", "click", async () => { await loadHot(true); toast("已拉取一次榜单"); });

    // 登录账号
    // 密码框被浏览器自动填充时不要误提交：只有人手输入过才算数
    ["#st-auth-pass", "#st-auth-pass2"].forEach((sel) => {
      const el = $(sel);
      if (el) {
        ["input", "keydown", "paste"].forEach((ev) =>
          el.addEventListener(ev, () => { el.dataset.touched = "1"; }));
      }
    });

    async function saveAuth() {
      const user = ($("#st-auth-user").value || "").trim();
      const passEl = $("#st-auth-pass");
      const pass2El = $("#st-auth-pass2");
      const pass = passEl.value || "";
      const pass2 = pass2El.value || "";
      const touched = passEl.dataset.touched === "1" || pass2El.dataset.touched === "1";
      if (!user) { toast("用户名不能为空", true); return; }

      if (pass || pass2) {
        if (!touched) {
          toast("密码框是浏览器自动填的，请手动输入一次", true);
          passEl.value = ""; pass2El.value = "";
          return;
        }
        if (pass !== pass2) { toast("两次输入的密码不一样", true); return; }
        if (pass.length < 8) { toast("密码至少 8 位", true); return; }
        if (!window.confirm("确定修改登录密码？改完之后所有已登录的设备都会掉线。")) return;
      }

      const payload = {
        settings: {
          auth_user: user,
          login_max_fails: Number($("#st-auth-fails").value) || 5,
          login_lock_minutes: Number($("#st-auth-lock").value) || 30,
        },
      };
      if (pass) { payload.password = pass; payload.password_confirm = pass2; }

      const res = await api("/api/settings", payload);
      if (!res.ok) { toast(res.error || "保存失败", true); return; }
      store.settings = res.settings;
      passEl.value = ""; pass2El.value = "";
      delete passEl.dataset.touched;
      delete pass2El.dataset.touched;
      fillSettings();
      toast(pass ? "账号已更新（其它已登录的设备会失效）" : "用户名已保存");
    }
    on("#st-auth-logout", "click", async () => {
      await api("/api/logout", {});
      location.reload();
    });
    on("#st-auth-unlock", "click", async () => {
      const res = await api("/api/auth/unlock", {});
      toast(res.message || res.error || "已处理", !res.ok);
    });

    const localeSelect = $("#st-locale");
    if (localeSelect) {
      localeSelect.addEventListener("change", async () => {
        const value = localeSelect.value;
        if (window.I18N) await window.I18N.setLocale(window.I18N.resolve(value));
        const res = await api("/api/settings", { settings: { locale: value } });
        if (res && res.ok) store.settings = res.settings;
        syncQuickControls();
        toast("界面语言已切换");
      });
    }

    // 侧栏快捷配置：语言 / 配色
    const qTheme = $("#q-theme");
    if (qTheme) {
      qTheme.addEventListener("change", async () => {
        const mode = qTheme.value;
        const res = await api("/api/settings", { settings: { theme: mode } });
        if (!res.ok) { toast(res.error || "保存失败", true); syncQuickControls(); return; }
        store.settings = res.settings;
        applyTheme();
        renderThemePicker();
      });
    }
    const qLocale = $("#q-locale");
    if (qLocale) {
      qLocale.addEventListener("change", async () => {
        const value = qLocale.value;
        if (window.I18N) await window.I18N.setLocale(window.I18N.resolve(value));
        const res = await api("/api/settings", { settings: { locale: value } });
        if (res && res.ok) store.settings = res.settings;
        syncQuickControls();
        toast("界面语言已切换");
      });
    }

    // 外观：白天 / 夜间 / 跟随系统
    $$("[data-theme-opt]").forEach((btn) => {
      btn.addEventListener("click", () => setTheme(btn.dataset.themeOpt));
    });
    if (window.matchMedia) {
      THEME_MQ.addEventListener("change", () => { if (themeMode() === "auto") applyTheme(); });
    }

    // 上下文下拉：切换时更新 KV 估算
    on("#run-ctx", "change", () => {
      $("#run-ctx-note").textContent = ctxNote($("#run-ctx").value);
    });

    // 模型
    on("#md-import", "click", importModel);
    bindEngines();
    on("#md-refresh", "click", loadModels);
    on("#md-path-add", "click", async () => {
      const path = $("#md-path").value.trim();
      if (!path) return;
      const res = await api("/api/models/import", { path });
      toast(res.message || res.error, !res.ok);
      if (res.ok) { $("#md-path").value = ""; await loadModels(); await poll(); }
    });
    on("#md-wb-config", "click", async () => {
      const model = store.settings.last_model || (store.models.find((r) => r.valid) || {}).path;
      if (!model) { toast("请先选择一个 .basalt 模型", true); return; }
      const res = await api("/api/workbuddy/configure", { model });
      toast(res.message || res.error, !res.ok);
      if (res.ok) $("#md-wb-state").textContent = `已写入 ${res.path}；重启 WorkBuddy 后生效`;
    });
    on("#md-wb-copy", "click", async () => {
      const model = store.settings.last_model || (store.models.find((r) => r.valid) || {}).path;
      if (!model) { toast("请先选择一个 .basalt 模型", true); return; }
      const res = await api("/api/workbuddy/preview?model=" + encodeURIComponent(model));
      if (!res.ok) { toast(res.error || "预览失败", true); return; }
      const copied = await api("/api/clipboard", { text: JSON.stringify(res.entry, null, 2) });
      toast(copied.ok ? "已复制 WorkBuddy 模型配置 JSON" : "复制失败，请手动复制");
    });
    on("#md-dsh-config", "click", async () => {
      const model = store.settings.last_model || (store.models.find((r) => r.valid) || {}).path;
      if (!model) { toast("请先选择一个 .basalt 模型", true); return; }
      const res = await api("/api/harness/configure", { model });
      toast(res.message || res.error, !res.ok);
      if (res.ok) await loadHarnessStatus();
    });
    on("#md-dsh-copy", "click", async () => {
      const model = store.settings.last_model || (store.models.find((r) => r.valid) || {}).path;
      if (!model) { toast("请先选择一个 .basalt 模型", true); return; }
      const res = await api("/api/harness/preview?model=" + encodeURIComponent(model));
      if (!res.ok) { toast(res.error || "预览失败", true); return; }
      const copied = await api("/api/clipboard", { text: res.yaml });
      toast(copied.ok ? "已复制 DeepSeek Harness 配置 YAML" : "复制失败，请手动复制");
    });
    on("#md-preset-apply", "click", async () => {
      if (!confirm("套用 RTX 4070 Ti Super 16 GB / 64 GB 内存的 Basalt-Ada 推荐参数？\n仅适用于该硬件配置，写入前会自动备份，重启引擎后生效。")) return;
      const res = await api("/api/preset/apply", {});
      toast(res.message || res.error, !res.ok);
      if (res.ok) await poll();
      else if (res.error && res.error.includes("未检测到")) await loadPresetEligibility();
    });

    // 运行
    on("#run-start", "click", startEngine);
    on("#run-stop", "click", stopEngine);
    on("#run-restart", "click", restartEngine);

    // 对话（性能自测）
    on("#chat-send", "click", sendChat);
    on("#chat-clear", "click", () => {
      store.chat = { messages: [], decode: [], last: null, busy: false };
      persistChat();
      renderChatPage();
      toast("对话已清空");
    });
    on("#chat-text", "keydown", (ev) => {
      if (ev.key === "Enter" && !ev.shiftKey) {
        ev.preventDefault();
        sendChat();
      }
    });
    ["#chat-temp", "#chat-maxtok", "#chat-effort"].forEach((sel) => {
      $(sel).addEventListener("change", saveChatOpts);
    });
    on("#run-log-clear", "click", () => { store.logLines = []; $("#run-log").textContent = ""; });
    document.addEventListener("click", (ev) => {
      const btn = ev.target.closest("[data-copy]");
      if (!btn) return;
      const target = $("#" + btn.dataset.copy);
      const text = target ? String(target.textContent || "").trim() : "";
      copyText(text, "已复制", target);
    });


    // 路径扫描
    on("#st-scan", "click", scanPaths);

    // 分层规划
    // 启动参数：改动即自动保存，并顺带刷新占用预估
    ["#run-port", "#run-ctx", "#run-kv", "#run-running", "#run-vision", "#run-ple",
     "#run-spec", "#run-vram", "#run-ram", "#run-cache", "#run-extra",
     "#run-peer-reserve", "#run-resident"]
      .forEach((sel) => {
        on(sel, "input", schedulePlan);
        on(sel, "change", schedulePlan);
      });
    on("#run-gpu-mode", "change", () => { syncGpuMode(); schedulePlan(); });
    on("#run-gpus", "change", (ev) => {
      if (ev.target && ev.target.matches('input[type="checkbox"]') && !selectedGpuIds().length) {
        ev.target.checked = true;
        toast("至少保留一张显卡", true);
      }
      syncGpuMode();
      schedulePlan();
    });
    on("#plan-refresh", "click", loadRunPlan);
    on("#run-lan", "change", schedulePlan);
    on("#top-engine", "click", () => go("engines"));
    on("#run-model", "change", () => {
      persistCurrentModel($("#run-model").value);
      schedulePlan();
    });

    // 检测（现在是设置里的自检卡片）
    on("#dt-run", "click", loadDetect);
    on("#dt-test", "click", testRequest);

    // 设置
    // 设置项改动即保存（500ms 防抖），成功给提示
    ["#st-engine", "#st-watchdog", "#st-autostart", "#st-autostart-hidden",
     "#st-close-action", "#st-auto-model"].forEach((sel) => on(sel, "change", scheduleSettingsSave));
    on("#st-window-mode", "change", scheduleSettingsSave);
    on("#st-model-source", "change", saveSource);
    on("#st-ms-token", "change", saveSource);
    on("#st-auth-user", "change", saveAuth);
    on("#st-auth-fails", "change", saveAuth);
    on("#st-auth-lock", "change", saveAuth);
    on("#st-auth-pass2", "change", () => {
      if (($("#st-auth-pass").value || "") || ($("#st-auth-pass2").value || "")) saveAuth();
    });
    on("#st-web-token", "change", applyWeb);
    on("#run-key", "change", saveApiKey);

    on("#st-autostart", "change", () => {
      $("#st-autostart-hidden").disabled = !$("#st-autostart").checked;
    });
    on("#st-copy-autostart", "click", async () => {
      const info = (await api("/api/state")).autostart || {};
      if (!info.enabled || !info.command) { toast("还没有登记开机自启", true); return; }
      copyText(info.command, "已复制自启命令");
    });

    // 局域网 Web 访问
    async function applyWeb() {
      const enabled = $("#st-web-lan").checked;
      const token = $("#st-web-token").value.trim();
      const res = await api("/api/web", { enabled, token });
      if (res.ok) {
        store.settings = res.settings;
        toast(res.message || "已应用");
        fillSettings();
        await poll();
      } else {
        toast(res.error || res.message || "应用失败", true);
        await poll();
      }
    }
    on("#st-web-gen", "click", async () => {
      const bytes = new Uint8Array(4);
      crypto.getRandomValues(bytes);
      $("#st-web-token").value = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
      toast("已生成新访问码，正在应用");
      await applyWeb();
    });
    on("#st-web-copy", "click", () => {
      const web = store.web || {};
      const url = (web.urls || [])[0];
      if (!url) { toast("先开启局域网访问再复制", true); return; }
      copyText(url, "已复制，其他电脑直接在浏览器打开");
    });
    on("#st-web-lan", "change", async () => {
      const tokenInput = $("#st-web-token");
      if ($("#st-web-lan").checked && !tokenInput.value.trim()) {
        const bytes = new Uint8Array(4);
        crypto.getRandomValues(bytes);
        tokenInput.value = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
      }
      await applyWeb();
    });
    on("#run-recommend", "click", async () => {
      const model = $("#run-model").value || (store.settings || {}).last_model || "";
      if (!model) { toast("先选一个模型", true); return; }
      const gpuIds = selectedGpuIds();
      const res = await api("/api/recommend?model=" + encodeURIComponent(model)
        + "&gpu=" + encodeURIComponent(gpuIds.join(",") || "0"));
      if (!res.ok || !res.preset) { toast("这个模型还没有推荐参数", true); return; }
      const rec = res.preset.settings;
      $("#run-kv").value = rec.kv;
      $("#run-kvres").value = rec.kv_resident ?? 0;
      $("#run-ple").value = rec.ple_io;
      $("#run-running").value = rec.max_running;
      if ($("#run-vision")) $("#run-vision").value = rec.vision || "dynamic";
      if (rec.max_context) $("#run-ctx").value = String(rec.max_context);
      $("#run-vram").value = rec.vram_reserve_mib;
      $("#run-ram").value = rec.ram_reserve_mib;
      $("#run-spec").value = rec.spec;
      $("#run-cache").value = rec.expert_cache || "auto";
      if (rec.gpu) setGpuPicker(rec.gpu);
      $("#run-gpu-mode").value = rec.gpu_mode || "";
      $("#run-peer-reserve").value = rec.peer_reserve_mib ?? 0;
      $("#run-resident").value = rec.resident_budget_gib ?? 0;
      syncGpuMode();
      const note = $("#run-rec-note");
      if (note) { note.hidden = false; note.textContent = res.preset.label + "：" + res.preset.note; }
      if (engineBusy()) {
        toast("参数已填入；停止引擎后点「保存并启动」生效");
        return;
      }
      await saveRunNow();
      toast("已应用推荐参数");
    });

    on("#run-key-gen", "click", async () => {
      const res = await api("/api/settings/key", {});
      if (res.ok) {
        store.settings = res.settings;
        $("#run-key").value = res.settings.api_key;
        toast("已生成新的 API Key，重启引擎后生效");
      }
    });
    on("#run-key-copy", "click", () => {
      const key = $("#run-key").value.trim();
      if (!key) { toast("还没有 API Key，点「生成」", true); return; }
      copyText(key, "已复制 API Key", $("#run-key"));
    });
    async function saveApiKey() {
      const res = await api("/api/settings", { settings: { api_key: $("#run-key").value.trim() } });
      if (!res.ok) { toast(res.error || "保存失败", true); return; }
      store.settings = res.settings;
      toast("API Key 已保存，重启引擎后生效");
    }
    on("#st-dir-add", "click", async () => {
      const picked = await api("/api/models/pick", { mode: "dir" });
      if (picked.ok && picked.path) {
        store.settings.models_dirs = store.settings.models_dirs || [];
        if (!store.settings.models_dirs.includes(picked.path)) store.settings.models_dirs.push(picked.path);
        renderDirs();
      }
    });
    on("#st-open-data", "click", async () => {
      const info = await api("/api/data-dir");
      if (info.ok && info.path) await api("/api/models/reveal", { path: info.path });
    });
    $$("[data-pick]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const picked = await api("/api/models/pick", { mode: btn.dataset.pick });
        if (!picked.ok || !picked.path) return;
        const target = $("#" + btn.dataset.target);
        if (!target) return;
        target.value = picked.path;
        // 浏览选完要触发 change，设置项现在是改动即保存
        target.dispatchEvent(new Event("change", { bubbles: true }));
      });
    });

    // 心跳
    setInterval(() => {
      if (document.hidden) return;
      fetch("api/heartbeat", { method: "POST" }).catch(() => {});
    }, 4000);
  }

  /* ---------------- 启动 ---------------- */
  async function boot() {
    console.log("[app] boot begin");
    bind();
    console.log("[app] bound");
    restoreChat();
    restoreChatOpts();
    try {
      const net = await api("/api/net");
      if (net.ok) store.ips = net.ips || [];
    } catch { /* 忽略 */ }
    await poll();          // 先把状态拿回来，再渲染页面，避免用空表单覆盖配置
    await loadModels();
    await refreshHw();     // 运行页的显卡勾选项需要先拿到硬件列表
    go((location.hash || "#overview").slice(1));
    loadHot(false);
    setInterval(() => { if (!document.hidden) refreshHw(); }, 3000);
    setInterval(() => { if (!document.hidden) poll(); }, 1500);
    setInterval(() => { if (!document.hidden) pollLogs(); }, 1000);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) poll(); });
    window.addEventListener("resize", () => { hideHwTip(); if (store.page === "monitor") renderExpertMap(); });
    window.addEventListener("scroll", hideHwTip, true);
  }

  document.addEventListener("DOMContentLoaded", boot);
})();
