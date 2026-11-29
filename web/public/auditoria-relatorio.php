<?php
require_once __DIR__ . '/../src/bootstrap.php';
require_once __DIR__ . '/../src/nav.php';
parque_page_head('Auditoria · Relatório');
parque_render_shell_start('auditoria-relatorio.php');
parque_render_topbar('Relatório da Auditoria', 'O que aconteceu no período: alterações, divergências, gastos e inativações, comparado ao período anterior');
?>
<div class="pt-card pt-rep-filters" style="margin-bottom:14px;">
  <form id="filters" style="display:flex;flex-wrap:wrap;gap:10px;align-items:end;">
    <div style="min-width:170px;"><label class="pt-label" for="f-month">Mês</label><input class="pt-input" id="f-month" type="month"></div>
    <div style="min-width:150px;"><label class="pt-label" for="f-from">Data de início</label><input class="pt-input" id="f-from" type="date" required></div>
    <div style="min-width:150px;"><label class="pt-label" for="f-to">Data de fim</label><input class="pt-input" id="f-to" type="date" required></div>
    <div class="pt-btn-group" role="group" aria-label="Períodos prontos">
      <button type="button" class="pt-btn pt-btn--ghost" data-preset="month">Este mês</button>
      <button type="button" class="pt-btn pt-btn--ghost" data-preset="last-month">Mês passado</button>
      <button type="button" class="pt-btn pt-btn--ghost" data-preset="30">Últimos 30 dias</button>
      <button type="button" class="pt-btn pt-btn--ghost" data-preset="year">Este ano</button>
    </div>
    <button type="submit" class="pt-btn pt-btn--brand"><i class="fa-solid fa-chart-pie"></i> Gerar relatório</button>
    <button type="button" class="pt-btn pt-btn--ghost" id="btn-print" disabled title="Imprimir ou salvar em PDF"><i class="fa-solid fa-print"></i> Imprimir / PDF</button>
  </form>
</div>

<div id="report"><div class="pt-card pt-muted">Escolha um mês ou as datas de início e fim e clique em <b>Gerar relatório</b>.</div></div>

<script>
const brl = (n) => Number(n || 0).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const num = (n) => Number(n || 0).toLocaleString("pt-BR", { maximumFractionDigits: 3 });
const esc = (v) => PT.esc(v == null ? "" : v);
const dmy = (iso) => iso ? iso.slice(0, 10).split("-").reverse().join("/") : "—";
const iso = (d) => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
const STATUS_LABEL = { pendente: "Pendente", aprovado: "Aprovado (antigo)", comprado: "Comprado", negado: "Negado", recebido: "Recebido" };
const MATCH_LABEL = { hostname: "mesmo nome", ip: "mesmo IP", hostname_ip: "mesmo nome e IP" };

// ---------------------------------------------------------------- período
function setRange(from, to, month) {
  document.getElementById("f-from").value = iso(from);
  document.getElementById("f-to").value = iso(to);
  document.getElementById("f-month").value = month || "";
}
function preset(kind) {
  const t = new Date(), y = t.getFullYear(), m = t.getMonth();
  if (kind === "month") setRange(new Date(y, m, 1), t, y + "-" + String(m + 1).padStart(2, "0"));
  else if (kind === "last-month") { const a = new Date(y, m - 1, 1); setRange(a, new Date(y, m, 0), a.getFullYear() + "-" + String(a.getMonth() + 1).padStart(2, "0")); }
  else if (kind === "30") setRange(new Date(y, m, t.getDate() - 29), t);
  else if (kind === "year") setRange(new Date(y, 0, 1), t);
}
document.getElementById("f-month").addEventListener("change", (e) => {
  if (!e.target.value) return;
  const [y, m] = e.target.value.split("-").map(Number), today = new Date();
  const end = new Date(y, m, 0);
  setRange(new Date(y, m - 1, 1), end > today ? today : end, e.target.value);
});
["f-from", "f-to"].forEach((id) => document.getElementById(id).addEventListener("change", () => { document.getElementById("f-month").value = ""; }));
document.querySelectorAll("[data-preset]").forEach((b) => b.addEventListener("click", () => { preset(b.dataset.preset); generate(); }));

