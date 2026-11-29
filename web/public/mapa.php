<?php
require_once __DIR__ . '/../src/bootstrap.php';
require_once __DIR__ . '/../src/nav.php';
parque_page_head('Visualização · Mapa Topológico', ['head_extra' => '<script src="https://unpkg.com/vis-network@9.1.9/standalone/umd/vis-network.min.js"></script>']);
parque_render_shell_start('mapa.php');
parque_render_topbar('Visualização · Mapa Topológico', 'Por loja (roteador/UTM → faixas → equipamentos) ou por setor (uma árvore por sigla: FIN, COM...)');
?>
<div style="display:flex;gap:10px;margin-bottom:10px;flex-wrap:wrap;align-items:center;">
  <div class="pt-btn-group" role="group" aria-label="Agrupar o mapa">
    <button type="button" class="pt-btn pt-btn--ghost" data-group-by="store" title="Uma árvore por loja: loja → roteador/UTM → faixas e equipamentos"><i class="fa-solid fa-store"></i> Por loja</button>
    <button type="button" class="pt-btn pt-btn--ghost" data-group-by="sector" title="Uma árvore por setor (ex.: FIN, COM), com os equipamentos de cada loja em coluna"><i class="fa-solid fa-people-group"></i> Por setor</button>
  </div>
  <select class="pt-select" id="f-store" style="max-width:260px;"><option value="">Todas as lojas</option></select>
  <select class="pt-select" id="f-sector" style="max-width:240px;" hidden><option value="">Todos os setores</option></select>
  <label id="f-intranet-box" style="display:flex;align-items:center;gap:6px;font-size:13px;"><input type="checkbox" id="f-intranet" checked> Intranet entre roteadores</label>
  <div class="pt-btn-group" role="group" aria-label="Auto arrumação do mapa">
    <button type="button" class="pt-btn pt-btn--ghost" data-layout="vertical" title="Cada loja com o roteador/UTM logo abaixo e os equipamentos embaixo dele"><i class="fa-solid fa-sitemap"></i> Árvore vertical</button>
    <button type="button" class="pt-btn pt-btn--ghost" data-layout="horizontal" title="Mesma árvore, da esquerda para a direita (bom para muitos equipamentos por loja)"><i class="fa-solid fa-sitemap fa-rotate-270"></i> Árvore horizontal</button>
    <button type="button" class="pt-btn pt-btn--ghost" data-layout="grid" title="Árvores (lojas ou setores) distribuídas em linhas e colunas (bom para muitas)"><i class="fa-solid fa-table-cells-large"></i> Grade</button>
  </div>
  <button class="pt-btn pt-btn--ghost" id="btn-fit" title="Enquadrar tudo na tela"><i class="fa-solid fa-crosshairs"></i> Centralizar</button>
  <div class="pt-btn-group" role="group" aria-label="Recolher equipamentos">
    <button type="button" class="pt-btn pt-btn--ghost" id="btn-collapse" title="Esconde os equipamentos pendurados em servidores e outros equipamentos (os roteadores/UTM continuam abertos)"><i class="fa-solid fa-compress"></i> Recolher todos</button>
    <button type="button" class="pt-btn pt-btn--ghost" id="btn-expand" title="Mostra todos os equipamentos"><i class="fa-solid fa-expand"></i> Expandir todos</button>
  </div>
</div>
<div style="display:flex;gap:14px;font-size:12px;flex-wrap:wrap;margin-bottom:10px;" class="pt-muted">
  <span><i class="fa-solid fa-circle" style="color:var(--pt-ok);font-size:9px;"></i> Online</span>
  <span><i class="fa-solid fa-circle" style="color:var(--pt-bad);font-size:9px;"></i> Offline</span>
  <span><i class="fa-solid fa-circle" style="color:#64748b;font-size:9px;"></i> Inativo (10+ dias desligado)</span>
  <span><i class="fa-solid fa-diamond" style="color:#c084fc;font-size:10px;"></i> Roteador / UTM</span>
  <span><i class="fa-solid fa-diamond" style="color:#f472b6;font-size:10px;"></i> Faixa de IP do roteador (anel <b style="color:#f59e0b;">âmbar</b>: parte offline · <b style="color:#f43f5e;">vermelho</b>: nenhum responde)</span>
  <span><i class="fa-solid fa-grip-lines-vertical" style="color:#a78bfa;font-size:10px;"></i> Faixas, servidores e setores: equipamentos em coluna, por ordem de IP</span>
  <span><span style="display:inline-block;width:18px;border-top:3px solid #22c55e;vertical-align:middle;"></span> Intranet comunicando</span>
  <span><span style="display:inline-block;width:18px;border-top:3px dashed #f43f5e;vertical-align:middle;"></span> Intranet sem comunicação</span>
  <span><i class="fa-regular fa-circle" style="color:var(--pt-brand);font-size:10px;-webkit-text-stroke:2px var(--pt-brand);"></i> Recolhido (▸ nº de ocultos)</span>
  <span style="margin-left:auto;">Clique recolhe/expande · botão direito: conectar, ping e editar · duplo clique edita</span>
</div>
<div class="pt-card" style="padding:0;overflow:hidden;">
  <div id="network" style="height:70vh;min-height:440px;"></div>
</div>
<script src="<?= h(url('/assets/js/equip.js')) ?>"></script>
<script src="<?= h(url('/assets/js/remote.js')) ?>"></script>
<script>
let network = null;
const nodes = new vis.DataSet([]), edges = new vis.DataSet([]);
let lastIds = "", forceArrange = true, keepView = false;

