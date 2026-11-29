<?php
require_once __DIR__ . '/../src/bootstrap.php';
require_once __DIR__ . '/../src/nav.php';
parque_page_head('Configurações · Setores');
parque_render_shell_start('setores.php');
parque_render_topbar('Configurações · Setores', 'Cada setor tem nome e sigla (ex.: Financeiro = FIN, Comercial = COM); no mapa, "Por setor" desenha uma árvore para cada um');
?>
<div style="margin-bottom:14px;"><button class="pt-btn pt-btn--brand" id="btn-new" data-requires="edit_equipment"><i class="fa-solid fa-plus"></i> Novo setor</button></div>
<div class="pt-table-wrap">
  <table class="pt-table">
    <thead><tr><th>Sigla</th><th>Nome</th><th>Equipamentos</th><th>Mapa</th><th>Ações</th></tr></thead>
    <tbody id="tbody"><tr><td colspan="5" class="pt-muted" style="padding:20px;">Carregando...</td></tr></tbody>
  </table>
</div>

<div class="pt-modal-overlay" id="modal">
  <div class="pt-modal">
    <div class="pt-modal__head"><h3 id="m-title">Setor</h3><button class="pt-icon-btn" id="m-close"><i class="fa-solid fa-xmark"></i></button></div>
    <form id="m-form">
      <div class="pt-modal__body">
        <div class="pt-field"><label class="pt-label">Nome *</label><input class="pt-input" id="m-name" required minlength="2" maxlength="80" placeholder="Financeiro"></div>
        <div class="pt-field"><label class="pt-label">Sigla</label><input class="pt-input" id="m-code" maxlength="10" placeholder="FIN" style="text-transform:uppercase;max-width:160px;">
          <div class="pt-field-help">Até 10 letras/números, única. É o nome da árvore do setor no mapa (Visualização → Mapa → Por setor).</div></div>
      </div>
      <div class="pt-modal__foot"><button type="button" class="pt-btn pt-btn--ghost" id="m-cancel">Cancelar</button><button type="submit" class="pt-btn pt-btn--brand">Salvar</button></div>
    </form>
  </div>
</div>

<script>
let editingId = null, sectors = [];
const modal = document.getElementById("modal");
function openModal(sector) {
  editingId = sector ? sector.id : null;
  document.getElementById("m-title").textContent = sector ? "Editar setor" : "Novo setor";
  document.getElementById("m-name").value = sector ? sector.name : "";
  document.getElementById("m-code").value = sector ? (sector.code || "") : "";
  modal.classList.add("open");
  document.getElementById("m-name").focus();
}
function closeModal() { modal.classList.remove("open"); }
document.getElementById("btn-new").addEventListener("click", () => openModal(null));
document.getElementById("m-close").addEventListener("click", closeModal);
document.getElementById("m-cancel").addEventListener("click", closeModal);
modal.addEventListener("mousedown", (e) => { if (e.target === modal) closeModal(); });

document.getElementById("m-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = { name: document.getElementById("m-name").value.trim(), code: document.getElementById("m-code").value.trim().toUpperCase() || null };
  try {
    if (editingId) await PT.put("/api/sectors/" + editingId, payload);
    else await PT.post("/api/sectors", payload);
    PT.toast("Setor salvo.");
    closeModal(); load();
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
});

function rowHtml(s) {
  const editable = PT.session.user && PT.session.user.permissions.edit_equipment;
  const pending = s.equipment_all - s.equipment_total;
  return `<tr>
    <td>${s.code ? `<b style="font-family:monospace;">${PT.esc(s.code)}</b>` : '<span class="pt-muted">—</span>'}</td><td>${PT.esc(s.name)}</td>
    <td>${s.equipment_total} <span class="pt-muted" style="font-size:11px;">(${s.equipment_online} online${pending ? ", " + pending + " aguardando adoção" : ""})</span></td>
    <td>${s.equipment_total ? `<a href="${PT.url("/mapa.php")}" data-map="${s.id}"><i class="fa-solid fa-diagram-project"></i> ver árvore</a>` : '<span class="pt-muted">—</span>'}</td>
    <td><button class="pt-btn pt-btn--icon pt-btn--ghost" data-edit="${s.id}" ${editable ? "" : "disabled"} title="Editar"><i class="fa-solid fa-pen"></i></button>
        <button class="pt-btn pt-btn--icon pt-btn--danger" data-del="${s.id}" ${editable && !s.equipment_all ? "" : "disabled"}
                title="${s.equipment_all ? "O setor possui equipamentos" : "Excluir"}"><i class="fa-solid fa-trash"></i></button></td></tr>`;
}
async function load() {
  try {
    sectors = await PT.get("/api/sectors");
    document.getElementById("tbody").innerHTML = sectors.length ? sectors.map(rowHtml).join("") : '<tr><td colspan="5" class="pt-muted" style="padding:20px;">Nenhum setor cadastrado.</td></tr>';
    if (PT.session.user) PT.applyPermissions(PT.session.user);
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
}
document.getElementById("tbody").addEventListener("click", async (e) => {
  const map = e.target.closest("[data-map]");
  if (map) {           // abre o mapa já agrupado por setor e filtrado neste setor
    try { localStorage.setItem("pt_map_group", "sector"); sessionStorage.setItem("pt_map_sector", map.dataset.map); } catch (err) {}
    return;
  }
  const editBtn = e.target.closest("[data-edit]");
  const delBtn = e.target.closest("[data-del]");
  if (editBtn) openModal(sectors.find((s) => String(s.id) === editBtn.dataset.edit));
  if (delBtn) {
    if (!confirm("Excluir este setor? Só é possível se não houver equipamentos vinculados.")) return;
    try { await PT.del("/api/sectors/" + delBtn.dataset.del); load(); } catch (err) { PT.toast(PT.errMsg(err), "error"); }
  }
});
document.addEventListener("pt:ready", load);
document.addEventListener("pt:changed", load);
</script>
<?php
parque_render_shell_end();
parque_page_foot();
