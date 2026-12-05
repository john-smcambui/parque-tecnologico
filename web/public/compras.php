<?php
require_once __DIR__ . '/../src/bootstrap.php';
if (!PARQUE_COMPRAS) { http_response_code(404); exit('Página não encontrada.'); }
require_once __DIR__ . '/../src/nav.php';
parque_page_head('Lista de Compras');
parque_render_shell_start('compras.php');
parque_render_topbar('Lista de Compras', 'Itens a comprar, sincronizados com a planilha Google · ao receber, o item entra no almoxarifado');
?>
<div class="pt-kpi-grid" id="kpis"></div>
<div id="sheet-banner"></div>

<div class="pt-card" style="margin-bottom:14px;">
  <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:end;">
    <div style="flex:1;min-width:180px;"><label class="pt-label">Buscar</label><input class="pt-input" id="f-q" placeholder="Produto, fornecedor, justificativa..."></div>
    <div style="min-width:160px;"><label class="pt-label">Status</label>
      <select class="pt-select" id="f-status">
        <option value="abertos">Em aberto (pendente, comprado)</option>
        <option value="pendente">Pendente</option>
        <option value="comprado">Comprado</option>
        <option value="negado">Negado</option>
        <option value="recebido">Recebido (Instalado / Finalizado)</option>
        <option value="all">Todos</option>
      </select></div>
    <button class="pt-btn pt-btn--brand" id="btn-new" data-requires="manage_purchases"><i class="fa-solid fa-plus"></i> Adicionar item</button>
  </div>
</div>

<div class="pt-bulk-bar" id="bulk-bar" hidden>
  <b id="bulk-count">0 marcados</b>
  <label class="pt-bulk-bar__field">Definir status:
    <select class="pt-select pt-select--sm" id="bulk-status"></select></label>
  <button type="button" class="pt-btn pt-btn--brand pt-btn--sm" id="bulk-apply"><i class="fa-solid fa-check-double"></i> Aplicar aos marcados</button>
  <button type="button" class="pt-btn pt-btn--ghost pt-btn--sm" id="bulk-clear">Desmarcar</button>
</div>

<div class="pt-table-wrap">
  <table class="pt-table">
    <thead><tr><th class="pt-col-check" data-requires="manage_purchases"><input type="checkbox" id="check-all" title="Marcar todos" aria-label="Marcar todos"></th><th>Status</th><th>Produto</th><th style="text-align:right;">Qtd</th><th style="text-align:right;">Valor unit.</th><th style="text-align:right;">Frete</th>
      <th style="text-align:right;">Valor total do item</th><th>Justificativa</th><th>Fornecedor</th><th>Link</th><th title="Sincronização com a planilha Google">Planilha</th><th>Ações</th></tr></thead>
    <tbody id="tbody"><tr><td colspan="12" class="pt-muted" style="padding:20px;">Carregando...</td></tr></tbody>
  </table>
</div>

<!-- cadastro / edição -->
<div class="pt-modal-overlay" id="purchase-modal">
  <div class="pt-modal pt-modal--wide">
    <div class="pt-modal__head"><h3 id="p-title">Adicionar item</h3><button class="pt-icon-btn" data-close><i class="fa-solid fa-xmark"></i></button></div>
    <form id="purchase-form">
      <div class="pt-modal__body">
        <div class="pt-grid-3">
          <div class="pt-field" style="grid-column:span 2;"><label class="pt-label">Produto *</label><input class="pt-input" id="p-product" required minlength="2" maxlength="200" placeholder='Ex.: SSD Kingston 480GB A400 2,5"'></div>
          <div class="pt-field"><label class="pt-label">Qtd *</label><input class="pt-input" id="p-qty" type="number" min="0.001" step="any" required value="1"></div>
        </div>
        <div class="pt-grid-3">
          <div class="pt-field"><label class="pt-label">Valor unitário (R$)</label><input class="pt-input" id="p-unit" type="number" min="0" step="0.01" value="0"></div>
          <div class="pt-field"><label class="pt-label">Frete (R$)</label><input class="pt-input" id="p-freight" type="number" min="0" step="0.01" value="0">
            <div class="pt-field-help">Frete total do item (não por unidade).</div></div>
          <div class="pt-field"><label class="pt-label">Valor total do item</label><div class="pt-input" id="p-total" style="font-weight:700;">R$ 0,00</div>
            <div class="pt-field-help">Qtd × valor unit. + frete</div></div>
        </div>
        <div class="pt-field"><label class="pt-label">Justificativa</label><input class="pt-input" id="p-just" maxlength="500" placeholder="Ex.: Reparo notebook Analista Tecnológico Romilson"></div>
        <div class="pt-grid-3">
          <div class="pt-field"><label class="pt-label">Fornecedor</label><input class="pt-input" id="p-supplier" list="p-supplier-list" maxlength="120" placeholder="Kabum, Mercado Livre..."><datalist id="p-supplier-list"></datalist></div>
          <div class="pt-field" style="grid-column:span 2;"><label class="pt-label">Link</label><input class="pt-input" id="p-link" type="url" maxlength="1000" placeholder="https://..."></div>
        </div>
      </div>
      <div class="pt-modal__foot"><button type="button" class="pt-btn pt-btn--ghost" data-close>Cancelar</button><button type="submit" class="pt-btn pt-btn--brand" id="p-save"><i class="fa-solid fa-check"></i> Salvar</button></div>
    </form>
  </div>
