<?php
require_once __DIR__ . '/../src/bootstrap.php';
require_once __DIR__ . '/../src/nav.php';
parque_page_head('Almoxarifado');
parque_render_shell_start('almoxarifado.php');
parque_render_topbar('Almoxarifado', 'Estoque de equipamentos e materiais: entradas, saídas e itens inativos (esgotados, quebrados, descartados)');
?>
<div class="pt-kpi-grid" id="kpis"></div>

<div class="pt-tabs" role="tablist">
  <button type="button" class="pt-tab active" data-tab="items">Itens</button>
  <button type="button" class="pt-tab" data-tab="moves">Últimas movimentações</button>
</div>

<section id="tab-items">
  <div class="pt-card" style="margin-bottom:14px;">
    <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:end;">
      <div style="flex:1;min-width:180px;"><label class="pt-label">Buscar</label><input class="pt-input" id="f-q" placeholder="Nome, código, categoria, local..."></div>
      <div style="min-width:150px;"><label class="pt-label">Categoria</label><select class="pt-select" id="f-category"><option value="">Todas</option></select></div>
      <div style="min-width:140px;"><label class="pt-label">Tipo</label><select class="pt-select" id="f-type"><option value="">Todos</option><option value="equipamento">Equipamento</option><option value="material">Material</option></select></div>
      <div style="min-width:140px;"><label class="pt-label">Situação</label><select class="pt-select" id="f-status"><option value="ativo">Ativos</option><option value="inativo">Inativos</option><option value="all">Todos</option></select></div>
      <label style="display:flex;align-items:center;gap:6px;font-size:13px;padding-bottom:9px;"><input type="checkbox" id="f-low"> Só no mínimo</label>
      <button class="pt-btn pt-btn--brand" id="btn-new" data-requires="manage_inventory"><i class="fa-solid fa-plus"></i> Novo item</button>
      <a class="pt-btn pt-btn--ghost" href="<?= h(url('/api/inventory/export.csv')) ?>"><i class="fa-solid fa-download"></i> Exportar CSV</a>
    </div>
  </div>
  <div class="pt-table-wrap">
    <table class="pt-table">
      <thead><tr><th>Item</th><th>Tipo</th><th>Local</th><th style="text-align:right;">Saldo</th><th style="text-align:right;">Mínimo</th><th>Situação</th><th>Ações</th></tr></thead>
      <tbody id="tbody"><tr><td colspan="7" class="pt-muted" style="padding:20px;">Carregando...</td></tr></tbody>
    </table>
  </div>
</section>

<section id="tab-moves" hidden>
  <div class="pt-table-wrap">
    <table class="pt-table">
      <thead><tr><th>Quando</th><th>Item</th><th>Movimento</th><th style="text-align:right;">Qtd.</th><th style="text-align:right;">Saldo após</th><th>Destino / origem</th><th>Por</th><th>Obs.</th></tr></thead>
      <tbody id="moves-body"><tr><td colspan="8" class="pt-muted" style="padding:20px;">Carregando...</td></tr></tbody>
    </table>
  </div>
</section>

