<?php
require_once __DIR__ . '/../src/bootstrap.php';
require_once __DIR__ . '/../src/nav.php';
parque_page_head('Visualização · Visão em loja');
parque_render_shell_start('loja.php');
parque_render_topbar('Visualização · Visão em loja', 'Planta da loja com os equipamentos no lugar onde estão, com o status ao vivo');
?>
<div class="pt-card pt-plan-bar">
  <select class="pt-select" id="f-store" style="max-width:260px;" aria-label="Loja"></select>
  <div class="pt-plan-tabs" id="plan-tabs" role="tablist" aria-label="Plantas da loja"></div>
  <div class="pt-plan-tools">
    <div class="pt-btn-group" role="group" aria-label="Zoom">
      <button type="button" class="pt-btn pt-btn--ghost" id="z-out" title="Diminuir"><i class="fa-solid fa-magnifying-glass-minus"></i></button>
      <button type="button" class="pt-btn pt-btn--ghost" id="z-fit" title="Ajustar à tela"><span id="z-val">100%</span></button>
      <button type="button" class="pt-btn pt-btn--ghost" id="z-in" title="Aumentar"><i class="fa-solid fa-magnifying-glass-plus"></i></button>
    </div>
    <label class="pt-plan-check"><input type="checkbox" id="f-names" checked> Nomes</label>
    <button type="button" class="pt-btn pt-btn--ghost" id="btn-full" title="Tela cheia"><i class="fa-solid fa-expand"></i></button>
    <button type="button" class="pt-btn pt-btn--ghost" id="btn-edit" data-requires="edit_equipment"><i class="fa-solid fa-pen-ruler"></i> Montar planta</button>
  </div>
</div>

<div class="pt-plan-legend" id="legend"></div>

<div class="pt-plan-layout" id="layout">
  <div class="pt-card pt-plan-wrap" id="wrap">
    <div class="pt-plan-viewport" id="viewport">
      <div class="pt-plan-empty" id="empty"></div>
      <div class="pt-plan-stage" id="stage" hidden>
        <img id="plan-img" alt="Planta da loja" draggable="false">
        <div class="pt-plan-pins" id="pins"></div>
      </div>
    </div>
  </div>

  <aside class="pt-card pt-plan-side" id="side" hidden>
    <h3 class="pt-plan-side__h">Plantas desta loja</h3>
    <div class="pt-plan-side__btns">
      <label class="pt-btn pt-btn--brand pt-btn--sm" title="Imagem PNG, JPG ou WebP (até 15 MB)"><i class="fa-solid fa-upload"></i> Enviar planta
        <input type="file" id="up-file" accept="image/png,image/jpeg,image/webp" hidden></label>
      <button type="button" class="pt-btn pt-btn--ghost pt-btn--sm" id="btn-import"><i class="fa-solid fa-file-import"></i> Importar do DVRweb</button>
    </div>
    <div class="pt-plan-side__btns" id="plan-actions" hidden>
      <button type="button" class="pt-btn pt-btn--ghost pt-btn--sm" id="btn-rename"><i class="fa-solid fa-i-cursor"></i> Renomear</button>
      <button type="button" class="pt-btn pt-btn--ghost pt-btn--sm" id="btn-del-plan" style="color:var(--pt-bad);"><i class="fa-solid fa-trash"></i> Excluir planta</button>
    </div>
    <div id="side-eq">
      <h3 class="pt-plan-side__h">Equipamentos fora da planta <span class="pt-badge pt-badge--muted" id="free-count">0</span></h3>
      <p class="pt-field-help" style="margin:0 0 8px;">Arraste para a planta, ou toque no equipamento e depois no lugar dele. Na planta: arraste para mover, botão direito (ou toque longo) para tirar.</p>
      <input class="pt-input" id="free-q" placeholder="Buscar nome, IP, setor..." style="margin-bottom:8px;">
      <div class="pt-plan-free" id="free"></div>
    </div>
  </aside>
</div>

