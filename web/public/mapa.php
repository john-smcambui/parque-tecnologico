<?php
require_once __DIR__ . '/../src/bootstrap.php';
require_once __DIR__ . '/../src/nav.php';
parque_page_head('Visualização · Mapa de Rede');
parque_render_shell_start('mapa.php');
parque_render_topbar('Visualização · Mapa de Rede', 'Todas as lojas lado a lado (roteador/UTM → áreas por faixa de IP ou setor → equipamentos); clique no nome da loja para abrir só ela');
?>
<style>
.mp-bar{display:flex;gap:10px;margin-bottom:10px;flex-wrap:wrap;align-items:center}
.mp-crumb{display:flex;align-items:center;gap:8px;font-size:15px;font-weight:600;margin:2px 0 8px;flex-wrap:wrap}
.mp-crumb a{color:var(--pt-brand);cursor:pointer;text-decoration:none}
.mp-crumb a:hover{text-decoration:underline}
.mp-crumb .sep{color:var(--pt-mute)}
.mp-crumb .info{font-weight:400;font-size:13px;color:var(--pt-mute)}
.mp-legend{display:flex;gap:14px;font-size:12px;flex-wrap:wrap;margin-bottom:10px;align-items:center}
.mp-dot{display:inline-block;width:10px;height:10px;border-radius:50%;vertical-align:-1px;margin-right:4px}
.mp-stage{position:relative;height:72vh;min-height:460px;overflow:hidden;cursor:grab;touch-action:none;user-select:none;
  background:radial-gradient(circle, color-mix(in srgb, var(--pt-mute) 25%, transparent) 1px, transparent 1px) 0 0/22px 22px}
