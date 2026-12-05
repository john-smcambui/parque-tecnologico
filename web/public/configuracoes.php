<?php
require_once __DIR__ . '/../src/bootstrap.php';
require_once __DIR__ . '/../src/nav.php';
parque_page_head('Configurações · Plataforma e Notificações');
parque_render_shell_start('configuracoes.php');
parque_render_topbar('Configurações · Plataforma e Notificações', 'Valem para todos os usuários · as cores ficam em Minhas preferências, por usuário');
$version = parque_public_settings()['version'];
?>
<div class="pt-settings">
  <!-- menu das seções -->
  <nav class="pt-settings__nav" aria-label="Seções de configuração">
    <a href="#plataforma" data-section="plataforma"><i class="fa-solid fa-id-card"></i><span><b>Plataforma</b><small>Nome, autoria e versão</small></span></a>
    <a href="#notificacoes" data-section="notificacoes"><i class="fa-solid fa-envelope"></i><span><b>Notificações</b><small>E-mail dos alertas</small></span></a>
    <a href="#agentes" data-section="agentes"><i class="fa-solid fa-cloud-arrow-down"></i><span><b>Agentes</b><small>Atualização remota</small></span></a>
    <?php if (PARQUE_COMPRAS): ?><a href="#compras" data-section="compras"><i class="fa-solid fa-table"></i><span><b>Planilha de compras</b><small>Google Planilhas</small></span></a><?php endif; ?>
  </nav>

  <div class="pt-settings__body">
    <!-- PLATAFORMA -->
    <section class="pt-settings__panel" id="sec-plataforma" hidden>
      <header class="pt-settings__head"><h2>Plataforma</h2><p>Nome e autoria aparecem na tela de login, no título das abas e no rodapé de todas as páginas.</p></header>
      <div class="pt-settings__cols">
        <form id="platform-form" class="pt-card">
          <div class="pt-field"><label class="pt-label" for="p-name">Nome da plataforma</label><input class="pt-input" id="p-name" maxlength="60" required></div>
          <div class="pt-field"><label class="pt-label" for="p-author">Desenvolvido por</label><input class="pt-input" id="p-author" maxlength="80" required></div>
          <div class="pt-settings__actions"><button type="submit" class="pt-btn pt-btn--brand"><i class="fa-solid fa-check"></i> Salvar</button></div>
        </form>
        <aside class="pt-card pt-settings__aside">
          <div class="pt-label">Como fica o rodapé</div>
          <div class="pt-footer-preview"><span id="pv-footer-name">—</span><span id="pv-footer-author">—</span></div>
          <dl class="pt-settings__facts">
            <dt>Versão instalada</dt><dd>v<?= h($version) ?></dd>
          </dl>
        </aside>
      </div>
    </section>

    <!-- AGENTES -->
    <section class="pt-settings__panel" id="sec-agentes" hidden>
      <header class="pt-settings__head"><h2>Atualização dos agentes</h2><p>O servidor oferece a versão do agente que está nele; cada agente baixa o arquivo assinado, confere, testa e reinicia sozinho na versão nova.</p></header>
      <div class="pt-settings__cols">
        <div class="pt-card">
          <div class="pt-settings__row"><div id="ag-status">Carregando...</div></div>
          <label class="pt-check"><input type="checkbox" id="ag-auto"> Atualizar automaticamente todos os agentes desatualizados (no próximo reporte de cada um)</label>
          <div class="pt-settings__actions">
            <button type="button" class="pt-btn pt-btn--brand" id="btn-ag-all"><i class="fa-solid fa-cloud-arrow-down"></i> Atualizar todos agora</button>
          </div>
          <div class="pt-table-wrap" style="margin-top:14px;max-height:360px;overflow:auto;">
            <table class="pt-table"><thead><tr><th>Equipamento</th><th>Loja</th><th>Versão</th><th>Situação</th><th>Último reporte</th></tr></thead><tbody id="ag-list"></tbody></table>
          </div>
        </div>
        <aside class="pt-card pt-settings__aside">
          <div class="pt-label">Como funciona</div>
          <ol class="pt-steps">
            <li>Agentes <b>1.5.0 ou mais novos</b> se atualizam pelo servidor: ligue a opção ao lado, use <b>Atualizar todos agora</b> ou o botão <b>Atualizar agente</b> no cadastro do equipamento.</li>
            <li>Agentes <b>até a 1.4.0</b> não têm esse recurso: rode o instalador novo <b>uma vez</b> em cada máquina (Configurações → Downloads). No Windows, <code>ParqueAgente-Setup-<span data-ag-version>x</span>.exe /VERYSILENT</code> mantém servidor, chave e loja; no Linux, <code>sudo ./install_linux.sh</code> sem parâmetros.</li>
            <li>Se algo falhar (download, assinatura, teste da versão nova), o agente continua na versão atual e tenta de novo em 15 min.</li>
          </ol>
        </aside>
      </div>
    </section>

    <!-- NOTIFICAÇÕES -->
    <section class="pt-settings__panel" id="sec-notificacoes" hidden>
      <header class="pt-settings__head"><h2>Notificações por e-mail</h2><p>Conta que envia os alertas. Recebe quem estiver marcado em <b>Usuários e Níveis → "Recebe alertas"</b> e tiver e-mail cadastrado.</p></header>
      <div class="pt-settings__cols">
        <form id="smtp-form" class="pt-card">
          <div class="pt-settings__row">
            <div id="smtp-status"></div>
            <button type="button" class="pt-btn pt-btn--ghost pt-btn--sm" id="btn-gmail"><i class="fa-brands fa-google"></i> Preencher para Gmail</button>
          </div>
          <div class="pt-grid-host">
            <div class="pt-field"><label class="pt-label" for="s-host">Servidor SMTP</label><input class="pt-input" id="s-host" maxlength="120" placeholder="smtp.gmail.com"></div>
            <div class="pt-field"><label class="pt-label" for="s-port">Porta</label><input class="pt-input" id="s-port" type="number" min="1" max="65535" value="587"></div>
          </div>
          <div class="pt-field"><label class="pt-label" for="s-user">Usuário (e-mail da conta)</label><input class="pt-input" id="s-user" maxlength="160" autocomplete="off" placeholder="alertas@gmail.com"></div>
          <div class="pt-field"><label class="pt-label" for="s-password">Senha</label>
            <input class="pt-input" id="s-password" type="password" maxlength="200" autocomplete="new-password" placeholder="em branco = manter a senha salva"></div>
          <div class="pt-field"><label class="pt-label" for="s-sender">Remetente (opcional)</label><input class="pt-input" id="s-sender" maxlength="160" placeholder="em branco = o próprio usuário"></div>
          <label class="pt-check"><input type="checkbox" id="s-starttls" checked> Usar STARTTLS (porta 587). Na porta 465 a conexão já é SSL.</label>
          <div class="pt-settings__actions">
            <button type="submit" class="pt-btn pt-btn--brand"><i class="fa-solid fa-check"></i> Salvar</button>
            <button type="button" class="pt-btn pt-btn--ghost" id="btn-test-email"><i class="fa-solid fa-paper-plane"></i> Enviar e-mail de teste</button>
          </div>
        </form>
        <aside class="pt-card pt-settings__aside">
          <div class="pt-label">Gmail em 3 passos</div>
          <ol class="pt-steps">
            <li>Na conta Google, ative a <b>Verificação em duas etapas</b>.</li>
            <li>Em <b>Segurança → Senhas de app</b>, gere uma senha (16 letras).</li>
            <li>Cole aqui no campo <b>Senha</b>, salve e clique em <b>Enviar e-mail de teste</b>.</li>
          </ol>
          <p class="pt-muted" style="font-size:12px;margin:0;">A senha normal da conta é recusada pelo Gmail. A senha salva nunca é exibida de volta.</p>
          <dl class="pt-settings__facts"><dt>WhatsApp</dt><dd id="wa-status">—</dd></dl>
        </aside>
      </div>
    </section>

    <!-- PLANILHA DE COMPRAS -->
    <section class="pt-settings__panel" id="sec-compras" hidden>
      <header class="pt-settings__head"><h2>Planilha de compras (Google)</h2><p>Cada item adicionado em <b>Lista de Compras</b> vira uma linha na planilha, no padrão dela; ao receber, a linha passa para <b>Instalado / Finalizado</b>.</p></header>
      <div class="pt-settings__cols">
        <form id="sheet-form" class="pt-card">
          <div class="pt-settings__row"><div id="sheet-status"></div></div>
          <div class="pt-field"><label class="pt-label" for="g-url">URL do App da Web (Apps Script)</label>
            <input class="pt-input" id="g-url" maxlength="300" placeholder="https://script.google.com/macros/s/.../exec" autocomplete="off"></div>
          <div class="pt-field"><label class="pt-label" for="g-sheet">Aba da lista</label>
            <input class="pt-input" id="g-sheet" maxlength="100" placeholder="em branco = primeira aba da planilha">
            <div class="pt-field-help">Mudou a aba? Copie o script de novo e atualize no Apps Script.</div></div>
          <label class="pt-check"><input type="checkbox" id="g-enabled" checked> Sincronização ligada</label>
          <div class="pt-settings__actions">
            <button type="submit" class="pt-btn pt-btn--brand"><i class="fa-solid fa-check"></i> Salvar</button>
            <button type="button" class="pt-btn pt-btn--ghost" id="btn-sheet-test"><i class="fa-solid fa-plug-circle-check"></i> Testar conexão</button>
          </div>
          <div id="sheet-test-result" class="pt-muted" style="font-size:12px;margin-top:10px;"></div>
          <div class="pt-field" style="margin-top:14px;"><label class="pt-label">Código do Apps Script</label>
            <div class="pt-settings__actions" style="margin:0 0 8px;">
              <button type="button" class="pt-btn pt-btn--ghost pt-btn--sm" id="btn-sheet-script"><i class="fa-solid fa-code"></i> Mostrar código</button>
              <button type="button" class="pt-btn pt-btn--ghost pt-btn--sm" id="btn-sheet-copy" hidden><i class="fa-solid fa-copy"></i> Copiar</button>
              <button type="button" class="pt-btn pt-btn--ghost pt-btn--sm" id="btn-sheet-token"><i class="fa-solid fa-key"></i> Gerar novo token</button>
            </div>
            <textarea class="pt-input pt-code-box" id="g-script" readonly hidden></textarea>
            <div class="pt-field-help">O código contém o token que autoriza o Parque a escrever na planilha: não compartilhe.</div></div>
        </form>
        <aside class="pt-card pt-settings__aside">
          <div class="pt-label">Ligar a planilha em 4 passos</div>
          <ol class="pt-steps">
            <li>Clique em <b>Mostrar código</b> e depois em <b>Copiar</b>.</li>
            <li>Na planilha: <b>Extensões → Apps Script</b>. Apague o conteúdo, cole o código e salve.</li>
            <li><b>Implantar → Nova implantação → App da Web</b>. Executar como: <b>Eu</b>; Quem pode acessar: <b>Qualquer pessoa</b>. Autorize.</li>
            <li>Cole a URL (termina em <code>/exec</code>) aqui, salve e clique em <b>Testar conexão</b>.</li>
          </ol>
          <p class="pt-muted" style="font-size:12px;margin:0;">As colunas são achadas pelo cabeçalho (Status, Produto, Qtd, Valor Unit, Frete, Valor Total, Justificativa, Fornecedor, Link). Linhas novas entram abaixo da última com produto, com a formatação da linha de cima.</p>
        </aside>
      </div>
    </section>
  </div>