<!-- importar do DVRweb -->
<div class="pt-modal-overlay" id="import-modal">
  <div class="pt-modal pt-modal--wide">
    <div class="pt-modal__head"><h3>Importar planta do DVRweb</h3><button class="pt-icon-btn" data-close><i class="fa-solid fa-xmark"></i></button></div>
    <div class="pt-modal__body"><p class="pt-muted" style="margin-top:0;font-size:13px;">Plantas das pastas <b>Mapas</b> de cada loja, as mesmas da aba "Câmeras Em Loja" do DVRweb. A imagem é copiada para o Parque.</p>
      <div class="pt-plan-sources" id="sources"></div></div>
    <div class="pt-modal__foot"><button type="button" class="pt-btn pt-btn--ghost" data-close>Fechar</button></div>
  </div>
</div>

<script src="<?= h(url('/assets/js/equip.js')) ?>?v=<?= h(parque_public_settings()['version']) ?>"></script>
<script src="<?= h(url('/assets/js/remote.js')) ?>"></script>
<script>
const KIND_ICON = { server: "fa-server", desktop: "fa-desktop", notebook: "fa-laptop", mobile: "fa-mobile-screen", pdv: "fa-cash-register",
                    printer: "fa-print", camera: "fa-video", dvr: "fa-hard-drive", voip: "fa-phone", fxs: "fa-tty", router: "fa-network-wired", peripheral: "fa-plug",
                    coletor: "fa-barcode", tablet: "fa-tablet-screen-button", celular: "fa-mobile-screen", ramal: "fa-phone-volume",
                    switch: "fa-ethernet", unifi: "fa-wifi", tv: "fa-tv", roku: "fa-tv", balanca_prix3: "fa-scale-balanced", balanca_prix4: "fa-scale-balanced", balanca_prix5: "fa-scale-balanced", balanca_checkout: "fa-scale-balanced", balanca_plataforma: "fa-scale-balanced", etiquetadora: "fa-tags" };
const STATUS_LABEL = { online: "Online", offline: "Offline", inactive: "Inativo", unknown: "Sem dados" };
const ZOOMS = [0.5, 0.75, 1, 1.25, 1.5, 2, 2.5, 3, 4];
const state = { store: null, plan: null, plans: [], pins: [], equipment: [], zoom: 1, edit: false, picked: null };
const $ = (id) => document.getElementById(id);
const canEdit = () => !!(PT.session.user && PT.session.user.permissions.edit_equipment);
const remember = () => {
  history.replaceState(null, "", "#loja=" + (state.store || "") + (state.plan ? "&planta=" + state.plan : ""));
  try { localStorage.setItem("pt_plan_last", JSON.stringify({ store: state.store, plan: state.plan })); } catch (e) {}
};

// ---------------------------------------------------------------- carregamento
async function loadStores() {
  const stores = (await PT.get("/api/stores")).filter((s) => s.active);
  $("f-store").innerHTML = stores.map((s) => `<option value="${s.id}">${PT.esc(s.code)} — ${PT.esc(s.name)}</option>`).join("");
  let want = {};
  try { want = JSON.parse(localStorage.getItem("pt_plan_last") || "{}"); } catch (e) {}
  const h = new URLSearchParams(location.hash.slice(1));
  if (h.get("loja")) want = { store: +h.get("loja"), plan: +h.get("planta") || null };
  const s = stores.find((x) => x.id === want.store) || stores[0];
  if (!s) { showEmpty("Nenhuma loja cadastrada. Cadastre em Lojas / Filiais."); return; }
  $("f-store").value = s.id;
  await selectStore(s.id, want.plan);
}

async function selectStore(id, planId) {
  state.store = +id;
  state.picked = null;
  const [plans, equipment] = await Promise.all([PT.get("/api/plans?store_id=" + id),
    PT.get("/api/equipment?store_id=" + id + "&adoption=adopted&limit=2000")]);
  state.plans = plans; state.equipment = equipment;
  const p = plans.find((x) => x.id === planId) || plans[0];
  renderTabs();
  if (p) await selectPlan(p.id, true); else { state.plan = null; state.pins = []; showEmpty(); renderSide(); remember(); }
}

async function selectPlan(id, fit) {
  const changed = state.plan !== id;
  state.plan = id;
  renderTabs();
  if (changed) {
    $("stage").hidden = true;
    const img = $("plan-img");
    await new Promise((ok) => { img.onload = ok; img.onerror = ok; img.src = PT.url("/api/plans/" + id + "/image?v=" + encodeURIComponent(planMeta().updated_at)); });
    $("empty").hidden = true; $("stage").hidden = false;
    if (fit) fitZoom();
  }
  await loadPins();
  remember();
}