</div>

<!-- recebimento -->
<div class="pt-modal-overlay" id="receive-modal">
  <div class="pt-modal pt-modal--wide">
    <div class="pt-modal__head"><h3 id="r-title">Receber</h3><button class="pt-icon-btn" data-close><i class="fa-solid fa-xmark"></i></button></div>
    <form id="receive-form">
      <div class="pt-modal__body">
        <p class="pt-muted" style="margin-top:0;font-size:13px;">O item entra no <b>almoxarifado</b> como uma entrada (fornecedor e nº da compra no histórico) e a planilha passa para <b>Instalado / Finalizado</b>.</p>
        <div class="pt-grid-3">
          <div class="pt-field"><label class="pt-label">Quantidade recebida *</label><input class="pt-input" id="r-qty" type="number" min="0.001" step="any" required></div>
          <div class="pt-field" style="grid-column:span 2;"><label class="pt-label">Observação</label><input class="pt-input" id="r-note" maxlength="250" placeholder="Ex.: NF 1234, instalado no notebook do Romilson"></div>
        </div>
        <div class="pt-field"><label class="pt-label">No almoxarifado</label>
          <label class="pt-check"><input type="radio" name="r-mode" value="existing" checked> Somar a um item que já existe</label>
          <label class="pt-check"><input type="radio" name="r-mode" value="new"> Cadastrar como item novo</label></div>
        <div id="r-existing" class="pt-field"><label class="pt-label">Item do almoxarifado *</label><select class="pt-select" id="r-item"></select></div>
        <div id="r-new" hidden>
          <div class="pt-field"><label class="pt-label">Nome do item *</label><input class="pt-input" id="r-name" minlength="2" maxlength="120"></div>
          <div class="pt-grid-3">
            <div class="pt-field"><label class="pt-label">Tipo</label><select class="pt-select" id="r-type"><option value="material">Material</option><option value="equipamento">Equipamento</option></select></div>
            <div class="pt-field"><label class="pt-label">Unidade</label><input class="pt-input" id="r-unit" maxlength="12" value="un"></div>
            <div class="pt-field"><label class="pt-label">Guardado em</label><select class="pt-select" id="r-store"><option value="">Almoxarifado central</option></select></div>
          </div>
          <div class="pt-field-help">Código, categoria, estoque mínimo e local podem ser completados depois no Almoxarifado.</div>
        </div>
      </div>
      <div class="pt-modal__foot"><button type="button" class="pt-btn pt-btn--ghost" data-close>Cancelar</button><button type="submit" class="pt-btn pt-btn--brand" id="r-save"><i class="fa-solid fa-box-open"></i> Confirmar recebimento</button></div>
    </form>
  </div>
</div>

<script>
const STATUS = {
  pendente: ["Pendente", "warn"], comprado: ["Comprado", "accent"], negado: ["Negado", "bad"],
  recebido: ["Instalado / Finalizado", "ok"],
};
const MANUAL = ["pendente", "comprado", "negado"];      // troca livre; "recebido" só pelo botão Receber
const RECEIVABLE = ["pendente", "comprado"];
let rows = [], invItems = [], editingId = null, receiving = null, sheetEnabled = false, lookups = null;

const brl = (n) => Number(n || 0).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const fmtQty = (n) => Number(n || 0).toLocaleString("pt-BR", { maximumFractionDigits: 3 });
const canEdit = () => !!(PT.session.user && PT.session.user.permissions.manage_purchases);
const canConfig = () => !!(PT.session.user && PT.session.user.permissions.manage_settings);
const safeHref = (u) => /^https?:\/\//i.test(u || "") ? u : null;

