/* Menu suspenso genérico (PT.menu) e conexão remota aos equipamentos (PT.remote).
   Usado na lista de Equipamentos (botão "Conectar", ao lado do ping) e no Mapa (clique com o botão direito). */
(function (global) {
  "use strict";
  const PT = global.PT;

  // ---------------------------------------------------------------- menu suspenso
  // items: [{ label, icon, run, disabled, title, danger } | { header: "texto" } | { separator: true }]
  // at:    { x, y } (coordenadas da janela) ou um elemento (abre logo abaixo dele)
  let openMenu = null;

  function closeMenu() {
    if (!openMenu) return;
    openMenu.el.remove();
    document.removeEventListener("mousedown", openMenu.outside, true);
    document.removeEventListener("keydown", openMenu.keys, true);
    window.removeEventListener("resize", closeMenu);
    window.removeEventListener("scroll", closeMenu, true);
    if (openMenu.anchor) openMenu.anchor.setAttribute("aria-expanded", "false");
    openMenu = null;
  }

  function open(at, items) {
    closeMenu();
    const el = document.createElement("div");
    el.className = "pt-menu";
    el.setAttribute("role", "menu");
    items.forEach((it) => {
      if (it.separator) { el.appendChild(Object.assign(document.createElement("div"), { className: "pt-menu__sep" })); return; }
      if (it.header) {
        const h = document.createElement("div");
        h.className = "pt-menu__header";
        h.textContent = it.header;
        if (it.sub) { const s = document.createElement("small"); s.textContent = it.sub; h.appendChild(s); }
        el.appendChild(h);
        return;
      }
      const b = document.createElement("button");
      b.type = "button";
      b.className = "pt-menu__item" + (it.danger ? " pt-menu__item--danger" : "");
      b.setAttribute("role", "menuitem");
      b.innerHTML = '<i class="fa-solid ' + (it.icon || "fa-circle") + '"></i><span></span>';
      b.querySelector("span").textContent = it.label;
      if (it.title) b.title = it.title;
      if (it.disabled) b.disabled = true;
      b.addEventListener("click", () => { closeMenu(); it.run && it.run(); });
      el.appendChild(b);
    });
    document.body.appendChild(el);

    // posição: abaixo do botão (ou no ponto do clique), sem sair da tela
    let x, y;
    const anchor = at instanceof Element ? at : null;
    if (anchor) {
      const r = anchor.getBoundingClientRect();
      x = r.right - el.offsetWidth; y = r.bottom + 4;
      if (x < 8) x = r.left;
      if (y + el.offsetHeight > window.innerHeight - 8) y = r.top - el.offsetHeight - 4;
      anchor.setAttribute("aria-expanded", "true");
    } else {
      x = at.x; y = at.y;
      if (x + el.offsetWidth > window.innerWidth - 8) x = at.x - el.offsetWidth;
      if (y + el.offsetHeight > window.innerHeight - 8) y = Math.max(8, window.innerHeight - el.offsetHeight - 8);
    }
    el.style.left = Math.max(8, x) + "px";
    el.style.top = Math.max(8, y) + "px";

    const buttons = () => [...el.querySelectorAll(".pt-menu__item:not(:disabled)")];
    const outside = (e) => { if (!el.contains(e.target) && e.target !== anchor && !(anchor && anchor.contains(e.target))) closeMenu(); };
    const keys = (e) => {
      if (e.key === "Escape") { e.preventDefault(); closeMenu(); if (anchor) anchor.focus(); return; }
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
      e.preventDefault();
      const list = buttons(), i = list.indexOf(document.activeElement);
      const next = e.key === "ArrowDown" ? (i + 1) % list.length : (i - 1 + list.length) % list.length;
      if (list[next]) list[next].focus();
    };
    openMenu = { el, outside, keys, anchor };
    setTimeout(() => {                    // não fecha com o mesmo clique que abriu
      document.addEventListener("mousedown", outside, true);
      document.addEventListener("keydown", keys, true);
      window.addEventListener("resize", closeMenu);
      window.addEventListener("scroll", closeMenu, true);
    }, 0);
    const first = buttons()[0];
    if (first && anchor) first.focus();
  }

  /** Abre o menu no botão; um segundo clique no mesmo botão fecha. */
  function toggle(anchor, items) {
    if (openMenu && openMenu.anchor === anchor) { closeMenu(); return; }
    open(anchor, items);
  }

  PT.menu = { open, toggle, close: closeMenu };

  // ---------------------------------------------------------------- conexão remota
  // O navegador não pode executar programas: cada opção usa o caminho que o Windows já entende
  // (arquivo .rdp, endereço ssh: registrado pelo programa, ultravnc:/parque-anydesk: registrados pelo Conector,
  // ou uma aba nova). IMPORTANTE: abrir o programa ANTES de copiar para a área de transferência — a cópia pelo
  // método antigo (execCommand) consome a permissão do clique e o Chrome passa a bloquear a abertura em silêncio.
  const CONNECTOR_URL = PT.url("/api/downloads/latest/conector");   // versão mais nova (Configurações → Downloads)
  const METHODS = {
    rdp:     { label: "Área de Trabalho Remota (RDP)", icon: "fa-desktop", hint: "Baixa um arquivo .rdp: abra-o para conectar (Windows já tem o programa)." },
    anydesk: { label: "AnyDesk", icon: "fa-display", hint: "Abre o AnyDesk instalado já conectando no ID cadastrado (sem ID, no IP), pelo Conector do Parque instalado uma vez neste computador. O ID também é copiado (Ctrl+V)." },
    vnc:     { label: "UltraVNC", icon: "fa-tv", hint: "Abre o UltraVNC instalado já conectando no IP e porta VNC do equipamento, pelo Conector do Parque instalado uma vez neste computador." },
    ssh:     { label: "SSH (terminal)", icon: "fa-terminal", hint: "Abre o cliente SSH registrado e copia o comando ssh para colar no terminal." },
    http:    { label: "Página web (HTTP)", icon: "fa-globe", hint: "Abre http://IP numa aba nova (roteadores, impressoras, câmeras)." },
    https:   { label: "Página web (HTTPS)", icon: "fa-lock", hint: "Abre https://IP numa aba nova." },
    copy_ip: { label: "Copiar IP", icon: "fa-copy", hint: "Copia o IP para colar em outro programa (Winbox, PuTTY...)." },
  };
  const ORDER = ["rdp", "anydesk", "vnc", "ssh", "http", "https", "copy_ip"];
  // formatos de link do AnyDesk (support.anydesk.com/docs/url-handler)
  const ANYDESK_FORMATS = {
    connector: "Pelo Conector do Parque (recomendado): abre já conectando no ID",
    standard: "Cliente padrão (site da AnyDesk): anydesk:ID",
    custom: "Cliente personalizado: anydesk-PREFIXO:ID",
    msi: "Cliente personalizado instalado por MSI: anydesk:AnyDesk-PREFIXO_msi:ID",
  };

  function prefs() {
    const p = ((PT.session.user || {}).preferences || {}).remote || {};
    const methods = Array.isArray(p.methods) ? p.methods.filter((m) => METHODS[m]) : ORDER;
    return { methods, ssh_user: p.ssh_user || "",
             anydesk_format: ANYDESK_FORMATS[p.anydesk_format] ? p.anydesk_format : "connector", anydesk_prefix: p.anydesk_prefix || "" };
  }

  function anydeskUri(target) {
    const p = prefs();
    if (p.anydesk_format === "connector") return "parque-anydesk:" + target;
    if (p.anydesk_format === "custom" && p.anydesk_prefix) return "anydesk-" + p.anydesk_prefix + ":" + target;
    if (p.anydesk_format === "msi" && p.anydesk_prefix) return "anydesk:AnyDesk-" + p.anydesk_prefix + "_msi:" + target;
    return "anydesk:" + target;
  }

  const SAFE_ID = /^[A-Za-z0-9@._-]{1,64}$/;

  function openUri(uri) {
    // endereço de programa (anydesk:, ultravnc:, ssh:) via <a>: não troca a página atual
    const a = document.createElement("a");
    a.href = uri;
    a.rel = "noopener";
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  /** Baixa um arquivo de conexão (.rdp) com o nome do equipamento; o Windows abre no programa associado. */
  function downloadConnectionFile(eq, ext, lines, type) {
    const blob = new Blob([lines.join("\r\n") + "\r\n"], { type });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = (String(eq.hostname || eq.ip_address).replace(/[^A-Za-z0-9._-]+/g, "_") || "conexao") + "." + ext;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  }

  function downloadRdp(eq) {
    downloadConnectionFile(eq, "rdp", ["full address:s:" + eq.ip_address, "prompt for credentials:i:1", "screen mode id:i:2",
                                       "use multimon:i:0", "redirectclipboard:i:1", "authentication level:i:2"], "application/x-rdp");
  }

  /** Por que o método não serve para este equipamento (texto) ou null se pode usar. */
  function unavailable(eq, method) {
    if (method === "anydesk") {
      if (eq.anydesk_id && !SAFE_ID.test(String(eq.anydesk_id).replace(/\s+/g, ""))) return "AnyDesk ID cadastrado é inválido";
      if (!eq.anydesk_id && !eq.ip_address) return "sem AnyDesk ID nem IP cadastrado";
      return null;
    }
    return eq.ip_address ? null : "equipamento sem IP cadastrado (DHCP)";
  }

  async function launch(eq, method) {
    const why = unavailable(eq, method);
    if (why) { PT.toast(METHODS[method].label + ": " + why + ".", "error"); return; }
    const ip = eq.ip_address;
    switch (method) {
      case "rdp":
        downloadRdp(eq);
        PT.toast("Arquivo .rdp baixado: abra-o para conectar em " + ip + ".");
        break;
      case "anydesk": {
        const target = eq.anydesk_id ? String(eq.anydesk_id).replace(/\s+/g, "") : ip;
        openUri(anydeskUri(target));                // primeiro abre (precisa da permissão do clique)...
        const copied = await PT.copyText(target);   // ...depois copia: se o campo vier vazio, Ctrl+V
        PT.toast("Abrindo o AnyDesk em " + target + "." + (prefs().anydesk_format === "connector"
          ? " Se nada abrir, instale o Conector do Parque neste computador (Minhas preferências → Conexão remota)."
          : (copied ? " O ID foi copiado: se o campo vier vazio, cole com Ctrl+V." : "")));
        break;
      }
      case "vnc": {
        const port = eq.vnc_port || 5900;
        openUri("ultravnc://" + ip + ":" + port);
        PT.toast("Abrindo o UltraVNC em " + ip + ":" + port + ". Se nada abrir, instale o Conector do Parque neste computador (Minhas preferências → Conexão remota).");
        break;
      }
      case "ssh": {
        const user = prefs().ssh_user;
        const cmd = "ssh " + (user ? user + "@" : "") + ip;
        openUri("ssh://" + (user ? user + "@" : "") + ip);
        const copied = await PT.copyText(cmd);
        PT.toast(copied ? "Comando copiado: " + cmd + " (cole no terminal se o SSH não abrir sozinho)." : "Use no terminal: " + cmd);
        break;
      }
      case "http":
      case "https":
        window.open(method + "://" + ip, "_blank", "noopener");
        break;
      case "copy_ip": {
        const ok = await PT.copyText(ip);
        PT.toast(ok ? "IP " + ip + " copiado." : "Não foi possível copiar. IP: " + ip, ok ? "info" : "error");
        break;
      }
    }
    if (eq.id) PT.post("/api/equipment/" + eq.id + "/connect", { method }).catch(() => {});   // auditoria
  }

  /** Itens de menu "Conectar" para o equipamento (só os programas que o usuário habilitou). */
  function menuItems(eq) {
    const items = prefs().methods.map((m) => {
      const why = unavailable(eq, m);
      return { label: METHODS[m].label, icon: METHODS[m].icon, disabled: !!why, title: why || METHODS[m].hint, run: () => launch(eq, m) };
    });
    if (!items.length) items.push({ label: "Nenhum programa habilitado (Minhas preferências)", icon: "fa-gear",
                                    run: () => { location.href = PT.url("/preferencias.php#conexao"); } });
    return items;
  }

  PT.remote = { METHODS, ORDER, ANYDESK_FORMATS, CONNECTOR_URL, prefs, launch, menuItems };

  /** Ping manual (botão da lista e menu do mapa). */
  PT.pingEquipment = async function (id) {
    try {
      const r = await PT.post("/api/equipment/" + id + "/ping");
      const level = r.ping_success && r.latency_ms != null ? PT.SIGNAL_LEVELS.find(([max]) => r.latency_ms < max)[2] + " · " : "";
      if (r.ping_success) PT.toast(`Online · ${level}${Math.round(r.latency_ms || 0)} ms`);
      else if (r.agent_alive) PT.toast("Não responde ao ping (firewall), mas o agente está reportando: continua online.");
      else PT.toast("Sem resposta (offline)", "error");
      return r;
    } catch (err) { PT.toast(PT.errMsg(err), "error"); return null; }
  };
})(window);
