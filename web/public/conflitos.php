<?php
require_once __DIR__ . '/../src/bootstrap.php';
require_once __DIR__ . '/../src/nav.php';
parque_page_head('Equipamentos · Divergência');
parque_render_shell_start('conflitos.php');
parque_render_topbar('Equipamentos · Divergência', 'Agente com o mesmo nome ou IP de outro equipamento cadastrado, mas com informações diferentes');
?>
<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;flex-wrap:wrap;gap:10px;">
  <p class="pt-muted" style="margin:0;font-size:13px;max-width:760px;">
    Enquanto o conflito estiver em aberto, o aviso se repete (faixa de atenção nas telas e alerta por e-mail/WhatsApp).
    Ele some sozinho quando os dados passam a bater — por exemplo, depois de corrigir o cadastro.
  </p>
  <label style="display:flex;align-items:center;gap:8px;"><input type="checkbox" id="f-all"> Mostrar também os resolvidos</label>
</div>
<div id="list"><p class="pt-muted">Carregando...</p></div>

<script src="<?= h(url('/assets/js/equip.js')) ?>"></script>
<script>
const MATCH = { hostname: "Mesmo nome", ip: "Mesmo IP", hostname_ip: "Mesmo nome e IP" };
const RESOLUTION = { merged: ["Unificado", "ok"], ignored: ["Ignorado (máquinas diferentes)", "muted"], auto: ["Resolvido: dados passaram a bater", "ok"] };

function side(title, e, icon) {
  if (!e) return `<div class="pt-card"><div class="pt-label">${title}</div><p class="pt-muted">Equipamento excluído.</p></div>`;
  const store = e.store_code ? PT.esc(e.store_code + " — " + e.store_name) : '<span class="pt-muted">sem loja</span>';
  return `<div class="pt-card" style="flex:1;min-width:240px;">
    <div class="pt-label"><i class="fa-solid ${icon}"></i> ${title}</div>
    <div style="font-size:15px;margin:4px 0;"><b>${PT.esc(e.hostname)}</b> ${e.adoption_status === "pending" ? '<span class="pt-badge pt-badge--warn">pendente de adoção</span>' : ""}</div>
    <div style="font-size:13px;line-height:1.7;">
      Loja: ${store}<br>IP: ${PT.ipHtml({ ip_address: e.ip })}<br>
      MAC: <span style="font-family:monospace;">${PT.esc(e.mac_address || "—")}</span><br>
      Agente: ${e.agent_id ? PT.esc(e.agent_id) + (e.agent_version ? " (v" + PT.esc(e.agent_version) + ")" : "") : '<span class="pt-muted">sem agente (cadastro manual)</span>'}<br>
      Visto: ${PT.esc(PT.fmtRelative(e.last_seen))}
    </div>
    <button type="button" class="pt-btn pt-btn--ghost pt-btn--sm" data-edit="${e.id}" data-requires="edit_equipment" style="margin-top:8px;"><i class="fa-solid fa-pen"></i> Editar este cadastro</button>
  </div>`;
}