async function loadPins() {
  if (!state.plan) return;
  try { state.pins = await PT.get("/api/plans/" + state.plan + "/pins"); } catch (err) { PT.toast(PT.errMsg(err), "error"); return; }
  renderPins(); renderLegend(); renderSide();
}

const planMeta = () => state.plans.find((p) => p.id === state.plan) || {};

// ---------------------------------------------------------------- desenho
function showEmpty(text) {
  $("stage").hidden = true;
  $("empty").hidden = false;
  $("legend").innerHTML = "";
  $("empty").innerHTML = text ? PT.esc(text) : `<i class="fa-regular fa-map" style="font-size:34px;opacity:.5;"></i>
    <p><b>Esta loja ainda não tem planta.</b></p>
    <p class="pt-muted">${canEdit() ? "Clique em <b>Montar planta</b> para enviar a imagem da planta ou importar uma do DVRweb." : "Peça a um Administrador ou Diretor para cadastrar a planta da loja."}</p>`;
}

function renderTabs() {
  $("plan-tabs").innerHTML = state.plans.map((p) => `<button type="button" role="tab" class="pt-plan-tab${p.id === state.plan ? " active" : ""}"
      aria-selected="${p.id === state.plan}" data-plan="${p.id}">${PT.esc(p.name)} <span class="pt-muted">${p.pins}</span></button>`).join("");
  $("plan-actions").hidden = !state.plan;
}

function pinHtml(p) {
  const st = p.status || "unknown";
  return `<button type="button" class="pt-pin pt-pin--${st}" data-id="${p.id}" style="left:${p.x_pct}%;top:${p.y_pct}%"
      aria-label="${PT.esc(p.hostname + " · " + (STATUS_LABEL[st] || st))}">
      <span class="pt-pin__dot"><i class="fa-solid ${KIND_ICON[p.kind] || "fa-circle"}"></i></span>
      <span class="pt-pin__label">${PT.esc(p.hostname)}</span></button>`;
}

function renderPins() {
  $("pins").innerHTML = state.pins.map(pinHtml).join("");
  $("stage").classList.toggle("pt-plan-stage--names", $("f-names").checked);
}

function renderLegend() {
  const c = { online: 0, offline: 0, inactive: 0, unknown: 0 };
  state.pins.forEach((p) => { c[p.status || "unknown"] = (c[p.status || "unknown"] || 0) + 1; });
  const free = state.equipment.length - state.pins.length;
  $("legend").innerHTML = ["online", "offline", "inactive", "unknown"].map((k) =>
      `<span class="pt-plan-leg pt-plan-leg--${k}"><span class="pt-plan-leg__dot"></span>${STATUS_LABEL[k]} <b>${c[k]}</b></span>`).join("") +
    `<span class="pt-muted" style="margin-left:auto;">${state.pins.length} na planta${free > 0 ? " · " + free + " da loja fora dela" : ""}</span>`;
}

function renderSide() {
  $("side").hidden = !state.edit;
  $("layout").classList.toggle("pt-plan-layout--edit", state.edit);
  $("btn-edit").classList.toggle("pt-btn--brand", state.edit);
  $("btn-edit").classList.toggle("pt-btn--ghost", !state.edit);
  $("btn-edit").innerHTML = state.edit ? '<i class="fa-solid fa-check"></i> Concluir' : '<i class="fa-solid fa-pen-ruler"></i> Montar planta';
  $("stage").classList.toggle("pt-plan-stage--edit", state.edit);
  if (!state.edit) return;
  const placed = new Set(state.pins.map((p) => p.id));
  const q = $("free-q").value.trim().toLowerCase();
  const free = state.equipment.filter((e) => !placed.has(e.id))
    .filter((e) => !q || [e.hostname, e.ip_address, e.sector_name, e.owner_name, e.kind_label].some((v) => (v || "").toLowerCase().includes(q)));
  $("free-count").textContent = state.equipment.length - placed.size;
  $("side-eq").hidden = !state.plan;
  $("free").innerHTML = free.length ? free.map((e) => `<div class="pt-plan-free__item${state.picked === e.id ? " picked" : ""}" draggable="true" data-eq="${e.id}" tabindex="0">
      <i class="fa-solid ${KIND_ICON[e.kind] || "fa-circle"} pt-plan-free__icon pt-pin--${e.status || "unknown"}"></i>
      <span><b>${PT.esc(e.hostname)}</b><span class="pt-muted">${PT.esc([e.ip_address, e.sector_name].filter(Boolean).join(" · ") || e.kind_label)}</span></span></div>`).join("")
    : `<div class="pt-muted" style="font-size:13px;padding:6px 2px;">${placed.size ? "Todos os equipamentos já estão na planta." : "Nenhum equipamento nesta loja."}</div>`;
  $("stage").classList.toggle("pt-plan-stage--placing", !!state.picked);
}

