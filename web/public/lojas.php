<?php
require_once __DIR__ . '/../src/bootstrap.php';
require_once __DIR__ . '/../src/nav.php';
parque_page_head('Configurações · Filiais');
parque_render_shell_start('lojas.php');
parque_render_topbar('Configurações · Filiais', 'Cada filial (loja) é identificada pelo nº + nome, com o IP do roteador/UTM como endereço');
?>
<div style="margin-bottom:14px;"><button class="pt-btn pt-btn--brand" id="btn-new" data-requires="edit_equipment"><i class="fa-solid fa-plus"></i> Nova filial</button></div>
<div class="pt-table-wrap">
  <table class="pt-table">
    <thead><tr><th>Nº</th><th>Nome</th><th>Roteador/UTM (IP)</th><th>Status</th><th>Equipamentos</th><th>Ações</th></tr></thead>
    <tbody id="tbody"><tr><td colspan="6" class="pt-muted" style="padding:20px;">Carregando...</td></tr></tbody>
  </table>
</div>

<div class="pt-modal-overlay" id="modal">
  <div class="pt-modal">
    <div class="pt-modal__head"><h3 id="m-title">Loja</h3><button class="pt-icon-btn" id="m-close"><i class="fa-solid fa-xmark"></i></button></div>
    <form id="m-form">
      <div class="pt-modal__body">
        <div class="pt-field"><label class="pt-label">Nº da loja *</label><input class="pt-input" id="m-code" required maxlength="20"></div>
        <div class="pt-field"><label class="pt-label">Nome *</label><input class="pt-input" id="m-name" required maxlength="100"></div>
        <div class="pt-field"><label class="pt-label">IP do roteador/UTM principal *</label><input class="pt-input" id="m-ip" required placeholder="192.168.1.1">
          <div class="pt-field-help">Este endereço é monitorado; se parar de responder, a loja é considerada "sem comunicação".</div></div>
      </div>
      <div class="pt-modal__foot"><button type="button" class="pt-btn pt-btn--ghost" id="m-cancel">Cancelar</button><button type="submit" class="pt-btn pt-btn--brand">Salvar</button></div>
    </form>
  </div>
</div>

<script>
let editingId = null;
const modal = document.getElementById("modal");
function openModal(store) {
  editingId = store ? store.id : null;
  document.getElementById("m-title").textContent = store ? "Editar loja" : "Nova loja";
  document.getElementById("m-code").value = store ? store.code : "";
  document.getElementById("m-name").value = store ? store.name : "";
  document.getElementById("m-ip").value = store ? store.router_ip : "";
  modal.classList.add("open");
}
function closeModal() { modal.classList.remove("open"); }
document.getElementById("btn-new").addEventListener("click", () => openModal(null));
document.getElementById("m-close").addEventListener("click", closeModal);
document.getElementById("m-cancel").addEventListener("click", closeModal);
modal.addEventListener("mousedown", (e) => { if (e.target === modal) closeModal(); });

document.getElementById("m-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = { code: document.getElementById("m-code").value.trim(), name: document.getElementById("m-name").value.trim(), router_ip: document.getElementById("m-ip").value.trim() };
  try {
    if (editingId) await PT.put("/api/stores/" + editingId, payload);
    else await PT.post("/api/stores", payload);
    PT.toast("Loja salva.");
    closeModal(); load();
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
});

function rowHtml(s) {
  const editable = PT.session.user && PT.session.user.permissions.edit_equipment;
  return `<tr>
    <td><b>${PT.esc(s.code)}</b></td><td>${PT.esc(s.name)}</td><td style="font-family:monospace;">${PT.esc(s.router_ip || "—")}</td>
    <td>${PT.statusBadge(s.router_status)}</td>
    <td>${s.equipment_total} <span class="pt-muted" style="font-size:11px;">(${s.equipment_online} online)</span></td>
    <td><button class="pt-btn pt-btn--icon pt-btn--ghost" data-edit='${JSON.stringify(s).replace(/'/g, "&apos;")}' ${editable ? "" : "disabled"}><i class="fa-solid fa-pen"></i></button>
        <button class="pt-btn pt-btn--icon pt-btn--danger" data-del="${s.id}" ${editable ? "" : "disabled"}><i class="fa-solid fa-trash"></i></button></td></tr>`;
}
async function load() {
  try {
    const stores = await PT.get("/api/stores");
    document.getElementById("tbody").innerHTML = stores.length ? stores.map(rowHtml).join("") : '<tr><td colspan="6" class="pt-muted" style="padding:20px;">Nenhuma loja cadastrada.</td></tr>';
    if (PT.session.user) PT.applyPermissions(PT.session.user);
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
}
document.getElementById("tbody").addEventListener("click", async (e) => {
  const editBtn = e.target.closest("[data-edit]");
  const delBtn = e.target.closest("[data-del]");
  if (editBtn) openModal(JSON.parse(editBtn.dataset.edit.replace(/&apos;/g, "'")));
  if (delBtn) {
    if (!confirm("Excluir esta loja? Só é possível se não houver equipamentos vinculados.")) return;
    try { await PT.del("/api/stores/" + delBtn.dataset.del); load(); } catch (err) { PT.toast(PT.errMsg(err), "error"); }
  }
});
document.addEventListener("pt:ready", load);
document.addEventListener("pt:changed", load);
</script>
<?php
parque_render_shell_end();
parque_page_foot();