</div>

<script>
let currentSettings = null;

// ---------------------------------------------------------------- seções (#plataforma, #notificacoes)
function showSection(name) {
  if (!document.getElementById("sec-" + name)) name = "plataforma";
  document.querySelectorAll(".pt-settings__panel").forEach((p) => { p.hidden = p.id !== "sec-" + name; });
  document.querySelectorAll("[data-section]").forEach((a) => {
    a.classList.toggle("active", a.dataset.section === name);
    if (a.dataset.section === name) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
}
window.addEventListener("hashchange", () => showSection(location.hash.slice(1)));
showSection(location.hash.slice(1));

async function load() {
  currentSettings = await PT.get("/api/settings/public");
  document.getElementById("p-name").value = currentSettings.platform.name;
  document.getElementById("p-author").value = currentSettings.platform.author;
  updateFooterPreview();
}

// ---------------------------------------------------------------- plataforma
function updateFooterPreview() {
  document.getElementById("pv-footer-name").textContent = (document.getElementById("p-name").value || "—") + " · versão <?= h($version) ?>";
  document.getElementById("pv-footer-author").textContent = "Desenvolvido por " + (document.getElementById("p-author").value || "—");
}
["p-name", "p-author"].forEach((id) => document.getElementById(id).addEventListener("input", updateFooterPreview));
document.getElementById("platform-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await PT.put("/api/settings/platform", { name: document.getElementById("p-name").value.trim(), author: document.getElementById("p-author").value.trim() });
    PT.toast("Identidade da plataforma atualizada."); location.reload();
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
});

// ---------------------------------------------------------------- notificações por e-mail
function renderSmtp(cfg) {
  document.getElementById("s-host").value = cfg.host || "";
  document.getElementById("s-port").value = cfg.port || 587;
  document.getElementById("s-user").value = cfg.user || "";
  document.getElementById("s-sender").value = (cfg.sender && cfg.sender !== cfg.user) ? cfg.sender : "";
  document.getElementById("s-starttls").checked = cfg.starttls !== false;
  document.getElementById("s-password").value = "";
  document.getElementById("s-password").placeholder = cfg.has_password ? "•••••••• (salva) — em branco = manter" : "senha de app";
  document.getElementById("smtp-status").innerHTML = cfg.host
    ? '<span class="pt-badge pt-badge--ok">Configurado</span> <span class="pt-muted" style="font-size:12px;">' + PT.esc(cfg.host + ":" + cfg.port) + (cfg.source === "env" ? " (pelo .env)" : "") + "</span>"
    : '<span class="pt-badge pt-badge--warn">Não configurado</span> <span class="pt-muted" style="font-size:12px;">alertas por e-mail ficam como "não enviado"</span>';
  document.getElementById("wa-status").textContent = cfg.whatsapp_provider === "none" ? "desativado nesta versão (somente e-mail)" : cfg.whatsapp_provider;
}
async function loadSmtp() {
  try { renderSmtp(await PT.get("/api/settings/notifications")); } catch (err) { PT.toast(PT.errMsg(err), "error"); }
}
document.getElementById("btn-gmail").addEventListener("click", () => {
  document.getElementById("s-host").value = "smtp.gmail.com";
  document.getElementById("s-port").value = 587;
  document.getElementById("s-starttls").checked = true;
  document.getElementById("s-user").focus();
});
document.getElementById("smtp-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const cfg = await PT.put("/api/settings/notifications/smtp", {
      host: document.getElementById("s-host").value.trim(), port: parseInt(document.getElementById("s-port").value, 10) || 587,
      user: document.getElementById("s-user").value.trim(), password: document.getElementById("s-password").value || null,
      sender: document.getElementById("s-sender").value.trim(), starttls: document.getElementById("s-starttls").checked,
    });
    renderSmtp(cfg);
    PT.toast('Configuração de e-mail salva. Use "Enviar e-mail de teste" para conferir.');
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
});
document.getElementById("btn-test-email").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  const to = prompt("Enviar o teste para qual e-mail? (em branco = o seu e-mail cadastrado)", "");
  if (to === null) return;
  btn.disabled = true;
  try {
    const r = await PT.post("/api/settings/notifications/test-email", { to: to.trim() || null });
    if (r.status === "sent") PT.toast("E-mail de teste enviado para " + r.to + ". Confira a caixa de entrada (e o spam).");
    else PT.toast("Não enviado (" + r.status + "): " + (r.error || ""), "error");
  } catch (err) { PT.toast(PT.errMsg(err), "error"); } finally { btn.disabled = false; }
});