function openModal(id) { document.getElementById(id).classList.add("open"); }
function closeModals() { document.querySelectorAll(".pt-modal-overlay.open").forEach((m) => m.classList.remove("open")); }
document.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", closeModals));
document.querySelectorAll(".pt-modal-overlay").forEach((m) => m.addEventListener("mousedown", (e) => { if (e.target === m) closeModals(); }));
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeModals(); });

/** A planilha é atualizada em segundo plano: a coluna "Planilha" mostra "enviando..." até o Google responder. */
function savedToast(r, okMsg) {
  PT.toast(okMsg + (r.sheet_sync === "pendente" ? " Enviando para a planilha..." : r.sheet_sync === "desligado" ? " (planilha não configurada)" : ""));
}

// ---------------------------------------------------------------- carregamento
async function loadSummary() {
  const s = await PT.get("/api/purchases/summary");
  sheetEnabled = s.sheet_enabled;
  document.getElementById("kpis").innerHTML = [
    ["Pendentes", s.pending, s.pending > 0 ? "warn" : ""], ["Comprados (aguardando)", s.bought, "accent"],
    ["Recebidos", s.received, "ok"], ["Total em aberto", brl(s.open_total), ""],
  ].map(([label, value, cls]) => `<div class="pt-kpi"><div class="pt-kpi__label">${PT.esc(label)}</div><div class="pt-kpi__value ${cls ? "pt-kpi__value--" + cls : ""}">${PT.esc(value)}</div></div>`).join("");
  const banner = document.getElementById("sheet-banner");
  if (!s.sheet_enabled) {
    banner.innerHTML = `<div class="pt-card" style="margin-bottom:14px;border-color:var(--pt-warn);"><i class="fa-solid fa-triangle-exclamation" style="color:var(--pt-warn);"></i>
      A sincronização com a planilha Google não está configurada: os itens ficam só no Parque.
      ${canConfig() ? `<a href="${PT.esc(PT.url("/configuracoes.php#compras"))}">Configurar agora</a>` : "Peça a um Administrador para configurar."}</div>`;
  } else if (s.sync_errors > 0) {
    banner.innerHTML = `<div class="pt-card" style="margin-bottom:14px;border-color:var(--pt-bad);display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
      <span><i class="fa-solid fa-circle-exclamation" style="color:var(--pt-bad);"></i> ${s.sync_errors} item(ns) não chegaram à planilha.</span>
      ${canEdit() ? '<button class="pt-btn pt-btn--sm pt-btn--ghost" id="btn-resync-all"><i class="fa-solid fa-rotate"></i> Reenviar todos</button>' : ""}</div>`;
    document.getElementById("btn-resync-all")?.addEventListener("click", resyncAll);
  } else banner.innerHTML = "";
}

function sheetCell(p) {
  if (p.sheet_sync === "ok") return `<span class="pt-badge pt-badge--ok" title="Sincronizado ${PT.esc(PT.fmtDate(p.sheet_synced_at))}"><i class="fa-solid fa-check"></i> linha ${PT.esc(p.sheet_row)}</span>`;
  if (p.sheet_sync === "desligado") return '<span class="pt-muted" title="Planilha não configurada quando o item foi salvo">—</span>';
  if (p.sheet_sync === "pendente") return '<span class="pt-badge pt-badge--muted" title="Na fila para a planilha Google"><i class="fa-solid fa-spinner fa-spin"></i> enviando</span>';
  return `<span class="pt-badge pt-badge--bad" title="${PT.esc(p.sheet_error || "erro")}"><i class="fa-solid fa-triangle-exclamation"></i> erro</span>`;
}

