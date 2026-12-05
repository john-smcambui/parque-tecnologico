<?php
require_once __DIR__ . '/../src/bootstrap.php';
require_once __DIR__ . '/../src/nav.php';
parque_page_head('Equipamentos · Levantamento');
parque_render_shell_start('equipamentos.php');
parque_render_topbar('Equipamentos · Levantamento', 'Inventário completo, com filtros por loja, setor e tipo');
?>
<div class="pt-card" style="margin-bottom:14px;">
  <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:end;">
    <div style="flex:1;min-width:180px;"><label class="pt-label">Buscar</label><input class="pt-input" id="f-q" placeholder="Hostname, IP, etiqueta, dono..."></div>
    <div style="min-width:160px;"><label class="pt-label">Loja</label><select class="pt-select" id="f-store"><option value="">Todas</option></select></div>
    <div style="min-width:160px;"><label class="pt-label">Setor</label><select class="pt-select" id="f-sector"><option value="">Todos</option></select></div>
    <div style="min-width:150px;"><label class="pt-label">Tipo</label><select class="pt-select" id="f-kind"><option value="">Todos</option></select></div>
    <div style="min-width:140px;"><label class="pt-label">Status</label><select class="pt-select" id="f-status"><option value="">Todos</option><option value="online">Online</option><option value="offline">Offline</option><option value="inactive">Inativo</option></select></div>
    <button class="pt-btn pt-btn--ghost" id="btn-clear">Limpar</button>
    <button class="pt-btn pt-btn--brand" id="btn-new" data-requires="edit_equipment"><i class="fa-solid fa-plus"></i> Novo</button>
    <button class="pt-btn pt-btn--ghost" id="btn-import" data-requires="edit_equipment" title="Cadastrar ou atualizar equipamentos por planilha (.xlsx ou .csv)"><i class="fa-solid fa-file-import"></i> Importar</button>
    <button class="pt-btn pt-btn--ghost" id="btn-export" aria-haspopup="menu" aria-expanded="false" title="Baixa o que está filtrado na tela"><i class="fa-solid fa-file-export"></i> Exportar <i class="fa-solid fa-caret-down"></i></button>
  </div>
</div>

<!-- importação por planilha: escolhe o arquivo -> pré-visualização (nada é gravado) -> importar -->
<div class="pt-modal-overlay" id="import-modal">
  <div class="pt-modal pt-modal--wide" role="dialog" aria-modal="true" aria-labelledby="im-title">
    <div class="pt-modal__head"><h3 id="im-title">Importar equipamentos</h3><button class="pt-icon-btn" id="im-close" aria-label="Fechar"><i class="fa-solid fa-xmark"></i></button></div>
    <div class="pt-modal__body">
      <p class="pt-muted" style="margin:0 0 12px;font-size:13px;">Planilha <b>.xlsx</b> ou <b>.csv</b> com as mesmas colunas da exportação. Linha <b>sem ID</b> cadastra um equipamento novo;
        linha <b>com o ID</b> de um existente atualiza só as células preenchidas (exporte, edite no Excel e importe de volta).
        <a href="<?= h(url('/api/equipment/import-template.xlsx')) ?>"><i class="fa-solid fa-download"></i> Baixar modelo</a></p>
      <label class="pt-import-drop" id="im-drop">
        <i class="fa-solid fa-file-excel"></i>
        <b id="im-file-label">Clique para escolher o arquivo ou arraste aqui</b>
        <span style="font-size:12px;">.xlsx ou .csv · até 2.000 linhas · 5 MB</span>
        <input type="file" id="im-file" accept=".xlsx,.csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv" hidden>
      </label>
      <div id="im-result"></div>
    </div>
    <div class="pt-modal__foot">
      <button type="button" class="pt-btn pt-btn--ghost" id="im-cancel">Fechar</button>
      <button type="button" class="pt-btn pt-btn--brand" id="im-confirm" disabled><i class="fa-solid fa-check"></i> Importar</button>
    </div>
  </div>
