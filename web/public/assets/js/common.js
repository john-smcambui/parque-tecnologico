/* Parque Tecnológico v2 - utilitários compartilhados entre as páginas PHP (objeto global PT) */
(function (global) {
  "use strict";
  const PT = {};

  PT.KIND_LABELS = { pdv: "PDV", printer: "Impressora", desktop: "Desktop", notebook: "Laptop", server: "Servidor",
                     coletor: "Coletor", tablet: "Tablet", celular: "Celular", voip: "VoIP", ramal: "Ramal", fxs: "FXS",
                     router: "Roteador", switch: "Switch", unifi: "UniFi", dvr: "DVR", camera: "Câmera IP", tv: "TV",
                     roku: "Roku Stick", balanca_prix3: "Balança Prix 3", balanca_prix4: "Balança Prix 4 Uno", balanca_prix5: "Balança Prix 5 Plus",
                     balanca_checkout: "Balança de checkout", balanca_plataforma: "Balança de plataforma", etiquetadora: "Etiquetadora IT400M", peripheral: "Periférico", mobile: "Coletor" };
  PT.KIND_ICONS = { server: "fa-server", desktop: "fa-computer", notebook: "fa-laptop", coletor: "fa-barcode",
                    tablet: "fa-tablet-screen-button", celular: "fa-mobile-screen", mobile: "fa-barcode",
                    pdv: "fa-cash-register", printer: "fa-print", camera: "fa-video", dvr: "fa-hard-drive", voip: "fa-phone",
                    ramal: "fa-phone-volume", fxs: "fa-tty", router: "fa-ethernet", switch: "fa-network-wired", unifi: "fa-wifi",
                    tv: "fa-tv", roku: "fa-tv", balanca_prix3: "fa-scale-balanced", balanca_prix4: "fa-scale-balanced", balanca_prix5: "fa-scale-balanced", balanca_checkout: "fa-scale-balanced", balanca_plataforma: "fa-scale-balanced", etiquetadora: "fa-tags", peripheral: "fa-plug" };
  PT.ROLE_LABELS = { administrador: "Administrador", diretor: "Diretor", supervisor: "Supervisor", encarregado: "Encarregado", operacao: "Operação" };

  PT.esc = function (v) {
    return String(v === null || v === undefined ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  };

  // ---------------------------------------------------------------- Caminho base
  /** Prefixo do app no gateway Nginx (ex.: "/parq"), definido pelo PHP; vazio quando publicado na raiz. */
  PT.base = global.PT_BASE || "";
  /** Tela de aplicações do gateway; vazio quando o Parque roda sozinho. */
  PT.portal = global.PT_PORTAL || "";
  /** URL interna com o caminho base: PT.url("/api/x") -> "/parq/api/x". Já prefixada ou externa passa intacta. */
  /** Destino depois do login (?next=): só endereços da PRÓPRIA origem. Bloqueia javascript:, outros
   *  sites e truques como "/\t/site" (o navegador remove TAB/quebra de linha e vira "//site"). */
  PT.safeNext = function (next, fallback) {
    try {
      const u = new URL(String(next || ""), location.origin);
      if (next && u.origin === location.origin && /^https?:$/.test(u.protocol)) return u.pathname + u.search + u.hash;
    } catch (e) {}
    return PT.url(fallback);
  };

  PT.url = function (path) {
    if (typeof path !== "string" || path.charAt(0) !== "/" || path.charAt(1) === "/") return path;
    return PT.base && !path.startsWith(PT.base + "/") ? PT.base + path : path;
  };

  // ---------------------------------------------------------------- API
  PT.api = async function (path, options) {
    options = options || {};
    const res = await fetch(PT.url(path), Object.assign({ credentials: "same-origin", headers: { "Content-Type": "application/json" } }, options));
    if (res.status === 204) return null;
    let body = null;
    try { body = await res.json(); } catch (e) { /* sem corpo */ }
    if (!res.ok) {
      const err = new Error((body && body.detail && body.detail.message) || "Erro " + res.status);
      err.code = body && body.detail && body.detail.code;
      err.status = res.status;
      err.retryAfter = res.headers.get("Retry-After");
      throw err;
    }
    return body;
  };
  PT.get = (p) => PT.api(p);
  PT.post = (p, body) => PT.api(p, { method: "POST", body: JSON.stringify(body || {}) });
  PT.put = (p, body) => PT.api(p, { method: "PUT", body: JSON.stringify(body || {}) });
  PT.del = (p) => PT.api(p, { method: "DELETE" });
  /** Envia arquivo(s) em multipart/form-data (o navegador define o Content-Type com o boundary). */
  PT.upload = async function (path, formData) {
    const res = await fetch(PT.url(path), { method: "POST", credentials: "same-origin", body: formData });
    let body = null;
    try { body = await res.json(); } catch (e) { /* sem corpo */ }
    if (!res.ok) {
      const err = new Error((body && body.detail && body.detail.message) || "Erro " + res.status);
      err.code = body && body.detail && body.detail.code;
      err.status = res.status;
      throw err;
    }
    return body;
  };

  /** Copia texto. navigator.clipboard só existe em HTTPS/localhost; em http://IP usa o método antigo. */
  PT.copyText = async function (text) {
    if (navigator.clipboard && window.isSecureContext) {
      try { await navigator.clipboard.writeText(text); return true; } catch (e) { /* tenta o método antigo */ }
    }
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.cssText = "position:fixed;top:-1000px;opacity:0;";
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    ta.remove();
    return ok;
  };

  // ---------------------------------------------------------------- Tema do usuário
  // Cada usuário escolhe as cores em "Minhas preferências". Ficam também neste navegador para a página
  // já abrir com as cores certas (aplicadas por bootstrap.php antes de desenhar, sem "piscar").
  PT.THEME_KEYS = ["brand", "accent", "base", "surface", "line", "ink", "mute"];
  PT.applyTheme = function (theme) {
    const root = document.documentElement;
    PT.THEME_KEYS.forEach(function (k) {
      if (theme && /^#[0-9a-fA-F]{6}$/.test(theme[k] || "")) root.style.setProperty("--pt-" + k, theme[k]);
      else root.style.removeProperty("--pt-" + k);
    });
    try {
      if (theme) localStorage.setItem("pt_user_theme", JSON.stringify(theme));
      else localStorage.removeItem("pt_user_theme");
    } catch (e) {}
    document.dispatchEvent(new CustomEvent("pt:theme"));
  };

  // ---------------------------------------------------------------- Toasts
  PT.toast = function (message, type) {
    let box = document.getElementById("pt-toasts");
    if (!box) {
      box = document.createElement("div");
      box.id = "pt-toasts";
      box.className = "pt-toasts";
      document.body.appendChild(box);
    }
    const t = document.createElement("div");
    t.className = "pt-toast" + (type === "error" ? " pt-toast--error" : "");
    const icon = document.createElement("i");
    icon.className = "fa-solid " + (type === "error" ? "fa-circle-xmark" : "fa-circle-info");
    const span = document.createElement("span");
    span.textContent = message;
    t.appendChild(icon); t.appendChild(span);
    box.appendChild(t);
    setTimeout(function () { t.classList.add("leaving"); setTimeout(() => t.remove(), 300); }, 4500);
  };

  PT.errMsg = function (err) {
    if (err && err.status === 429) return err.message + (err.retryAfter ? " (tente em " + err.retryAfter + "s)" : "");
    return (err && err.message) || "Erro inesperado.";
  };

  // ---------------------------------------------------------------- Sessão / guarda de página
  PT.session = { user: null };

  /** Chama no topo de cada página protegida. Redireciona para /login.php se não houver sessão válida. */
  PT.requireSession = async function (opts) {
    opts = opts || {};
    try {
      const user = await PT.get("/api/auth/me");
      PT.session.user = user;
      PT.applyTheme((user.preferences || {}).theme || null);
      if (user.must_change_password && !opts.allowPasswordChange) {
        location.href = PT.url("/trocar-senha.php");
        return null;
      }
      PT.applyPermissions(user);
      PT.startPresence();
      return user;
    } catch (err) {
      const next = encodeURIComponent(location.pathname + location.search);
      location.href = PT.url("/login.php?next=" + next);
      return null;
    }
  };

  /** Esconde/mostra elementos marcados com data-requires="edit_equipment|manage_users|..." */
  PT.applyPermissions = function (user) {
    document.querySelectorAll("[data-requires]").forEach(function (el) {
      const need = el.getAttribute("data-requires").split(",");
      const ok = need.every((p) => user.permissions[p.trim()]);
      el.classList.toggle("pt-hidden", !ok);
      if (!ok) el.setAttribute("disabled", "disabled");
    });
    // grupo do menu sem nenhum sub-item permitido some (ex.: Auditoria para quem não vê Log/Relatório continua por causa de Alertas)
    document.querySelectorAll(".pt-nav__group").forEach(function (g) {
      if (g.classList.contains("pt-hidden")) return;
      const visible = [...g.querySelectorAll(".pt-nav__sub a")].some((a) => !a.classList.contains("pt-hidden"));
      g.classList.toggle("pt-hidden", !visible);
    });
    document.querySelectorAll("[data-user-name]").forEach((el) => (el.textContent = user.full_name));
    // página aberta pelo endereço cujo item do menu está escondido para este usuário: volta ao painel
    const atual = document.querySelector(".pt-nav a.active");
    if (atual && atual.classList.contains("pt-hidden")) location.replace(PT.url ? PT.url("/dashboard.php") : "dashboard.php");
    document.querySelectorAll("[data-user-role]").forEach((el) => (el.textContent = user.role_label));
  };

  /** Mantém a sessão viva enquanto existir pelo menos uma aba aberta.
   *  Sem expiração por tempo: o servidor só encerra quando a última aba avisa que fechou. */
  PT.startPresence = function () {
    if (PT._presenceStarted) return;
    PT._presenceStarted = true;
    const KEY = "pt_open_tabs";
    const tabId = Math.random().toString(36).slice(2) + Date.now().toString(36);

    function tabs() {
      try { return JSON.parse(localStorage.getItem(KEY) || "[]"); } catch (e) { return []; }
    }
    function saveTabs(list) {
      try { localStorage.setItem(KEY, JSON.stringify(list)); } catch (e) {}
    }
    function register() { const l = tabs(); if (!l.includes(tabId)) { l.push(tabId); saveTabs(l); } }
    function unregister() { const l = tabs().filter((t) => t !== tabId); saveTabs(l); return l.length; }

    // celular/tablet: trocar de app ou bloquear a tela dispara "pagehide" como se a página fechasse;
    // ali a sessão termina por inatividade no servidor (MOBILE_IDLE_H), sem o aviso de fechamento
    const mobile = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
    const beat = function () { register(); PT.post("/api/auth/heartbeat").catch(function () {}); };

    register();
    setInterval(beat, 20000);
    // o aviso de fechamento da página anterior pode chegar DEPOIS do 1º batimento desta (comum ao trocar
    // de página no celular ou ao ir para o hub): um 2º batimento logo em seguida cancela esse aviso
    setTimeout(beat, 4000);

    window.addEventListener("pageshow", function (e) { if (e.persisted) beat(); });
    window.addEventListener("pagehide", function (e) {
      if (e.persisted) { unregister(); return; }          // foi para o cache do navegador (voltar/avançar): não fechou
      if (unregister() === 0 && !mobile) {
        try { navigator.sendBeacon(PT.url("/api/auth/closing"), new Blob([], { type: "application/json" })); } catch (e) {}
      }
    });
    document.addEventListener("visibilitychange", function () {
      // apenas revalida ao voltar; esconder a aba NÃO encerra a sessão
      if (document.visibilityState === "visible") beat();
    });
  };

  /** Sino do topo: bolinha vermelha com os alertas que chegaram desde a última vez que o usuário viu.
   *  Abrir o sino (ou a tela de Alertas) marca como vistos. Atualiza sozinho com o tempo real. */
  PT.alertBell = function () {
    const btn = document.getElementById("pt-bell-btn"), panel = document.getElementById("pt-bell-panel");
    const badge = document.getElementById("pt-bell-badge"), list = document.getElementById("pt-bell-list");
    if (!btn || PT._bellStarted) return;
    PT._bellStarted = true;
    const SEV = { critical: ["fa-circle-exclamation", "bad"], warning: ["fa-triangle-exclamation", "warn"], info: ["fa-circle-info", "accent"] };
    let last = null, timer = null;

    function setBadge(n) {
      badge.hidden = !n;
      badge.textContent = n > 99 ? "99+" : String(n);
      btn.title = n ? n + " notificação(ões) nova(s)" : "Notificações (alertas)";
      if (last !== null && n > last) { btn.classList.remove("pt-bell__btn--ring"); void btn.offsetWidth; btn.classList.add("pt-bell__btn--ring"); }
      last = n;
    }
    function render(r) {
      list.innerHTML = r.items.length ? r.items.map(function (a) {
        const [icon, cls] = SEV[a.severity] || SEV.info;
        return '<a class="pt-bell__item' + (a.unread ? " pt-bell__item--new" : "") + '" href="' + PT.esc(PT.url("/alertas.php")) + '">' +
          '<i class="fa-solid ' + icon + '" style="color:var(--pt-' + cls + ')"></i><span><span class="pt-bell__msg">' + PT.esc(a.message) +
          '</span><span class="pt-bell__when">' + PT.esc(PT.fmtRelative(a.created_at)) + (a.store_name ? " · " + PT.esc(a.store_name) : "") + "</span></span></a>";
      }).join("") : '<div class="pt-bell__empty">Nenhum alerta por enquanto.</div>';
    }
    async function refresh() {
      try { const r = await PT.get("/api/alerts/unread"); setBadge(r.count); if (!panel.hidden) render(r); return r; } catch (e) { return null; }
    }
    async function open() {
      panel.hidden = false;
      btn.setAttribute("aria-expanded", "true");
      const r = await refresh();
      if (r) render(r);
      if (r && r.count) { try { await PT.post("/api/alerts/seen"); } catch (e) {} setBadge(0); }
    }
    function close() { panel.hidden = true; btn.setAttribute("aria-expanded", "false"); }
    btn.addEventListener("click", function (e) { e.stopPropagation(); panel.hidden ? open() : close(); });
    document.addEventListener("click", function (e) { if (!panel.hidden && !e.target.closest("#pt-bell")) close(); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !panel.hidden) close(); });
    document.addEventListener("pt:changed", function () { clearTimeout(timer); timer = setTimeout(refresh, 800); });
    setInterval(refresh, 60000);
    PT.alertBell.markSeen = async function () { try { await PT.post("/api/alerts/seen"); } catch (e) {} setBadge(0); };
    refresh();
  };

  PT.logout = async function () {
    try { sessionStorage.removeItem("pt_nav_open"); } catch (e) {}   // saiu do Parque: menus voltam fechados
    // atrás do gateway a sessão é do login central: Sair volta para as aplicações (o logout fica lá)
    if (PT.portal) { location.href = PT.portal; return; }
    try { await PT.post("/api/auth/logout"); } catch (e) {}
    try { localStorage.removeItem("pt_user_theme"); } catch (e) {}     // próximo usuário deste PC começa no padrão
    location.href = PT.url("/login.php");
  };

  // ---------------------------------------------------------------- Tempo real
  PT.onRealtimeChange = function (handler) {
    function connect() {
      const proto = location.protocol === "https:" ? "wss:" : "ws:";
      let ws;
      try { ws = new WebSocket(proto + "//" + location.host + PT.url("/ws")); } catch (e) { setTimeout(connect, 5000); return; }
      ws.onopen = function () { window.dispatchEvent(new CustomEvent("pt:ws-open")); };
      ws.onmessage = function (ev) {
        try { handler(JSON.parse(ev.data)); } catch (e) {}
      };
      ws.onclose = function () { window.dispatchEvent(new CustomEvent("pt:ws-close")); setTimeout(connect, 5000); };
      ws.onerror = function () { ws.close(); };
    }
    connect();
  };

  // ---------------------------------------------------------------- Formatação
  PT.fmtDate = function (iso) {
    if (!iso) return "—";
    return new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
  };
  PT.fmtRelative = function (iso) {
    if (!iso) return "nunca";
    const diff = (Date.now() - new Date(iso).getTime()) / 1000;
    if (diff < 60) return "agora há pouco";
    if (diff < 3600) return Math.floor(diff / 60) + " min atrás";
    if (diff < 86400) return Math.floor(diff / 3600) + " h atrás";
    return Math.floor(diff / 86400) + " dia(s) atrás";
  };

  PT.statusBadge = function (status) {
    const map = { online: ["ONLINE", "ok"], offline: ["OFFLINE", "bad"],
                  inactive: ["INATIVO", "muted"], unknown: ["DESCONHECIDO", "muted"] };
    const [label, cls] = map[status] || map.unknown;
    return '<span class="pt-badge pt-badge--' + cls + '"><span class="pt-dot"></span>' + label + "</span>";
  };
  /** Sinal do ping em barras (como Wi-Fi/celular): quanto menor a latência, mais barras.
   *  4 barras < 50 ms · 3 < 100 ms · 2 < 200 ms · 1 = 200 ms ou mais · sem barras = sem resposta. */
  PT.SIGNAL_LEVELS = [[50, 4, "Ótimo"], [100, 3, "Bom"], [200, 2, "Regular"], [Infinity, 1, "Ruim"]];
  PT.signalIcon = function (latency, status) {
    const online = latency != null && status !== "offline" && status !== "inactive";
    const [, bars, label] = online ? PT.SIGNAL_LEVELS.find(([max]) => latency < max) : [0, 0, status === "offline" || status === "inactive" ? "Sem resposta" : "Sem medição"];
    const tip = online ? label + " · " + Math.round(latency) + " ms" : label;
    let rects = "";
    for (let i = 1; i <= 4; i++) rects += `<rect x="${(i - 1) * 5}" y="${16 - i * 4}" width="3.5" height="${i * 4}" rx="1"${i <= bars ? ' class="on"' : ""}/>`;
    return `<span class="pt-signal pt-signal--${bars}" title="${PT.esc(tip)}" role="img" aria-label="Sinal: ${PT.esc(tip)}">` +
           `<svg viewBox="0 0 19 16" width="19" height="16" aria-hidden="true">${rects}</svg>` +
           (online ? "" : '<i class="fa-solid fa-xmark pt-signal__x" aria-hidden="true"></i>') + "</span>";
  };

  /** IP com a faixa da loja (três primeiros números) discreta e o final em destaque, mais os sinais de troca:
   *  ↻ IP mudou nos últimos 7 dias · ⚠ IP fora da faixa da loja do cadastro. */
  PT.ipHtml = function (e) {
    if (!e.ip_address) return PT.esc(e.ip_type === "dhcp" ? "DHCP" : "—");
    const ip = String(e.ip_address), cut = ip.lastIndexOf(".");
    let html = cut > 0 ? `<span class="pt-ip"><span class="pt-ip__range">${PT.esc(ip.slice(0, cut + 1))}</span><b>${PT.esc(ip.slice(cut + 1))}</b></span>`
                       : `<span class="pt-ip">${PT.esc(ip)}</span>`;
    const range = (v) => (v && v.lastIndexOf(".") > 0 ? v.slice(0, v.lastIndexOf(".")) : null);
    if (e.ip_outside_store) {
      html += ` <i class="fa-solid fa-triangle-exclamation pt-ip__flag pt-ip__flag--warn" title="${PT.esc(
        "IP fora da faixa da loja do cadastro (" + e.store_ip_range + ".x): o equipamento pode ter mudado de loja.")}"></i>`;
    }
    if (e.previous_ip && e.ip_changed_at && Date.now() - new Date(e.ip_changed_at).getTime() < 7 * 86400000) {
      const sameRange = range(e.previous_ip) === range(ip);
      html += ` <i class="fa-solid ${sameRange ? "fa-arrows-rotate" : "fa-right-left"} pt-ip__flag${sameRange ? "" : " pt-ip__flag--warn"}" title="${PT.esc(
        "IP mudou " + PT.fmtRelative(e.ip_changed_at) + ": " + e.previous_ip + " → " + ip +
        (sameRange ? " (mesma faixa da loja, só o final mudou)" : " (mudou de faixa: outra loja?)"))}"></i>`;
    }
    return html;
  };

  /** Faixa de atenção (todas as telas) enquanto houver conflito de dados entre agente e cadastro. */
  PT.conflictBanner = function () {
    let last = 0, timer = null;
    async function refresh() {
      last = Date.now();
      let n = 0;
      try { n = (await PT.get("/api/conflicts/count")).open; } catch (e) { return; }
      let el = document.getElementById("pt-conflict-banner");
      if (!n) { if (el) el.remove(); return; }
      if (!el) {
        el = document.createElement("div");
        el.id = "pt-conflict-banner";
        el.className = "pt-attention";
        el.setAttribute("role", "alert");
        const content = document.querySelector(".pt-content");
        if (!content) return;
        content.prepend(el);
      }
      el.innerHTML = `<i class="fa-solid fa-triangle-exclamation"></i><span><b>Atenção:</b> ${n} conflito${n > 1 ? "s" : ""} de dados — ` +
        `agente com o mesmo nome ou IP de outro equipamento cadastrado, com informações diferentes.</span>` +
        (location.pathname.endsWith("/conflitos.php") ? "" : '<a class="pt-btn pt-btn--sm" href="' + PT.url("/conflitos.php") + '">Resolver</a>');
    }
    refresh();
    // as mudanças chegam em tempo real a cada reporte de agente: consulta no máximo a cada 15 s
    document.addEventListener("pt:changed", () => {
      if (timer) return;
      timer = setTimeout(() => { timer = null; refresh(); }, Math.max(0, 15000 - (Date.now() - last)));
    });
    return refresh;
  };

  // ---------------------------------------------------------------- Alarme sonoro
  /** Som de alarme (Web Audio, sem arquivo): sirene de dois tons, 3 ciclos. Devolve false se o navegador
   *  ainda não liberou o áudio (é preciso um clique na página antes). */
  PT.ALARM_DEFAULTS = { enabled: true, volume: 70, repeat_min: 2 };
  PT.alarmPrefs = function () {
    return Object.assign({}, PT.ALARM_DEFAULTS, ((PT.session.user || {}).preferences || {}).alarm || {});
  };
  PT.playAlarm = function (volume) {
    const Ctx = global.AudioContext || global.webkitAudioContext;
    if (!Ctx) return false;
    try { PT._audio = PT._audio || new Ctx(); } catch (e) { return false; }
    const ctx = PT._audio;
    if (ctx.state === "suspended") ctx.resume().catch(function () {});
    if (ctx.state !== "running") return false;
    const vol = Math.max(0.05, Math.min(1, (volume == null ? PT.alarmPrefs().volume : volume) / 100)) * 0.5;
    const t0 = ctx.currentTime + 0.05;
    for (let i = 0; i < 6; i++) {
      const osc = ctx.createOscillator(), gain = ctx.createGain(), t = t0 + i * 0.32;
      osc.type = "square";
      osc.frequency.setValueAtTime(i % 2 ? 660 : 990, t);
      gain.gain.setValueAtTime(0.0001, t);
      gain.gain.exponentialRampToValueAtTime(vol, t + 0.02);
      gain.gain.setValueAtTime(vol, t + 0.24);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.3);
      osc.connect(gain).connect(ctx.destination);
      osc.start(t);
      osc.stop(t + 0.31);
    }
    return true;
  };

  /** Alarme (todas as telas): toca quando um servidor ou roteador/UTM fica offline, ou quando o roteador/UTM
   *  de uma loja para de responder (loja sem comunicação). Repete a cada `repeat_min` minutos até alguém
   *  clicar em Silenciar; o que já tocou não toca de novo ao trocar de página (lembrado neste navegador).
   *  Várias abas abertas tocam uma vez só. */
  PT.downAlarm = function () {
    if (PT._alarmStarted) return;
    PT._alarmStarted = true;
    const KNOWN = "pt_alarm_known", SILENCED = "pt_alarm_silenced", LAST = "pt_alarm_last";
    const KIND = { server: ["fa-server", "Servidor"], router: ["fa-ethernet", "Roteador/UTM"], store: ["fa-store-slash", "Loja sem comunicação"] };
    let items = [], last = 0, timer = null, blocked = false;
    const read = (k) => { try { return JSON.parse(localStorage.getItem(k) || "{}"); } catch (e) { return {}; } };
    const write = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} };
    const id = (it) => it.key + "@" + (it.since || "");          // mesma chave com outro início = caiu de novo
    const loud = () => { const s = read(SILENCED); return items.filter((it) => s[it.key] !== id(it)); };

    function ring(force) {
      const p = PT.alarmPrefs();
      if (!p.enabled || !loud().length) return;
      const now = Date.now(), prev = Number(read(LAST).t || 0);
      const every = p.repeat_min > 0 ? p.repeat_min * 60000 : Infinity;
      if (!force && now - prev < every) return;
      if (now - prev < 4000) return;                          // outra aba acabou de tocar
      blocked = !PT.playAlarm(p.volume);                      // navegador bloqueou o som: a faixa pede um clique
      if (!blocked) write(LAST, { t: now });
      render();
    }

    function render() {
      let el = document.getElementById("pt-alarm-banner");
      const list = loud();
      if (!items.length) { if (el) el.remove(); return; }
      if (!el) {
        const content = document.querySelector(".pt-content");
        if (!content) return;
        el = document.createElement("div");
        el.id = "pt-alarm-banner";
        el.setAttribute("role", "alert");
        content.prepend(el);
      }
      el.className = "pt-attention pt-attention--bad" + (list.length ? "" : " pt-attention--quiet");
      const names = items.slice(0, 6).map(function (it) {
        const [icon, label] = KIND[it.kind] || KIND.server;
        return `<span class="pt-alarm__item" title="${PT.esc(label + (it.ip ? " · " + it.ip : "") + (it.since ? " · desde " + PT.fmtDate(it.since) : ""))}">` +
          `<i class="fa-solid ${icon}"></i> ${PT.esc(it.name)}${it.store_code && it.kind !== "store" ? " (" + PT.esc(it.store_code) + ")" : ""}</span>`;
      }).join(" ") + (items.length > 6 ? ` <span class="pt-muted">+${items.length - 6}</span>` : "");
      const p = PT.alarmPrefs();
      el.innerHTML = `<i class="fa-solid ${list.length && p.enabled ? "fa-volume-high" : "fa-volume-xmark"}"></i><span><b>${items.length} equipamento${items.length > 1 ? "s" : ""} crítico${items.length > 1 ? "s" : ""} sem comunicação:</b> ${names}</span>` +
        (blocked && list.length && p.enabled ? '<button type="button" class="pt-btn pt-btn--sm" data-alarm="enable"><i class="fa-solid fa-volume-high"></i> Ativar som</button>' : "") +
        (list.length ? '<button type="button" class="pt-btn pt-btn--sm" data-alarm="mute"><i class="fa-solid fa-bell-slash"></i> Silenciar</button>' : '<span class="pt-muted" style="font-size:12px;">silenciado</span>') +
        (location.pathname.endsWith("/mapa.php") ? "" : '<a class="pt-btn pt-btn--sm pt-btn--ghost" href="' + PT.url("/mapa.php") + '">Ver no mapa</a>');
    }

    async function refresh() {
      last = Date.now();
      let r;
      try { r = await PT.get("/api/alerts/critical-down"); } catch (e) { return; }
      items = r.items || [];
      const known = read(KNOWN), now = {}, fresh = items.filter((it) => known[it.key] !== id(it));
      items.forEach((it) => { now[it.key] = id(it); });
      write(KNOWN, now);                                       // quem voltou sai da lista: se cair de novo, toca de novo
      const s = read(SILENCED);
      Object.keys(s).forEach((k) => { if (!now[k]) delete s[k]; });
      write(SILENCED, s);
      render();
      ring(fresh.length > 0);
    }

    // o navegador só libera o som depois de um clique/tecla na página: o primeiro já destrava o áudio
    function unlock() {
      const Ctx = global.AudioContext || global.webkitAudioContext;
      if (!PT._audio && Ctx) { try { PT._audio = new Ctx(); } catch (e) { return Promise.resolve(); } }
      return PT._audio && PT._audio.state === "suspended" ? PT._audio.resume().catch(function () {}) : Promise.resolve();
    }
    document.addEventListener("keydown", unlock);
    document.addEventListener("click", function (e) {
      const btn = e.target.closest("[data-alarm]");
      const ready = unlock();
      if (!btn) { if (blocked) ready.then(function () { if (PT._audio && PT._audio.state === "running") { blocked = false; ring(true); } }); return; }
      if (btn.dataset.alarm === "mute") {
        const s = read(SILENCED);
        items.forEach((it) => { s[it.key] = id(it); });
        write(SILENCED, s);
        blocked = false;
        render();
      } else {
        ready.then(function () { blocked = false; ring(true); });
      }
    });
    // o alarme também repete sozinho, sem precisar de nenhum dado novo
    setInterval(function () { ring(false); }, 15000);
    setInterval(refresh, 30000);
    document.addEventListener("pt:changed", function () {
      if (timer) return;
      timer = setTimeout(function () { timer = null; refresh(); }, Math.max(0, 8000 - (Date.now() - last)));
    });
    refresh();
  };

  PT.kindBadge = function (kind) {
    return '<span class="pt-chip"><i class="fa-solid ' + (PT.KIND_ICONS[kind] || "fa-microchip") + '"></i>' + PT.esc(PT.KIND_LABELS[kind] || kind) + "</span>";
  };

  global.PT = PT;
})(window);