<!-- cadastro / edição de item -->
<div class="pt-modal-overlay" id="item-modal">
  <div class="pt-modal pt-modal--wide">
    <div class="pt-modal__head"><h3 id="i-title">Item</h3><button class="pt-icon-btn" data-close><i class="fa-solid fa-xmark"></i></button></div>
    <form id="item-form">
      <div class="pt-modal__body">
        <div class="pt-grid-3">
          <div class="pt-field" style="grid-column:span 2;"><label class="pt-label">Nome do item *</label><input class="pt-input" id="i-name" required minlength="2" maxlength="120" placeholder="Ex.: Mouse USB, Cabo de rede Cat6"></div>
          <div class="pt-field"><label class="pt-label">Código</label><input class="pt-input" id="i-code" maxlength="40" placeholder="opcional"></div>
        </div>
        <div class="pt-grid-3">
          <div class="pt-field"><label class="pt-label">Tipo *</label><select class="pt-select" id="i-type"><option value="material">Material</option><option value="equipamento">Equipamento</option></select></div>
          <div class="pt-field"><label class="pt-label">Categoria</label><input class="pt-input" id="i-category" list="i-category-list" maxlength="60" placeholder="Periféricos, cabos, peças..."><datalist id="i-category-list"></datalist></div>
          <div class="pt-field"><label class="pt-label">Unidade *</label><input class="pt-input" id="i-unit" list="i-unit-list" required maxlength="12" value="un"><datalist id="i-unit-list"><option value="un"><option value="cx"><option value="m"><option value="kg"><option value="rolo"><option value="par"><option value="pct"></datalist></div>
        </div>
        <div class="pt-grid-3">
          <div class="pt-field" id="i-qty-field"><label class="pt-label">Saldo inicial</label><input class="pt-input" id="i-qty" type="number" min="0" step="any" value="0">
            <div class="pt-field-help">Vira uma entrada "Saldo inicial" no histórico.</div></div>
          <div class="pt-field"><label class="pt-label">Estoque mínimo</label><input class="pt-input" id="i-min" type="number" min="0" step="any" value="0">
            <div class="pt-field-help">No mínimo ou abaixo: gera alerta.</div></div>
          <div class="pt-field"><label class="pt-label">Guardado em</label><select class="pt-select" id="i-store"><option value="">Almoxarifado central</option></select></div>
        </div>
        <div class="pt-field"><label class="pt-label">Local (prateleira / armário)</label><input class="pt-input" id="i-location" maxlength="80"></div>
        <div class="pt-field"><label class="pt-label">Descrição / observações</label><textarea class="pt-input" id="i-desc" rows="2" maxlength="500"></textarea></div>
      </div>
      <div class="pt-modal__foot"><button type="button" class="pt-btn pt-btn--ghost" data-close>Cancelar</button><button type="submit" class="pt-btn pt-btn--brand"><i class="fa-solid fa-check"></i> Salvar</button></div>
    </form>
  </div>
</div>

<!-- movimentação -->
<div class="pt-modal-overlay" id="move-modal">
  <div class="pt-modal">
    <div class="pt-modal__head"><h3 id="mv-title">Movimentar</h3><button class="pt-icon-btn" data-close><i class="fa-solid fa-xmark"></i></button></div>
    <form id="move-form">
      <div class="pt-modal__body">
        <div class="pt-field"><label class="pt-label">Movimento *</label>
          <select class="pt-select" id="mv-type">
            <option value="saida">Saída (retirada do estoque)</option>
            <option value="entrada">Entrada (compra / devolução)</option>
            <option value="ajuste">Ajuste de contagem (informar o saldo real)</option>
          </select></div>
        <div class="pt-field"><label class="pt-label" id="mv-qty-label">Quantidade *</label><input class="pt-input" id="mv-qty" type="number" min="0" step="any" required>
          <div class="pt-field-help" id="mv-balance"></div></div>
        <div class="pt-field" id="mv-store-field"><label class="pt-label">Loja de destino</label><select class="pt-select" id="mv-store"><option value="">—</option></select></div>
        <div class="pt-field"><label class="pt-label" id="mv-counterpart-label">Retirado por</label><input class="pt-input" id="mv-counterpart" maxlength="120"></div>
        <div class="pt-field"><label class="pt-label">Observação</label><input class="pt-input" id="mv-note" maxlength="300" placeholder="Ex.: chamado 123, troca do PDV 04"></div>
      </div>
      <div class="pt-modal__foot"><button type="button" class="pt-btn pt-btn--ghost" data-close>Cancelar</button><button type="submit" class="pt-btn pt-btn--brand"><i class="fa-solid fa-check"></i> Registrar</button></div>
    </form>
  </div>
</div>