// ---------------------------------------------------------------- planilha de compras
function renderSheet(cfg) {
  document.getElementById("g-url").value = cfg.url || "";
  document.getElementById("g-sheet").value = cfg.sheet_name || "";
  document.getElementById("g-enabled").checked = cfg.enabled !== false;
  document.getElementById("sheet-status").innerHTML = cfg.configured
    ? '<span class="pt-badge pt-badge--ok">Ligada</span>'
    : '<span class="pt-badge pt-badge--warn">' + (cfg.url ? "Desligada" : "Não configurada") + '</span> <span class="pt-muted" style="font-size:12px;">os itens ficam só no Parque</span>';
}
async function loadSheet() {
  try { renderSheet(await PT.get("/api/purchases/sheet/config")); } catch (err) { PT.toast(PT.errMsg(err), "error"); }
}
async function showScript() {
  const box = document.getElementById("g-script");
  const res = await fetch(PT.url("/api/purchases/sheet/script"), { credentials: "same-origin" });   // texto puro, não JSON
  if (!res.ok) { PT.toast("Não foi possível obter o código (" + res.status + ").", "error"); return; }
  box.value = await res.text();
  box.hidden = false;
  document.getElementById("btn-sheet-copy").hidden = false;
}
document.getElementById("sheet-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    renderSheet(await PT.put("/api/purchases/sheet/config", { url: document.getElementById("g-url").value.trim(),
      sheet_name: document.getElementById("g-sheet").value.trim(), enabled: document.getElementById("g-enabled").checked }));
    PT.toast('Planilha salva. Clique em "Testar conexão".');
    if (!document.getElementById("g-script").hidden) showScript();
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
});
document.getElementById("btn-sheet-test").addEventListener("click", async (e) => {
  const btn = e.currentTarget, out = document.getElementById("sheet-test-result");
  btn.disabled = true; out.textContent = "Testando...";
  try {
    const r = await PT.post("/api/purchases/sheet/test");
    if (!r.ok) { out.innerHTML = '<span style="color:var(--pt-bad);">' + PT.esc(r.error) + "</span>"; return; }
    const names = { status: "Status", produto: "Produto", qtd: "Qtd", unit: "Valor unit.", frete: "Frete", total: "Valor total", justificativa: "Justificativa", fornecedor: "Fornecedor", link: "Link" };
    const letter = (n) => { let s = ""; while (n > 0) { s = String.fromCharCode(65 + (n - 1) % 26) + s; n = Math.floor((n - 1) / 26); } return s; };
    const cols = Object.keys(names).map((k) => names[k] + ": " + (r.columns[k] ? letter(r.columns[k]) : "não achada")).join(" · ");
    out.innerHTML = '<span style="color:var(--pt-ok);"><i class="fa-solid fa-check"></i> Conectado</span> à planilha <b>' + PT.esc(r.spreadsheet) + "</b>, aba <b>" + PT.esc(r.sheet) + "</b>. "
      + (r.header_found ? "Cabeçalho na linha " + r.header_row : "Cabeçalho não reconhecido: usando as posições padrão") + ". Última linha com produto: " + r.last_row + ".<br>" + PT.esc(cols);
  } catch (err) { out.textContent = PT.errMsg(err); } finally { btn.disabled = false; }
});
document.getElementById("btn-sheet-script").addEventListener("click", showScript);
document.getElementById("btn-sheet-copy").addEventListener("click", async () => {
  PT.toast((await PT.copyText(document.getElementById("g-script").value)) ? "Código copiado. Cole no Apps Script da planilha." : "Não foi possível copiar: selecione o texto e copie manualmente.");
});
document.getElementById("btn-sheet-token").addEventListener("click", async () => {
  if (!confirm("Gerar um novo token? O script que está na planilha para de funcionar até você colar o código novo.")) return;
  try { renderSheet(await PT.post("/api/purchases/sheet/token")); await showScript(); PT.toast("Token novo gerado. Copie o código e atualize o Apps Script (Nova versão)."); }
  catch (err) { PT.toast(PT.errMsg(err), "error"); }
});

