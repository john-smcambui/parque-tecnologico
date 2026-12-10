/* Modal de cadastro/edição/adoção de equipamento, compartilhado entre equipamentos.php, adocao.php e mapa.php */
(function (global) {
  "use strict";
  let modalEl = null;
  let mode = "create";   // create | edit | adopt
  let currentId = null;
  let storesCache = [], sectorsCache = [];
  let onSaved = function () {};

  function esc(v) { return PT.esc(v); }

  function field(label, inputHtml, help) {
    return `<div class="pt-field"><label class="pt-label">${esc(label)}</label>${inputHtml}${help ? '<div class="pt-field-help">' + esc(help) + "</div>" : ""}</div>`;
  }

  function detailFieldsFor(kind) {
    const map = {
      server: [["server_role", "Função do servidor", "text", "Arquivos, banco de dados, PDV central..."],
                ["virtualization", "Virtualização", "text", "Físico, VMware, Hyper-V, Proxmox..."]],
      desktop: [["form_factor", "Formato", "text", "Torre, mini-PC, all-in-one"], ["monitor", "Monitor", "text", ""]],
      notebook: [["screen_size", "Tamanho da tela", "text", 'Ex.: 14"'], ["battery_health", "Saúde da bateria", "text", ""]],
      coletor: [["imei", "IMEI", "text", ""], ["phone_number", "Nº da linha", "text", ""]],
      tablet: [["imei", "IMEI", "text", ""], ["phone_number", "Nº da linha", "text", ""]],
      celular: [["imei", "IMEI", "text", ""], ["phone_number", "Nº da linha", "text", ""]],
      camera: [["model", "Marca / modelo", "text", ""], ["serial", "N/Série", "text", ""]],
      dvr: [["model", "Marca / modelo", "text", ""], ["serial", "N/Série", "text", ""], ["channels", "Canais", "text", "Ex.: 16"]],
      voip: [["model", "Marca / modelo", "text", ""], ["serial", "N/Série", "text", ""], ["extension", "Ramal", "text", ""]],
      fxs: [["model", "Marca / modelo", "text", ""], ["serial", "N/Série", "text", ""], ["extension", "Ramais / linhas", "text", ""]],
      ramal: [["model", "Marca / modelo", "text", ""], ["serial", "N/Série", "text", ""], ["extension", "Ramal", "text", ""]],
      switch: [["model", "Marca / modelo", "text", ""], ["serial", "N/Série", "text", ""]],
      unifi: [["model", "Marca / modelo", "text", "Ex.: U6 Lite"], ["serial", "N/Série", "text", ""]],
      tv: [["model", "Marca / modelo", "text", ""], ["serial", "N/Série", "text", ""]],
      roku: [["model", "Marca / modelo", "text", ""], ["serial", "N/Série", "text", ""]],
      balanca_prix3: [["model", "Modelo", "text", ""], ["serial", "N/Série", "text", ""]],
      balanca_prix4: [["model", "Modelo", "text", ""], ["serial", "N/Série", "text", ""]],
      balanca_prix5: [["model", "Modelo", "text", ""], ["serial", "N/Série", "text", ""]],
      balanca_checkout: [["model", "Modelo", "text", ""], ["serial", "N/Série", "text", ""]],
      balanca_plataforma: [["model", "Modelo", "text", ""], ["serial", "N/Série", "text", ""]],
      etiquetadora: [["model", "Modelo", "text", ""], ["serial", "N/Série", "text", ""]],
    };
    return map[kind] || [];
  }

  function buildModal() {
    if (modalEl) return modalEl;
    modalEl = document.createElement("div");
    modalEl.className = "pt-modal-overlay";
    modalEl.id = "pt-equip-modal";
    modalEl.innerHTML = `
      <div class="pt-modal pt-modal--wide">
        <div class="pt-modal__head"><h3 id="eq-title">Equipamento</h3><button class="pt-icon-btn" id="eq-close"><i class="fa-solid fa-xmark"></i></button></div>
        <form id="eq-form">
          <div class="pt-modal__body">
            <div class="pt-grid-3">
              ${field("Tipo *", '<select class="pt-select" id="eq-kind" required></select>')}
              ${field("Hostname / nome *", '<input class="pt-input" id="eq-hostname" required maxlength="120">')}
              ${field("Etiqueta / série", '<input class="pt-input" id="eq-tag" maxlength="60">')}
            </div>
            <div class="pt-grid-3">
              ${field("Loja *", '<select class="pt-select" id="eq-store" required></select>', "Qual loja?")}
              ${field("Setor *", '<input class="pt-input" id="eq-sector" list="eq-sector-list" required maxlength="80"><datalist id="eq-sector-list"></datalist>', "Qual setor?")}
              ${field("A quem pertence *", '<input class="pt-input" id="eq-owner" required maxlength="120">', "Quem usa este equipamento?")}
            </div>
            <div class="pt-grid-3">
              ${field("Endereço IP", '<input class="pt-input" id="eq-ip" maxlength="45" placeholder="192.168.1.10">', "Qual endereço IP?")}
              ${field("Tipo de IP", '<select class="pt-select" id="eq-iptype"><option value="fixed">Fixo</option><option value="dhcp">DHCP (dinâmico)</option></select>')}
              ${field("Endereço MAC", '<input class="pt-input" id="eq-mac" maxlength="20" placeholder="AA:BB:CC:DD:EE:FF">')}
            </div>
            <div class="pt-grid-3">
              ${field("Pai no mapa (raiz)", '<select class="pt-select" id="eq-parent"><option value="">— Raiz da loja (roteador/UTM) —</option></select>', "Deixe em branco para pendurar no roteador/UTM da loja.")}
              ${field("AnyDesk ID", '<input class="pt-input" id="eq-anydesk" maxlength="40">')}
              ${field("Porta VNC", '<input class="pt-input" id="eq-vnc" type="number" min="1" max="65535" value="5900">')}
            </div>
            <div class="pt-grid-3">
              ${field("Sistema operacional", '<input class="pt-input" id="eq-os" maxlength="120">')}
              ${field("CPU", '<input class="pt-input" id="eq-cpu" maxlength="120">')}
              ${field("RAM", '<input class="pt-input" id="eq-ram" maxlength="40">')}
            </div>
            <div id="eq-ranges" class="pt-ranges" hidden>
              <div class="pt-ranges__head"><b><i class="fa-solid fa-network-wired"></i> Faixas de IP deste roteador/UTM</b>
                <button type="button" class="pt-btn pt-btn--ghost pt-btn--sm" id="eq-range-add"><i class="fa-solid fa-plus"></i> Adicionar faixa</button></div>
              <div class="pt-field-help">Cada faixa vira um ramo abaixo do roteador no mapa, com os equipamentos dela em linha, por ordem de IP.
                Uma faixa dentro de outra (ex.: 10.0.5.0/24 dentro de 10.0.0.0/16) vira sub-ramo. Aceita 192.168.30, 192.168.30.x ou 192.168.30.0/24.</div>
              <div id="eq-range-list"></div>
            </div>
            <div id="eq-agentinfo" class="pt-agentinfo" hidden></div>
            <div id="eq-details" class="pt-grid-2"></div>
            ${field("Descrição / observações", '<textarea class="pt-input" id="eq-desc" rows="2" maxlength="500"></textarea>')}
          </div>
          <div class="pt-modal__foot">
            <button type="button" class="pt-btn pt-btn--ghost" id="eq-cancel">Cancelar</button>
            <button type="submit" class="pt-btn pt-btn--brand" id="eq-save"><i class="fa-solid fa-check"></i> Salvar</button>
          </div>
        </form>
      </div>`;
    document.body.appendChild(modalEl);
    modalEl.querySelector("#eq-close").addEventListener("click", close);
    modalEl.querySelector("#eq-cancel").addEventListener("click", close);
    modalEl.querySelector("#eq-kind").addEventListener("change", () => { renderDetailFields(); toggleRanges(); });
    modalEl.querySelector("#eq-range-add").addEventListener("click", () => { addRangeRow(); modalEl.querySelector("#eq-range-list .pt-range-row:last-child input")?.focus(); });
    modalEl.querySelector("#eq-range-list").addEventListener("click", (e) => { const b = e.target.closest("[data-range-del]"); if (b) b.closest(".pt-range-row").remove(); });
    modalEl.querySelector("#eq-form").addEventListener("submit", submit);
    modalEl.addEventListener("mousedown", (e) => { if (e.target === modalEl) close(); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && modalEl.classList.contains("open")) close(); });
    return modalEl;
  }

  function renderDetailFields(existing) {
    const kind = modalEl.querySelector("#eq-kind").value;
    const fields = detailFieldsFor(kind);
    modalEl.querySelector("#eq-details").innerHTML = fields.map(([key, label, type, ph]) =>
      field(label, `<input class="pt-input" id="eq-d-${key}" data-detail="${key}" placeholder="${esc(ph || "")}" value="${esc((existing || {})[key] || "")}">`)).join("");
  }

  function toggleRanges() {
    modalEl.querySelector("#eq-ranges").hidden = modalEl.querySelector("#eq-kind").value !== "router";
  }

  function addRangeRow(r) {
    r = r || {};
    const row = document.createElement("div");
    row.className = "pt-range-row";
    row.innerHTML = `<input class="pt-input" data-range-cidr maxlength="50" placeholder="192.168.30.0/24" value="${esc(r.cidr || "")}">
      <input class="pt-input" data-range-label maxlength="80" placeholder="Descrição (ex.: câmeras, Wi-Fi)" value="${esc(r.label || "")}">
      <button type="button" class="pt-icon-btn" data-range-del title="Remover faixa"><i class="fa-solid fa-trash"></i></button>`;
    modalEl.querySelector("#eq-range-list").appendChild(row);
  }

  function renderRanges(list) {
    modalEl.querySelector("#eq-range-list").innerHTML = "";
    (list || []).forEach(addRangeRow);
    toggleRanges();
  }

  async function fillLookups(kindsList) {
    const [kinds, stores, sectors] = await Promise.all([kindsList || PT.get("/api/meta/kinds"), PT.get("/api/stores"), PT.get("/api/sectors")]);
    storesCache = stores; sectorsCache = sectors;
    modalEl.querySelector("#eq-kind").innerHTML = [...new Set(kinds.map(k => k.group))].map(group =>
      `<optgroup label="${esc(group)}">` + kinds.filter(k => k.group === group).map(k => `<option value="${k.value}">${esc(k.label)}</option>`).join("") + "</optgroup>").join("");
    modalEl.querySelector("#eq-store").innerHTML = stores.filter(s => s.active).map(s => `<option value="${s.id}">${esc(s.code)} — ${esc(s.name)}</option>`).join("");
    modalEl.querySelector("#eq-sector-list").innerHTML = sectors.map(s => `<option value="${esc(s.name)}"${s.code ? ` label="${esc(s.code + " — " + s.name)}"` : ""}>`).join("");
  }

  async function fillParentOptions(storeId, excludeId) {
    const sel = modalEl.querySelector("#eq-parent");
    sel.innerHTML = '<option value="">— Raiz da loja (roteador/UTM) —</option>';
    if (!storeId) return;
    try {
      const all = await PT.get("/api/equipment?store_id=" + storeId + "&adoption=adopted&limit=500");
      const pais = new Set(all.map(e => e.parent_id).filter(Boolean));          // mestres: já têm dependentes
      const list = all.filter(e => e.id !== excludeId);
      const resto = list.filter(e => e.kind !== "router" && e.kind !== "server");
      const mestres = {};                                                        // um grupo por tipo (ex.: "Switch")
      resto.filter(e => pais.has(e.id)).forEach(e => (mestres[PT.KIND_LABELS[e.kind] || e.kind] ||= []).push(e));
      const groups = [
        ["Roteadores / UTM", list.filter(e => e.kind === "router")],
        ["Servidores", list.filter(e => e.kind === "server")],
        ...Object.entries(mestres).sort(([a], [b]) => a.localeCompare(b)),
        ["Outros equipamentos", resto.filter(e => !pais.has(e.id))],
      ];
      sel.innerHTML += groups.filter(([, items]) => items.length).map(([label, items]) =>
        `<optgroup label="${esc(label)}">` + items.map(e =>
          `<option value="${e.id}">${esc(e.hostname)} (${esc(e.ip_address || "s/IP")})</option>`).join("") + "</optgroup>").join("");
    } catch (e) { /* ignora: o campo continua utilizável como raiz */ }
  }

  /** Quadro da coleta de hardware feita pelo agente (disco, última coleta, período) e troca de IP, com "Coletar agora". */
  function renderAgentInfo(data) {
    const box = modalEl.querySelector("#eq-agentinfo");
    if (!data || !data.agent_id) { box.hidden = true; box.innerHTML = ""; return; }
    const parts = [`<span><i class="fa-solid fa-microchip"></i> Hardware coletado pelo agente: <b>${
      data.inventory_at ? PT.esc(PT.fmtDate(data.inventory_at)) : "aguardando a 1ª coleta (agente anterior à 1.4)"}</b>${
      data.inventory_interval_h ? " · a cada <b>" + data.inventory_interval_h + " h</b>" : ""}</span>`];
    if (data.storage_size) parts.push(`<span>Disco: <b>${PT.esc(data.storage_size)}</b></span>`);
    parts.push(data.software_at
      ? `<a href="${PT.esc(PT.url("/programas.php?equipment=" + data.id))}"><i class="fa-solid fa-list-check"></i> Programas: <b>${PT.esc(data.software_count)}</b></a> <span>coletados ${PT.esc(PT.fmtRelative(data.software_at))}</span>`
      : "<span>Programas: aguardando a coleta (agente 1.7.0)</span>");
    if (data.previous_ip) parts.push(`<span>IP anterior: <b>${PT.esc(data.previous_ip)}</b> (${PT.esc(PT.fmtRelative(data.ip_changed_at))})</span>`);
    const canEdit = PT.session.user && PT.session.user.permissions.edit_equipment;
    parts.push(data.inventory_requested
      ? '<span class="pt-badge pt-badge--warn">Coleta pedida: chega no próximo reporte do agente</span>'
      : `<button type="button" class="pt-btn pt-btn--ghost pt-btn--sm" id="eq-collect" ${canEdit ? "" : "disabled"}><i class="fa-solid fa-rotate"></i> Coletar agora</button>`);
    parts.push(agentVersionHtml(data, canEdit));
    box.innerHTML = parts.join("");
    box.hidden = false;
    const up = box.querySelector("#eq-agent-update");
    if (up) up.onclick = async () => {
      up.disabled = true;
      try {
        const r = await PT.post("/api/equipment/" + data.id + "/agent-update");
        PT.toast("Atualização pedida: o agente baixa a versão " + data.agent_server_version + " no próximo reporte (até " + Math.round((r.interval_s || 60) * 2 / 60 + 1) + " min).");
        renderAgentInfo(Object.assign({}, data, { agent_update_requested: true }));
      } catch (err) { PT.toast(PT.errMsg(err), "error"); up.disabled = false; }
    };
    const btn = box.querySelector("#eq-collect");
    if (btn) btn.onclick = async () => {
      btn.disabled = true;
      try {
        const r = await PT.post("/api/equipment/" + data.id + "/collect");
        PT.toast("Coleta pedida: o agente refaz a consulta de hardware em até " + Math.round((r.interval_s || 60) * 2 / 60 + 1) + " min.");
        renderAgentInfo(Object.assign({}, data, { inventory_requested: true }));
      } catch (err) { PT.toast(PT.errMsg(err), "error"); btn.disabled = false; }
    };
  }

  /** Versão do agente e, se houver versão nova no servidor, o botão "Atualizar agente" (ou o aviso de reinstalar, até a 1.4). */
  function agentVersionHtml(data, canEdit) {
    const v = data.agent_version ? "v" + PT.esc(data.agent_version) : "versão desconhecida";
    const srv = PT.esc(data.agent_server_version || "");
    switch (data.agent_update_state) {
      case "current": return `<span>Agente: <b>${v}</b> <span class="pt-badge pt-badge--ok">em dia</span></span>`;
      case "outdated": return `<span>Agente: <b>${v}</b></span>` + (data.agent_update_requested
        ? `<span class="pt-badge pt-badge--warn">Atualização para v${srv} pedida: chega no próximo reporte</span>`
        : `<button type="button" class="pt-btn pt-btn--ghost pt-btn--sm" id="eq-agent-update" ${canEdit ? "" : "disabled"}><i class="fa-solid fa-cloud-arrow-down"></i> Atualizar agente para v${srv}</button>`);
      case "manual": return `<span>Agente: <b>${v}</b> <span class="pt-badge pt-badge--warn" title="${PT.esc(
        "Agentes até a 1.4 não se atualizam pelo servidor: rode o instalador novo uma vez nesta máquina (Configurações → Downloads). No Windows: ParqueAgente-Setup-" + (data.agent_server_version || "") + ".exe /VERYSILENT mantém a configuração.")}">reinstalar uma vez para v${srv}</span></span>`;
      default: return `<span>Agente: <b>${v}</b></span>`;
    }
  }

  function close() { modalEl.classList.remove("open"); }

  async function open(opts) {
    opts = opts || {};
    mode = opts.mode || "create";
    currentId = opts.id || null;
    onSaved = opts.onSaved || function () {};
    buildModal();
    await fillLookups();
    const g = (sel) => modalEl.querySelector(sel);
    modalEl.querySelector("#eq-title").textContent = mode === "adopt" ? "Adotar equipamento" : mode === "edit" ? "Editar equipamento" : "Novo equipamento";

    let data = {};
    if (currentId) {
      data = await PT.get("/api/equipment/" + currentId);
      g("#eq-kind").value = data.kind;
      g("#eq-hostname").value = data.hostname;
      g("#eq-tag").value = data.asset_tag || "";
      g("#eq-store").value = data.store_id || "";
      g("#eq-sector").value = data.sector_name || "";
      g("#eq-owner").value = data.owner_name || "";
      g("#eq-ip").value = data.ip_address || "";
      g("#eq-iptype").value = data.ip_type;
      g("#eq-mac").value = data.mac_address || "";
      g("#eq-anydesk").value = data.anydesk_id || "";
      g("#eq-vnc").value = data.vnc_port || 5900;
      g("#eq-os").value = data.os_name || "";
      g("#eq-cpu").value = data.cpu || "";
      g("#eq-ram").value = data.ram || "";
      g("#eq-desc").value = data.description || "";
      renderDetailFields(data.details);
      renderRanges(data.ip_ranges);
      renderAgentInfo(data);
      await fillParentOptions(data.store_id, data.id);
      g("#eq-parent").value = data.parent_id || "";
    } else {
      modalEl.querySelector("#eq-form").reset();
      g("#eq-vnc").value = 5900;
      const preset = opts.preset || {};
      if (preset.kind) g("#eq-kind").value = preset.kind;
      if (preset.hostname) g("#eq-hostname").value = preset.hostname;
      if (preset.ip_address) g("#eq-ip").value = preset.ip_address;
      if (preset.store_id) g("#eq-store").value = preset.store_id;
      if (preset.sector_name) g("#eq-sector").value = preset.sector_name;
      renderAgentInfo(null);
      renderDetailFields();
      renderRanges([]);
      toggleRanges();
      if (g("#eq-store").value) await fillParentOptions(g("#eq-store").value, null);
      if (preset.parent_id) g("#eq-parent").value = String(preset.parent_id);
    }
    g("#eq-store").onchange = () => fillParentOptions(g("#eq-store").value, currentId);
    modalEl.classList.add("open");
  }

  function collect() {
    const g = (sel) => modalEl.querySelector(sel);
    const details = {};
    modalEl.querySelectorAll("[data-detail]").forEach((el) => { if (el.value) details[el.dataset.detail] = el.value; });
    return {
      kind: g("#eq-kind").value, hostname: g("#eq-hostname").value.trim(), asset_tag: g("#eq-tag").value.trim() || null,
      store_id: parseInt(g("#eq-store").value, 10), sector_name: g("#eq-sector").value.trim(), owner_name: g("#eq-owner").value.trim(),
      ip_address: g("#eq-ip").value.trim() || null, ip_type: g("#eq-iptype").value, mac_address: g("#eq-mac").value.trim() || null,
      parent_id: g("#eq-parent").value ? parseInt(g("#eq-parent").value, 10) : null, anydesk_id: g("#eq-anydesk").value.trim() || null,
      vnc_port: parseInt(g("#eq-vnc").value, 10) || 5900, os_name: g("#eq-os").value.trim() || null, cpu: g("#eq-cpu").value.trim() || null,
      ram: g("#eq-ram").value.trim() || null, description: g("#eq-desc").value.trim() || null, details,
      ...(g("#eq-kind").value === "router" ? { ip_ranges: [...modalEl.querySelectorAll(".pt-range-row")]
        .map((row) => ({ cidr: row.querySelector("[data-range-cidr]").value.trim(), label: row.querySelector("[data-range-label]").value.trim() || null }))
        .filter((r) => r.cidr) } : {}),
    };
  }

  async function submit(e) {
    e.preventDefault();
    const btn = modalEl.querySelector("#eq-save");
    btn.disabled = true;
    try {
      const payload = collect();
      if (mode === "create") await PT.post("/api/equipment", payload);
      else if (mode === "adopt") await PT.post("/api/equipment/" + currentId + "/adopt", payload);
      else await PT.put("/api/equipment/" + currentId, payload);
      PT.toast("Equipamento salvo com sucesso.");
      close();
      onSaved();
    } catch (err) {
      PT.toast(PT.errMsg(err), "error");
    } finally {
      btn.disabled = false;
    }
  }

  global.PT = global.PT || {};
  global.PT.equipModal = { open, close };
})(window);