<!-- inativação -->
<div class="pt-modal-overlay" id="inactivate-modal">
  <div class="pt-modal">
    <div class="pt-modal__head"><h3 id="in-title">Inativar item</h3><button class="pt-icon-btn" data-close><i class="fa-solid fa-xmark"></i></button></div>
    <form id="inactivate-form">
      <div class="pt-modal__body">
        <p class="pt-muted" style="margin-top:0;font-size:13px;">O item sai da lista de ativos e não movimenta mais estoque. O histórico continua guardado e ele pode ser reativado depois.</p>
        <div class="pt-field"><label class="pt-label">Motivo *</label>
          <select class="pt-select" id="in-reason" required>
            <option value="esgotado">Esgotado (acabou)</option>
            <option value="quebrado">Quebrado / com defeito</option>
            <option value="descartado">Descartado</option>
            <option value="outro">Outro</option>
          </select></div>
        <div class="pt-field"><label class="pt-label">Observação</label><input class="pt-input" id="in-note" maxlength="300"></div>
      </div>
      <div class="pt-modal__foot"><button type="button" class="pt-btn pt-btn--ghost" data-close>Cancelar</button><button type="submit" class="pt-btn pt-btn--danger"><i class="fa-solid fa-ban"></i> Inativar</button></div>
    </form>
  </div>
</div>

<!-- histórico -->
<div class="pt-modal-overlay" id="history-modal">
  <div class="pt-modal pt-modal--wide">
    <div class="pt-modal__head"><h3 id="h-title">Histórico</h3><button class="pt-icon-btn" data-close><i class="fa-solid fa-xmark"></i></button></div>
    <div class="pt-modal__body"><div id="h-body" class="pt-muted">Carregando...</div></div>
  </div>
</div>

<script>
const MOVE_LABELS = { entrada: ["Entrada", "ok"], saida: ["Saída", "warn"], ajuste: ["Ajuste", "muted"] };
const REASON_LABELS = { esgotado: "Esgotado", quebrado: "Quebrado", descartado: "Descartado", outro: "Outro" };
let items = [], stores = [], editingId = null, movingItem = null, inactivatingId = null;

const fmtQty = (n) => Number(n || 0).toLocaleString("pt-BR", { maximumFractionDigits: 3 });
const canEdit = () => !!(PT.session.user && PT.session.user.permissions.manage_inventory);
const storeLabel = (code, name) => code ? PT.esc(code + " — " + name) : '<span class="pt-muted">Almoxarifado central</span>';

function openModal(id) { document.getElementById(id).classList.add("open"); }
function closeModals() { document.querySelectorAll(".pt-modal-overlay.open").forEach((m) => m.classList.remove("open")); }
document.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", closeModals));
document.querySelectorAll(".pt-modal-overlay").forEach((m) => m.addEventListener("mousedown", (e) => { if (e.target === m) closeModals(); }));
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeModals(); });

// ---------------------------------------------------------------- abas
document.querySelectorAll(".pt-tab").forEach((t) => t.addEventListener("click", () => {
  document.querySelectorAll(".pt-tab").forEach((x) => x.classList.toggle("active", x === t));
  document.getElementById("tab-items").hidden = t.dataset.tab !== "items";
  document.getElementById("tab-moves").hidden = t.dataset.tab !== "moves";
  if (t.dataset.tab === "moves") loadMoves();
}));

// ---------------------------------------------------------------- carregamento
async function loadSummary() {
  const s = await PT.get("/api/inventory/summary");
  document.getElementById("kpis").innerHTML = [
    ["Itens ativos", s.active, ""], ["No estoque mínimo", s.low_stock, s.low_stock > 0 ? "bad" : "ok"],
    ["Inativos", s.inactive, "muted"], ["Movimentações hoje", s.movements_today, "accent"],
  ].map(([label, value, cls]) => `<div class="pt-kpi"><div class="pt-kpi__label">${PT.esc(label)}</div><div class="pt-kpi__value ${cls ? "pt-kpi__value--" + cls : ""}">${PT.esc(value)}</div></div>`).join("");
}