// ---------------------------------------------------------------- zoom
function setZoom(z) {
  state.zoom = Math.min(4, Math.max(0.2, z));
  $("stage").style.width = (state.zoom * 100) + "%";
  $("z-val").textContent = Math.round(state.zoom * 100) + "%";
}
function fitZoom() {
  const img = $("plan-img"), vp = $("viewport");
  // celular: a área acompanha a altura da planta, então "ajustar" é ocupar a largura
  if (!img.naturalWidth || window.matchMedia("(max-width: 880px)").matches) { setZoom(1); return; }
  const byHeight = (vp.clientHeight - 8) / (img.naturalHeight * (vp.clientWidth / img.naturalWidth));
  setZoom(Math.min(1, byHeight));
}
$("z-in").addEventListener("click", () => setZoom(ZOOMS.find((z) => z > state.zoom + 0.01) || 4));
$("z-out").addEventListener("click", () => setZoom([...ZOOMS].reverse().find((z) => z < state.zoom - 0.01) || 0.2));
$("z-fit").addEventListener("click", fitZoom);
$("viewport").addEventListener("wheel", (e) => {
  if (!e.ctrlKey || $("stage").hidden) return;                 // Ctrl + roda: zoom (a roda sozinha rola a planta)
  e.preventDefault();
  setZoom(state.zoom * (e.deltaY < 0 ? 1.15 : 1 / 1.15));
}, { passive: false });
$("btn-full").addEventListener("click", () => {
  const el = $("wrap");
  if (document.fullscreenElement) document.exitFullscreen();
  else if (el.requestFullscreen) el.requestFullscreen().then(() => setTimeout(fitZoom, 200)).catch(() => {});
});
document.addEventListener("fullscreenchange", () => { $("btn-full").innerHTML = document.fullscreenElement ? '<i class="fa-solid fa-compress"></i>' : '<i class="fa-solid fa-expand"></i>'; setTimeout(fitZoom, 150); });
$("f-names").addEventListener("change", renderPins);

// ---------------------------------------------------------------- posicionar
function pctAt(clientX, clientY) {
  const r = $("plan-img").getBoundingClientRect();
  return { x_pct: Math.min(100, Math.max(0, (clientX - r.left) / r.width * 100)), y_pct: Math.min(100, Math.max(0, (clientY - r.top) / r.height * 100)) };
}
async function place(eqId, pos) {
  try { await PT.put("/api/plans/" + state.plan + "/pins/" + eqId, pos); } catch (err) { PT.toast(PT.errMsg(err), "error"); }
  state.picked = null;
  await loadPins();
  const p = state.plans.find((x) => x.id === state.plan);
  if (p) { p.pins = state.pins.length; renderTabs(); }
}
async function unplace(eqId) {
  const eq = state.pins.find((p) => p.id === eqId);
  if (!confirm("Tirar " + (eq ? eq.hostname : "o equipamento") + " desta planta? (o cadastro não muda)")) return;
  try { await PT.del("/api/plans/" + state.plan + "/pins/" + eqId); } catch (err) { PT.toast(PT.errMsg(err), "error"); }
  await loadPins();
  const p = state.plans.find((x) => x.id === state.plan);
  if (p) { p.pins = state.pins.length; renderTabs(); }
}