function rowHtml(p) {
  const edit = canEdit();
  const [label, cls] = STATUS[p.status] || [p.status, "muted"];
  const open = MANUAL.includes(p.status), receivable = RECEIVABLE.includes(p.status);
  const href = safeHref(p.link);
  const received = p.status === "recebido"
    ? `<div class="pt-muted" style="font-size:11px;">${fmtQty(p.received_quantity)} → ${PT.esc(p.inventory_item_name || "almoxarifado")} · ${PT.esc(PT.fmtDate(p.received_at))}${p.received_by_name ? " · " + PT.esc(p.received_by_name) : ""}</div>` : "";
  const resend = edit && p.sheet_sync === "erro" && sheetEnabled
    ? `<button class="pt-btn pt-btn--icon pt-btn--ghost" title="Reenviar para a planilha" data-act="sync" data-id="${p.id}"><i class="fa-solid fa-rotate"></i></button>` : "";
  const check = edit ? `<td class="pt-col-check">${open
      ? `<input type="checkbox" data-check="${p.id}" ${selected.has(p.id) ? "checked" : ""} aria-label="Marcar ${PT.esc(p.product)}">`
      : '<input type="checkbox" disabled title="Já recebido: o status não muda mais">'}</td>` : "";
  return `<tr class="${selected.has(p.id) ? "pt-row-checked" : ""}">${check}
    <td>${open && edit
      ? `<select class="pt-select pt-select--sm" data-act="status" data-id="${p.id}" style="min-width:120px;">
           ${MANUAL.map((s) => `<option value="${s}" ${s === p.status ? "selected" : ""}>${STATUS[s][0]}</option>`).join("")}</select>`
      : `<span class="pt-badge pt-badge--${cls}">${PT.esc(label)}</span>`}</td>
    <td><b>${PT.esc(p.product)}</b>${received}</td>
    <td style="text-align:right;">${fmtQty(p.quantity)}</td>
    <td style="text-align:right;white-space:nowrap;">${brl(p.unit_price)}</td>
    <td style="text-align:right;white-space:nowrap;">${brl(p.freight)}</td>
    <td style="text-align:right;white-space:nowrap;font-weight:700;">${brl(p.total)}</td>
    <td style="max-width:260px;">${PT.esc(p.justification || "")}</td>
    <td>${PT.esc(p.supplier || "—")}</td>
    <td>${href ? `<a href="${PT.esc(href)}" target="_blank" rel="noopener noreferrer" title="${PT.esc(href)}"><i class="fa-solid fa-arrow-up-right-from-square"></i> abrir</a>` : "—"}</td>
    <td style="white-space:nowrap;">${sheetCell(p)}</td>
    <td style="white-space:nowrap;">
      ${receivable ? `<button class="pt-btn pt-btn--sm pt-btn--brand" title="Dar como recebido: entra no almoxarifado" data-act="receive" data-id="${p.id}" ${edit ? "" : "disabled"}><i class="fa-solid fa-box-open"></i> Receber</button>` : ""}
      ${p.status !== "recebido" ? `<button class="pt-btn pt-btn--icon pt-btn--ghost" title="Editar" data-act="edit" data-id="${p.id}" ${edit ? "" : "disabled"}><i class="fa-solid fa-pen"></i></button>` : ""}
      ${resend}
    </td></tr>`;
}

async function load() {
  const params = new URLSearchParams({ status: document.getElementById("f-status").value });
  const q = document.getElementById("f-q").value.trim();
  if (q) params.set("q", q);
  try {
    const [list] = await Promise.all([PT.get("/api/purchases?" + params), loadSummary()]);
    rows = list;
    const visible = new Set(rows.filter((r) => MANUAL.includes(r.status)).map((r) => r.id));
    [...selected].forEach((id) => { if (!visible.has(id)) selected.delete(id); });   // marcado que sumiu do filtro ou foi recebido
    document.getElementById("tbody").innerHTML = rows.length ? rows.map(rowHtml).join("")
      : '<tr><td colspan="12" class="pt-muted" style="padding:20px;">Nenhum item na lista.</td></tr>';
    updateBulk();
    const suppliers = [...new Set(rows.map((r) => r.supplier).filter(Boolean))].sort();
    document.getElementById("p-supplier-list").innerHTML = suppliers.map((s) => `<option value="${PT.esc(s)}">`).join("");
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
}

// ---------------------------------------------------------------- cadastro / edição
function updateTotal() {
  const n = (id) => parseFloat(document.getElementById(id).value) || 0;
  document.getElementById("p-total").textContent = brl(Math.round((n("p-qty") * n("p-unit") + n("p-freight")) * 100) / 100);
}
["p-qty", "p-unit", "p-freight"].forEach((id) => document.getElementById(id).addEventListener("input", updateTotal));

function openPurchase(p) {
  editingId = p ? p.id : null;
  document.getElementById("p-title").textContent = p ? "Editar item da lista" : "Adicionar item à lista";
  document.getElementById("p-product").value = p ? p.product : "";
  document.getElementById("p-qty").value = p ? Number(p.quantity) : 1;
  document.getElementById("p-unit").value = p ? Number(p.unit_price) : 0;
  document.getElementById("p-freight").value = p ? Number(p.freight) : 0;
  document.getElementById("p-just").value = p ? (p.justification || "") : "";
  document.getElementById("p-supplier").value = p ? (p.supplier || "") : "";
  document.getElementById("p-link").value = p ? (p.link || "") : "";
  updateTotal();
  openModal("purchase-modal");
  document.getElementById("p-product").focus();
}

document.getElementById("purchase-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const g = (id) => document.getElementById(id).value.trim();
  const payload = {
    product: g("p-product"), quantity: parseFloat(g("p-qty")), unit_price: parseFloat(g("p-unit")) || 0, freight: parseFloat(g("p-freight")) || 0,
    justification: g("p-just") || null, supplier: g("p-supplier") || null, link: g("p-link") || null,
  };
  const btn = document.getElementById("p-save");
  btn.disabled = true;
  try {
    const r = editingId ? await PT.put("/api/purchases/" + editingId, payload) : await PT.post("/api/purchases", payload);
    savedToast(r, editingId ? "Item atualizado." : "Item adicionado à lista como Pendente.");
    closeModals(); load();
  } catch (err) { PT.toast(PT.errMsg(err), "error"); } finally { btn.disabled = false; }
});

