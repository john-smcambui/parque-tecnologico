<?php
require_once __DIR__ . '/../src/bootstrap.php';
require_once __DIR__ . '/../src/nav.php';
parque_page_head('Painel');
parque_render_shell_start('dashboard.php');
parque_render_topbar('Painel', 'Visão geral do parque de equipamentos');
?>
<div class="pt-kpi-grid" id="kpis"></div>

<div class="pt-grid-2" style="align-items:start;">
  <div class="pt-card">
    <h3 style="margin-top:0;">Equipamentos por tipo</h3>
    <div id="by-kind" class="pt-muted">Carregando...</div>
  </div>
  <div class="pt-card">
    <h3 style="margin-top:0;">Lojas com problema</h3>
    <div id="stores-issue" class="pt-muted">Carregando...</div>
  </div>
</div>

<div class="pt-card" style="margin-top:16px;">
  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
    <h3 style="margin:0;">Alertas recentes</h3>
    <a href="<?= h(url('/alertas.php')) ?>" class="pt-btn pt-btn--ghost" style="padding:6px 12px;font-size:12px;">Ver todos</a>
  </div>
  <div id="recent-alerts" class="pt-muted">Carregando...</div>
</div>

<script>
async function load() {
  try {
    const [summary, groups, alerts] = await Promise.all([PT.get("/api/summary"), PT.get("/api/groups"), PT.get("/api/alerts?limit=6")]);

    document.getElementById("kpis").innerHTML = [
      ["Equipamentos adotados", summary.total, ""],
      ["Online", summary.online, "ok"],
      ["Offline", summary.offline, "bad"],
      ["Inativos", summary.inactive, "muted"],
      ["Pendentes de adoção", summary.pending, "accent"],
      ["Alertas em aberto", summary.open_alerts, summary.open_alerts > 0 ? "bad" : "ok"],
      ["Conflitos de dados", summary.open_conflicts, summary.open_conflicts > 0 ? "warn" : "ok", PT.url("/conflitos.php")],
      // sinal médio da rede: barras como Wi-Fi/celular (o valor em ms fica na dica)
      ["Sinal médio (ping)", { html: summary.avg_latency != null
          ? PT.signalIcon(summary.avg_latency, "online") + ' <span style="font-size:14px;">' + PT.esc(PT.SIGNAL_LEVELS.find(([max]) => summary.avg_latency < max)[2]) + "</span>"
          : PT.signalIcon(null, "unknown") }, ""],
    ].map(([label, value, cls, href]) => `<${href ? 'a href="' + href + '" style="text-decoration:none;color:inherit;"' : "div"} class="pt-kpi"><div class="pt-kpi__label">${PT.esc(label)}</div><div class="pt-kpi__value ${cls ? 'pt-kpi__value--' + cls : ''}">${value && value.html ? value.html : PT.esc(value)}</div></${href ? "a" : "div"}>`).join("");

    document.getElementById("by-kind").innerHTML = summary.by_kind.length
      ? summary.by_kind.map(k => `<div style="display:flex;justify-content:space-between;padding:6px 0;border-bottom:1px solid var(--pt-line);">${PT.kindBadge(k.kind)}<b>${k.total}</b></div>`).join("")
      : '<p class="pt-muted">Nenhum equipamento adotado ainda.</p>';

    const issues = groups.filter(g => g.router_status === "offline" || g.offline > 0);
    document.getElementById("stores-issue").innerHTML = issues.length
      ? issues.map(g => `<div style="padding:8px 0;border-bottom:1px solid var(--pt-line);">
            <b>${PT.esc(g.code)} — ${PT.esc(g.name)}</b><br>
            <span class="pt-muted" style="font-size:12px;">${g.router_status === 'offline' ? '⚠️ Roteador/UTM sem resposta · ' : ''}${g.offline} equipamento(s) offline de ${g.total}</span>
          </div>`).join("")
      : '<p class="pt-muted">Nenhuma loja com problema no momento. 🎉</p>';

    document.getElementById("recent-alerts").innerHTML = alerts.length
      ? '<div class="pt-table-wrap"><table class="pt-table"><tbody>' + alerts.map(a => `
          <tr><td>${PT.fmtRelative(a.created_at)}</td>
              <td><span class="pt-badge pt-badge--${a.severity === 'critical' ? 'bad' : a.severity === 'info' ? 'ok' : 'warn'}">${PT.esc(a.severity.toUpperCase())}</span></td>
              <td>${PT.esc(a.message)}</td></tr>`).join("") + "</tbody></table></div>"
      : '<p class="pt-muted">Sem alertas recentes.</p>';
  } catch (err) {
    PT.toast(PT.errMsg(err), "error");
  }
}
document.addEventListener("pt:ready", load);
document.addEventListener("pt:changed", load);
</script>
<?php
parque_render_shell_end();
parque_page_foot();
