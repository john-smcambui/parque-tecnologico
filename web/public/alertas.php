<?php
require_once __DIR__ . '/../src/bootstrap.php';
require_once __DIR__ . '/../src/nav.php';
parque_page_head('Auditoria · Alertas');
parque_render_shell_start('alertas.php');
parque_render_topbar('Auditoria · Alertas', 'Quedas, erros recorrentes e falhas de comunicação — enviados por e-mail e WhatsApp');
?>
<div style="display:flex;justify-content:space-between;margin-bottom:14px;flex-wrap:wrap;gap:10px;">
  <label style="display:flex;align-items:center;gap:8px;"><input type="checkbox" id="f-resolved"> Mostrar resolvidos</label>
  <button class="pt-btn pt-btn--ghost" id="btn-test" data-requires="manage_settings"><i class="fa-solid fa-paper-plane"></i> Enviar alerta de teste</button>
</div>
<div class="pt-bulk-bar" id="bulk-bar" hidden>
  <b id="bulk-count">0 marcados</b>
  <button type="button" class="pt-btn pt-btn--brand pt-btn--sm" id="bulk-ack"><i class="fa-solid fa-check-double"></i> Marcar como resolvidos</button>
  <button type="button" class="pt-btn pt-btn--ghost pt-btn--sm" id="bulk-clear">Desmarcar</button>
</div>
<div class="pt-table-wrap">
  <table class="pt-table">
    <thead><tr><th class="pt-col-check" data-requires="ack_alerts"><input type="checkbox" id="check-all" title="Marcar todos os em aberto" aria-label="Marcar todos os em aberto"></th><th>Quando</th><th>Severidade</th><th>Mensagem</th><th>Envio</th><th>Situação</th><th></th></tr></thead>
    <tbody id="tbody"><tr><td colspan="7" class="pt-muted" style="padding:20px;">Carregando...</td></tr></tbody>
  </table>
