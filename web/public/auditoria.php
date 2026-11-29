<?php
require_once __DIR__ . '/../src/bootstrap.php';
require_once __DIR__ . '/../src/nav.php';
parque_page_head('Auditoria · Log');
parque_render_shell_start('auditoria.php');
parque_render_topbar('Auditoria · Log', 'Quem fez o quê, de onde e em qual navegador — visível para Administrador e Diretor');
?>
<div class="pt-card" style="margin-bottom:14px;">
  <form id="filters" style="display:flex;flex-wrap:wrap;gap:10px;align-items:end;">
    <div style="flex:1;min-width:180px;"><label class="pt-label" for="f-q">Buscar</label><input class="pt-input" id="f-q" placeholder="Item, IP, navegador, detalhe..."></div>
    <div style="min-width:150px;"><label class="pt-label" for="f-user">Usuário</label><input class="pt-input" id="f-user" placeholder="login"></div>
    <div style="min-width:200px;"><label class="pt-label" for="f-action">Ação</label><select class="pt-select" id="f-action"><option value="">Todas</option></select></div>
    <div style="min-width:140px;"><label class="pt-label" for="f-from">De</label><input class="pt-input" id="f-from" type="date"></div>
    <div style="min-width:140px;"><label class="pt-label" for="f-to">Até</label><input class="pt-input" id="f-to" type="date"></div>
    <button type="button" class="pt-btn pt-btn--ghost" id="btn-clear">Limpar</button>
  </form>
</div>

<div class="pt-table-wrap">
  <table class="pt-table">
    <thead><tr><th>Quando</th><th>Usuário</th><th>Ação</th><th>Item</th><th>IP</th><th>Navegador</th></tr></thead>
    <tbody id="tbody"><tr><td colspan="6" class="pt-muted" style="padding:20px;">Carregando...</td></tr></tbody>
  </table>
</div>

<nav class="pt-pager" id="pager" aria-label="Paginação da auditoria">
  <div class="pt-pager__info" id="pager-info">—</div>
  <div class="pt-pager__pages" id="pager-pages"></div>
  <label class="pt-pager__size">Por página
    <select class="pt-select" id="f-per-page"><option>25</option><option selected>50</option><option>100</option><option>200</option></select>
  </label>
</nav>

<script>
const ACTION_LABELS = {
  login: "Login", logout: "Logout", login_failed: "Login falhou", login_blocked_locked: "Login bloqueado",
  password_changed: "Senha alterada", password_reset: "Senha redefinida (admin)", user_created: "Usuário criado", user_updated: "Usuário alterado",
  equipment_created: "Equipamento cadastrado", equipment_updated: "Equipamento alterado", equipment_deleted: "Equipamento excluído",
  equipment_adopted: "Equipamento adotado", equipment_bulk: "Importação em lote", store_created: "Loja criada", store_updated: "Loja alterada",
  store_deleted: "Loja excluída", sector_created: "Setor criado", theme_updated: "Aparência alterada", alert_acknowledged: "Alerta resolvido",
  alert_test: "Alerta de teste enviado", sector_renamed: "Setor renomeado", sector_deleted: "Setor excluído",
  theme_reset: "Aparência restaurada", platform_updated: "Plataforma alterada", login_rate_limited: "Login limitado (excesso)",
  password_change_failed: "Troca de senha falhou", profile_updated: "Perfil alterado",
  smtp_updated: "E-mail de alertas configurado", smtp_test: "E-mail de teste enviado",
  equipment_import: "Importação de planilha", remote_connect: "Conexão remota aberta", preferences_updated: "Preferências alteradas",
  conflict_merged: "Conflito de dados: cadastros unificados", conflict_ignored: "Conflito de dados ignorado", inventory_requested: "Coleta de hardware pedida", agent_update_requested: "Atualização do agente pedida", agent_update_settings: "Atualização automática dos agentes",
  inventory_item_created: "Almoxarifado: item cadastrado", inventory_item_updated: "Almoxarifado: item alterado",
  inventory_item_inactivated: "Almoxarifado: item inativado", inventory_item_reactivated: "Almoxarifado: item reativado",
  inventory_movement: "Almoxarifado: movimentação",
  purchase_created: "Compras: item adicionado", purchase_updated: "Compras: item alterado", purchase_status: "Compras: status alterado",
  purchase_received: "Compras: item recebido", purchase_sheet_updated: "Compras: planilha configurada",
  purchase_sheet_script_viewed: "Compras: código da planilha exibido", purchase_sheet_token_rotated: "Compras: token da planilha trocado",
};
// a página atual fica no endereço (#p=3): recarregar ou voltar mantém a posição
const state = { page: 1 };
try { state.page = Math.max(1, parseInt(new URLSearchParams(location.hash.slice(1)).get("p"), 10) || 1); } catch (e) {}
let loading = 0;

function query() {
  const p = new URLSearchParams({ page: state.page, per_page: document.getElementById("f-per-page").value });
  [["q", "f-q"], ["username", "f-user"], ["action", "f-action"], ["date_from", "f-from"], ["date_to", "f-to"]].forEach(([k, id]) => {
    const v = document.getElementById(id).value.trim();
    if (v) p.set(k, v);
  });
  return p;
}

