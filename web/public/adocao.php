<?php
require_once __DIR__ . '/../src/bootstrap.php';
require_once __DIR__ . '/../src/nav.php';
parque_page_head('Equipamentos · Adoção');
parque_render_shell_start('adocao.php');
parque_render_topbar('Equipamentos · Adoção', 'Equipamentos descobertos pelo agente, aguardando loja, setor, dono e IP');
?>
<div id="pending-list"></div>
<script src="<?= h(url('/assets/js/equip.js')) ?>"></script>
<script>
async function load() {
  try {
    const list = await PT.get("/api/adoption/pending");
    const box = document.getElementById("pending-list");
    if (!list.length) { box.innerHTML = '<div class="pt-card pt-muted">Nenhum equipamento pendente de adoção no momento.</div>'; return; }
    box.innerHTML = '<div class="pt-table-wrap"><table class="pt-table"><thead><tr><th>Detectado</th><th>Hostname</th><th>Tipo</th><th>IP</th><th>Sistema</th><th>Ações</th></tr></thead><tbody>' +
      list.map(e => `<tr>
        <td>${PT.fmtRelative(e.created_at)}</td>
        <td><b>${PT.esc(e.hostname)}</b></td>
        <td>${PT.kindBadge(e.kind)}</td>
        <td style="font-family:monospace;">${PT.esc(e.ip_address || "—")}</td>
        <td>${PT.esc(e.os_name || "—")}</td>
        <td><button class="pt-btn pt-btn--brand" data-adopt="${e.id}" data-requires="edit_equipment"><i class="fa-solid fa-clipboard-check"></i> Adotar</button>
            <button class="pt-btn pt-btn--danger" data-del="${e.id}" data-requires="edit_equipment"><i class="fa-solid fa-trash"></i></button></td>
      </tr>`).join("") + "</tbody></table></div>";
    if (PT.session.user) PT.applyPermissions(PT.session.user);
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
}
document.getElementById("pending-list").addEventListener("click", async (e) => {
  const adoptBtn = e.target.closest("[data-adopt]");
  const delBtn = e.target.closest("[data-del]");
  if (adoptBtn) PT.equipModal.open({ mode: "adopt", id: parseInt(adoptBtn.dataset.adopt, 10), onSaved: load });
  if (delBtn) {
    if (!confirm("Descartar este equipamento descoberto?")) return;
    try { await PT.del("/api/equipment/" + delBtn.dataset.del); load(); } catch (err) { PT.toast(PT.errMsg(err), "error"); }
  }
});
document.addEventListener("pt:ready", load);
document.addEventListener("pt:changed", load);
</script>
<?php
parque_render_shell_end();
parque_page_foot();