function rowHtml(i) {
  const edit = canEdit();
  const active = i.status === "ativo";
  const qtyColor = i.low_stock ? "color:var(--pt-bad);font-weight:700;" : "";
  const situacao = active
    ? (i.low_stock ? '<span class="pt-badge pt-badge--bad">' + (Number(i.quantity) === 0 ? "SEM ESTOQUE" : "NO MÍNIMO") + "</span>" : '<span class="pt-badge pt-badge--ok">ATIVO</span>')
    : `<span class="pt-badge pt-badge--muted" title="${PT.esc((i.inactive_note || "") + (i.inactivated_by_name ? " — por " + i.inactivated_by_name : ""))}">INATIVO · ${PT.esc(REASON_LABELS[i.inactive_reason] || i.inactive_reason)}</span>`;
  return `<tr>
    <td><b>${PT.esc(i.name)}</b>${i.category ? '<div class="pt-muted" style="font-size:11px;">' + PT.esc(i.category) + "</div>" : ""}</td>
    <td><span class="pt-chip"><i class="fa-solid ${i.item_type === "equipamento" ? "fa-computer" : "fa-box"}"></i>${i.item_type === "equipamento" ? "Equipamento" : "Material"}</span></td>
    <td>${storeLabel(i.store_code, i.store_name)}${i.location ? '<div class="pt-muted" style="font-size:11px;">' + PT.esc(i.location) + "</div>" : ""}</td>
    <td style="text-align:right;white-space:nowrap;${qtyColor}">${fmtQty(i.quantity)} ${PT.esc(i.unit)}</td>
    <td style="text-align:right;white-space:nowrap;" class="pt-muted">${fmtQty(i.min_quantity)}</td>
    <td>${situacao}</td>
    <td style="white-space:nowrap;">
      ${active ? `<button class="pt-btn pt-btn--icon pt-btn--ghost" title="Entrada / saída" data-act="move" data-id="${i.id}" ${edit ? "" : "disabled"}><i class="fa-solid fa-right-left"></i></button>` : ""}
      <button class="pt-btn pt-btn--icon pt-btn--ghost" title="Histórico" data-act="history" data-id="${i.id}"><i class="fa-solid fa-clock-rotate-left"></i></button>
      <button class="pt-btn pt-btn--icon pt-btn--ghost" title="Editar" data-act="edit" data-id="${i.id}" ${edit ? "" : "disabled"}><i class="fa-solid fa-pen"></i></button>
      ${active
        ? `<button class="pt-btn pt-btn--icon pt-btn--danger" title="Inativar (acabou, quebrou...)" data-act="inactivate" data-id="${i.id}" ${edit ? "" : "disabled"}><i class="fa-solid fa-ban"></i></button>`
        : `<button class="pt-btn pt-btn--icon pt-btn--ghost" title="Reativar" data-act="reactivate" data-id="${i.id}" ${edit ? "" : "disabled"}><i class="fa-solid fa-rotate-left"></i></button>`}
    </td></tr>`;
}