// ---------------------------------------------------------------- auto arrumação
// O posicionamento é calculado aqui (não pelo vis-network): cada loja é uma árvore
// loja -> roteador/UTM raiz (logo abaixo, centralizado) -> equipamentos. As linhas da
// intranet são só desenhadas e não puxam os roteadores para fora da sua loja.
const LAYOUTS = {
  vertical:   { sib: 190, lvl: 135, gap: 90,  horizontal: false, grid: false },
  horizontal: { sib: 64,  lvl: 260, gap: 50,  horizontal: true,  grid: false },
  grid:       { sib: 190, lvl: 135, gap: 120, horizontal: false, grid: true },
};
const PER_ROW = 5;         // no topo do mapa, no máximo 5 árvores (lojas/setores) por linha
const WRAP = 6;            // mais de 6 "folhas" sob o mesmo pai: quebra em linhas (grade compacta)
const LINE_STEP = 0.75;    // faixa de IP: equipamentos um abaixo do outro (fração do nível)
const KIND_ORDER = { router: 0, range: 1, group: 1, server: 2 };
const isRange = (id) => String(id).startsWith("range-");
const RANGE_COLOR = "#f472b6";     // faixa de IP: rosa, cor exclusiva dela no mapa
const isBranch = (id) => /^(range|sg)-/.test(String(id));          // faixa de IP ou loja dentro de um setor
const isRoot = (id) => /^(store|sector)-/.test(String(id));         // caixa que abre uma árvore (loja ou setor)
const ipNum = (ip) => (ip || "").split(".").reduce((n, p) => n * 256 + (parseInt(p, 10) || 0), 0);

/** Faixas de IP dos roteadores viram itens do mapa ("range-<id>"), com os equipamentos da faixa pendurados nelas. */
function withRanges(data) {
  const ranges = (data.ranges || []).map((r) => ({
    id: "range-" + r.id, kind: "range", hostname: r.cidr, label: r.label, router_id: r.router_id, store_id: r.store_id,
    map_parent: r.map_parent, status: null, ip_address: null, equipment_count: r.equipment_count, cidr: r.cidr,
  }));
  const roots = data.stores.map((s) => ({ id: "store-" + s.id, kind: "store", store: s }));
  const equipment = [...data.equipment, ...ranges].map((e) => ({ ...e, root: "store-" + e.store_id }));
  return { ...data, equipment, roots };
}

const sectorTag = (s) => s.code ? s.code : s.name;

/** Agrupar por setor: uma árvore por setor (sigla, ex.: FIN, COM). Vendo todas as lojas, cada loja vira um
 *  ramo do setor ("sg-<setor>-<loja>"); o pai de um equipamento só é mantido se for do mesmo setor e loja,
 *  senão ele fica direto no ramo. Os equipamentos ficam em coluna, por IP, como nas faixas dos roteadores. */
function bySector(data, sectorFilter) {
  const multiStore = !document.getElementById("f-store").value;
  const storeById = new Map(data.stores.map((s) => [s.id, s]));
  const byId = new Map(data.equipment.map((e) => [e.id, e]));
  const secOf = (e) => e.sector_id || 0;
  const list = data.equipment.filter((e) => !sectorFilter || String(secOf(e)) === sectorFilter);
  const used = new Set(list.map(secOf));
  const roots = (data.sectors || []).filter((s) => used.has(s.id)).map((s) => ({ id: "sector-" + s.id, kind: "sector", sector: s }));
  if (used.has(0)) roots.push({ id: "sector-0", kind: "sector", sector: { id: 0, name: "Sem setor", code: null } });
  const groups = new Map();
  const equipment = list.map((e) => {
    const root = "sector-" + secOf(e);
    let top = root;
    if (multiStore) {
      const gid = "sg-" + secOf(e) + "-" + (e.store_id || 0);
      if (!groups.has(gid)) {
        const st = storeById.get(e.store_id);
        groups.set(gid, { id: gid, kind: "group", hostname: st ? st.code + " · " + st.name : "Sem loja", store_id: e.store_id,
                          map_parent: root, root, status: null, ip_address: null });
      }
      top = gid;
    }
    const cand = byId.get(e.parent_id != null ? e.parent_id : e.map_parent);
    const keep = cand && cand.id !== e.id && secOf(cand) === secOf(e) && cand.store_id === e.store_id;
    return { ...e, map_parent: keep ? cand.id : top, root: top };
  });
  return { ...data, equipment: [...equipment, ...groups.values()], roots, ranges: [] };
}

let layoutMode = "vertical";
try { layoutMode = localStorage.getItem("pt_map_layout") || "vertical"; } catch (e) {}
if (!LAYOUTS[layoutMode]) layoutMode = "vertical";
let groupBy = "store";
try { groupBy = localStorage.getItem("pt_map_group") === "sector" ? "sector" : "store"; } catch (e) {}

/** Pai de cada equipamento no mapa -> lista de filhos (pai inexistente = a caixa da loja). */
function buildKids(data) {
  const ids = new Set(data.equipment.map((e) => e.id));
  const kids = new Map();
  const addKid = (parent, child) => { if (!kids.has(parent)) kids.set(parent, []); kids.get(parent).push(child); };
  [...data.equipment]
    .sort((a, b) => ((KIND_ORDER[a.kind] ?? 2) - (KIND_ORDER[b.kind] ?? 2)) || a.hostname.localeCompare(b.hostname, "pt-BR"))
    .forEach((e) => addKid((e.map_parent && ids.has(e.map_parent)) ? e.map_parent : (e.root || "store-" + e.store_id), e.id));
  // nos pais "em coluna" (faixa de IP, servidor, loja dentro do setor...) a ordem é a do IP (192.168.30.2, .3, .10...)
  const byId = new Map(data.equipment.map((e) => [e.id, e]));
  kids.forEach((list, parent) => {
    if (columnParent(parent, byId)) list.sort((a, b) => (isBranch(a) - isBranch(b)) || (ipNum(byId.get(a).ip_address) - ipNum(byId.get(b).ip_address)));
  });
  return kids;
}