// ---------------------------------------------------------------- recebimento
function setReceiveMode(mode) {
  document.querySelectorAll('input[name="r-mode"]').forEach((r) => { r.checked = r.value === mode; });
  document.getElementById("r-existing").hidden = mode !== "existing";
  document.getElementById("r-new").hidden = mode !== "new";
  document.getElementById("r-name").required = mode === "new";
}
document.querySelectorAll('input[name="r-mode"]').forEach((r) => r.addEventListener("change", () => setReceiveMode(r.value)));

/** Itens do almoxarifado e lojas para a janela de recebimento (carregados uma vez; recarrega quando algo muda). */
function loadLookups() {
  if (!lookups) lookups = Promise.all([PT.get("/api/inventory/items?status=ativo"), PT.get("/api/stores")]).then(([items, stores]) => {
    invItems = items;
    document.getElementById("r-item").innerHTML = '<option value="">— escolha —</option>' + items.map((i) =>
      `<option value="${i.id}">${PT.esc(i.name)}${i.code ? " (" + PT.esc(i.code) + ")" : ""} · saldo ${fmtQty(i.quantity)} ${PT.esc(i.unit)}</option>`).join("");
    document.getElementById("r-store").innerHTML = '<option value="">Almoxarifado central</option>' + stores.filter((s) => s.active)
      .map((s) => `<option value="${s.id}">${PT.esc(s.code)} — ${PT.esc(s.name)}</option>`).join("");
  }).catch((err) => { lookups = null; throw err; });
  return lookups;
}

async function openReceive(p) {
  receiving = p;
  document.getElementById("r-title").textContent = "Receber: " + p.product;
  document.getElementById("receive-form").reset();
  document.getElementById("r-qty").value = Number(p.quantity);
  document.getElementById("r-name").value = p.product.slice(0, 120);
  setReceiveMode("new");
  openModal("receive-modal");
  document.getElementById("r-qty").focus();
  try { await loadLookups(); } catch (err) { PT.toast(PT.errMsg(err), "error"); return; }
  if (receiving !== p) return;
  // produto com o mesmo nome já no almoxarifado: sugere somar a ele; senão, cadastrar novo
  const same = invItems.find((i) => i.name.trim().toLowerCase() === p.product.trim().toLowerCase());
  if (same) { document.getElementById("r-item").value = same.id; setReceiveMode("existing"); }
}

document.getElementById("receive-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const g = (id) => document.getElementById(id).value.trim();
  const mode = document.querySelector('input[name="r-mode"]:checked').value;
  const payload = { quantity: parseFloat(g("r-qty")), note: g("r-note") || null };
  if (mode === "existing") {
    if (!g("r-item")) { PT.toast("Escolha o item do almoxarifado (ou cadastre um novo).", "error"); return; }
    payload.inventory_item_id = parseInt(g("r-item"), 10);
  } else {
    payload.new_item = { name: g("r-name"), item_type: g("r-type"), unit: g("r-unit") || "un",
                         store_id: g("r-store") ? parseInt(g("r-store"), 10) : null };
  }
  const btn = document.getElementById("r-save");
  btn.disabled = true;
  try {
    const r = await PT.post("/api/purchases/" + receiving.id + "/receive", payload);
    savedToast(r, "Recebido e lançado no almoxarifado (" + (r.inventory_item_name || "") + ").");
    closeModals(); lookups = null; load();
  } catch (err) { PT.toast(PT.errMsg(err), "error"); } finally { btn.disabled = false; }
});