// lista lateral: arrastar (computador) ou tocar e depois tocar na planta (celular)
$("free").addEventListener("dragstart", (e) => { const it = e.target.closest("[data-eq]"); if (it) e.dataTransfer.setData("text/plain", it.dataset.eq); });
$("free").addEventListener("click", (e) => {
  const it = e.target.closest("[data-eq]"); if (!it) return;
  state.picked = state.picked === +it.dataset.eq ? null : +it.dataset.eq;
  renderSide();
  if (state.picked) PT.toast("Agora toque na planta, no lugar do equipamento.");
});
$("free-q").addEventListener("input", renderSide);
$("stage").addEventListener("dragover", (e) => { if (state.edit) e.preventDefault(); });
$("stage").addEventListener("drop", (e) => {
  if (!state.edit) return;
  e.preventDefault();
  const id = +e.dataTransfer.getData("text/plain");
  if (id) place(id, pctAt(e.clientX, e.clientY));
});
$("stage").addEventListener("click", (e) => {
  if (state.edit && state.picked && !e.target.closest(".pt-pin")) place(state.picked, pctAt(e.clientX, e.clientY));
});

// pinos: no modo de montagem arrastam; fora dele, clique abre o menu do equipamento
let drag = null, longPress = null;
$("pins").addEventListener("pointerdown", (e) => {
  const pin = e.target.closest(".pt-pin"); if (!pin || !state.edit || e.button > 0) return;
  e.preventDefault();
  pin.setPointerCapture(e.pointerId);
  drag = { pin, id: +pin.dataset.id, moved: false, x: e.clientX, y: e.clientY };
  longPress = setTimeout(() => { if (drag && !drag.moved) { const id = drag.id; drag = null; unplace(id); } }, 650);
});
$("pins").addEventListener("pointermove", (e) => {
  if (!drag) return;
  if (Math.abs(e.clientX - drag.x) + Math.abs(e.clientY - drag.y) > 4) { drag.moved = true; clearTimeout(longPress); }
  if (!drag.moved) return;
  const p = pctAt(e.clientX, e.clientY);
  drag.pin.style.left = p.x_pct + "%"; drag.pin.style.top = p.y_pct + "%";
  drag.pin.classList.add("dragging");
});
$("pins").addEventListener("pointerup", (e) => {
  clearTimeout(longPress);
  if (!drag) return;
  const d = drag; drag = null;
  d.pin.classList.remove("dragging");
  if (d.moved) place(d.id, pctAt(e.clientX, e.clientY));
});
$("pins").addEventListener("contextmenu", (e) => {
  const pin = e.target.closest(".pt-pin"); if (!pin) return;
  e.preventDefault();
  if (state.edit) unplace(+pin.dataset.id); else openPinMenu(pin, e);
});
$("pins").addEventListener("click", (e) => {
  const pin = e.target.closest(".pt-pin"); if (!pin || state.edit) return;
  openPinMenu(pin, e);
});

async function openPinMenu(pin, e) {
  let eq;
  try { eq = await PT.get("/api/equipment/" + pin.dataset.id); } catch (err) { PT.toast(PT.errMsg(err), "error"); return; }
  const st = eq.status || "unknown";
  const items = [{ header: eq.hostname, sub: (eq.ip_address || "sem IP") + " · " + (STATUS_LABEL[st] || st) + (eq.latency_ms != null && st === "online" ? " · " + Math.round(eq.latency_ms) + " ms" : "") },
    ...PT.remote.menuItems(eq), { separator: true },
    { label: "Testar ping", icon: "fa-bolt", disabled: !eq.ip_address, run: async () => { if (await PT.pingEquipment(eq.id)) loadPins(); } },
    { label: "Editar equipamento", icon: "fa-pen", disabled: !canEdit(), run: () => PT.equipModal.open({ mode: "edit", id: eq.id, onSaved: loadPins }) }];
  PT.menu.open({ x: e.clientX, y: e.clientY }, items);
}

// ---------------------------------------------------------------- plantas (montagem)
$("btn-edit").addEventListener("click", () => { state.edit = !state.edit; state.picked = null; renderSide(); });
$("f-store").addEventListener("change", (e) => selectStore(e.target.value));
$("plan-tabs").addEventListener("click", (e) => { const b = e.target.closest("[data-plan]"); if (b) selectPlan(+b.dataset.plan, true); });