async function load() {
  const params = new URLSearchParams({ status: document.getElementById("f-status").value });
  const q = document.getElementById("f-q").value.trim();
  if (q) params.set("q", q);
  const cat = document.getElementById("f-category").value; if (cat) params.set("category", cat);
  const type = document.getElementById("f-type").value; if (type) params.set("item_type", type);
  if (document.getElementById("f-low").checked) params.set("low", "true");
  try {
    const [list] = await Promise.all([PT.get("/api/inventory/items?" + params), loadSummary()]);
    items = list;
    document.getElementById("tbody").innerHTML = items.length ? items.map(rowHtml).join("")
      : '<tr><td colspan="7" class="pt-muted" style="padding:20px;">Nenhum item encontrado.</td></tr>';
    if (!document.getElementById("tab-moves").hidden) loadMoves();
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
}

async function loadLookups() {
  const [st, cats] = await Promise.all([PT.get("/api/stores"), PT.get("/api/inventory/categories")]);
  stores = st.filter((s) => s.active);
  const opts = stores.map((s) => `<option value="${s.id}">${PT.esc(s.code)} — ${PT.esc(s.name)}</option>`).join("");
  document.getElementById("i-store").innerHTML = '<option value="">Almoxarifado central</option>' + opts;
  document.getElementById("mv-store").innerHTML = '<option value="">—</option>' + opts;
  const sel = document.getElementById("f-category"), cur = sel.value;
  sel.innerHTML = '<option value="">Todas</option>' + cats.map((c) => `<option value="${PT.esc(c)}">${PT.esc(c)}</option>`).join("");
  sel.value = cur;
  document.getElementById("i-category-list").innerHTML = cats.map((c) => `<option value="${PT.esc(c)}">`).join("");
}

function moveRow(m, withItem) {
  const [label, cls] = MOVE_LABELS[m.movement_type] || [m.movement_type, "muted"];
  const sign = m.movement_type === "entrada" ? "+" : m.movement_type === "saida" ? "−" : "=";
  const dest = [m.store_code ? m.store_code + " — " + m.store_name : "", m.counterpart || ""].filter(Boolean).join(" · ");
  return `<tr><td style="white-space:nowrap;">${PT.fmtDate(m.created_at)}</td>
    ${withItem ? `<td><b>${PT.esc(m.item_name)}</b></td>` : ""}
    <td><span class="pt-badge pt-badge--${cls}">${label}</span></td>
    <td style="text-align:right;white-space:nowrap;">${sign} ${fmtQty(m.quantity)}</td>
    <td style="text-align:right;white-space:nowrap;">${fmtQty(m.balance_after)}${m.unit ? " " + PT.esc(m.unit) : ""}</td>
    <td>${PT.esc(dest || "—")}</td><td>${PT.esc(m.user_name || "—")}</td><td>${PT.esc(m.note || "")}</td></tr>`;
}

async function loadMoves() {
  try {
    const list = await PT.get("/api/inventory/movements?limit=200");
    document.getElementById("moves-body").innerHTML = list.length ? list.map((m) => moveRow(m, true)).join("")
      : '<tr><td colspan="8" class="pt-muted" style="padding:20px;">Nenhuma movimentação ainda.</td></tr>';
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
}

// ---------------------------------------------------------------- cadastro / edição
function openItem(item) {
  editingId = item ? item.id : null;
  document.getElementById("i-title").textContent = item ? "Editar item" : "Novo item";
  document.getElementById("i-name").value = item ? item.name : "";
  document.getElementById("i-code").value = item ? (item.code || "") : "";
  document.getElementById("i-type").value = item ? item.item_type : "material";
  document.getElementById("i-category").value = item ? (item.category || "") : "";
  document.getElementById("i-unit").value = item ? item.unit : "un";
  document.getElementById("i-qty").value = 0;
  document.getElementById("i-qty-field").hidden = !!item;     // saldo só muda por movimentação
  document.getElementById("i-min").value = item ? Number(item.min_quantity) : 0;
  document.getElementById("i-store").value = item && item.store_id ? item.store_id : "";
  document.getElementById("i-location").value = item ? (item.location || "") : "";
  document.getElementById("i-desc").value = item ? (item.description || "") : "";
  openModal("item-modal");
  document.getElementById("i-name").focus();
}

document.getElementById("item-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const g = (id) => document.getElementById(id).value.trim();
  const payload = {
    name: g("i-name"), code: g("i-code") || null, item_type: g("i-type"), category: g("i-category") || null, unit: g("i-unit"),
    min_quantity: parseFloat(g("i-min")) || 0, store_id: g("i-store") ? parseInt(g("i-store"), 10) : null,
    location: g("i-location") || null, description: g("i-desc") || null,
  };
  try {
    if (editingId) await PT.put("/api/inventory/items/" + editingId, payload);
    else await PT.post("/api/inventory/items", Object.assign(payload, { quantity: parseFloat(g("i-qty")) || 0 }));
    PT.toast("Item salvo.");
    closeModals(); await loadLookups(); load();
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
});

// ---------------------------------------------------------------- movimentação
function refreshMoveForm() {
  const type = document.getElementById("mv-type").value;
  document.getElementById("mv-store-field").hidden = type !== "saida";
  document.getElementById("mv-qty-label").textContent = type === "ajuste" ? "Saldo contado (real) *" : "Quantidade *";
  document.getElementById("mv-counterpart-label").textContent = type === "entrada" ? "Fornecedor / origem" : type === "saida" ? "Retirado por" : "Contado por";
  document.getElementById("mv-balance").textContent = movingItem ? "Saldo atual: " + fmtQty(movingItem.quantity) + " " + movingItem.unit : "";
}
document.getElementById("mv-type").addEventListener("change", refreshMoveForm);

function openMove(item) {
  movingItem = item;
  document.getElementById("mv-title").textContent = "Movimentar: " + item.name;
  document.getElementById("move-form").reset();
  refreshMoveForm();
  openModal("move-modal");
  document.getElementById("mv-qty").focus();
}

document.getElementById("move-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const g = (id) => document.getElementById(id).value.trim();
  const type = g("mv-type");
  try {
    const r = await PT.post("/api/inventory/items/" + movingItem.id + "/movements", {
      movement_type: type, quantity: parseFloat(g("mv-qty")),
      store_id: type === "saida" && g("mv-store") ? parseInt(g("mv-store"), 10) : null,
      counterpart: g("mv-counterpart") || null, note: g("mv-note") || null,
    });
    PT.toast("Registrado. Saldo: " + fmtQty(r.item.quantity) + " " + r.item.unit + (r.item.low_stock ? " (no mínimo!)" : ""), r.item.low_stock ? "error" : "info");
    closeModals(); load();
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
});

// ---------------------------------------------------------------- inativar / reativar / histórico
document.getElementById("inactivate-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await PT.post("/api/inventory/items/" + inactivatingId + "/inactivate",
                  { reason: document.getElementById("in-reason").value, note: document.getElementById("in-note").value.trim() || null });
    PT.toast("Item inativado.");
    closeModals(); load();
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
});