// ---------------------------------------------------------------- agentes
const AG_STATES = { current: ["Em dia", "ok"], outdated: ["Desatualizado", "warn"], manual: ["Reinstalar uma vez", "bad"], unknown: ["Versão desconhecida", "muted"] };
function renderAgents(r) {
  const c = r.counts;
  document.getElementById("ag-status").innerHTML = r.version
    ? `Versão no servidor: <b>v${PT.esc(r.version)}</b> · <span class="pt-badge pt-badge--ok">${c.current} em dia</span> ` +
      `<span class="pt-badge pt-badge--warn">${c.outdated} se atualizam sozinhos</span> <span class="pt-badge pt-badge--bad">${c.manual} reinstalar uma vez</span>`
    : '<span class="pt-badge pt-badge--bad">Arquivo do agente não encontrado no servidor</span>';
  document.querySelectorAll("[data-ag-version]").forEach((el) => { el.textContent = r.version || "x"; });
  document.getElementById("ag-auto").checked = !!r.auto;
  document.getElementById("btn-ag-all").disabled = !c.outdated;
  document.getElementById("ag-list").innerHTML = r.agents.length ? r.agents.map((a) => {
    const [label, cls] = AG_STATES[a.update_state] || AG_STATES.unknown;
    return `<tr><td>${PT.esc(a.hostname)}</td><td>${PT.esc(a.store_code || "—")}</td><td>${a.agent_version ? "v" + PT.esc(a.agent_version) : "—"}</td>` +
      `<td><span class="pt-badge pt-badge--${cls}">${label}</span>${a.agent_update_requested && a.update_state === "outdated" ? ' <span class="pt-muted" style="font-size:12px;">pedida</span>' : ""}</td>` +
      `<td>${PT.esc(PT.fmtRelative(a.last_seen))}</td></tr>`;
  }).join("") : '<tr><td colspan="5" class="pt-muted">Nenhum equipamento com agente.</td></tr>';
}
async function loadAgents() {
  try { renderAgents(await PT.get("/api/settings/agents")); } catch (err) { document.getElementById("ag-status").textContent = PT.errMsg(err); }
}
document.getElementById("ag-auto").addEventListener("change", async (e) => {
  try {
    renderAgents(await PT.put("/api/settings/agents", { auto: e.target.checked }));
    PT.toast(e.target.checked ? "Atualização automática ligada: os agentes desatualizados se atualizam no próximo reporte." : "Atualização automática desligada.");
  } catch (err) { e.target.checked = !e.target.checked; PT.toast(PT.errMsg(err), "error"); }
});
document.getElementById("btn-ag-all").addEventListener("click", async (e) => {
  e.currentTarget.disabled = true;
  try { const r = await PT.post("/api/settings/agents/update-all"); renderAgents(r); PT.toast(r.requested + " agente(s) vão se atualizar no próximo reporte."); }
  catch (err) { PT.toast(PT.errMsg(err), "error"); e.currentTarget.disabled = false; }
});

document.addEventListener("pt:ready", load);
document.addEventListener("pt:ready", loadAgents);
document.addEventListener("pt:ready", loadSmtp);
<?php if (PARQUE_COMPRAS): ?>document.addEventListener("pt:ready", loadSheet);<?php endif; ?>
</script>
<?php
parque_render_shell_end();
parque_page_foot();