/** Pais cujos filhos ficam em coluna (layout da faixa de IP): tudo, menos as caixas raiz e os roteadores/UTM
 *  (o roteador abre os ramos lado a lado: faixas, servidores...). */
function columnParent(id, byId) {
  if (isRoot(id)) return false;
  if (isBranch(id)) return true;
  const e = byId.get(id);
  return !!e && e.kind !== "router";
}

/** Todos os descendentes de `id` (filhos, netos...), protegido contra ciclos de "pai no mapa". */
function descendants(kids, id) {
  const out = [], seen = new Set([id]), stack = [...(kids.get(id) || [])];
  while (stack.length) {
    const c = stack.pop();
    if (seen.has(c)) continue;
    seen.add(c); out.push(c);
    stack.push(...(kids.get(c) || []));
  }
  return out;
}

// ---------------------------------------------------------------- recolher / expandir
// Um clique num equipamento que tem outros pendurados (servidor, roteador/UTM...) esconde ou mostra
// toda a sua subárvore. O nó recolhido mostra quantos estão ocultos e fica com borda vermelha se algum
// deles estiver offline. A escolha fica salva no navegador.
let collapsed = new Set();
try { collapsed = new Set(JSON.parse(localStorage.getItem("pt_map_collapsed") || "[]").map(String)); } catch (e) {}
const isCollapsed = (id) => collapsed.has(String(id));
function saveCollapsed() {
  try { localStorage.setItem("pt_map_collapsed", JSON.stringify([...collapsed])); } catch (e) {}
}
let lastKids = new Map();     // árvore do último load (para o clique saber quem tem filhos)

function computeLayout(data, mode) {
  const cfg = LAYOUTS[mode];
  const kids = buildKids(data);
  const byId = new Map(data.equipment.map((e) => [e.id, e]));

  const children = (id) => isCollapsed(id) ? [] : (kids.get(id) || []);
  const isLeaf = (id) => children(id).length === 0;
  const wrapCols = (id) => (children(id).length > WRAP && children(id).every(isLeaf)) ? WRAP : 0;
  // faixa de IP, servidor e demais equipamentos com dependentes: os filhos sem dependentes ficam em coluna
  // logo abaixo (por ordem de IP); quem tem dependentes abre o próprio ramo ao lado da coluna
  const linear = (id) => columnParent(id, byId) && children(id).length > 0;
  const width = new Map();

  function measure(id, seen) {
    if (seen.has(id)) return cfg.sib;
    seen.add(id);
    const ch = children(id), cols = wrapCols(id);
    const w = !ch.length ? (isBranch(id) ? cfg.sib * 1.25 : cfg.sib)
      : linear(id) ? Math.max(cfg.sib * 1.25, (ch.some(isLeaf) ? cfg.sib * 1.25 : 0) + ch.filter((c) => !isLeaf(c)).reduce((s, c) => s + measure(c, seen), 0))
      : cols ? cols * cfg.sib : Math.max(cfg.sib, ch.reduce((s, c) => s + measure(c, seen), 0));
    width.set(id, w);
    return w;
  }

  const pos = new Map();
  /** posiciona a subárvore a partir de `left` (moldura vertical) e devolve o y mais baixo usado */
  function place(id, left, y, seen) {
    if (seen.has(id)) return y;
    seen.add(id);
    const w = width.get(id) || cfg.sib, ch = children(id), cols = wrapCols(id);
    let bottom = y;
    if (!ch.length) { pos.set(id, { x: left + w / 2, y }); return y; }
    if (linear(id)) {
      const leaves = ch.filter(isLeaf), branches = ch.filter((c) => !isLeaf(c));
      const colX = left + cfg.sib * 1.25 / 2;
      leaves.forEach((c, i) => {
        const cy = y + cfg.lvl * (isRange(id) ? 1.05 : 0.7) + i * cfg.lvl * LINE_STEP;   // a faixa tem 3 linhas de texto embaixo
        pos.set(c, { x: colX, y: cy });
        seen.add(c);
        bottom = Math.max(bottom, cy);
      });
      let cursor = left + (leaves.length ? cfg.sib * 1.25 : 0);
      branches.forEach((c) => { bottom = Math.max(bottom, place(c, cursor, y + cfg.lvl, seen)); cursor += width.get(c) || cfg.sib; });
      pos.set(id, { x: leaves.length ? colX : (pos.get(branches[0]).x + pos.get(branches[branches.length - 1]).x) / 2, y });
      return bottom;
    }
    if (cols) {
      const x0 = left + (w - cols * cfg.sib) / 2 + cfg.sib / 2;
      ch.forEach((c, i) => {
        const cy = y + cfg.lvl + Math.floor(i / cols) * cfg.lvl * 0.6;
        pos.set(c, { x: x0 + (i % cols) * cfg.sib, y: cy });
        seen.add(c);
        bottom = Math.max(bottom, cy);
      });
      pos.set(id, { x: left + w / 2, y });
      return bottom;
    }
    let cursor = left;
    ch.forEach((c) => { bottom = Math.max(bottom, place(c, cursor, y + cfg.lvl, seen)); cursor += width.get(c) || cfg.sib; });
    pos.set(id, { x: (pos.get(ch[0]).x + pos.get(ch[ch.length - 1]).x) / 2, y });    // pai centralizado sobre os filhos
    return bottom;
  }

  // uma árvore por loja (ordem do cadastro: nº da loja) ou por setor (ordem da sigla)
  const trees = data.roots.map((r) => {
    const root = r.id;
    const w = measure(root, new Set());
    pos.clear();
    const bottom = place(root, 0, 0, new Set());
    return { w, h: bottom, local: new Map(pos) };     // posições locais (a loja começa em x=0, y=0)
  });
  pos.clear();

  // distribui as árvores lado a lado, no máximo PER_ROW (5) por linha no topo; as demais descem para
  // novas linhas. Na grade, a linha também quebra antes se ficar larga demais
  let rowLimit = Infinity;
  if (cfg.grid) {
    const area = trees.reduce((s, t) => s + t.w * (t.h + cfg.lvl), 0);
    rowLimit = Math.max(cfg.sib * 6, Math.sqrt(area) * 1.6);
  }
  let x = 0, y = 0, rowH = 0, inRow = 0;
  trees.forEach((t) => {
    if (x > 0 && (inRow >= PER_ROW || x + t.w > rowLimit)) { x = 0; y += rowH + cfg.lvl + cfg.gap; rowH = 0; inRow = 0; }
    t.local.forEach((p, k) => pos.set(k, { x: p.x + x, y: p.y + y }));
    x += t.w + cfg.gap;
    rowH = Math.max(rowH, t.h);
    inRow++;
  });

  // equipamento cuja loja não está no mapa (ex.: loja desativada): fileira separada embaixo
  // (os escondidos dentro de um nó recolhido não entram: ficam sem posição até expandir)
  const hidden = new Set();
  collapsed.forEach((c) => {
    const id = data.equipment.find((e) => String(e.id) === c)?.id;
    if (id !== undefined) descendants(kids, id).forEach((d) => hidden.add(d));
  });
  let maxY = 0;
  pos.forEach((p) => { maxY = Math.max(maxY, p.y); });
  let orphanX = 0;
  data.equipment.forEach((e) => { if (!pos.has(e.id) && !hidden.has(e.id)) { pos.set(e.id, { x: orphanX, y: maxY + cfg.lvl * 1.5 }); orphanX += cfg.sib; } });

  if (cfg.horizontal) pos.forEach((p, k) => pos.set(k, { x: p.y, y: p.x }));   // árvore deitada: raiz à esquerda
  return pos;
}

