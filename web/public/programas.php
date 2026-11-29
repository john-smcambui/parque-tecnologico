<?php
require_once __DIR__ . '/../src/bootstrap.php';
require_once __DIR__ . '/../src/nav.php';
parque_page_head('Equipamentos · Programas');
parque_render_shell_start('programas.php');
parque_render_topbar('Equipamentos · Programas', 'Programas instalados nas máquinas com agente 1.7.0: o que existe no parque e onde está');
?>
<div class="pt-kpi-grid" id="kpis"></div>

<div class="pt-card" style="margin-bottom:14px;">
  <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:end;">
    <div style="flex:1;min-width:220px;"><label class="pt-label">Buscar</label><input class="pt-input" id="f-q" placeholder="Nome do programa ou fabricante..."></div>
    <div style="min-width:180px;" id="f-store-box"><label class="pt-label">Loja</label><select class="pt-select" id="f-store"><option value="">Todas</option></select></div>
    <a class="pt-btn pt-btn--ghost" id="btn-all" href="<?= h(url('/programas.php')) ?>" hidden><i class="fa-solid fa-arrow-left"></i> Todos os programas</a>
  </div>
</div>

<div class="pt-table-wrap">
  <table class="pt-table">
    <thead id="thead"></thead>
    <tbody id="tbody"><tr><td colspan="4" class="pt-muted" style="padding:20px;">Carregando...</td></tr></tbody>
  </table>
</div>

<script>
const equipmentId = parseInt(new URLSearchParams(location.search).get("equipment"), 10) || null;
let machineList = [];
const $ = (id) => document.getElementById(id);
const empty = (text) => `<tr><td colspan="4" class="pt-muted" style="padding:20px;">${PT.esc(text)}</td></tr>`;

async function loadSummary() {
  const s = await PT.get("/api/software/summary");
  $("kpis").innerHTML = [["Programas diferentes", s.programs, ""], ["Máquinas com lista", s.machines, "ok"], ["Aguardando agente 1.7.0", s.waiting, s.waiting ? "warn" : "muted"]]
    .map(([label, value, cls]) => `<div class="pt-kpi"><div class="pt-kpi__label">${PT.esc(label)}</div><div class="pt-kpi__value ${cls ? "pt-kpi__value--" + cls : ""}">${PT.esc(value)}</div></div>`).join("")
    + `<div class="pt-kpi"><div class="pt-kpi__label">Última coleta</div><div class="pt-kpi__value" style="font-size:14px;">${s.last_at ? PT.esc(PT.fmtDate(s.last_at)) : "—"}</div></div>`;
}

// ---------------------------------------------------------------- todas as máquinas
async function loadPrograms() {
  const params = new URLSearchParams();
  if ($("f-q").value.trim()) params.set("q", $("f-q").value.trim());
  if ($("f-store").value) params.set("store_id", $("f-store").value);
  try {
    const list = await PT.get("/api/software?" + params);
    $("tbody").innerHTML = list.length ? list.map((p) => `<tr class="pt-row-link" data-name="${PT.esc(p.name)}" tabindex="0">
      <td><i class="fa-solid fa-caret-right pt-muted"></i> <b>${PT.esc(p.name)}</b></td><td>${PT.esc(p.publisher || "—")}</td>
      <td class="pt-mono">${PT.esc(p.versions.filter(Boolean).slice(0, 4).join(", ") || "—")}${p.versions.length > 4 ? " +" + (p.versions.length - 4) : ""}</td>
      <td><b>${p.machines}</b></td></tr>`).join("") : empty("Nenhum programa encontrado. A lista chega quando as máquinas estiverem com o agente 1.7.0.");
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
}

async function toggleMachines(row) {
  const next = row.nextElementSibling;
  if (next && next.dataset.detail) { next.remove(); row.querySelector("i").className = "fa-solid fa-caret-right pt-muted"; return; }
  row.querySelector("i").className = "fa-solid fa-caret-down pt-muted";
  const params = new URLSearchParams({ name: row.dataset.name });
  if ($("f-store").value) params.set("store_id", $("f-store").value);
  try {
    const list = await PT.get("/api/software/machines?" + params);
    row.insertAdjacentHTML("afterend", `<tr data-detail="1"><td colspan="4"><div class="pt-software-where">${list.map((m) => `<a href="${PT.esc(PT.url("/programas.php?equipment=" + m.id))}">
      ${PT.kindBadge(m.kind)} <b>${PT.esc(m.hostname)}</b> <span class="pt-muted">${PT.esc([m.store_code, m.ip_address, m.version].filter(Boolean).join(" · "))}</span></a>`).join("")}</div></td></tr>`);
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
}

// ---------------------------------------------------------------- uma máquina (programas.php?equipment=ID)
function showMachine() {
  const q = $("f-q").value.trim().toLowerCase();
  const list = machineList.filter((p) => !q || [p.name, p.publisher].some((t) => (t || "").toLowerCase().includes(q)));
  $("tbody").innerHTML = list.length ? list.map((p) => `<tr><td><b>${PT.esc(p.name)}</b></td><td>${PT.esc(p.publisher || "—")}</td>
    <td class="pt-mono">${PT.esc(p.version || "—")}</td><td>${PT.esc(PT.fmtDate(p.first_seen))}</td></tr>`).join("") : empty("Nenhum programa nesta máquina (ou agente anterior à 1.7.0).");
}

async function loadMachine() {
  try {
    const [eq, list] = await Promise.all([PT.get("/api/equipment/" + equipmentId), PT.get("/api/equipment/" + equipmentId + "/software")]);
    machineList = list;
    document.querySelector(".pt-topbar h1, .pt-topbar__title")?.replaceChildren("Programas de " + eq.hostname);
    showMachine();
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
}

$("tbody").addEventListener("click", (e) => { const row = e.target.closest("tr[data-name]"); if (row) toggleMachines(row); });
$("tbody").addEventListener("keydown", (e) => { const row = e.target.closest("tr[data-name]"); if (row && e.key === "Enter") toggleMachines(row); });
let timer = null;
$("f-q").addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(equipmentId ? showMachine : loadPrograms, 250); });
$("f-store").addEventListener("change", loadPrograms);

document.addEventListener("pt:ready", async () => {
  $("thead").innerHTML = equipmentId ? "<tr><th>Programa</th><th>Fabricante</th><th>Versão</th><th>Visto desde</th></tr>"
    : "<tr><th>Programa</th><th>Fabricante</th><th>Versões</th><th>Máquinas</th></tr>";
  $("btn-all").hidden = !equipmentId;
  $("f-store-box").hidden = !!equipmentId;
  try {
    await loadSummary();
    const stores = (await PT.get("/api/stores")).filter((s) => s.active);
    $("f-store").innerHTML += stores.map((s) => `<option value="${s.id}">${PT.esc(s.code)} — ${PT.esc(s.name)}</option>`).join("");
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
  equipmentId ? loadMachine() : loadPrograms();
});
document.addEventListener("pt:changed", () => { if (!equipmentId) loadPrograms(); });
</script>
<?php
parque_render_shell_end();
parque_page_foot();