// ---------------------------------------------------------------- pedaços do relatório
function delta(cur, prev, opts = {}) {
  cur = Number(cur || 0); prev = Number(prev || 0);
  if (cur === prev) return '<span class="pt-rep-delta">= anterior</span>';
  const up = cur > prev, pct = prev ? Math.round((cur - prev) / prev * 100) : null;
  const bad = opts.goodWhenUp ? !up : up;          // por padrão, subir é ruim (quedas, gastos, conflitos)
  const cls = opts.neutral ? "" : bad ? " pt-rep-delta--bad" : " pt-rep-delta--ok";
  const txt = (up ? "▲ " : "▼ ") + (pct === null ? "novo" : Math.abs(pct) + "%");
  return `<span class="pt-rep-delta${cls}" title="Período anterior: ${esc(opts.money ? brl(prev) : num(prev))}">${txt}</span>`;
}

function kpi(label, cur, prev, opts = {}) {
  const val = opts.money ? brl(cur) : num(cur);
  return `<div class="pt-kpi"><div class="pt-kpi__label">${esc(label)}</div>
    <div class="pt-kpi__value${opts.cls ? " pt-kpi__value--" + opts.cls : ""}" style="font-size:${opts.money ? 20 : 24}px;">${val}</div>
    <div class="pt-rep-kpi-foot">${delta(cur, prev, opts)}<span class="pt-muted">antes: ${opts.money ? brl(prev) : num(prev)}</span></div></div>`;
}

function table(head, rows, empty) {
  if (!rows.length) return `<div class="pt-muted pt-rep-empty">${esc(empty || "Nada no período.")}</div>`;
  return `<div class="pt-table-wrap"><table class="pt-table pt-rep-table"><thead><tr>${head.map((h) =>
    `<th${h.startsWith(">") ? ' style="text-align:right;"' : ""}>${esc(h.replace(/^>/, ""))}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
}
const right = (v) => `<td style="text-align:right;white-space:nowrap;">${v}</td>`;

function section(id, icon, title, count, body, note) {
  return `<section class="pt-card pt-rep-section" id="${id}">
    <h2 class="pt-rep-h2"><i class="fa-solid ${icon}"></i> ${esc(title)}${count != null ? ` <span class="pt-badge pt-badge--muted">${count}</span>` : ""}</h2>
    ${note ? `<p class="pt-muted pt-rep-note">${note}</p>` : ""}${body}</section>`;
}

function sub(title) { return `<h3 class="pt-rep-h3">${esc(title)}</h3>`; }

function bars(items, valueKey, labelKey) {
  const max = Math.max(...items.map((i) => Number(i[valueKey]) || 0), 1);
  return items.map((i) => `<div class="pt-rep-bar"><span class="pt-rep-bar__label">${esc(i[labelKey])}</span>
    <span class="pt-rep-bar__track"><span style="width:${Math.max(2, (Number(i[valueKey]) || 0) / max * 100)}%"></span></span>
    <b>${brl(i[valueKey])}</b><span class="pt-muted">${i.items} item(ns)</span></div>`).join("");
}