function applyEdgeStyle() {
  const dir = LAYOUTS[layoutMode].horizontal ? "horizontal" : "vertical";
  network.setOptions({ edges: { smooth: { type: "cubicBezier", forceDirection: dir, roundness: 0.4 } } });
  document.querySelectorAll("[data-layout]").forEach((b) => {
    const on = b.dataset.layout === layoutMode;
    b.classList.toggle("pt-btn--brand", on);
    b.classList.toggle("pt-btn--ghost", !on);
    b.setAttribute("aria-pressed", on ? "true" : "false");
  });
}

// ---------------------------------------------------------------- qualidade em qualquer zoom
// No canvas tudo cresce/encolhe junto com o zoom: de longe os rótulos viram borrões, de perto ficam
// enormes. Aqui o tamanho em pixels NA TELA é mantido dentro de uma faixa legível (divide-se pelo
// zoom), e de longe os rótulos menos importantes somem (nível de detalhe): equipamentos -> roteadores.
const ZOOM_MIN = 0.06, ZOOM_MAX = 4;
const STYLE = {                 // tamanho desejado na tela (px) e faixa de zoom em que ele fica constante
  store:  { font: 14, node: 0,  min: 0.35, max: 1.6, hideBelow: 0 },
  sector: { font: 14, node: 0,  min: 0.35, max: 1.6, hideBelow: 0 },
  group:  { font: 12, node: 0,  min: 0.5,  max: 1.6, hideBelow: 0.3 },
  router: { font: 13, node: 17, min: 0.55, max: 1.6, hideBelow: 0.3 },
  range:  { font: 12, node: 15, min: 0.55, max: 1.6, hideBelow: 0.3 },
  server: { font: 12, node: 15, min: 0.6,  max: 1.6, hideBelow: 0.45 },
  equip:  { font: 12, node: 11, min: 0.6,  max: 1.6, hideBelow: 0.45 },
};
const EDGE_PX = { tree: 1.4, intranet: 2.6 };
const FONT_FACE = '-apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif';
let lastStyledScale = null;

function themeColor(name, fallback) {
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return v || fallback;
}
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

/** Mistura duas cores #rgb/#rrggbb (t=0 -> a, t=1 -> b). Cor em outro formato: devolve `a`. */
function mixColor(a, b, t) {
  const parse = (c) => {
    let h = String(c).trim().replace("#", "");
    if (h.length === 3) h = h.split("").map((x) => x + x).join("");
    return /^[0-9a-f]{6}$/i.test(h) ? [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)) : null;
  };
  const pa = parse(a), pb = parse(b);
  if (!pa || !pb) return a;
  return "#" + pa.map((v, i) => Math.round(v + (pb[i] - v) * t).toString(16).padStart(2, "0")).join("");
}

// Contraste dos rótulos: o texto puro do tema (quase branco no tema escuro) com contorno escuro
// ofuscava. Cada nível puxa a cor do texto em direção ao tom "mute" (lojas mais destacadas,
// equipamentos mais suaves) e o contorno usa a cor do fundo do mapa, então só esconde as linhas
// que passam atrás do texto, sem desenhar um halo visível.
const LABEL_SOFTEN = { store: 0.12, sector: 0.12, router: 0.28, range: 0.2, group: 0.2, server: 0.38, equip: 0.45 };

function groupOptions(scale) {
  const ink = themeColor("--pt-ink", "#f1f5f9"), mute = themeColor("--pt-mute", "#94a3b8");
  const bg = themeColor("--pt-surface", "#1e293b");
  const groups = {};
  Object.entries(STYLE).forEach(([name, st]) => {
    const k = 1 / clamp(scale, st.min, st.max);          // converte px de tela em unidades do mapa
    const visible = scale >= st.hideBelow;
    const halo = visible && !["store", "sector", "group"].includes(name);   // caixas já têm fundo próprio
    groups[name] = {
      font: { size: st.font * k, face: FONT_FACE, color: visible ? mixColor(ink, mute, LABEL_SOFTEN[name]) : "rgba(0,0,0,0)",
              strokeWidth: halo ? 2.5 * k : 0, strokeColor: bg, vadjust: (name === "store" || name === "sector") ? 0 : 2 * k },
    };
    if (st.node) groups[name].size = st.node * k;
    if (name === "store" || name === "sector") groups[name].margin = { top: 8 * k, bottom: 8 * k, left: 12 * k, right: 12 * k };
    if (name === "group") groups[name].margin = { top: 5 * k, bottom: 5 * k, left: 9 * k, right: 9 * k };
  });
  return groups;
}