</div>

<div class="pt-table-wrap">
  <table class="pt-table">
    <thead><tr><th>Status</th><th>Equipamento</th><th>Tipo</th><th>Loja</th><th>Setor</th><th>Pertence a</th><th>IP</th><th title="Ping: mais barras = resposta mais rápida">Sinal</th><th>Ações</th></tr></thead>
    <tbody id="tbody"><tr><td colspan="9" class="pt-muted" style="padding:20px;">Carregando...</td></tr></tbody>
  </table>
</div>

<script src="<?= h(url('/assets/js/equip.js')) ?>?v=<?= h(parque_public_settings()['version']) ?>"></script>
<script src="<?= h(url('/assets/js/remote.js')) ?>"></script>
<script>
let cache = [];

function rowHtml(e) {
  const editable = PT.session.user && PT.session.user.permissions.edit_equipment;
  return `<tr>
    <td>${PT.statusBadge(e.status)}</td>
    <td><b>${PT.esc(e.hostname)}</b>${e.open_conflicts ? `<a href="${PT.url("/conflitos.php")}" class="pt-conflict-mark" title="Conflito de dados com outro cadastro (mesmo nome/IP, informações diferentes): clique para resolver"><i class="fa-solid fa-triangle-exclamation"></i></a>` : ""}${e.asset_tag ? '<div class="pt-muted" style="font-size:11px;">' + PT.esc(e.asset_tag) + "</div>" : ""}</td>
    <td>${PT.kindBadge(e.kind)}</td>
    <td>${e.store_code ? PT.esc(e.store_code + " — " + e.store_name) : '<span class="pt-muted">—</span>'}</td>
    <td>${e.sector_name ? PT.esc(e.sector_name) : '<span class="pt-muted">—</span>'}</td>
    <td>${PT.esc(e.owner_name || "—")}</td>
    <td>${PT.ipHtml(e)}</td>
    <td>${PT.signalIcon(e.latency_ms, e.status)}</td>
    <td style="white-space:nowrap;">
      <button class="pt-btn pt-btn--icon pt-btn--ghost" title="Testar ping" data-act="ping" data-id="${e.id}"><i class="fa-solid fa-bolt"></i></button>
      <button class="pt-btn pt-btn--icon pt-btn--ghost" title="Conectar (acesso remoto)" data-act="connect" data-id="${e.id}" aria-haspopup="menu" aria-expanded="false"><i class="fa-solid fa-plug"></i></button>
      <button class="pt-btn pt-btn--icon pt-btn--ghost" title="Editar" data-act="edit" data-id="${e.id}" ${editable ? "" : "disabled"}><i class="fa-solid fa-pen"></i></button>
      <button class="pt-btn pt-btn--icon pt-btn--danger" title="Excluir" data-act="del" data-id="${e.id}" ${editable ? "" : "disabled"}><i class="fa-solid fa-trash"></i></button>
    </td></tr>`;
}

function applyFilters() {
  const q = document.getElementById("f-q").value.toLowerCase();
  const filtered = cache.filter(e => !q || [e.hostname, e.ip_address, e.asset_tag, e.owner_name].some(v => (v || "").toLowerCase().includes(q)));
  document.getElementById("tbody").innerHTML = filtered.length ? filtered.map(rowHtml).join("") : '<tr><td colspan="9" class="pt-muted" style="padding:20px;">Nenhum equipamento encontrado.</td></tr>';
}

/** Filtros da tela no formato da API (usados na listagem e na exportação CSV). */
function filterParams() {
  const params = new URLSearchParams();
  // nome do parâmetro na API: store_id, sector_id, kind, status
  const API_PARAM = { store: "store_id", sector: "sector_id", kind: "kind", status: "status" };
  Object.keys(API_PARAM).forEach(k => { const v = document.getElementById("f-" + k).value; if (v) params.set(API_PARAM[k], v); });
  return params;
}