.mp-stage.dragging{cursor:grabbing}
.mp-world{position:absolute;left:0;top:0;transform-origin:0 0;-webkit-font-smoothing:antialiased;text-rendering:geometricPrecision}
.mp-links{position:absolute;left:-20000px;top:-20000px;width:40000px;height:40000px;overflow:visible;pointer-events:none}
.mp-node{position:absolute;box-sizing:border-box}
.mp-store{width:214px;height:98px;border:1px solid var(--pt-line);border-left:6px solid var(--st);border-radius:10px;background:var(--pt-surface);color:var(--pt-ink);display:flex;gap:10px;align-items:center;padding:8px 10px;cursor:pointer;box-shadow:0 2px 8px rgba(0,0,0,.14)}
.mp-store:hover{outline:2px solid var(--pt-brand)}
.mp-store img{width:50px;height:50px;flex:none}
.mp-store .t{font-weight:700;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mp-store .s{font-size:11.5px;color:var(--pt-mute);white-space:nowrap}
.mp-mini{display:flex;height:6px;border-radius:3px;overflow:hidden;background:var(--pt-line);margin-top:5px;width:128px}
.mp-mini i{display:block;height:100%}
.mp-badge{position:absolute;top:-10px;right:-10px;min-width:22px;height:22px;border-radius:11px;background:#f43f5e;color:#fff;font-size:12px;font-weight:700;display:flex;align-items:center;justify-content:center;padding:0 6px;box-shadow:0 0 0 2px var(--pt-surface)}
.mp-badge.find{background:var(--pt-brand);right:auto;left:-10px}
.mp-area{min-width:280px;border:1px solid var(--pt-line);border-top:4px solid var(--st);border-radius:10px;background:color-mix(in srgb, var(--pt-surface) 93%, var(--st) 7%);overflow:hidden}
.mp-area-h{display:flex;align-items:center;gap:8px;height:40px;padding:0 10px;cursor:pointer;border-bottom:1px solid var(--pt-line);font-size:13px;color:var(--pt-ink)}
.mp-area-h:hover{background:var(--pt-hover, rgba(148,163,184,.14))}
.mp-area-h img{width:28px;height:28px;flex:none}
.mp-area-h .n{font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mp-area-h .sub{font-size:11px;color:var(--pt-mute);font-family:var(--pt-mono, ui-monospace, SFMono-Regular, Consolas, monospace);white-space:nowrap}
.mp-area-h .grow{flex:1}
.mp-cnt{font-size:12px;white-space:nowrap;color:var(--pt-mute)}
.mp-grid{display:grid;padding:6px 6px 8px;justify-content:start}
.mp-dev{width:92px;height:86px;display:flex;flex-direction:column;align-items:center;padding-top:4px;border-radius:8px;cursor:pointer;color:var(--pt-ink);text-align:center;box-sizing:border-box}
.mp-dev:hover{background:var(--pt-hover, rgba(148,163,184,.14))}
.mp-dev img{width:42px;height:42px;pointer-events:none}
.mp-dev .h{font-size:11px;line-height:1.2;max-width:88px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;margin-top:2px}
.mp-dev .ip{font-size:10px;color:var(--pt-mute);font-family:var(--pt-mono, ui-monospace, SFMono-Regular, Consolas, monospace)}
.mp-dev.off .h{color:#f43f5e;font-weight:700}
.mp-dev.hit{outline:2px solid var(--pt-brand);background:color-mix(in srgb, var(--pt-brand) 14%, transparent)}
.mp-dim{opacity:.22}
.mp-more{width:88px;height:80px;margin:3px;display:flex;align-items:center;justify-content:center;text-align:center;font-size:12px;color:var(--pt-brand);cursor:pointer;border:1px dashed var(--pt-line);border-radius:8px;box-sizing:border-box}
.mp-sum{padding:9px 12px;font-size:12px;color:var(--pt-mute);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mp-block{position:absolute;width:10000px;height:0;overflow:visible}
.mp-title{left:-170px;top:0;width:340px;height:40px;display:flex;align-items:center;gap:8px;padding:0 14px;border:2px solid var(--st);border-radius:20px;background:var(--pt-surface);color:var(--pt-ink);font-size:14px;cursor:pointer;white-space:nowrap;overflow:hidden;box-shadow:0 2px 8px rgba(0,0,0,.14)}
.mp-title b{overflow:hidden;text-overflow:ellipsis}
.mp-title .mp-cnt{margin-left:auto}
.mp-title:hover{outline:2px solid var(--pt-brand)}
.mp-root{width:220px;text-align:center;color:var(--pt-ink);cursor:pointer}
.mp-root img{width:66px;height:66px}
.mp-root .h{font-weight:700;font-size:14px}
.mp-root .ip{font-size:11px;color:var(--pt-mute);font-family:var(--pt-mono, ui-monospace, SFMono-Regular, Consolas, monospace)}
.mp-empty{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:var(--pt-mute);pointer-events:none}
.mp-zoom{position:absolute;right:10px;bottom:10px;display:flex;flex-direction:column;gap:4px;z-index:2}
.mp-zoom button{width:32px;height:32px;padding:0;justify-content:center}
</style>

<div class="mp-bar">
  <select class="pt-select" id="f-store" style="max-width:260px;" title="Ir direto para uma loja"><option value="">Todas as lojas (visão geral)</option></select>
  <div class="pt-btn-group" role="group" aria-label="Áreas dentro da loja">
    <button type="button" class="pt-btn pt-btn--ghost" data-group-by="range" title="Dentro da loja: uma área por faixa de IP do roteador/UTM"><i class="fa-solid fa-network-wired"></i> Por faixa de IP</button>
    <button type="button" class="pt-btn pt-btn--ghost" data-group-by="sector" title="Dentro da loja: uma área por setor (FIN, COM, T.I...)"><i class="fa-solid fa-people-group"></i> Por setor</button>
  </div>
  <input class="pt-input" id="f-search" placeholder="Buscar hostname, IP, setor ou responsável" style="max-width:280px;" autocomplete="off">
  <label style="display:flex;align-items:center;gap:6px;font-size:13px;"><input type="checkbox" id="f-problems"> Só problemas</label>
  <label style="display:flex;align-items:center;gap:6px;font-size:13px;"><input type="checkbox" id="f-intranet" checked> Intranet entre lojas</label>
  <button type="button" class="pt-btn pt-btn--ghost" id="btn-fit" title="Enquadrar tudo na tela"><i class="fa-solid fa-crosshairs"></i> Centralizar</button>
  <div class="pt-btn-group" role="group" aria-label="Recolher áreas">
    <button type="button" class="pt-btn pt-btn--ghost" id="btn-collapse" title="Mostra só o resumo de cada área"><i class="fa-solid fa-compress"></i> Recolher áreas</button>
    <button type="button" class="pt-btn pt-btn--ghost" id="btn-expand" title="Mostra os equipamentos de todas as áreas"><i class="fa-solid fa-expand"></i> Expandir áreas</button>
  </div>
  <span id="mp-updated" class="pt-muted" style="margin-left:auto;font-size:12px;"></span>
</div>
<div class="mp-crumb" id="mp-crumb"></div>
<div class="mp-legend pt-muted">
  <span><span class="mp-dot" style="background:#22c55e"></span>Tudo online</span>
  <span><span class="mp-dot" style="background:#f59e0b"></span>Parte offline</span>
  <span><span class="mp-dot" style="background:#f43f5e"></span>Offline</span>
  <span><span class="mp-dot" style="background:#64748b"></span>Inativo / sem dados</span>
  <span>Linhas só nas ligações reais (intranet entre lojas · roteador → áreas); a cor é o pior status da ponta</span>
  <span style="margin-left:auto;">Arraste para mover · roda do mouse: zoom · clique no equipamento: conectar, ping, editar · botão direito no mapa: adicionar equipamento, loja ou setor</span>
</div>
<div class="pt-card" style="padding:0;overflow:hidden;">
  <div class="mp-stage" id="stage">
    <div class="mp-world" id="world"></div>
    <div class="mp-empty" id="mp-empty" hidden></div>
    <div class="mp-zoom">
      <button type="button" class="pt-btn pt-btn--ghost" id="z-in" title="Aproximar"><i class="fa-solid fa-plus"></i></button>
      <button type="button" class="pt-btn pt-btn--ghost" id="z-out" title="Afastar"><i class="fa-solid fa-minus"></i></button>
    </div>
  </div>
</div>

<script src="<?= h(url('/assets/js/equip.js')) ?>?v=<?= h(parque_public_settings()['version']) ?>"></script>
<script src="<?= h(url('/assets/js/remote.js')) ?>?v=<?= h(parque_public_settings()['version']) ?>"></script>
<script>
/* Mapa de rede no estilo Zabbix/NMS:
   - Visão geral: um elemento por loja com o status agregado; linhas = intranet entre os roteadores.
   - Loja: roteador/UTM no topo e as ÁREAS (faixa de IP ou setor) embaixo, cada uma com o status agregado.
     Uma linha por área (barramento), nunca uma linha por máquina. As máquinas ficam em grade dentro da área.
   - ?demo=1 na URL gera dados fictícios (muitas máquinas) para testar o desenho. */
const ICON_BASE = <?= json_encode(url('/assets/map-icons/')) ?>;
const ICON_VER = <?= json_encode(parque_public_settings()['version']) ?>;
const DEMO = new URLSearchParams(location.search).has("demo");
const KIND_ICON = { router: "net_firewall", server: "srv_rack_2u", desktop: "est_desktop", notebook: "est_notebook", mobile: "est_mobile",
  coletor: "mov_coletor", tablet: "mov_tablet", celular: "mov_celular", switch: "net_switch_24p", unifi: "net_unifi_ap", ramal: "tel_ramal",
  tv: "mid_tv", roku: "mid_roku_stick",
  balanca_prix3: "bal_prix3_fit", balanca_prix4: "bal_prix4_uno", balanca_prix5: "bal_prix5_plus", balanca_checkout: "bal_checkout_8217", balanca_plataforma: "bal_plataforma_2099", etiquetadora: "bal_it400m",
  pdv: "est_pdv", printer: "est_printer", camera: "inf_cam_box", dvr: "inf_nvr", voip: "est_voip", fxs: "est_fxs", peripheral: "est_peripheral" };
const KIND_NAME = { router: "Roteador/UTM", server: "Servidor", desktop: "Desktop", notebook: "Laptop", mobile: "Coletor", pdv: "PDV",
  coletor: "Coletor", tablet: "Tablet", celular: "Celular", switch: "Switch", unifi: "UniFi", ramal: "Ramal", tv: "TV", roku: "Roku Stick",
  balanca_prix3: "Balança Prix 3", balanca_prix4: "Balança Prix 4", balanca_prix5: "Balança Prix 5", balanca_checkout: "Balança checkout",
  balanca_plataforma: "Balança plataforma", etiquetadora: "Etiquetadora",
  printer: "Impressora", camera: "Câmera", dvr: "DVR", voip: "VoIP", fxs: "FXS", peripheral: "Periférico" };
const KIND_ORDER = ["router", "switch", "unifi", "server", "dvr", "camera", "pdv", "desktop", "notebook", "printer", "voip", "ramal", "fxs",
  "coletor", "tablet", "celular", "tv", "roku", "balanca_prix3", "balanca_prix4", "balanca_prix5", "balanca_checkout", "balanca_plataforma", "etiquetadora", "mobile", "peripheral"];
const ST_COLOR = { ok: "#22c55e", warn: "#f59e0b", down: "#f43f5e", off: "#64748b" };
const ST_RANK = { off: 0, ok: 1, warn: 2, down: 3 };
const DEV_STATE = { online: "ok", offline: "down", inactive: "off" };
const STATUS_TXT = { online: "online", offline: "offline", inactive: "inativo" };
const CELL_W = 92, MAX_SHOW = 40;

const stage = document.getElementById("stage");
const world = document.getElementById("world");
let raw = null, groups = new Map(), storeSel = null, query = "", onlyProblems = false, needFit = true;
let groupBy = "range", view = { x: 0, y: 0, s: 1 }, bounds = null;
let collapsed = new Set(), showAll = new Set();
try { groupBy = localStorage.getItem("pt_map2_group") || "range"; } catch (e) {}
try { collapsed = new Set(JSON.parse(localStorage.getItem("pt_map2_collapsed") || "[]")); } catch (e) {}
if (!["range", "sector"].includes(groupBy)) groupBy = "range";

const esc = (s) => PT.esc(s == null ? "" : String(s));
function iconUrl(kind, state) { return ICON_BASE + (KIND_ICON[kind] || "est_peripheral") + "_" + state + ".svg?v=" + encodeURIComponent(ICON_VER); }
function devState(e) { return DEV_STATE[e.status] || "off"; }
function worse(a, b) { return ST_RANK[a] >= ST_RANK[b] ? a : b; }
function ipNum(ip) {
  if (!ip) return Infinity;
  const p = String(ip).split("/")[0].split(".");
  return p.length === 4 ? (+p[0]) * 16777216 + (+p[1]) * 65536 + (+p[2]) * 256 + (+p[3]) : Infinity;
}
function tally(list) {
  const t = { online: 0, offline: 0, inactive: 0, total: list.length };
  list.forEach((e) => { if (t[e.status] !== undefined) t[e.status]++; });
  return t;
}
function aggState(t) {
  if (!t.total) return "off";
  if (!t.offline) return t.online ? "ok" : "off";
  return t.online ? "warn" : "down";
}
function matches(e) {
  if (!query) return false;
  return [e.hostname, e.ip_address, e.owner_name, e.sector_code, e.sector_name, KIND_NAME[e.kind]]
    .some((v) => v && String(v).toLowerCase().includes(query));
}
function persistCollapsed() { try { localStorage.setItem("pt_map2_collapsed", JSON.stringify([...collapsed])); } catch (e) {} }

/* ---------------------------------------------------------------- dados */
function prep(d) {
  const out = new Map();
  (d.stores || []).forEach((s) => out.set(s.id, { store: s, eq: [], root: null, intranet: null }));
  (d.equipment || []).forEach((e) => {
    const sid = e.store_id == null ? "none" : e.store_id;
    if (!out.has(sid)) out.set(sid, { store: { id: sid, code: "—", name: sid === "none" ? "Sem loja" : "Loja #" + sid }, eq: [], root: null, intranet: null });
    out.get(sid).eq.push(e);
  });
  (d.intranet || []).forEach((i) => {
    const g = out.get(i.store_id);
    if (!g) return;
    g.intranet = i;
    if (typeof i.node === "number") g.root = g.eq.find((e) => e.id === i.node) || null;
  });
  out.forEach((g) => {
    g.others = g.eq.filter((e) => e !== g.root);
    g.t = tally(g.eq);
    const rootSt = g.root ? devState(g.root) : (g.store.router_status ? (DEV_STATE[g.store.router_status] || "off") : "off");
    g.rootState = rootSt;
    g.state = rootSt === "down" ? "down" : worse(aggState(g.t), rootSt === "off" ? "off" : rootSt);
    g.hits = query ? g.eq.filter(matches).length : 0;
  });
  return out;
}

function buildAreas(g) {
  const m = new Map();
  const ranges = new Map((raw.ranges || []).map((r) => [r.id, r]));
  g.others.forEach((e) => {
    let id, mk;
    if (groupBy === "range") {
      const r = e.range_id ? ranges.get(e.range_id) : null;
      id = r ? "r" + r.id : "r0";
      mk = () => ({ id, name: r ? (r.label || r.cidr) : "Sem faixa de IP", sub: r && r.label ? r.cidr : "", icon: "net_switch_24p",
                    order: r ? ipNum(r.cidr) : Infinity, routerId: r ? r.router_id : null, cidr: r ? r.cidr : "", list: [] });
    } else {
      id = e.sector_id ? "s" + e.sector_id : "s0";
      mk = () => ({ id, name: e.sector_id ? (e.sector_code || e.sector_name) : "Sem setor", sub: e.sector_id && e.sector_code ? e.sector_name : "",
                    icon: "net_switch_8p", order: e.sector_id ? 0 : 1, sectorName: e.sector_name || "", list: [] });
    }
    if (!m.has(id)) m.set(id, mk());
    m.get(id).list.push(e);
  });
  const areas = [...m.values()];
  areas.sort((a, b) => (a.order - b.order) || String(a.name).localeCompare(String(b.name)));
  const kidx = (k) => { const i = KIND_ORDER.indexOf(k); return i < 0 ? 99 : i; };
  areas.forEach((a) => a.list.sort((x, y) => (kidx(x.kind) - kidx(y.kind)) || (ipNum(x.ip_address) - ipNum(y.ip_address))
                                          || String(x.hostname).localeCompare(String(y.hostname))));
  return areas;
}

/* ---------------------------------------------------------------- desenho */
function devTooltip(e) {
  const byId = new Map((raw.equipment || []).map((x) => [x.id, x]));
  const parent = e.parent_id ? byId.get(e.parent_id) : null;
  return [e.hostname, (KIND_NAME[e.kind] || e.kind) + " · " + (STATUS_TXT[e.status] || e.status) + (e.latency_ms != null ? " · " + e.latency_ms + " ms" : ""),
    e.ip_address || "sem IP", e.sector_name ? "Setor: " + e.sector_name : "", e.owner_name ? "Responsável: " + e.owner_name : "",
    parent && parent.kind !== "router" ? "Ligado em: " + parent.hostname : ""].filter(Boolean).join("\n");
}
function devHtml(e) {
  const hit = matches(e);
  const cls = ["mp-dev", e.status === "offline" ? "off" : "", hit ? "hit" : "", query && !hit ? "mp-dim" : ""].join(" ");
  return `<div class="${cls}" data-eq="${e.id}" title="${esc(devTooltip(e))}"><img src="${iconUrl(e.kind, devState(e))}" alt="" draggable="false">` +
         `<div class="h">${esc(e.hostname || "—")}</div><div class="ip">${esc(e.ip_address || "sem IP")}</div></div>`;
}
function cntHtml(t) {
  return `<span class="mp-cnt"><b style="color:#22c55e">${t.online}</b>/${t.total} online` +
         (t.offline ? ` · <b style="color:#f43f5e">${t.offline}</b> off` : "") + (t.inactive ? ` · ${t.inactive} inat.` : "") + `</span>`;
}
function miniBar(t) {
  if (!t.total) return '<div class="mp-mini"></div>';
  const pct = (n) => (100 * n / t.total).toFixed(1) + "%";
  return `<div class="mp-mini"><i style="width:${pct(t.online)};background:#22c55e"></i><i style="width:${pct(t.offline)};background:#f43f5e"></i>` +
         `<i style="width:${pct(t.inactive)};background:#64748b"></i></div>`;
}
function line(x1, y1, x2, y2, color, opts) {
  const o = opts || {};
  return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${color}" stroke-width="${o.w || 3}" stroke-linecap="round"` +
         (o.dash ? ` stroke-dasharray="${o.dash}"` : "") + ` />`;
}
function svgWrap(inner) { return `<svg class="mp-links" viewBox="-20000 -20000 40000 40000" xmlns="http://www.w3.org/2000/svg">${inner}</svg>`; }

/* Bloco de uma loja: título (opcional) → roteador/UTM → barramento → áreas com as máquinas.
   Coordenadas locais com o centro do roteador em x=0; o bloco é posicionado depois (medido no DOM). */
function storeBlock(g, maxRowW, withTitle) {
  const block = document.createElement("div");
  block.className = "mp-node mp-block";
  block.style.visibility = "hidden";
  block.dataset.sid = String(g.store.id);
  world.appendChild(block);
  const maxCols = Math.max(2, Math.floor((maxRowW - 16) / CELL_W));
  const laid = buildAreas(g).map((a) => {
    const aref = String(g.store.id) + ":" + groupBy + ":" + a.id;
    const t = tally(a.list);
    const vis = onlyProblems ? a.list.filter((e) => e.status !== "online") : a.list;
    const folded = collapsed.has(aref);
    const shown = folded ? [] : (showAll.has(aref) ? vis : vis.slice(0, MAX_SHOW));
    const extra = folded ? 0 : vis.length - shown.length;
    const cells = shown.length + (extra ? 1 : 0);
    const cols = Math.max(2, Math.min(maxCols, Math.ceil(Math.sqrt(cells * 1.8))));
    const hits = query ? a.list.filter(matches).length : 0;
    return { ...a, aref, t, vis, folded, shown, extra, cells, cols, hits, state: aggState(t) };
  });
  const TITLE_H = withTitle ? 54 : 0;
  const root = g.root, rootState = g.rootState;
  let html = "";
  if (withTitle) {
    html += `<div class="mp-node mp-title" data-store="${esc(g.store.id)}" style="--st:${ST_COLOR[g.state]}" title="Abrir só esta loja">` +
      `<span class="mp-dot" style="background:${ST_COLOR[g.state]}"></span><b>${esc(g.store.code)} — ${esc(g.store.name)}</b>${cntHtml(g.t)}` +
      (g.hits ? `<span class="mp-cnt" style="color:var(--pt-brand)"><i class="fa-solid fa-magnifying-glass"></i> ${g.hits}</span>` : "") +
      `<i class="fa-solid fa-up-right-from-square" style="font-size:11px;color:var(--pt-mute)"></i></div>`;
  }
  html += `<div class="mp-node mp-root" style="left:-110px;top:${TITLE_H}px;" ${root ? `data-eq="${root.id}" title="${esc(devTooltip(root))}"` : `title="Roteador da loja (sem equipamento cadastrado)"`}>` +
    `<img src="${iconUrl("router", rootState)}" alt="" draggable="false"><div class="h">${esc(root ? root.hostname : (g.store.router_ip || "Sem roteador"))}</div>` +
    `<div class="ip">${esc(root ? (root.ip_address || "sem IP") : (g.store.code || ""))}</div></div>`;
  laid.forEach((a) => {
    const dim = (query && !a.hits) || (onlyProblems && a.state === "ok" && !a.vis.length);
    const flat = a.folded || !a.cells;
    html += `<div class="mp-node mp-area ${dim ? "mp-dim" : ""}" data-cidr="${esc(a.cidr || "")}" data-sector="${esc(a.sectorName || "")}" style="left:0;top:0;visibility:hidden;${flat ? "width:280px;" : ""}--st:${ST_COLOR[a.state]}">` +
      `<div class="mp-area-h" data-area="${esc(a.aref)}" data-router="${a.routerId || ""}" title="Clique para ${a.folded ? "expandir" : "recolher"} a área">` +
      `<img src="${iconUrl("router", a.state).replace(KIND_ICON.router, a.icon)}" alt="" draggable="false">` +
      `<span class="n">${esc(a.name)}</span>${a.sub ? `<span class="sub">${esc(a.sub)}</span>` : ""}<span class="grow"></span>${cntHtml(a.t)}` +
      `<i class="fa-solid ${a.folded ? "fa-chevron-down" : "fa-chevron-up"}" style="color:var(--pt-mute);font-size:11px;"></i></div>`;
    if (flat) {
      const kinds = {};
      a.list.forEach((e) => { kinds[e.kind] = (kinds[e.kind] || 0) + 1; });
      const txt = Object.entries(kinds).sort((p, q) => q[1] - p[1]).map(([k, n]) => n + " " + (KIND_NAME[k] || k)).join(" · ");
      html += `<div class="mp-sum" title="${esc(txt)}">${onlyProblems && !a.folded ? "Tudo online nesta área" : esc(txt)}</div>`;
    } else {
      html += `<div class="mp-grid" style="grid-template-columns:repeat(${a.cols},${CELL_W}px);">${a.shown.map(devHtml).join("")}` +
        (a.extra ? `<div class="mp-more" data-more="${esc(a.aref)}">+${a.extra}<br>mostrar todos</div>` : "") + `</div>`;
    }
    html += `</div>`;
  });
  block.innerHTML = html;
  const els = block.querySelectorAll(".mp-area");
  laid.forEach((a, i) => { a.el = els[i]; a.w = a.el.offsetWidth; a.h = a.el.offsetHeight; });
  const rootEl = block.querySelector(".mp-root");
  const rootBottom = TITLE_H + (rootEl ? rootEl.offsetHeight : 110);
  const GAP = 30, rows = [];
  let cur = [], curW = 0;
  laid.forEach((a) => {
    if (cur.length && curW + GAP + a.w > maxRowW) { rows.push(cur); cur = []; curW = 0; }
    curW += (cur.length ? GAP : 0) + a.w; cur.push(a);
  });
  if (cur.length) rows.push(cur);
  let y = rootBottom + 80;
  rows.forEach((r) => {
    const rw = r.reduce((s, a) => s + a.w, 0) + GAP * (r.length - 1);
    let x = Math.round(-rw / 2);
    const rh = Math.max(...r.map((a) => a.h));
    r.forEach((a) => { a.x = x; a.y = y; x += a.w + GAP; a.el.style.left = a.x + "px"; a.el.style.top = a.y + "px"; a.el.style.visibility = ""; });
    r.top = y; y += rh + 70;
  });
  // ligações: roteador → barramento → uma descida por área (nunca uma linha por máquina)
  let svg = "";
  if (laid.length) {
    const minX = Math.min(...laid.map((a) => a.x));
    const trunkX = rows.length > 1 ? minX - 34 : null;
    const busYs = rows.map((r) => r.top - 32);
    svg += line(0, rootBottom + 2, 0, busYs[0], ST_COLOR[rootState], { w: 4 });
    rows.forEach((r, i) => {
      const xs = r.map((a) => a.x + a.w / 2).concat(i === 0 ? [0] : []).concat(trunkX != null ? [trunkX] : []);
      svg += line(Math.min(...xs), busYs[i], Math.max(...xs), busYs[i], "var(--pt-mute)", { w: 3 });
      r.forEach((a) => {
        const cx = Math.round(a.x + a.w / 2);
        svg += line(cx, busYs[i], cx, a.y, ST_COLOR[a.state], { w: 4, dash: a.state === "down" ? "8 6" : "" });
        svg += `<circle cx="${cx}" cy="${busYs[i]}" r="4.5" fill="${ST_COLOR[a.state]}" />`;
      });
    });
    if (trunkX != null) svg += line(trunkX, busYs[0], trunkX, busYs[busYs.length - 1], "var(--pt-mute)", { w: 3 });
  }
  block.insertAdjacentHTML("afterbegin", svgWrap(svg));
  const xs1 = laid.map((a) => a.x).concat([-170]), xs2 = laid.map((a) => a.x + a.w).concat([170]);
  return { g, el: block, lx1: Math.min(...xs1) - 44, lx2: Math.max(...xs2) + 10, h: Math.max(rootBottom, ...laid.map((a) => a.y + a.h)) + 10, areas: laid.length };
}

function renderOverview() {
  const list = [...groups.values()].filter((g) => g.eq.length || g.store.router_ip);
  world.innerHTML = "";
  if (!list.length) return empty("Nenhuma loja com equipamentos adotados.");
  const hub = list.find((g) => g.store.code === "001" || /matriz/i.test(g.store.name || "")) || list[0];
  list.sort((p, q) => (p === hub ? -1 : q === hub ? 1 : String(p.store.code).localeCompare(String(q.store.code))));
  const maxRowW = Math.max(700, Math.min(1300, stage.clientWidth - 80));
  const blocks = list.map((g) => storeBlock(g, maxRowW, true));
  // empacota as lojas lado a lado; a intranet vira um barramento acima de cada linha de lojas
  const GAP = 110, ROW_MAX = Math.max(2400, stage.clientWidth * 2), rows = [];
  let cur = [], curW = 0;
  blocks.forEach((b) => {
    const w = b.lx2 - b.lx1;
    if (cur.length && curW + GAP + w > ROW_MAX) { rows.push(cur); cur = []; curW = 0; }
    curW += (cur.length ? GAP : 0) + w; cur.push(b);
  });
  if (cur.length) rows.push(cur);
  let y = 0;
  rows.forEach((r) => {
    const rw = r.reduce((s, b) => s + (b.lx2 - b.lx1), 0) + GAP * (r.length - 1);
    let x = -rw / 2;
    r.forEach((b) => {
      b.X = Math.round(x - b.lx1); b.Y = y;
      b.el.style.left = b.X + "px"; b.el.style.top = b.Y + "px"; b.el.style.visibility = "";
      x += (b.lx2 - b.lx1) + GAP;
    });
    r.top = y; y += Math.max(...r.map((b) => b.h)) + 150;
  });
  let svg = "";
  if (document.getElementById("f-intranet").checked && blocks.length > 1) {
    const minX = Math.min(...blocks.map((b) => b.X + b.lx1));
    const trunkX = rows.length > 1 ? minX - 50 : null;
    const busYs = rows.map((r) => r.top - 46);
    rows.forEach((r, i) => {
      const xs = r.map((b) => b.X).concat(trunkX != null ? [trunkX] : []);
      svg += line(Math.min(...xs), busYs[i], Math.max(...xs), busYs[i], "var(--pt-brand)", { w: 4 });
      r.forEach((b) => {
        const st = b.g.rootState;
        svg += line(b.X, busYs[i], b.X, b.Y, ST_COLOR[st], { w: 4, dash: st === "down" ? "9 7" : (st === "off" ? "2 6" : "") });
        svg += `<circle cx="${b.X}" cy="${busYs[i]}" r="5" fill="${ST_COLOR[st]}" />`;
      });
    });
    if (trunkX != null) svg += line(trunkX, busYs[0], trunkX, busYs[busYs.length - 1], "var(--pt-brand)", { w: 4 });
    svg += `<text x="${Math.min(...rows[0].map((b) => b.X))}" y="${busYs[0] - 10}" fill="var(--pt-mute)" font-size="13">Intranet</text>`;
  }
  world.insertAdjacentHTML("afterbegin", svgWrap(svg));
  bounds = { x1: Math.min(...blocks.map((b) => b.X + b.lx1)) - 60, y1: -80,
             x2: Math.max(...blocks.map((b) => b.X + b.lx2)) + 10, y2: Math.max(...blocks.map((b) => b.Y + b.h)) };
  const tot = list.reduce((a, g) => a + g.t.total, 0), off = list.reduce((a, g) => a + g.t.offline, 0);
  crumb(`<span>Todas as lojas</span><span class="info">${list.length} lojas · ${tot} equipamentos${off ? ` · <b style="color:#f43f5e">${off} offline</b>` : ""} · clique no nome da loja para abrir só ela${DEMO ? " · <b>DEMONSTRAÇÃO</b>" : ""}</span>`);
}

function renderStore(g) {
  world.innerHTML = "";
  const b = storeBlock(g, Math.max(900, stage.clientWidth - 80), false);
  b.el.style.left = "0px"; b.el.style.top = "0px"; b.el.style.visibility = "";
  bounds = { x1: b.lx1, y1: -10, x2: b.lx2, y2: b.h };
  crumb(`<a data-go="">Todas as lojas</a><span class="sep">›</span><span>${esc(g.store.code)} — ${esc(g.store.name)}</span>` +
        `<span class="info">${b.areas} ${groupBy === "range" ? "faixas" : "setores"} · ${cntHtml(g.t)}${DEMO ? " · <b>DEMONSTRAÇÃO</b>" : ""}</span>`);
}

function crumb(html) { document.getElementById("mp-crumb").innerHTML = html; }
function empty(msg) {
  world.innerHTML = ""; bounds = null;
  const el = document.getElementById("mp-empty"); el.textContent = msg; el.hidden = false;
}

function render() {
  document.getElementById("mp-empty").hidden = true;
  if (!raw) return;
  groups = prep(raw);
  document.getElementById("f-store").value = storeSel == null ? "" : String(storeSel);
  if (storeSel == null) renderOverview();
  else {
    const g = groups.get(storeSel);
    if (!g) { storeSel = null; return render(); }
    renderStore(g);
  }
  if (needFit) { fit(); needFit = false; } else applyView();
}

/* ---------------------------------------------------------------- navegação (zoom / arrasto) */
function applyView() { world.style.transform = `translate(${Math.round(view.x)}px,${Math.round(view.y)}px) scale(${view.s})`; }
function fit() {
  if (!bounds) return;
  const W = stage.clientWidth, H = stage.clientHeight, bw = bounds.x2 - bounds.x1, bh = bounds.y2 - bounds.y1;
  // nunca encolhe a ponto de ficar ilegível: se não couber, mostra o topo (roteador) e o resto se arrasta
  const minS = storeSel == null ? 0.5 : 0.7;
  const s = Math.max(minS, Math.min(1, (W - 60) / bw, (H - 60) / bh));
  const x = bw * s <= W - 40 ? W / 2 - (bounds.x1 + bw / 2) * s : 30 - bounds.x1 * s;
  const y = bh * s <= H - 40 ? H / 2 - (bounds.y1 + bh / 2) * s : 24 - bounds.y1 * s;
  view = { s, x, y };
  applyView();
}
function zoomAt(mx, my, f) {
  const ns = Math.max(0.15, Math.min(2.5, view.s * f));
  view.x = mx - (mx - view.x) * (ns / view.s); view.y = my - (my - view.y) * (ns / view.s); view.s = ns;
  applyView();
}
let drag = null, moved = false;
stage.addEventListener("pointerdown", (ev) => {
  if (ev.button !== 0 || ev.target.closest(".mp-zoom")) return;
  drag = { x: ev.clientX, y: ev.clientY, vx: view.x, vy: view.y }; moved = false;
});
window.addEventListener("pointermove", (ev) => {
  if (!drag) return;
  const dx = ev.clientX - drag.x, dy = ev.clientY - drag.y;
  if (!moved && Math.abs(dx) + Math.abs(dy) < 5) return;
  moved = true; stage.classList.add("dragging");
  view.x = drag.vx + dx; view.y = drag.vy + dy; applyView();
});
window.addEventListener("pointerup", () => { drag = null; stage.classList.remove("dragging"); });
stage.addEventListener("wheel", (ev) => {
  ev.preventDefault();
  const r = stage.getBoundingClientRect();
  zoomAt(ev.clientX - r.left, ev.clientY - r.top, Math.exp(-ev.deltaY * 0.0015));
}, { passive: false });
document.getElementById("z-in").addEventListener("click", () => zoomAt(stage.clientWidth / 2, stage.clientHeight / 2, 1.25));
document.getElementById("z-out").addEventListener("click", () => zoomAt(stage.clientWidth / 2, stage.clientHeight / 2, 0.8));
document.getElementById("btn-fit").addEventListener("click", fit);

/* ---------------------------------------------------------------- cliques */
function goStore(id) { location.hash = id == null || id === "" ? "" : "loja=" + id; }
function readHash() {
  const m = /loja=([^&]+)/.exec(location.hash);
  if (!m) return null;
  return m[1] === "none" ? "none" : (Number(m[1]) || null);
}
window.addEventListener("hashchange", () => { storeSel = readHash(); needFit = true; showAll.clear(); render(); });
document.getElementById("mp-crumb").addEventListener("click", (ev) => { if (ev.target.closest("[data-go]")) goStore(null); });
document.getElementById("f-store").addEventListener("change", (ev) => goStore(ev.target.value));

world.addEventListener("click", (ev) => {
  if (moved) return;
  const st = ev.target.closest("[data-store]");
  if (st) return goStore(st.dataset.store);
  const more = ev.target.closest("[data-more]");
  if (more) { showAll.add(more.dataset.more); return render(); }
  const ah = ev.target.closest("[data-area]");
  if (ah) {
    const v = ah.dataset.area;
    if (collapsed.has(v)) collapsed.delete(v); else collapsed.add(v);
    persistCollapsed(); return render();
  }
  const d = ev.target.closest("[data-eq]");
  if (d) devMenu(Number(d.dataset.eq), { x: ev.clientX, y: ev.clientY });
});
world.addEventListener("dblclick", (ev) => {
  const d = ev.target.closest("[data-eq]");
  if (!d || DEMO) return;
  PT.menu.close && PT.menu.close();
  PT.equipModal.open({ mode: "edit", id: Number(d.dataset.eq), onSaved: load });
});
/* Botão direito em qualquer lugar do mapa: adicionar equipamento/roteador/loja/setor já com o contexto
   (loja do bloco, faixa de IP ou setor da área) e as ações da área. */
function canEditEq() { return !!(PT.session.user && PT.session.user.permissions.edit_equipment) && !DEMO; }
function ipPrefix(cidr) {
  const p = String(cidr || "").split("/")[0].split(".");
  return p.length === 4 ? p.slice(0, 3).join(".") + "." : "";
}
function newEquipment(preset) { PT.equipModal.open({ mode: "create", preset, onSaved: load }); }
stage.addEventListener("contextmenu", (ev) => {
  if (ev.target.closest(".mp-zoom")) return;
  ev.preventDefault();
  const at = { x: ev.clientX, y: ev.clientY };
  const d = ev.target.closest("[data-eq]");
  if (d) return devMenu(Number(d.dataset.eq), at);
  const areaEl = ev.target.closest(".mp-area");
  const blockEl = ev.target.closest("[data-sid]");
  const sidTxt = blockEl ? blockEl.dataset.sid : (storeSel != null ? String(storeSel) : "");
  const sid = sidTxt && sidTxt !== "none" ? Number(sidTxt) : null;
  const g = sid != null ? groups.get(sid) : null;
  const preset = sid ? { store_id: sid } : {};
  let where = g ? (g.store.code + " — " + g.store.name) : "";
  if (areaEl) {
    if (areaEl.dataset.cidr) { preset.ip_address = ipPrefix(areaEl.dataset.cidr); where += " · faixa " + areaEl.dataset.cidr; }
    if (areaEl.dataset.sector) { preset.sector_name = areaEl.dataset.sector; where += " · setor " + areaEl.dataset.sector; }
  }
  const ok = canEditEq(), why = DEMO ? "Indisponível na demonstração" : (ok ? "" : "Sem permissão para editar");
  const items = [{ header: areaEl ? "Nesta área" : (g ? "Nesta loja" : "Mapa"), sub: where || "Todas as lojas" },
    { label: areaEl ? "Adicionar equipamento nesta área" : (g ? "Adicionar equipamento nesta loja" : "Adicionar equipamento"),
      icon: "fa-plus", disabled: !ok, title: why, run: () => newEquipment({ ...preset }) },
    { label: "Adicionar roteador/UTM", icon: "fa-shield-halved", disabled: !ok, title: why,
      run: () => newEquipment({ store_id: preset.store_id, kind: "router" }) },
    { separator: true },
    { label: "Nova loja…", icon: "fa-store", disabled: !ok, title: why, run: newStore },
    { label: "Novo setor…", icon: "fa-people-group", disabled: !ok, title: why, run: newSector }];
  if (areaEl) {
    const h = areaEl.querySelector("[data-area]"), v = h.dataset.area, rid = Number(h.dataset.router);
    items.push({ separator: true },
      { label: collapsed.has(v) ? "Expandir área" : "Recolher área", icon: collapsed.has(v) ? "fa-expand" : "fa-compress",
        run: () => { if (collapsed.has(v)) collapsed.delete(v); else collapsed.add(v); persistCollapsed(); render(); } },
      { label: "Editar faixas do roteador", icon: "fa-pen", disabled: !rid || !ok, run: () => PT.equipModal.open({ mode: "edit", id: rid, onSaved: load }) });
  }
  items.push({ separator: true }, { label: "Centralizar", icon: "fa-crosshairs", run: fit });
  if (storeSel != null) items.push({ label: "Voltar para todas as lojas", icon: "fa-arrow-left", run: () => goStore(null) });
  else if (sid) items.push({ label: "Abrir só esta loja", icon: "fa-up-right-from-square", run: () => goStore(sid) });
  PT.menu.open(at, items);
});

/* formulário simples (nova loja / novo setor) no padrão de modal do Parque */
function formModal(title, fields, onSubmit) {
  let el = document.getElementById("mp-form-modal");
  if (!el) { el = document.createElement("div"); el.className = "pt-modal-overlay"; el.id = "mp-form-modal"; document.body.appendChild(el); }
  el.innerHTML = `<div class="pt-modal"><div class="pt-modal__head"><h3>${esc(title)}</h3>` +
    `<button type="button" class="pt-icon-btn" data-x><i class="fa-solid fa-xmark"></i></button></div><form><div class="pt-modal__body">` +
    fields.map((f) => `<div class="pt-field"><label class="pt-label">${esc(f.label)}</label><input class="pt-input" name="${f.name}"` +
      `${f.required ? " required" : ""} maxlength="${f.max || 100}" placeholder="${esc(f.ph || "")}">` +
      (f.help ? `<div class="pt-field-help">${esc(f.help)}</div>` : "") + `</div>`).join("") +
    `</div><div class="pt-modal__foot"><button type="button" class="pt-btn pt-btn--ghost" data-x>Cancelar</button>` +
    `<button type="submit" class="pt-btn pt-btn--brand"><i class="fa-solid fa-check"></i> Salvar</button></div></form></div>`;
  el.classList.add("open");
  el.querySelectorAll("[data-x]").forEach((b) => { b.onclick = () => el.classList.remove("open"); });
  const form = el.querySelector("form");
  form.onsubmit = async (ev) => {
    ev.preventDefault();
    const vals = Object.fromEntries(new FormData(form));
    try { await onSubmit(vals); el.classList.remove("open"); load(); }
    catch (err) { PT.toast(PT.errMsg(err), "error"); }
  };
  setTimeout(() => { const i = form.querySelector("input"); if (i) i.focus(); }, 50);
}
function newStore() {
  formModal("Nova loja", [
    { name: "code", label: "Nº da loja *", required: true, max: 20, ph: "Ex.: 008" },
    { name: "name", label: "Nome *", required: true, max: 100, ph: "Ex.: Porto Seguro" },
    { name: "router_ip", label: "IP do roteador/UTM *", required: true, max: 45, ph: "Ex.: 192.168.108.1", help: "Endereço da loja na intranet" },
  ], async (v) => { await PT.post("/api/stores", v); PT.toast("Loja cadastrada.", "success"); });
}
function newSector() {
  formModal("Novo setor", [
    { name: "name", label: "Nome *", required: true, max: 80, ph: "Ex.: Financeiro" },
    { name: "code", label: "Sigla", max: 10, ph: "Ex.: FIN" },
  ], async (v) => { await PT.post("/api/sectors", { name: v.name, code: v.code || null }); PT.toast("Setor cadastrado.", "success"); });
}

async function devMenu(id, at) {
  if (DEMO) { PT.toast("Equipamento de demonstração: sem ações."); return; }
  let eq;
  try { eq = await PT.get("/api/equipment/" + id); } catch (err) { PT.toast(PT.errMsg(err), "error"); return; }
  const canEdit = !!(PT.session.user && PT.session.user.permissions.edit_equipment);
  PT.menu.open(at, [{ header: eq.hostname, sub: eq.ip_address || "sem IP" }, ...PT.remote.menuItems(eq), { separator: true },
    { label: "Testar ping", icon: "fa-bolt", disabled: !eq.ip_address, run: async () => { if (await PT.pingEquipment(id)) load(); } },
    { label: "Editar equipamento", icon: "fa-pen", disabled: !canEdit, title: canEdit ? "" : "Sem permissão para editar",
      run: () => PT.equipModal.open({ mode: "edit", id, onSaved: load }) },
    { label: "Adicionar equipamento ligado a este", icon: "fa-plus", disabled: !canEdit,
      run: () => newEquipment({ store_id: eq.store_id, parent_id: id, sector_name: eq.sector_name || "" }) }]);
}

/* ---------------------------------------------------------------- filtros */
function applyGroupBtns() {
  document.querySelectorAll("[data-group-by]").forEach((b) => {
    const on = b.dataset.groupBy === groupBy;
    b.classList.toggle("pt-btn--brand", on); b.classList.toggle("pt-btn--ghost", !on);
    b.setAttribute("aria-pressed", on ? "true" : "false");
  });
}
document.querySelectorAll("[data-group-by]").forEach((b) => b.addEventListener("click", () => {
  groupBy = b.dataset.groupBy;
  try { localStorage.setItem("pt_map2_group", groupBy); } catch (e) {}
  applyGroupBtns(); needFit = true; render();
}));
let searchTimer = null;
document.getElementById("f-search").addEventListener("input", (ev) => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { query = ev.target.value.trim().toLowerCase(); render(); }, 200);
});
document.getElementById("f-problems").addEventListener("change", (ev) => { onlyProblems = ev.target.checked; render(); });
document.getElementById("f-intranet").addEventListener("change", render);
function setAllAreas(fold) {
  const list = storeSel == null ? [...groups.values()] : [groups.get(storeSel)].filter(Boolean);
  list.forEach((g) => buildAreas(g).forEach((a) => {
    const v = String(g.store.id) + ":" + groupBy + ":" + a.id;
    if (fold) collapsed.add(v); else collapsed.delete(v);
  }));
  persistCollapsed(); needFit = true; render();
}
document.getElementById("btn-collapse").addEventListener("click", () => setAllAreas(true));
document.getElementById("btn-expand").addEventListener("click", () => setAllAreas(false));

/* ---------------------------------------------------------------- carga */
function demoData() {
  let seed = 7;
  const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
  const sectors = [["FIN", "Financeiro"], ["COM", "Comercial"], ["T.I", "Tecnologia"], ["RH", "Recursos Humanos"], ["FRENT", "Frente de caixa"],
                   ["CPD", "CPD"], ["MNT", "Manutenção"], ["AMX", "Almoxarifado"]].map((s, i) => ({ id: i + 1, code: s[0], name: s[1] }));
  const specs = [["001", "Matriz", 90], ["004", "CENTRO", 160], ["002", "Loja Praia", 45], ["007", "Loja Leste", 30], ["005", "Loja Norte", 22], ["006", "C.V", 12]];
  const labels = ["Administrativo", "Frente de loja", "CFTV", "Servidores e rede"];
  const kinds = ["desktop", "desktop", "desktop", "pdv", "pdv", "printer", "notebook", "camera", "camera", "voip", "server", "coletor"];
  const stores = [], equipment = [], ranges = [], intranet = [];
  let id = 1000, rid = 1;
  specs.forEach(([code, name, n], si) => {
    const sid = si + 1, rootStatus = si === 4 ? "offline" : "online";
    stores.push({ id: sid, code, name, router_ip: `10.${sid}.0.1`, router_status: rootStatus });
    const root = { id: id++, hostname: "fw-" + code, kind: "router", ip_address: `10.${sid}.0.1`, status: rootStatus, store_id: sid, parent_id: null };
    equipment.push(root); intranet.push({ store_id: sid, node: root.id, label: root.hostname, status: rootStatus });
    const mine = [];
    for (let k = 0; k < (n > 60 ? 4 : 2); k++) {
      const rg = { id: rid++, router_id: root.id, store_id: sid, cidr: `10.${sid}.${k * 10 + 10}.0/24`, label: labels[k] };
      ranges.push(rg); mine.push(rg);
    }
    for (let j = 0; j < n; j++) {
      const kind = kinds[Math.floor(rnd() * kinds.length)], rg = mine[Math.floor(rnd() * mine.length)], x = rnd();
      const status = rootStatus === "offline" ? "offline" : (x < 0.07 ? "offline" : (x < 0.11 ? "inactive" : "online"));
      const sec = sectors[Math.floor(rnd() * sectors.length)];
      equipment.push({ id: id++, hostname: kind.slice(0, 3).toUpperCase() + "-" + code + "-" + String(j + 1).padStart(3, "0"), kind,
        ip_address: rg.cidr.replace("0/24", String(j + 10)), status, store_id: sid, parent_id: null, range_id: rg.id,
        sector_id: sec.id, sector_code: sec.code, sector_name: sec.name, owner_name: "", latency_ms: status === "online" ? Math.round(rnd() * 30) : null });
    }
  });
  return { stores, equipment, ranges, intranet, sectors };
}

async function load() {
  try {
    raw = DEMO ? demoData() : await PT.get("/api/map");
    const sel = document.getElementById("f-store");
    const list = (raw.stores || []).map((s) => `<option value="${s.id}">${esc(s.code)} — ${esc(s.name)}</option>`).join("") +
                 ((raw.equipment || []).some((e) => e.store_id == null) ? '<option value="none">Sem loja</option>' : "");
    if (sel.dataset.filled !== list) { sel.innerHTML = '<option value="">Todas as lojas (visão geral)</option>' + list; sel.dataset.filled = list; }
    render();
    document.getElementById("mp-updated").textContent = "Atualizado às " + new Date().toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
}

storeSel = readHash();
applyGroupBtns();
document.addEventListener("pt:ready", load);
document.addEventListener("pt:changed", load);
let resizeTimer = null;
window.addEventListener("resize", () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => { needFit = true; render(); }, 250); });
setInterval(() => { if (!DEMO && document.visibilityState === "visible" && !drag) load(); }, 60000);
</script>
<?php
parque_render_shell_end();
parque_page_foot();