$("up-file").addEventListener("change", async (e) => {
  const f = e.target.files[0]; e.target.value = "";
  if (!f) return;
  const name = prompt("Nome da planta (ex.: Loja, ADM, Depósito):", f.name.replace(/\.[^.]+$/, ""));
  if (name === null) return;
  const fd = new FormData();
  fd.append("store_id", state.store); fd.append("name", name.trim()); fd.append("file", f);
  try {
    const res = await fetch(PT.url("/api/plans"), { method: "POST", body: fd, credentials: "same-origin" });
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error((data && data.detail && data.detail.message) || "Erro " + res.status);
    PT.toast("Planta enviada.");
    await selectStore(state.store, data.id);
  } catch (err) { PT.toast(err.message, "error"); }
});

$("btn-import").addEventListener("click", async () => {
  $("import-modal").classList.add("open");
  $("sources").innerHTML = '<div class="pt-muted">Carregando...</div>';
  try {
    const list = await PT.get("/api/plans/sources");
    $("sources").innerHTML = list.length ? list.map((s) => `<button type="button" class="pt-plan-source" data-path="${PT.esc(s.path)}" data-name="${PT.esc(s.name)}">
        <i class="fa-regular fa-image"></i><span><b>${PT.esc(s.name)}</b><span class="pt-muted">${PT.esc(s.folder)} · ${(s.size / 1048576).toFixed(1).replace(".", ",")} MB</span></span></button>`).join("")
      : '<div class="pt-muted">Nenhuma planta encontrada nas pastas do DVRweb.</div>';
  } catch (err) { $("sources").innerHTML = '<div class="pt-muted">' + PT.esc(PT.errMsg(err)) + "</div>"; }
});
$("sources").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-path]"); if (!b) return;
  const name = prompt("Nome da planta nesta loja:", b.dataset.name.replace(/^Mapa\s+/i, ""));
  if (name === null) return;
  b.disabled = true;
  try {
    const p = await PT.post("/api/plans/import", { store_id: state.store, path: b.dataset.path, name: name.trim() || null });
    $("import-modal").classList.remove("open");
    PT.toast("Planta importada.");
    await selectStore(state.store, p.id);
  } catch (err) { PT.toast(PT.errMsg(err), "error"); b.disabled = false; }
});
document.querySelectorAll("#import-modal [data-close]").forEach((b) => b.addEventListener("click", () => $("import-modal").classList.remove("open")));

$("btn-rename").addEventListener("click", async () => {
  const name = prompt("Novo nome da planta:", planMeta().name || "");
  if (!name || !name.trim()) return;
  try { await PT.put("/api/plans/" + state.plan, { name: name.trim() }); await selectStore(state.store, state.plan); } catch (err) { PT.toast(PT.errMsg(err), "error"); }
});
$("btn-del-plan").addEventListener("click", async () => {
  if (!confirm("Excluir a planta \"" + (planMeta().name || "") + "\"? As posições dos equipamentos nela serão perdidas (os cadastros não mudam).")) return;
  try { await PT.del("/api/plans/" + state.plan); state.plan = null; await selectStore(state.store); } catch (err) { PT.toast(PT.errMsg(err), "error"); }
});

// tempo real: status dos equipamentos e mudanças feitas por outras pessoas
let refreshTimer = null;
document.addEventListener("pt:changed", () => {
  clearTimeout(refreshTimer);
  refreshTimer = setTimeout(async () => {
    if (!state.store || drag) return;
    try {
      const [plans, equipment] = await Promise.all([PT.get("/api/plans?store_id=" + state.store),
        PT.get("/api/equipment?store_id=" + state.store + "&adoption=adopted&limit=2000")]);
      state.equipment = equipment;
      const gone = state.plan && !plans.some((p) => p.id === state.plan);
      state.plans = plans;
      if (gone) { await selectStore(state.store); return; }
      renderTabs();
      await loadPins();
    } catch (e) {}
  }, 700);
});
window.addEventListener("resize", () => { if (!$("stage").hidden && state.zoom <= 1) fitZoom(); });
document.addEventListener("pt:ready", () => loadStores().catch((err) => PT.toast(PT.errMsg(err), "error")));
</script>
<?php
parque_render_shell_end();
parque_page_foot();