async function load() {
  const params = filterParams();
  try {
    cache = await PT.get("/api/equipment?" + params.toString());
    applyFilters();
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
}

async function loadFilters() {
  const [stores, sectors, kinds] = await Promise.all([PT.get("/api/stores"), PT.get("/api/sectors"), PT.get("/api/meta/kinds")]);
  document.getElementById("f-store").innerHTML += stores.map(s => `<option value="${s.id}">${PT.esc(s.code)} — ${PT.esc(s.name)}</option>`).join("");
  document.getElementById("f-sector").innerHTML += sectors.map(s => `<option value="${s.id}">${PT.esc(s.name)}</option>`).join("");
  document.getElementById("f-kind").innerHTML += kinds.map(k => `<option value="${k.value}">${PT.esc(k.label)}</option>`).join("");
}

document.getElementById("tbody").addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-act]");
  if (!btn) return;
  const id = parseInt(btn.dataset.id, 10);
  if (btn.dataset.act === "ping") {
    btn.disabled = true;
    if (await PT.pingEquipment(id)) load();
    btn.disabled = false;
  } else if (btn.dataset.act === "connect") {
    const eq = cache.find((x) => x.id === id);
    if (eq) PT.menu.toggle(btn, [{ header: eq.hostname, sub: eq.ip_address || "sem IP" }, ...PT.remote.menuItems(eq)]);
  } else if (btn.dataset.act === "edit") {
    PT.equipModal.open({ mode: "edit", id, onSaved: load });
  } else if (btn.dataset.act === "del") {
    const reason = prompt("Excluir este equipamento? Esta ação não pode ser desfeita.\n\nMotivo (aparece no relatório da auditoria):", "");
    if (reason === null) return;
    try { await PT.del("/api/equipment/" + id + (reason.trim() ? "?reason=" + encodeURIComponent(reason.trim().slice(0, 300)) : "")); PT.toast("Equipamento excluído."); load(); } catch (err) { PT.toast(PT.errMsg(err), "error"); }
  }
});

document.getElementById("btn-new").addEventListener("click", () => PT.equipModal.open({ mode: "create", onSaved: load }));
document.getElementById("btn-clear").addEventListener("click", () => { ["f-q", "f-store", "f-sector", "f-kind", "f-status"].forEach(id => document.getElementById(id).value = ""); load(); });
// ---------------------------------------------------------------- exportação (o que está filtrado na tela)
function exportTo(ext) {
  const params = filterParams();
  const q = document.getElementById("f-q").value.trim();
  if (q) params.set("q", q);
  location.href = PT.url("/api/equipment/export." + ext + (params.toString() ? "?" + params.toString() : ""));
}
document.getElementById("btn-export").addEventListener("click", (e) => {
  PT.menu.toggle(e.currentTarget, [
    { label: "Excel (.xlsx)", icon: "fa-file-excel", run: () => exportTo("xlsx") },
    { label: "CSV (separado por ;)", icon: "fa-file-csv", run: () => exportTo("csv") },
  ]);
});

// ---------------------------------------------------------------- importação
const importModal = document.getElementById("import-modal");
let importFile = null;

function openImport() {
  importFile = null;
  document.getElementById("im-file").value = "";
  document.getElementById("im-file-label").textContent = "Clique para escolher o arquivo ou arraste aqui";
  document.getElementById("im-result").innerHTML = "";
  document.getElementById("im-confirm").disabled = true;
  importModal.classList.add("open");
}
function closeImport() { importModal.classList.remove("open"); }

const ACTION_BADGE = { create: ["Novo", "ok"], update: ["Atualizar", "warn"], error: ["Erro", "bad"] };
const DONE_BADGE = { create: ["Cadastrado", "ok"], update: ["Atualizado", "ok"], error: ["Não importado", "bad"] };