function card(c) {
  const a = c.agent_equipment, r = c.registered_equipment;
  const diffs = c.differences || [];
  const table = diffs.length
    ? `<table class="pt-diff"><thead><tr><th>Campo</th><th>Agente informa</th><th>Cadastro mostra</th></tr></thead><tbody>${diffs.map(d =>
        `<tr><td>${PT.esc(d.label)}</td><td class="pt-diff--bad">${PT.esc(d.agent)}</td><td>${PT.esc(d.registered)}</td></tr>`).join("")}</tbody></table>`
    : '<p style="margin:0;">Os dados batem: provável <b>cadastro duplicado</b> da mesma máquina.</p>';
  const resolved = c.resolved_at
    ? `<span class="pt-badge pt-badge--${RESOLUTION[c.resolution][1]}">${PT.esc(RESOLUTION[c.resolution][0])}</span>
       <span class="pt-muted" style="font-size:12px;">${PT.esc(PT.fmtDate(c.resolved_at))}${c.resolved_by_name ? " · " + PT.esc(c.resolved_by_name) : ""}</span>`
    : `<button type="button" class="pt-btn pt-btn--brand pt-btn--sm" data-merge="${c.id}" data-requires="edit_equipment" ${c.can_merge ? "" : "disabled"}
         title="${c.can_merge ? "Liga o agente ao cadastro existente (que mantém loja, setor e dono) e apaga o equipamento descoberto pelo agente"
                              : "Não dá para unificar: o equipamento do agente já foi adotado ou o outro cadastro tem agente próprio. Corrija ou exclua o cadastro errado."}">
         <i class="fa-solid fa-code-merge"></i> É a mesma máquina: unificar</button>
       <button type="button" class="pt-btn pt-btn--ghost pt-btn--sm" data-ignore="${c.id}" data-requires="edit_equipment"
         title="Para de avisar sobre este par. Se as diferenças mudarem, o aviso volta."><i class="fa-solid fa-eye-slash"></i> São máquinas diferentes: ignorar</button>`;
  return `<section class="pt-card" style="margin-bottom:14px;${c.resolved_at ? "opacity:.75;" : "border-color:color-mix(in srgb,var(--pt-warn) 55%,transparent);"}">
    <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:10px;">
      <div><span class="pt-badge pt-badge--warn"><i class="fa-solid fa-triangle-exclamation"></i> ${PT.esc(MATCH[c.match_on])}</span>
        <span class="pt-muted" style="font-size:12px;margin-left:8px;">desde ${PT.esc(PT.fmtDate(c.first_seen))} · último aviso ${PT.esc(PT.fmtRelative(c.last_seen))} · ${c.occurrences} reporte(s) do agente</span></div>
    </div>
    <div style="display:flex;gap:12px;flex-wrap:wrap;margin-bottom:12px;">
      ${side("Agente (o que a máquina informa)", a, "fa-satellite-dish")}
      ${side("Cadastro (o que aparece no sistema)", r, "fa-database")}
    </div>
    ${table}
    <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:12px;">${resolved}</div>
  </section>`;
}

async function load() {
  const all = document.getElementById("f-all").checked;
  try {
    const rows = await PT.get("/api/conflicts?open_only=" + !all);
    document.getElementById("list").innerHTML = rows.length ? rows.map(card).join("")
      : '<div class="pt-card"><p style="margin:0;"><i class="fa-solid fa-circle-check" style="color:var(--pt-ok);"></i> Nenhum conflito em aberto: os agentes e o cadastro batem.</p></div>';
    PT.applyPermissions(PT.session.user);
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
}

document.getElementById("list").addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-merge],[data-ignore],[data-edit]");
  if (!btn) return;
  if (btn.dataset.edit) { PT.equipModal.open({ mode: "edit", id: parseInt(btn.dataset.edit, 10), onSaved: load }); return; }
  const merge = !!btn.dataset.merge;
  const id = btn.dataset.merge || btn.dataset.ignore;
  if (merge && !confirm("Unificar? O agente passa para o cadastro existente e o equipamento descoberto pelo agente (pendente) é apagado.")) return;
  btn.disabled = true;
  try {
    await PT.post("/api/conflicts/" + id + (merge ? "/merge" : "/ignore"));
    PT.toast(merge ? "Cadastros unificados: o agente agora atualiza o cadastro existente." : "Conflito ignorado.");
    load();
    if (PT.refreshConflicts) PT.refreshConflicts();
  } catch (err) { PT.toast(PT.errMsg(err), "error"); btn.disabled = false; }
});
document.getElementById("f-all").addEventListener("change", load);
document.addEventListener("pt:ready", load);
document.addEventListener("pt:changed", () => { clearTimeout(window.__ptReload); window.__ptReload = setTimeout(load, 3000); });
</script>
<?php
parque_render_shell_end();
parque_page_foot();