async function openHistory(item) {
  document.getElementById("h-title").textContent = "Histórico: " + item.name;
  document.getElementById("h-body").innerHTML = "Carregando...";
  openModal("history-modal");
  try {
    const list = await PT.get("/api/inventory/items/" + item.id + "/movements");
    document.getElementById("h-body").innerHTML = list.length
      ? '<div class="pt-table-wrap"><table class="pt-table"><thead><tr><th>Quando</th><th>Movimento</th><th style="text-align:right;">Qtd.</th><th style="text-align:right;">Saldo após</th><th>Destino / origem</th><th>Por</th><th>Obs.</th></tr></thead><tbody>'
        + list.map((m) => moveRow(Object.assign({ unit: item.unit }, m), false)).join("") + "</tbody></table></div>"
      : '<p class="pt-muted">Nenhuma movimentação registrada.</p>';
  } catch (err) { document.getElementById("h-body").textContent = PT.errMsg(err); }
}

document.getElementById("tbody").addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-act]");
  if (!btn) return;
  const item = items.find((i) => i.id === parseInt(btn.dataset.id, 10));
  if (!item) return;
  const act = btn.dataset.act;
  if (act === "move") openMove(item);
  else if (act === "edit") openItem(item);
  else if (act === "history") openHistory(item);
  else if (act === "inactivate") {
    inactivatingId = item.id;
    document.getElementById("in-title").textContent = "Inativar: " + item.name;
    document.getElementById("inactivate-form").reset();
    document.getElementById("in-reason").value = Number(item.quantity) === 0 ? "esgotado" : "quebrado";
    openModal("inactivate-modal");
  } else if (act === "reactivate") {
    try { await PT.post("/api/inventory/items/" + item.id + "/reactivate"); PT.toast("Item reativado."); load(); }
    catch (err) { PT.toast(PT.errMsg(err), "error"); }
  }
});

document.getElementById("btn-new").addEventListener("click", () => openItem(null));
["f-category", "f-type", "f-status", "f-low"].forEach((id) => document.getElementById(id).addEventListener("change", load));
let searchTimer = null;
document.getElementById("f-q").addEventListener("input", () => { clearTimeout(searchTimer); searchTimer = setTimeout(load, 300); });

document.addEventListener("pt:ready", async () => { try { await loadLookups(); } catch (err) { PT.toast(PT.errMsg(err), "error"); } load(); });
document.addEventListener("pt:changed", load);
</script>
<?php
parque_render_shell_end();
parque_page_foot();
