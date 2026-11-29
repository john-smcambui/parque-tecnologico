<?php
require_once __DIR__ . '/../src/bootstrap.php';
require_once __DIR__ . '/../src/nav.php';
parque_page_head('Configurações · Downloads');
parque_render_shell_start('downloads.php');
parque_render_topbar('Configurações · Downloads', 'Instaladores do agente e do Conector do Parque, sempre na versão mais nova');
?>
<div class="pt-dl-grid" id="list"><div class="pt-card pt-muted">Carregando...</div></div>

<div class="pt-card" style="margin-top:14px;font-size:13px;">
  <b><i class="fa-solid fa-circle-info" style="color:var(--pt-accent);"></i> Como conferir o arquivo baixado</b>
  <p class="pt-muted" style="margin:6px 0 0;">No Windows (PowerShell): <code>Get-FileHash .\arquivo.exe</code> · no Linux: <code>sha256sum arquivo</code>.
    O resultado deve ser igual ao SHA-256 mostrado aqui. A chave dos agentes (AGENT_KEY) não vai nos instaladores: peça a um Administrador.</p>
</div>

<script>
const size = (n) => n == null ? "" : n > 1048576 ? (n / 1048576).toFixed(1).replace(".", ",") + " MB" : Math.max(1, Math.round(n / 1024)) + " KB";
const day = (iso) => iso ? new Date(iso).toLocaleDateString("pt-BR") : "";
const fileUrl = (f) => PT.url("/api/downloads/file/" + encodeURIComponent(f));

function card(p) {
  const l = p.latest;
  const btn = l ? `<a class="pt-btn pt-btn--brand" href="${PT.esc(fileUrl(l.file))}" download><i class="fa-solid fa-download"></i> Baixar${l.version ? " " + PT.esc(l.version) : ""}</a>`
                : '<span class="pt-badge pt-badge--muted">ainda não disponível no servidor</span>';
  const older = p.older.length ? `<details class="pt-dl-older"><summary>Versões anteriores (${p.older.length})</summary><ul>${p.older.map((o) =>
      `<li><a href="${PT.esc(fileUrl(o.file))}" download>${PT.esc(o.version)}</a> <span class="pt-muted">· ${size(o.size)} · ${day(o.date)}</span></li>`).join("")}</ul></details>` : "";
  return `<section class="pt-card pt-dl-card">
    <div class="pt-dl-head"><i class="${PT.esc(p.icon)} pt-dl-icon"></i><div><h2>${PT.esc(p.name)}</h2>
      ${l ? `<div class="pt-muted" style="font-size:12px;">${PT.esc(l.file)}${l.size ? " · " + size(l.size) : ""} · ${day(l.date)}</div>` : ""}</div></div>
    <p class="pt-dl-desc">${PT.esc(p.desc)}</p>
    <div class="pt-dl-actions">${btn}</div>
    ${l && l.sha256 ? `<div class="pt-dl-sha" title="SHA-256: confira depois de baixar">SHA-256 <code>${PT.esc(l.sha256)}</code></div>` : ""}
    ${older}</section>`;
}

async function load() {
  try {
    const items = await PT.get("/api/downloads");
    document.getElementById("list").innerHTML = items.length ? items.map(card).join("") : '<div class="pt-card pt-muted">Nenhum arquivo disponível.</div>';
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
}
document.addEventListener("pt:ready", load);
</script>
<?php
parque_render_shell_end();
parque_page_foot();