/** Reaplica tamanhos conforme o zoom atual (chamado no zoom, com limite de 1x por quadro). */
function styleForZoom(force) {
  const scale = network.getScale();
  if (!force && lastStyledScale && Math.abs(scale / lastStyledScale - 1) < 0.04) return;
  lastStyledScale = scale;
  const kEdge = 1 / clamp(scale, 0.3, 2.5);
  network.setOptions({ groups: groupOptions(scale), edges: { width: EDGE_PX.tree * kEdge, selectionWidth: 1.5 } });
  const intra = edges.get({ filter: (e) => String(e.id).startsWith("intranet-") });
  if (intra.length) edges.update(intra.map((e) => ({ id: e.id, width: EDGE_PX.intranet * kEdge })));
}

let zoomFrame = null;
function onZoom() {
  const scale = network.getScale();
  if (scale < ZOOM_MIN || scale > ZOOM_MAX) {           // limita o zoom: o mapa não "some" nem estoura
    network.moveTo({ scale: clamp(scale, ZOOM_MIN, ZOOM_MAX) });
  }
  if (zoomFrame) return;
  zoomFrame = requestAnimationFrame(() => { zoomFrame = null; styleForZoom(false); });
}

/** Densidade de pixels mudou (zoom do navegador, janela levada a outro monitor): refaz o canvas nítido. */
function watchPixelRatio() {
  const mq = window.matchMedia("(resolution: " + window.devicePixelRatio + "dppx)");
  const handler = () => { network.setSize("100%", "100%"); network.redraw(); styleForZoom(true); watchPixelRatio(); };
  if (mq.addEventListener) mq.addEventListener("change", handler, { once: true });
  else mq.addListener(function once() { mq.removeListener(once); handler(); });
}

function initNetwork() {
  network = new vis.Network(document.getElementById("network"), { nodes, edges }, {
    layout: { hierarchical: false, improvedLayout: false },
    nodes: { shape: "dot", borderWidth: 1.5, font: { face: FONT_FACE } },
    edges: { arrows: { to: { enabled: true, scaleFactor: 0.55 } }, color: { color: "#64748b" }, width: EDGE_PX.tree },
    groups: groupOptions(1),
    physics: false, interaction: { hover: true, dragNodes: true, zoomSpeed: 0.6, tooltipDelay: 150 },
  });
  network.on("zoom", onZoom);
  network.on("afterDrawing", () => { if (lastStyledScale === null) styleForZoom(true); });
  watchPixelRatio();
  // clique simples recolhe/expande; espera um instante para não brigar com o duplo clique (editar)
  let clickTimer = null;
  network.on("click", (p) => {
    const id = p.nodes.length === 1 ? p.nodes[0] : null;
    if (id === null || isRoot(id) || !lastKids.has(id)) return;
    clearTimeout(clickTimer);
    clickTimer = setTimeout(() => toggleCollapse(id), 260);
  });
  network.on("doubleClick", (p) => {
    clearTimeout(clickTimer);
    if (!p.nodes.length || isRoot(p.nodes[0]) || (isBranch(p.nodes[0]) && !isRange(p.nodes[0]))) return;
    const id = isRange(p.nodes[0]) ? nodes.get(p.nodes[0]).routerId : p.nodes[0];    // faixa: edita o roteador dono dela
    if (id) PT.equipModal.open({ mode: "edit", id, onSaved: load });
  });
  network.on("oncontext", openNodeMenu);
  applyEdgeStyle();
}

/** Botão direito num equipamento: conectar (programas das preferências), ping, editar e recolher/expandir. */
async function openNodeMenu(p) {
  p.event.preventDefault();                      // sem o menu do navegador sobre o mapa
  const id = network.getNodeAt(p.pointer.DOM);
  if (id === undefined || isRoot(id)) { PT.menu.close(); return; }
  if (isBranch(id) && !isRange(id)) {                 // loja dentro do setor: só recolher/expandir
    const n = nodes.get(id), folded = isCollapsed(id), box = document.getElementById("network").getBoundingClientRect();
    network.selectNodes([id]);
    PT.menu.open({ x: box.left + p.pointer.DOM.x, y: box.top + p.pointer.DOM.y }, [
      { header: n.storeLabel, sub: "equipamentos do setor nesta loja" },
      { label: folded ? "Expandir equipamentos" : "Recolher equipamentos", icon: folded ? "fa-expand" : "fa-compress", run: () => toggleCollapse(id) },
    ]);
    return;
  }
  if (isRange(id)) {
    const n = nodes.get(id), folded = isCollapsed(id);
    network.selectNodes([id]);
    PT.menu.open({ x: document.getElementById("network").getBoundingClientRect().left + p.pointer.DOM.x,
                   y: document.getElementById("network").getBoundingClientRect().top + p.pointer.DOM.y }, [
      { header: "Faixa " + n.cidr, sub: n.rangeLabel || "faixa do roteador" },
      { label: "Editar faixas do roteador", icon: "fa-pen", disabled: !(PT.session.user && PT.session.user.permissions.edit_equipment),
        run: () => PT.equipModal.open({ mode: "edit", id: n.routerId, onSaved: load }) },
      ...(lastKids.has(id) ? [{ label: folded ? "Expandir equipamentos da faixa" : "Recolher equipamentos da faixa",
                                icon: folded ? "fa-expand" : "fa-compress", run: () => toggleCollapse(id) }] : []),
    ]);
    return;
  }
  const box = document.getElementById("network").getBoundingClientRect();
  const at = { x: box.left + p.pointer.DOM.x, y: box.top + p.pointer.DOM.y };
  let eq;
  try { eq = await PT.get("/api/equipment/" + id); } catch (err) { PT.toast(PT.errMsg(err), "error"); return; }
  const canEdit = !!(PT.session.user && PT.session.user.permissions.edit_equipment);
  const items = [{ header: eq.hostname, sub: eq.ip_address || "sem IP" }, ...PT.remote.menuItems(eq), { separator: true },
    { label: "Testar ping", icon: "fa-bolt", disabled: !eq.ip_address, run: async () => { if (await PT.pingEquipment(id)) load(); } },
    { label: "Editar equipamento", icon: "fa-pen", disabled: !canEdit, title: canEdit ? "" : "Sem permissão para editar",
      run: () => PT.equipModal.open({ mode: "edit", id, onSaved: load }) }];
  if (lastKids.has(id)) {
    const folded = isCollapsed(id);
    items.push({ label: folded ? "Expandir equipamentos ligados" : "Recolher equipamentos ligados",
                 icon: folded ? "fa-expand" : "fa-compress", run: () => toggleCollapse(id) });
  }
  network.selectNodes([id]);
  PT.menu.open(at, items);
}