// ---------------------------------------------------------------- relatório
function render(r) {
  const k = r.kpis, p = r.previous, d = r.divergences, s = r.spending, inact = r.inactivations;
  const period = `${dmy(r.period.from)} a ${dmy(r.period.to)} (${r.period.days} dia${r.period.days > 1 ? "s" : ""})`;
  const prevTxt = `${dmy(r.period.previous_from)} a ${dmy(r.period.previous_to)}`;
  const levelIcon = { bad: "fa-circle-exclamation", warn: "fa-triangle-exclamation", info: "fa-circle-info", ok: "fa-circle-check" };

  const header = `<div class="pt-card pt-rep-head">
      <div><div class="pt-muted" style="font-size:12px;text-transform:uppercase;letter-spacing:.05em;">Relatório do período</div>
        <div class="pt-rep-period">${period}</div>
        <div class="pt-muted" style="font-size:12px;">Comparado com ${prevTxt} · gerado em ${esc(PT.fmtDate(new Date().toISOString()))} por ${esc(PT.session.user.full_name)}</div></div>
      <nav class="pt-rep-index">${[["rep-changes", "Alterações"], ["rep-div", "Divergências"], ["rep-spend", "Gastos"], ["rep-inact", "Inativações"],
        ["rep-avail", "Quedas"], ["rep-people", "Usuários"]].map(([id, l]) => `<a href="#${id}">${l}</a>`).join("")}</nav>
    </div>`;

  const highlights = `<section class="pt-card pt-rep-section"><h2 class="pt-rep-h2"><i class="fa-solid fa-list-check"></i> Resumo e pontos de atenção</h2>
      <ul class="pt-rep-highlights">${r.highlights.map((h) => `<li class="pt-rep-hl pt-rep-hl--${h.level}"><i class="fa-solid ${levelIcon[h.level]}"></i><span>${esc(h.text)}</span></li>`).join("")}</ul></section>`;

  const kpis = `<div class="pt-kpi-grid pt-rep-kpis">
      ${kpi("Equipamentos alterados", k.changed_equipment, p.changed_equipment, { neutral: true })}
      ${kpi("Cadastrados / adotados", k.created + k.adopted, p.created + p.adopted, { goodWhenUp: true, neutral: true })}
      ${kpi("Excluídos", k.deleted, p.deleted, { cls: k.deleted ? "warn" : "" })}
      ${kpi("Inativados", k.inactivated, p.inactivated, { cls: k.inactivated ? "warn" : "" })}
      ${kpi("Quedas (offline)", k.offline_events, p.offline_events, { cls: k.offline_events ? "bad" : "" })}
      ${kpi("Conflitos de dados abertos", k.conflicts_opened, p.conflicts_opened, { cls: k.conflicts_opened ? "bad" : "" })}
      ${kpi("Gasto (compras recebidas)", k.received_total, p.received_total, { money: true, cls: "accent" })}
      ${kpi("Pedidos de compra (valor)", k.requested_total, p.requested_total, { money: true, neutral: true })}
      ${kpi("Pedidos negados", k.denied_items, p.denied_items, { neutral: true })}
      ${kpi("Movimentações no almoxarifado", k.stock_entries + k.stock_exits + k.stock_adjustments, p.stock_entries + p.stock_exits + p.stock_adjustments, { neutral: true })}
      ${kpi("Alertas gerados", k.alerts, p.alerts)}
      ${kpi("Logins sem sucesso", k.failed_logins, p.failed_logins, { cls: k.failed_logins ? "warn" : "" })}
    </div>`;

  // 1. alterações
  const changeRows = r.changes.map((e, i) => `<tr class="pt-rep-row" data-toggle="chg-${i}">
      <td><i class="fa-solid fa-chevron-right pt-rep-caret"></i> <b>${esc(e.hostname)}</b>${e.status === "excluído" ? ' <span class="pt-badge pt-badge--bad">excluído</span>' : ""}
        <div class="pt-muted" style="font-size:12px;">${esc(e.kind_label)} · ${esc(e.ip_address || "sem IP")}</div></td>
      <td>${esc(e.store_code ? e.store_code + " - " + e.store_name : "—")}</td>
      ${right(e.count)}${right(e.manual)}${right(e.agent)}<td style="white-space:nowrap;">${esc(PT.fmtDate(e.last_at))}</td></tr>
    <tr class="pt-rep-detail" id="chg-${i}" hidden><td colspan="6"><ul class="pt-rep-entries">${e.entries.map((x) => `<li${x.divergent ? ' class="pt-rep-entry--warn"' : ""}>
        <span class="pt-muted">${esc(PT.fmtDate(x.at))} · ${x.source === "agente" ? '<i class="fa-solid fa-robot"></i> agente' : '<i class="fa-solid fa-user"></i> ' + esc(x.by || "—")}</span>
        <div>${x.lines.map(esc).join("<br>")}</div></li>`).join("")}</ul></td></tr>`);
  const changes = section("rep-changes", "fa-pen-to-square", "Equipamentos modificados", r.changes.length,
    table(["Equipamento", "Loja", ">Alterações", ">À mão", ">Pelo agente", "Última"], changeRows, "Nenhum equipamento alterado no período."),
    "Clique na linha para ver o que mudou (valor anterior → novo), quem mudou e quando. Alterações à mão anteriores à versão 1.6 mostram só o valor novo.");

  // 2. divergências
  const confRows = d.conflicts.map((c) => `<tr><td><b>${esc(c.hostname)}</b> × <b>${esc(c.other_hostname)}</b><div class="pt-muted" style="font-size:12px;">${esc(c.store_code || "sem loja")} · ${esc(MATCH_LABEL[c.match_on] || c.match_on)}</div></td>
      <td>${(c.differences || []).map((x) => `${esc(x.label || x.field)}: <span class="pt-muted">agente</span> ${esc(x.agent ?? "—")} · <span class="pt-muted">cadastro</span> ${esc(x.registered ?? "—")}`).join("<br>") || "—"}</td>
      ${right(c.occurrences)}<td style="white-space:nowrap;">${esc(dmy(c.first_seen))}</td>
      <td>${c.resolved_at ? `<span class="pt-badge pt-badge--ok">${esc(c.state)}</span><div class="pt-muted" style="font-size:12px;">${esc(dmy(c.resolved_at))}${c.resolved_by ? " · " + esc(c.resolved_by) : ""}</div>` : '<span class="pt-badge pt-badge--bad">em aberto</span>'}</td></tr>`);
  const outRows = d.ip_outside_store.map((e) => `<tr><td><b>${esc(e.hostname)}</b></td><td style="font-family:monospace;">${esc(e.ip_address)}</td>
      <td>${esc(e.store_code + " - " + e.store_name)}</td><td style="font-family:monospace;">${esc(e.store_range)}.x</td></tr>`);
  const incRows = d.incomplete.map((e) => `<tr><td><b>${esc(e.hostname)}</b></td><td>${esc(e.store_code || "—")}</td><td>${(e.missing || []).map((m) => `<span class="pt-badge pt-badge--warn">${esc(m)}</span>`).join(" ")}</td></tr>`);
  const divergences = section("rep-div", "fa-code-compare", "Divergências de informação", d.conflicts.length + d.ip_outside_store.length,
    sub(`Conflitos de dados (${d.conflicts.length}; ${d.open_conflicts} em aberto)`) +
    table(["Cadastros", "O que diverge", ">Avisos", "Desde", "Situação"], confRows, "Nenhum conflito de dados no período.") +
    sub(`IP fora das faixas da loja cadastrada (${d.ip_outside_store.length}, hoje)`) +
    table(["Equipamento", "IP", "Loja do cadastro", "Faixa da loja"], outRows, "Todos os IPs estão dentro das faixas das suas lojas.") +
    sub(`Cadastros incompletos (${d.incomplete.length}, hoje)` + (d.pending_adoption ? ` · ${d.pending_adoption} aguardando adoção` : "")) +
    table(["Equipamento", "Loja", "Falta informar"], incRows, "Nenhum cadastro incompleto."),
    "Conflito: o agente informou nome/IP iguais aos de outro cadastro com dados diferentes. Trocas de IP para outra faixa aparecem em destaque nas alterações.");

  // 3. gastos
  const recRows = s.received.map((x) => `<tr><td><b>${esc(x.product)}</b>${x.justification ? `<div class="pt-muted" style="font-size:12px;">${esc(x.justification)}</div>` : ""}</td>
      <td>${esc(x.supplier || "—")}</td>${right(num(x.quantity))}${right(brl(x.unit_price))}${right(brl(x.freight))}${right("<b>" + brl(x.total) + "</b>")}
      <td style="white-space:nowrap;">${esc(dmy(x.received_at))}</td></tr>`);
  const statusRows = s.by_status.map((x) => `<tr><td>${esc(STATUS_LABEL[x.status] || x.status)}</td>${right(x.items)}${right(brl(x.total))}</tr>`);
  const denRows = s.denied.map((x) => `<tr><td><b>${esc(x.product)}</b>${x.status_now !== "negado" ? `<div><span class="pt-badge pt-badge--accent" title="O status mudou depois de negado">hoje: ${esc(STATUS_LABEL[x.status_now] || x.status_now)}</span></div>` : ""}</td><td>${esc(x.justification || "—")}</td>${right(brl(x.total))}<td>${esc(x.username || "—")} · ${esc(dmy(x.created_at))}</td></tr>`);
  const conRows = s.consumption.map((x) => `<tr><td><b>${esc(x.name)}</b></td><td>${esc(x.store)}</td>${right(num(x.quantity) + " " + esc(x.unit))}${right(x.exits)}</tr>`);
  const spend = section("rep-spend", "fa-sack-dollar", "Gastos", null,
    `<div class="pt-rep-money">
       <div><span class="pt-muted">Recebido no período</span><b>${brl(k.received_total)}</b><span class="pt-muted">${k.received_items} item(ns) · frete ${brl(k.freight_total)}</span></div>
       <div><span class="pt-muted">Período anterior</span><b>${brl(p.received_total)}</b><span>${delta(k.received_total, p.received_total, { money: true })}</span></div>
       <div><span class="pt-muted">Pedidos feitos no período</span><b>${brl(k.requested_total)}</b><span class="pt-muted">${k.requested_items} pedido(s), sem os negados</span></div>
       <div><span class="pt-muted">Em aberto hoje</span><b>${brl(s.open_now.total)}</b><span class="pt-muted">${s.open_now.items} item(ns) pendente/comprado</span></div>
     </div>` +
    (s.by_supplier.length ? sub("Por fornecedor (recebidos)") + `<div class="pt-rep-bars">${bars(s.by_supplier, "total", "supplier")}</div>` : "") +
    sub(`Compras recebidas (${s.received.length})`) +
    table(["Produto / justificativa", "Fornecedor", ">Qtd", ">Valor unit.", ">Frete", ">Total", "Recebido em"], recRows, "Nenhuma compra recebida no período.") +
    `<div class="pt-grid-2 pt-rep-grid">
      <div>${sub("Pedidos do período por status")}${table(["Status", ">Itens", ">Valor"], statusRows, "Nenhum pedido no período.")}</div>
      <div>${sub(`Pedidos negados (${s.denied.length})`)}${table(["Produto", "Justificativa", ">Valor", "Negado por"], denRows, "Nenhum pedido negado.")}</div>
    </div>` +
    sub("Saídas do almoxarifado (consumo por loja)") + table(["Item", "Destino", ">Quantidade", ">Saídas"], conRows, "Nenhuma saída do almoxarifado no período."),
    "Gasto = valor total (com frete) das compras dadas como recebidas no período.");

  // 4. inativações
  const autoRows = inact.equipment.map((e) => `<tr><td><b>${esc(e.hostname)}</b><div class="pt-muted" style="font-size:12px;">${esc(e.kind_label)} · ${esc(e.ip_address || "sem IP")}</div></td>
      <td>${esc(e.store_code ? e.store_code + " - " + e.store_name : "—")}<div class="pt-muted" style="font-size:12px;">${esc([e.sector_name, e.owner_name].filter(Boolean).join(" · "))}</div></td>
      <td>${esc(e.reason)}</td><td style="white-space:nowrap;">${esc(dmy(e.created_at))}</td>
      <td>${e.back_online ? '<span class="pt-badge pt-badge--ok">voltou a responder</span>' : PT.statusBadge(e.status_now)}</td></tr>`);
  const delRows = inact.deleted.map((e) => `<tr><td><b>${esc(e.hostname)}</b><div class="pt-muted" style="font-size:12px;">${esc(e.kind_label)} · ${esc(e.ip_address || "sem IP")}</div></td>
      <td>${esc(e.store || "—")}</td><td${e.reason === "Motivo não informado" ? ' class="pt-muted"' : ""}>${esc(e.reason)}</td><td>${esc(e.username || "—")}</td><td style="white-space:nowrap;">${esc(dmy(e.created_at))}</td></tr>`);
  const stockRows = inact.inventory.map((e) => `<tr><td><b>${esc(e.name)}</b><div class="pt-muted" style="font-size:12px;">${esc(e.item_type)} · saldo ${num(e.quantity)} ${esc(e.unit)}</div></td>
      <td>${esc(e.reason)}</td><td>${esc(e.inactivated_by || "—")}</td><td style="white-space:nowrap;">${esc(dmy(e.inactivated_at))}</td>
      <td>${e.still_inactive ? '<span class="pt-badge pt-badge--muted">inativo</span>' : '<span class="pt-badge pt-badge--ok">reativado</span>'}</td></tr>`);
  const inactivations = section("rep-inact", "fa-power-off", "Inativações e motivos", inact.equipment.length + inact.deleted.length + inact.inventory.length,
    sub(`Equipamentos inativados (${inact.equipment.length})`) +
    table(["Equipamento", "Loja / setor / dono", "Motivo", "Inativado em", "Hoje"], autoRows, "Nenhum equipamento inativado no período.") +
    sub(`Equipamentos excluídos do cadastro (${inact.deleted.length})`) +
    table(["Equipamento", "Loja", "Motivo", "Por", "Quando"], delRows, "Nenhum equipamento excluído no período.") +
    sub(`Itens do almoxarifado inativados (${inact.inventory.length})`) +
    table(["Item", "Motivo", "Por", "Quando", "Hoje"], stockRows, "Nenhum item do almoxarifado inativado no período."),
    `Equipamento vira <b>inativo</b> sozinho depois de ${r.inactive_after_days} dias sem responder. Exclusões pedem o motivo desde a versão 1.6.`);

  // 5. quedas
  const availRows = r.availability.map((e) => `<tr><td><b>${esc(e.hostname)}</b><div class="pt-muted" style="font-size:12px;">${esc(e.kind_label)}</div></td>
      <td>${esc(e.store_code || "—")}</td>${right(e.drops)}<td style="white-space:nowrap;">${esc(PT.fmtDate(e.last_drop))}</td><td>${PT.statusBadge(e.status)}</td></tr>`);
  const avail = section("rep-avail", "fa-heart-pulse", "Quedas e disponibilidade", r.availability.length,
    `<p class="pt-rep-note">${num(k.offline_events)} queda(s) em ${num(k.offline_equipment)} equipamento(s) · período anterior: ${num(p.offline_events)} queda(s). ${num(k.alerts)} alerta(s), ${num(k.critical)} crítico(s).</p>` +
    table(["Equipamento", "Loja", ">Quedas", "Última queda", "Hoje"], availRows, "Nenhuma queda no período."), "Os 15 equipamentos que mais caíram.");

  // 6. usuários
  const pplRows = r.people.map((u) => `<tr><td><b>${esc(u.username)}</b></td>${right(u.actions)}${right(u.equipment)}${right(u.purchases)}${right(u.inventory)}${right(u.logins)}
      <td style="white-space:nowrap;">${esc(PT.fmtDate(u.last_at))}</td></tr>`);
  const people = section("rep-people", "fa-users", "Atividade por usuário", r.people.length,
    table(["Usuário", ">Ações", ">Equipamentos", ">Compras", ">Almoxarifado", ">Logins", "Última ação"], pplRows, "Nenhuma ação registrada no período."),
    `${num(k.actions)} ação(ões) de ${num(k.active_users)} usuário(s) · ${num(k.logins)} login(s). O detalhe de cada ação está em <a href="${PT.url("/auditoria.php")}">Auditoria → Log</a>.`);

  document.getElementById("report").innerHTML = header + highlights + kpis + changes + divergences + spend + inactivations + avail + people;
}