function detailTitle(d) {
  if (!d || typeof d !== "object" || !Object.keys(d).length) return "";
  if (d.changes && typeof d.changes === "object") {         // alteração com antes → depois (desde a 1.6)
    const lines = Object.entries(d.changes).map(([k, v]) => k + ": " + (Array.isArray(v) ? (v[0] ?? "—") + " → " + (v[1] ?? "—") : v));
    if (d.ip_ranges) lines.push("faixas: " + JSON.stringify(d.ip_ranges));
    return (d.hostname ? d.hostname + "\n" : "") + (lines.join("\n") || "sem mudança de valores");
  }
  return Object.entries(d).map(([k, v]) => k + ": " + (typeof v === "object" ? JSON.stringify(v) : v)).join("\n");
}

/** botões de página: 1 … 4 5 [6] 7 8 … 20 */
function pageList(page, pages) {
  const set = new Set([1, pages, page - 2, page - 1, page, page + 1, page + 2].filter((n) => n >= 1 && n <= pages));
  const out = [], sorted = [...set].sort((a, b) => a - b);
  sorted.forEach((n, i) => { if (i && n - sorted[i - 1] > 1) out.push("…"); out.push(n); });
  return out;
}

function renderPager(r) {
  const first = r.total ? (r.page - 1) * r.per_page + 1 : 0, last = Math.min(r.total, r.page * r.per_page);
  document.getElementById("pager-info").textContent = r.total
    ? `${first.toLocaleString("pt-BR")}–${last.toLocaleString("pt-BR")} de ${r.total.toLocaleString("pt-BR")} registros`
    : "Nenhum registro";
  const btn = (label, page, opts = {}) => `<button type="button" class="pt-btn pt-btn--ghost pt-pager__btn${opts.active ? " active" : ""}"
      data-page="${page}" ${opts.disabled ? "disabled" : ""} ${opts.active ? 'aria-current="page"' : ""} ${opts.title ? `title="${opts.title}"` : ""}>${label}</button>`;
  document.getElementById("pager-pages").innerHTML =
    btn('<i class="fa-solid fa-chevron-left"></i>', r.page - 1, { disabled: r.page <= 1, title: "Anterior" }) +
    pageList(r.page, r.pages).map((n) => n === "…" ? '<span class="pt-pager__gap">…</span>' : btn(n, n, { active: n === r.page })).join("") +
    btn('<i class="fa-solid fa-chevron-right"></i>', r.page + 1, { disabled: r.page >= r.pages, title: "Próxima" });
}

async function load() {
  const ticket = ++loading;                         // ignora respostas antigas se o usuário clicar rápido
  document.getElementById("tbody").style.opacity = "0.55";
  try {
    const r = await PT.get("/api/audit?" + query());
    if (ticket !== loading) return;
    state.page = r.page;
    history.replaceState(null, "", "#p=" + r.page);
    document.getElementById("tbody").innerHTML = r.items.length ? r.items.map((x) => `<tr>
        <td style="white-space:nowrap;">${PT.fmtDate(x.created_at)}</td><td>${PT.esc(x.username || "—")}</td>
        <td title="${PT.esc(detailTitle(x.detail))}">${PT.esc(ACTION_LABELS[x.action] || x.action)}</td>
        <td>${x.entity ? PT.esc(x.entity + (x.entity_id ? " #" + x.entity_id : "")) : "—"}</td>
        <td style="font-family:monospace;">${PT.esc(x.ip || "—")}</td><td>${PT.esc(x.browser_label || "—")}</td>
      </tr>`).join("") : '<tr><td colspan="6" class="pt-muted" style="padding:20px;">Nenhum registro com esses filtros.</td></tr>';
    renderPager(r);
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
  finally { if (ticket === loading) document.getElementById("tbody").style.opacity = ""; }
}

function goTo(page) { state.page = page; load(); window.scrollTo({ top: 0, behavior: "smooth" }); }
function filtersChanged() { state.page = 1; load(); }

document.getElementById("pager-pages").addEventListener("click", (e) => {
  const b = e.target.closest("[data-page]");
  if (b && !b.disabled) goTo(parseInt(b.dataset.page, 10));
});
let typing = null;
["f-q", "f-user"].forEach((id) => document.getElementById(id).addEventListener("input", () => { clearTimeout(typing); typing = setTimeout(filtersChanged, 350); }));
["f-action", "f-from", "f-to", "f-per-page"].forEach((id) => document.getElementById(id).addEventListener("change", filtersChanged));
document.getElementById("filters").addEventListener("submit", (e) => { e.preventDefault(); filtersChanged(); });
document.getElementById("btn-clear").addEventListener("click", () => {
  ["f-q", "f-user", "f-action", "f-from", "f-to"].forEach((id) => { document.getElementById(id).value = ""; });
  filtersChanged();
});

document.addEventListener("pt:ready", async () => {
  try {
    const actions = await PT.get("/api/audit/actions");
    document.getElementById("f-action").innerHTML = '<option value="">Todas</option>' + actions
      .map((a) => [a, ACTION_LABELS[a] || a]).sort((x, y) => x[1].localeCompare(y[1], "pt-BR"))
      .map(([a, label]) => `<option value="${PT.esc(a)}">${PT.esc(label)}</option>`).join("");
  } catch (err) { /* o filtro de ação é opcional */ }
  load();
});
</script>
<?php
parque_render_shell_end();
parque_page_foot();