function colorFor(kind, status) {
  const base = { server: "#818cf8", pdv: "#60a5fa", desktop: "#34d399", notebook: "#34d399",
                 mobile: "#fbbf24", printer: "#f59e0b", router: "#c084fc", peripheral: "#94a3b8" };
  if (status === "offline") return "#f43f5e";   // vermelho
  if (status === "inactive") return "#64748b";  // cinza
  return base[kind] || "#34d399";
}

/** Linhas da intranet: cada roteador principal ligado aos demais (malha). Não influenciam a posição. */
function intranetEdges(points) {
  const out = [];
  for (let i = 0; i < points.length; i++) {
    for (let j = i + 1; j < points.length; j++) {
      const a = points[i], b = points[j];
      const ok = a.status === "online" && b.status === "online";
      const down = [a.status, b.status].some((s) => s === "offline" || s === "inactive");
      out.push({
        id: "intranet-" + a.node + "-" + b.node, from: a.node, to: b.node, arrows: { to: { enabled: false } },
        width: EDGE_PX.intranet / clamp(network.getScale(), 0.3, 2.5), dashes: down, color: { color: ok ? "#22c55e" : down ? "#f43f5e" : "#94a3b8" },
        smooth: { type: "curvedCW", roundness: 0.25 },
        title: "Intranet: " + a.label + " ⇄ " + b.label + (ok ? " (comunicando)" : down ? " (sem comunicação)" : " (não testado)"),
      });
    }
  }
  return out;
}