document.getElementById("report").addEventListener("click", (e) => {
  const row = e.target.closest("[data-toggle]");
  if (!row) return;
  const det = document.getElementById(row.dataset.toggle);
  det.hidden = !det.hidden;
  row.classList.toggle("open", !det.hidden);
});

let loading = 0;
async function generate() {
  const from = document.getElementById("f-from").value, to = document.getElementById("f-to").value;
  if (!from || !to) { PT.toast("Informe a data de início e a de fim.", "error"); return; }
  const ticket = ++loading, box = document.getElementById("report");
  box.style.opacity = "0.55";
  try {
    const r = await PT.get("/api/audit/report?" + new URLSearchParams({ date_from: from, date_to: to }));
    if (ticket !== loading) return;
    render(r);
    document.getElementById("btn-print").disabled = false;
    const m = document.getElementById("f-month").value;
    history.replaceState(null, "", "#" + (m ? "m=" + m : "de=" + from + "&ate=" + to));
  } catch (err) { if (ticket === loading) PT.toast(PT.errMsg(err), "error"); }
  finally { if (ticket === loading) box.style.opacity = ""; }
}

document.getElementById("filters").addEventListener("submit", (e) => { e.preventDefault(); generate(); });
document.getElementById("btn-print").addEventListener("click", () => {
  document.querySelectorAll(".pt-rep-detail").forEach((d) => { d.hidden = false; });   // no papel, os detalhes vão abertos
  window.print();
});

document.addEventListener("pt:ready", () => {
  if (!PT.session.user.permissions.view_audit_report) { location.replace(PT.url("/auditoria.php")); return; }   // desligado neste ambiente (AUDIT_REPORT_ENABLED)
  // o período fica no endereço (#m=2026-09 ou #de=...&ate=...): recarregar ou compartilhar o link mantém o relatório
  const h = new URLSearchParams(location.hash.slice(1));
  if (h.get("m")) { document.getElementById("f-month").value = h.get("m"); document.getElementById("f-month").dispatchEvent(new Event("change")); }
  else if (h.get("de") && h.get("ate")) { document.getElementById("f-from").value = h.get("de"); document.getElementById("f-to").value = h.get("ate"); }
  else preset("month");
  generate();
});
</script>
<?php
parque_render_shell_end();
parque_page_foot();