</div>
<script>
function deliveryIcons(deliveries) {
  if (!deliveries || !deliveries.length) return '<span class="pt-muted">—</span>';
  return deliveries.map(d => {
    // WhatsApp é ícone de marca: precisa da família fa-brands, não fa-solid
    const icon = d.channel === "email" ? "fa-solid fa-envelope" : "fa-brands fa-whatsapp";
    const color = d.status === "sent" ? "ok" : d.status === "failed" ? "bad" : "mute";
    const label = { sent: "enviado", failed: "falhou", skipped: "não enviado" }[d.status] || d.status;
    const tip = (d.channel === "email" ? "E-mail" : "WhatsApp") + ": " + label + (d.error ? " — " + d.error : "");
    return `<span class="pt-chip" title="${PT.esc(tip)}"><i class="${icon}" style="color:var(--pt-${color});"></i></span>`;
  }).join(" ");
}
let rows = [];
const selected = new Set();
const markable = () => rows.filter((a) => !a.acknowledged_at);
async function load() {
  const showResolved = document.getElementById("f-resolved").checked;   // resolvidos ficam escondidos até marcar a caixa
  try {
    const list = await PT.get("/api/alerts?limit=200" + (showResolved ? "" : "&open_only=true"));
    const alerts = rows = [...list.filter((a) => !a.acknowledged_at), ...list.filter((a) => a.acknowledged_at)];   // resolvidos descem para o fim
    const open = new Set(markable().map((a) => a.id));
    [...selected].forEach((id) => { if (!open.has(id)) selected.delete(id); });   // marcado que sumiu do filtro ou já foi resolvido
    document.getElementById("tbody").innerHTML = alerts.length ? alerts.map(a => `<tr class="${selected.has(a.id) ? "pt-row-checked" : ""}">
        <td class="pt-col-check" data-requires="ack_alerts">${a.acknowledged_at ? "" : `<input type="checkbox" data-check="${a.id}" ${selected.has(a.id) ? "checked" : ""} aria-label="Marcar alerta">`}</td>
        <td>${PT.fmtDate(a.created_at)}</td>
        <td><span class="pt-badge pt-badge--${a.severity === 'critical' ? 'bad' : a.severity === 'info' ? 'ok' : 'warn'}">${PT.esc(a.severity.toUpperCase())}</span></td>
        <td>${PT.esc(a.message)}</td>
        <td>${deliveryIcons(a.deliveries)}</td>
        <td>${a.acknowledged_at ? '<span class="pt-badge pt-badge--muted">Resolvido por ' + PT.esc(a.acknowledged_by_name || '') + '</span>' : '<span class="pt-badge pt-badge--warn">Em aberto</span>'}</td>
        <td>${a.acknowledged_at ? "" : `<button class="pt-btn pt-btn--ghost" data-ack="${a.id}" data-requires="ack_alerts" style="font-size:12px;padding:6px 10px;">Marcar como resolvido</button>`}</td>
      </tr>`).join("") : '<tr><td colspan="7" class="pt-muted" style="padding:20px;">${showResolved ? "Nenhum alerta." : "Nenhum alerta em aberto."}</td></tr>';
    if (PT.session.user) PT.applyPermissions(PT.session.user);
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
  updateBulk();
}

// ---------------------------------------------------------------- marcar vários e dar como resolvidos
function updateBulk() {
  const n = selected.size, all = markable();
  document.getElementById("bulk-bar").hidden = !n;
  document.getElementById("bulk-count").textContent = n + (n === 1 ? " alerta marcado" : " alertas marcados");
  const box = document.getElementById("check-all");
  box.checked = !!all.length && n === all.length;
  box.indeterminate = n > 0 && n < all.length;
  box.disabled = !all.length;
  document.querySelectorAll("#tbody input[data-check]").forEach((c) => c.closest("tr").classList.toggle("pt-row-checked", c.checked));
}
document.getElementById("check-all").addEventListener("change", (e) => {
  selected.clear();
  if (e.target.checked) markable().forEach((a) => selected.add(a.id));
  document.querySelectorAll("#tbody input[data-check]").forEach((c) => { c.checked = selected.has(+c.dataset.check); });
  updateBulk();
});
document.getElementById("bulk-clear").addEventListener("click", () => {
  selected.clear();
  document.querySelectorAll("#tbody input[data-check]").forEach((c) => { c.checked = false; });
  updateBulk();
});
document.getElementById("bulk-ack").addEventListener("click", async () => {
  const n = selected.size;
  if (!n || !confirm(`Marcar ${n} alerta(s) como resolvido(s)?`)) return;
  const btn = document.getElementById("bulk-ack");
  btn.disabled = true;
  try {
    const r = await PT.post("/api/alerts/ack/bulk", { ids: [...selected] });
    PT.toast(`${r.changed} alerta(s) marcado(s) como resolvido(s)` + (r.unchanged ? ` · ${r.unchanged} já estava(m) resolvido(s).` : "."));
    selected.clear();
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
  btn.disabled = false;
  load();
});
document.getElementById("f-resolved").addEventListener("change", load);
document.getElementById("tbody").addEventListener("change", (e) => {
  const chk = e.target.closest("input[data-check]");
  if (chk) { chk.checked ? selected.add(+chk.dataset.check) : selected.delete(+chk.dataset.check); updateBulk(); }
});
document.getElementById("tbody").addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-ack]");
  if (!btn) return;
  try { await PT.post("/api/alerts/" + btn.dataset.ack + "/ack"); load(); } catch (err) { PT.toast(PT.errMsg(err), "error"); }
});
document.getElementById("btn-test").addEventListener("click", async () => {
  try { const r = await PT.post("/api/alerts/test"); PT.toast("Alerta de teste enviado a " + (r.deliveries ? r.deliveries.length : 0) + " destino(s)."); load(); }
  catch (err) { PT.toast(PT.errMsg(err), "error"); }
});
document.addEventListener("pt:ready", () => { load(); if (PT.alertBell.markSeen) PT.alertBell.markSeen(); });   // abrir a tela de Alertas zera o sino
document.addEventListener("pt:changed", load);
</script>
<?php
parque_render_shell_end();
parque_page_foot();