async function load() {
  const storeId = document.getElementById("f-store").value;
  try {
    const raw = await PT.get("/api/map" + (storeId ? "?store_id=" + storeId : ""));
    fillSectorFilter(raw.sectors || []);
    const data = groupBy === "sector" ? bySector(raw, document.getElementById("f-sector").value) : withRanges(raw);
    const nodeList = [], edgeList = [];
    const ids = new Set(data.equipment.map((e) => e.id));
    const kids = buildKids(data), byId = new Map(data.equipment.map((e) => [e.id, e]));
    lastKids = kids;
    const hidden = new Set(), folded = new Map();      // folded: nó recolhido -> seus descendentes
    data.equipment.forEach((e) => {
      if (!isCollapsed(e.id) || !kids.has(e.id)) return;
      const ds = descendants(kids, e.id);
      folded.set(e.id, ds);
      ds.forEach((d) => hidden.add(d));
    });
    if (groupBy === "sector") data.roots.forEach((r) => {
      const all = data.equipment.filter((e) => e.kind !== "group" && "sector-" + (e.sector_id || 0) === r.id);
      const down = all.filter((e) => e.status === "offline").length, on = all.filter((e) => e.status === "online").length;
      const border = !down ? themeColor("--pt-brand", "#818cf8") : on ? "#f59e0b" : "#f43f5e";     // âmbar: parte offline; vermelho: nenhum responde
      nodeList.push({ id: r.id, group: "sector", shape: "box", label: sectorTag(r.sector) + (r.sector.code ? "\n" + r.sector.name : "") + "\n" + all.length + " equip." + (down ? " · " + down + " offline" : ""),
                      color: { background: themeColor("--pt-surface", "#1e293b"), border },
                      borderWidth: 2, shapeProperties: { borderRadius: 6 },
                      title: "Setor " + r.sector.name + (r.sector.code ? " (" + r.sector.code + ")" : "") + " · " + all.length + " equipamento(s)" });
    });
    else data.stores.forEach((s) => {
      const storeDown = s.router_status === "offline";
      nodeList.push({ id: "store-" + s.id, group: "store", label: s.code + "\n" + s.name, shape: "box",
                      color: { background: storeDown ? "#f43f5e" : themeColor("--pt-surface", "#1e293b"), border: themeColor("--pt-brand", "#818cf8") },
                      borderWidth: 2, shapeProperties: { borderRadius: 6 },
                      title: "Loja " + s.code + " · roteador/UTM: " + (s.router_ip || "—") + (storeDown ? " (sem comunicação)" : "") });
    });
    data.equipment.forEach((e) => {
      if (e.kind === "range" || e.kind === "group") {   // ramo (faixa de IP do roteador ou loja dentro do setor): caixa discreta
        const ds = folded.get(e.id);
        const realKids = descendants(kids, e.id).filter((d) => !isBranch(d));
        const on = realKids.filter((d) => byId.get(d).status === "online").length;
        const down = realKids.filter((d) => byId.get(d).status === "offline").length;
        // status do ramo: verde = todos respondem, âmbar = parte offline, vermelho = ninguém responde
        const state = !realKids.length ? null : !down ? "online" : on ? "partial" : "offline";
        const border = { online: "#22c55e", partial: "#f59e0b", offline: "#f43f5e" }[state] || "#a78bfa";
        const range = e.kind === "range";
        const htmlEsc = (t) => String(t ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
        const count = !realKids.length ? "sem equipamentos"
          : "✓ " + on + " online" + (down ? "  ✕ " + down + " offline" : "") + "  · " + realKids.length + " equip.";
        const title = (range ? "Faixa de IP " + e.cidr + (e.label ? " (" + e.label + ")" : "") : "Loja " + e.hostname) + "\n" + realKids.length +
                      " equipamento(s) · " + on + " online" + (down ? " · " + down + " offline" : "") +
                      "\nClique para " + (ds ? "expandir" : "recolher") + (range ? " · duplo clique edita as faixas do roteador" : "");
        if (range) {
          // faixa de IP: mesmo formato do roteador/UTM (losango com o texto embaixo), na cor rosa da faixa.
          // Parte offline = anel âmbar; ninguém responde = losango vermelho (como o roteador fora do ar)
          const fill = state === "offline" ? "#f43f5e" : RANGE_COLOR;
          const ring = ds ? (down ? "#f43f5e" : themeColor("--pt-brand", "#818cf8")) : state === "partial" ? "#f59e0b" : mixColor(fill, "#000000", 0.25);
          const statusColor = { online: "#22c55e", partial: "#f59e0b", offline: "#f43f5e" }[state] || themeColor("--pt-mute", "#94a3b8");
          nodeList.push({ id: e.id, group: "range", shape: "diamond", cidr: e.cidr, rangeLabel: e.label, routerId: e.router_id, hidden: hidden.has(e.id),
                          label: "<b>" + htmlEsc(e.cidr) + "</b>" + (e.label ? "\n" + htmlEsc(e.label) : "") + "\n<i>" +
                 (ds ? "▸ " + realKids.length + " oculto(s)" : !realKids.length ? "sem equipamentos" : on + "/" + realKids.length + " online" + (down ? " · " + down + " offline" : "")) + "</i>",
                          font: { multi: "html", ital: { color: statusColor } },
                          borderWidth: ds ? 4 : state === "partial" ? 3 : 1.5,
                          color: { background: fill, border: ring, highlight: { background: fill, border: ring }, hover: { background: fill, border: ring } },
                          title });
          const parent = (e.map_parent && ids.has(e.map_parent)) ? e.map_parent : (e.root || "store-" + e.store_id);
          edgeList.push({ from: parent, to: e.id, hidden: hidden.has(e.id), color: { color: RANGE_COLOR } });
          return;
        }
        // loja dentro do setor (Por setor): etiqueta arredondada com fundo no tom do status
        const surface = themeColor("--pt-surface", "#1e293b"), tone = state ? border : "#a78bfa";
        const fill = mixColor(surface, tone, 0.16), fillHi = mixColor(surface, tone, 0.28);
        nodeList.push({ id: e.id, group: "group", shape: "box", storeLabel: e.hostname,
                        hidden: hidden.has(e.id), label: (ds ? "▸ " : "") + "<b>" + htmlEsc(e.hostname) + "</b>\n<i>" + count + "</i>",
                        font: { multi: "html", bold: { color: themeColor("--pt-ink", "#f1f5f9") }, ital: { color: tone } },
                        borderWidth: ds ? 3 : 1.5, shapeProperties: { borderRadius: 14 },
                        shadow: { enabled: true, color: "rgba(0,0,0,0.35)", size: 8, x: 0, y: 3 },
                        color: { background: fill, border: tone, highlight: { background: fillHi, border: tone }, hover: { background: fillHi, border: tone } },
                        title });
        const parent = (e.map_parent && ids.has(e.map_parent)) ? e.map_parent : (e.root || "store-" + e.store_id);
        edgeList.push({ from: parent, to: e.id, hidden: hidden.has(e.id), color: { color: "#a78bfa" } });
        return;
      }
      const router = e.kind === "router";
      const node = { id: e.id, group: router ? "router" : (e.kind === "server" ? "server" : "equip"),
                     label: e.hostname + (e.ip_address ? "\n" + e.ip_address : ""),
                     shape: router ? "diamond" : "dot", color: colorFor(e.kind, e.status), hidden: hidden.has(e.id),
                     title: (router ? "Roteador / UTM" : "") + (e.owner_name ? (router ? " · " : "") + "Pertence a: " + e.owner_name : "") };
      const nKids = descendants(kids, e.id).filter((d) => !isBranch(d)).length;
      if (folded.has(e.id)) {
        const ds = folded.get(e.id).filter((d) => !isBranch(d));
        const down = ds.filter((d) => byId.get(d).status === "offline").length;
        node.label += "\n▸ " + ds.length + " oculto" + (ds.length > 1 ? "s" : "") + (down ? " · " + down + " offline" : "");
        node.borderWidth = 4;
        const fill = colorFor(e.kind, e.status), ring = down ? "#f43f5e" : themeColor("--pt-brand", "#818cf8");
        node.color = { background: fill, border: ring, highlight: { background: fill, border: ring }, hover: { background: fill, border: ring } };
        node.title = (node.title ? node.title + "\n" : "") + "Clique para expandir os " + ds.length + " equipamento(s) ligados";
      } else if (nKids) {
        node.title = (node.title ? node.title + "\n" : "") + "Clique para recolher os " + nKids + " equipamento(s) ligados";
      }
      nodeList.push(node);
      const parent = (e.map_parent && ids.has(e.map_parent)) ? e.map_parent : (e.root || "store-" + e.store_id);
      const edge = { from: parent, to: e.id, dashes: e.status === "offline" || e.status === "inactive", hidden: hidden.has(e.id) };
      if (columnParent(parent, byId) && (!kids.has(e.id) || isCollapsed(e.id))) {     // coluna (faixa, servidor...): linha reta, sem seta
        Object.assign(edge, { smooth: { enabled: false }, arrows: { to: { enabled: false } }, color: { color: isRange(parent) ? RANGE_COLOR : "#a78bfa", opacity: 0.7 } });
        node.font = { background: themeColor("--pt-surface", "#1e293b") };   // a linha da coluna não risca o nome
      }
      edgeList.push(edge);
    });
    if (groupBy === "store" && document.getElementById("f-intranet").checked && !storeId) edgeList.push(...intranetEdges(data.intranet || []));

    // reorganiza só quando pedido ou quando entrou/saiu algum nó; nas atualizações de status
    // (a cada ciclo do monitor) mantém as posições atuais, inclusive as ajustadas à mão
    const idKey = nodeList.map((n) => n.id).sort().join(",");
    const arrange = forceArrange || idKey !== lastIds;
    const positions = arrange ? computeLayout(data, layoutMode) : null;
    const current = arrange ? null : network.getPositions();
    nodeList.forEach((n) => {
      const p = arrange ? positions.get(n.id) : current[n.id];
      if (p) { n.x = p.x; n.y = p.y; }
    });
    nodes.clear(); edges.clear();
    nodes.add(nodeList); edges.add(edgeList);
    if (arrange && !keepView) network.once("afterDrawing", () => { network.fit({ animation: false }); styleForZoom(true); });
    else styleForZoom(true);
    lastIds = idKey;
    forceArrange = false;
    keepView = false;
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
}

/** Recolhe/expande um nó e rearruma o mapa sem mudar o enquadramento (o espaço da subárvore é liberado). */
function toggleCollapse(id) {
  const k = String(id);
  if (collapsed.has(k)) collapsed.delete(k); else collapsed.add(k);
  saveCollapsed();
  forceArrange = true; keepView = true;
  load();
}

/** Recolhe todos os nós com equipamentos pendurados, exceto os roteadores/UTM (senão a loja ficaria vazia). */
function collapseAll(on) {
  if (!on) collapsed.clear();
  else nodes.get().forEach((n) => { if (!["router", "store", "sector", "group"].includes(n.group) && lastKids.has(n.id)) collapsed.add(String(n.id)); });
  saveCollapsed();
  forceArrange = true;
  load();
}

function arrange(mode) {
  layoutMode = mode;
  try { localStorage.setItem("pt_map_layout", mode); } catch (e) {}
  applyEdgeStyle();
  forceArrange = true;
  load();
}

document.querySelectorAll("[data-layout]").forEach((b) => b.addEventListener("click", () => arrange(b.dataset.layout)));

/** Por loja / Por setor: troca as árvores (cada setor, ex.: FIN e COM, vira uma árvore própria). */
function applyGroupBy() {
  document.querySelectorAll("[data-group-by]").forEach((b) => {
    const on = b.dataset.groupBy === groupBy;
    b.classList.toggle("pt-btn--brand", on);
    b.classList.toggle("pt-btn--ghost", !on);
    b.setAttribute("aria-pressed", on ? "true" : "false");
  });
  document.getElementById("f-sector").hidden = groupBy !== "sector";
  document.getElementById("f-intranet-box").style.display = groupBy === "store" ? "flex" : "none";
}
function setGroupBy(mode) {
  groupBy = mode;
  try { localStorage.setItem("pt_map_group", mode); } catch (e) {}
  applyGroupBy();
  forceArrange = true;
  load();
}
let sectorKey = "";
function fillSectorFilter(sectors) {
  const key = sectors.map((s) => s.id + ":" + s.code + ":" + s.name).join("|");
  if (key === sectorKey) return;
  sectorKey = key;
  const sel = document.getElementById("f-sector"), cur = sel.value;
  sel.innerHTML = '<option value="">Todos os setores</option>' +
    sectors.map((s) => `<option value="${s.id}">${PT.esc(s.code ? s.code + " — " + s.name : s.name)}</option>`).join("") + '<option value="0">Sem setor</option>';
  let want = cur;
  try { const pre = sessionStorage.getItem("pt_map_sector"); if (pre !== null) { want = pre; sessionStorage.removeItem("pt_map_sector"); } } catch (e) {}
  sel.value = [...sel.options].some((o) => o.value === want) ? want : "";      // Configurações → Setores → "ver árvore"
}
document.querySelectorAll("[data-group-by]").forEach((b) => b.addEventListener("click", () => setGroupBy(b.dataset.groupBy)));
document.getElementById("f-sector").addEventListener("change", () => { forceArrange = true; load(); });
applyGroupBy();
document.getElementById("btn-fit").addEventListener("click", () => { network.fit({ animation: false }); styleForZoom(true); });
document.getElementById("f-store").addEventListener("change", () => { forceArrange = true; load(); });
document.getElementById("f-intranet").addEventListener("change", load);
document.getElementById("btn-collapse").addEventListener("click", () => collapseAll(true));
document.getElementById("btn-expand").addEventListener("click", () => collapseAll(false));

document.addEventListener("DOMContentLoaded", () => { initNetwork(); });
document.addEventListener("pt:ready", async () => {
  const stores = await PT.get("/api/stores");
  document.getElementById("f-store").innerHTML += stores.map(s => `<option value="${s.id}">${PT.esc(s.code)} — ${PT.esc(s.name)}</option>`).join("");
  load();
});
document.addEventListener("pt:changed", load);
document.addEventListener("pt:theme", () => { if (network && lastIds) load(); });    // cores do usuário: refaz rótulos e caixas
</script>
<?php
parque_render_shell_end();
parque_page_foot();