// ---------------------------------------------------------------- status / reenviar
async function resyncAll() {
  try {
    const r = await PT.post("/api/purchases/sync/pending");
    PT.toast(`${r.queued} item(ns) na fila para a planilha.`);
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
  load();
}

// ---------------------------------------------------------------- marcar vários e definir o status
const selected = new Set();
const markable = () => rows.filter((r) => MANUAL.includes(r.status));
function updateBulk() {
  const n = selected.size, all = markable();
  document.getElementById("bulk-bar").hidden = !n;
  document.getElementById("bulk-count").textContent = n + (n === 1 ? " item marcado" : " itens marcados") + " · " +
    brl(rows.filter((r) => selected.has(r.id)).reduce((t, r) => t + Number(r.total || 0), 0));
  const box = document.getElementById("check-all");
  box.checked = !!all.length && n === all.length;
  box.indeterminate = n > 0 && n < all.length;
  box.disabled = !all.length;
  document.querySelectorAll("#tbody input[data-check]").forEach((c) => c.closest("tr").classList.toggle("pt-row-checked", c.checked));
}
document.getElementById("bulk-status").innerHTML = MANUAL.map((s) => `<option value="${s}">${STATUS[s][0]}</option>`).join("");
document.getElementById("check-all").addEventListener("change", (e) => {
  selected.clear();
  if (e.target.checked) markable().forEach((r) => selected.add(r.id));
  document.querySelectorAll("#tbody input[data-check]").forEach((c) => { c.checked = selected.has(+c.dataset.check); });
  updateBulk();
});
document.getElementById("bulk-clear").addEventListener("click", () => {
  selected.clear();
  document.querySelectorAll("#tbody input[data-check]").forEach((c) => { c.checked = false; });
  updateBulk();
});
document.getElementById("bulk-apply").addEventListener("click", async () => {
  const status = document.getElementById("bulk-status").value, n = selected.size;
  if (!n || !confirm(`Mudar ${n} item(ns) para "${STATUS[status][0]}"? A planilha é atualizada em seguida.`)) return;
  const btn = document.getElementById("bulk-apply");
  btn.disabled = true;
  try {
    const r = await PT.post("/api/purchases/status/bulk", { ids: [...selected], status });
    PT.toast(`${r.changed} item(ns) agora como ${STATUS[status][0]}` + (r.unchanged ? ` · ${r.unchanged} já estava(m)` : "") +
             (r.received_skipped ? ` · ${r.received_skipped} recebido(s) ficou(aram) como estava(m)` : "") + (sheetEnabled && r.changed ? " · planilha sendo atualizada." : "."));
    selected.clear();
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
  btn.disabled = false;
  load();
});

const tbody = document.getElementById("tbody");
tbody.addEventListener("change", async (e) => {
  const chk = e.target.closest("input[data-check]");
  if (chk) { chk.checked ? selected.add(+chk.dataset.check) : selected.delete(+chk.dataset.check); updateBulk(); return; }
  const sel = e.target.closest('select[data-act="status"]');
  if (!sel) return;
  sel.disabled = true;
  try {
    const r = await PT.post("/api/purchases/" + sel.dataset.id + "/status", { status: sel.value });
    savedToast(r, "Status: " + STATUS[sel.value][0] + ".");
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
  load();
});
tbody.addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-act]");
  if (!btn) return;
  const p = rows.find((x) => x.id === parseInt(btn.dataset.id, 10));
  if (!p) return;
  if (btn.dataset.act === "edit") openPurchase(p);
  else if (btn.dataset.act === "receive") openReceive(p);
  else if (btn.dataset.act === "sync") {
    btn.disabled = true;
    try { savedToast(await PT.post("/api/purchases/" + p.id + "/sync"), "Reenviando."); } catch (err) { PT.toast(PT.errMsg(err), "error"); }
    load();
  }
});

document.getElementById("btn-new").addEventListener("click", () => openPurchase(null));
document.getElementById("f-status").addEventListener("change", load);
let searchTimer = null;
document.getElementById("f-q").addEventListener("input", () => { clearTimeout(searchTimer); searchTimer = setTimeout(load, 300); });

document.addEventListener("pt:ready", load);
document.addEventListener("pt:changed", () => { lookups = null; load(); });
</script>
<?php
parque_render_shell_end();
parque_page_foot();