function renderImport(r) {
  const badges = r.dry_run ? ACTION_BADGE : DONE_BADGE;
  const chip = (n, label, cls) => n ? `<span class="pt-badge pt-badge--${cls}">${n} ${label}</span>` : "";
  const summary = r.dry_run
    ? chip(r.create, "novo(s)", "ok") + chip(r.update, "atualização(ões)", "warn") + chip(r.error, "com erro (serão ignoradas)", "bad")
    : chip(r.create, "cadastrado(s)", "ok") + chip(r.update, "atualizado(s)", "ok") + chip(r.error, "não importado(s)", "bad");
  const ignored = r.ignored_columns.length
    ? `<div class="pt-field-help">Colunas ignoradas (não reconhecidas): ${r.ignored_columns.map(PT.esc).join(", ")}</div>` : "";
  const rows = r.results.map((it) => {
    const [label, cls] = badges[it.action] || badges.error;
    return `<tr><td>${it.row}</td><td>${PT.esc(it.hostname || "—")}</td><td>${it.id ? PT.esc(it.id) : "—"}</td>
      <td><span class="pt-badge pt-badge--${cls}">${label}</span></td><td>${PT.esc(it.error || "")}</td></tr>`;
  }).join("");
  document.getElementById("im-result").innerHTML = `
    <div class="pt-import-summary">${summary || '<span class="pt-muted">Nenhuma linha preenchida.</span>'}</div>${ignored}
    <div class="pt-import-table"><table class="pt-table"><thead><tr><th>Linha</th><th>Hostname</th><th>ID</th><th>Resultado</th><th>Detalhe</th></tr></thead>
    <tbody>${rows}</tbody></table></div>`;
}

async function sendImport(dryRun) {
  const fd = new FormData();
  fd.append("file", importFile);
  return PT.upload("/api/equipment/import?dry_run=" + dryRun, fd);
}

async function pickFile(file) {
  if (!file) return;
  importFile = file;
  document.getElementById("im-file-label").textContent = file.name;
  document.getElementById("im-confirm").disabled = true;
  document.getElementById("im-result").innerHTML = '<p class="pt-muted">Conferindo a planilha (nada é gravado ainda)...</p>';
  try {
    const r = await sendImport(true);
    renderImport(r);
    const valid = r.create + r.update;
    const btn = document.getElementById("im-confirm");
    btn.disabled = !valid;
    btn.innerHTML = '<i class="fa-solid fa-check"></i> Importar ' + valid + " linha(s)";
  } catch (err) {
    document.getElementById("im-result").innerHTML = `<p class="pt-field-error">${PT.esc(PT.errMsg(err))}</p>`;
  }
}

document.getElementById("btn-import").addEventListener("click", openImport);
document.getElementById("im-close").addEventListener("click", closeImport);
document.getElementById("im-cancel").addEventListener("click", closeImport);
document.getElementById("im-file").addEventListener("change", (e) => pickFile(e.target.files[0]));
const drop = document.getElementById("im-drop");
drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("drag"); });
drop.addEventListener("dragleave", () => drop.classList.remove("drag"));
drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("drag"); pickFile(e.dataTransfer.files[0]); });
document.getElementById("im-confirm").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  try {
    const r = await sendImport(false);
    renderImport(r);
    btn.innerHTML = '<i class="fa-solid fa-check"></i> Importado';
    PT.toast(`Importação concluída: ${r.create} cadastrado(s), ${r.update} atualizado(s)` + (r.error ? `, ${r.error} com erro.` : "."), r.error ? "error" : "info");
    load();
  } catch (err) { PT.toast(PT.errMsg(err), "error"); btn.disabled = false; }
});
["f-store", "f-sector", "f-kind", "f-status"].forEach(id => document.getElementById(id).addEventListener("change", load));
document.getElementById("f-q").addEventListener("input", applyFilters);

document.addEventListener("pt:ready", async () => { await loadFilters(); await load(); });
document.addEventListener("pt:changed", load);
</script>
<?php
parque_render_shell_end();
parque_page_foot();
