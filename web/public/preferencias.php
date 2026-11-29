<?php
require_once __DIR__ . '/../src/bootstrap.php';
require_once __DIR__ . '/../src/nav.php';
parque_page_head('Configurações · Minhas preferências');
parque_render_shell_start('preferencias.php');
parque_render_topbar('Configurações · Minhas preferências', 'Valem só para o seu usuário, em qualquer computador');
?>
<div class="pt-settings">
  <nav class="pt-settings__nav" aria-label="Seções das preferências">
    <a href="#aparencia" data-section="aparencia"><i class="fa-solid fa-palette"></i><span><b>Aparência</b><small>Cores da sua tela</small></span></a>
    <a href="#conexao" data-section="conexao"><i class="fa-solid fa-plug"></i><span><b>Conexão remota</b><small>Programas do menu Conectar</small></span></a>
    <a href="#alarme" data-section="alarme"><i class="fa-solid fa-volume-high"></i><span><b>Alarme sonoro</b><small>Servidor e roteador/UTM offline</small></span></a>
  </nav>

  <div class="pt-settings__body">
    <!-- APARÊNCIA -->
    <section class="pt-settings__panel" id="sec-aparencia" hidden>
      <header class="pt-settings__head"><h2>Aparência</h2><p>Escolha uma paleta pronta ou ajuste cada cor. A pré-visualização muda na hora; ao <b>Salvar</b>, as cores passam a valer para você em todas as páginas (os outros usuários não são afetados).</p></header>
      <div class="pt-label">Paletas prontas</div>
      <div class="pt-presets" id="presets"></div>
      <div class="pt-settings__cols pt-settings__cols--theme">
        <form id="theme-form" class="pt-card">
          <div class="pt-settings__row"><div id="theme-status"></div></div>
          <div class="pt-color-grid" id="theme-fields"></div>
          <div class="pt-settings__actions">
            <button type="submit" class="pt-btn pt-btn--brand"><i class="fa-solid fa-check"></i> Salvar minhas cores</button>
            <button type="button" class="pt-btn pt-btn--ghost" id="btn-undo" title="Volta às cores salvas">Desfazer</button>
            <button type="button" class="pt-btn pt-btn--ghost" id="btn-default" title="Remove a personalização e usa as cores padrão do sistema">Usar tema padrão</button>
          </div>
        </form>
        <aside class="pt-settings__aside">
          <div class="pt-label">Pré-visualização</div>
          <div class="pt-theme-preview" id="theme-preview">
            <div class="tp-side">
              <div class="tp-brand"><span class="tp-logo"><i class="fa-solid fa-microchip"></i></span><b>Parque</b></div>
              <div class="tp-link active"><i class="fa-solid fa-gauge-high"></i> Painel</div>
              <div class="tp-link"><i class="fa-solid fa-diagram-project"></i> Mapa</div>
              <div class="tp-link"><i class="fa-solid fa-warehouse"></i> Almoxarifado</div>
            </div>
            <div class="tp-main">
              <div class="tp-top">Painel <span class="tp-dot"></span></div>
              <div class="tp-cards">
                <div class="tp-card"><small>Online</small><b class="tp-ok">42</b></div>
                <div class="tp-card"><small>Alertas</small><b class="tp-accent">3</b></div>
              </div>
              <div class="tp-card tp-wide">
                <div class="tp-row"><span>PDV-04</span><span class="tp-badge">ONLINE</span></div>
                <div class="tp-row tp-mute"><span>Texto secundário</span><span>12 ms</span></div>
              </div>
              <div class="tp-buttons"><span class="tp-btn">Salvar</span><span class="tp-btn tp-ghost">Cancelar</span></div>
            </div>
          </div>
        </aside>
      </div>
    </section>

    <!-- CONEXÃO REMOTA -->
    <section class="pt-settings__panel" id="sec-conexao" hidden>
      <header class="pt-settings__head"><h2>Conexão remota</h2><p>Programas que aparecem no botão <b>Conectar</b> (lista de Equipamentos) e no <b>botão direito</b> do Mapa. O programa precisa estar instalado neste computador; o RDP já vem com o Windows.</p></header>
      <div class="pt-settings__cols">
        <form id="remote-form" class="pt-card">
          <div class="pt-label">Exibir no menu Conectar</div>
          <div id="remote-methods"></div>
          <div class="pt-field" style="margin-top:14px;"><label class="pt-label" for="r-anydesk">Como abrir o AnyDesk</label>
            <select class="pt-select" id="r-anydesk" style="max-width:420px;"></select>
            <div class="pt-field-help">O Conector do Parque abre o AnyDesk instalado já conectando no ID. Os links anydesk: dependem do navegador e nem sempre preenchem o ID.
              Cliente personalizado é o gerado no portal my.anydesk (com a marca da empresa); o prefixo aparece no portal.</div></div>
          <div class="pt-field" id="r-anydesk-prefix-field" hidden><label class="pt-label" for="r-anydesk-prefix">Prefixo do cliente AnyDesk personalizado</label>
            <input class="pt-input" id="r-anydesk-prefix" maxlength="32" placeholder="ex.: abc12345" spellcheck="false" style="max-width:260px;"></div>
          <div class="pt-field"><label class="pt-label" for="r-ssh-user">Usuário padrão do SSH</label>
            <input class="pt-input" id="r-ssh-user" maxlength="32" placeholder="em branco = o programa pergunta" spellcheck="false" style="max-width:260px;"></div>
          <div class="pt-settings__actions"><button type="submit" class="pt-btn pt-btn--brand"><i class="fa-solid fa-check"></i> Salvar</button></div>
        </form>
        <aside class="pt-card pt-settings__aside">
          <div class="pt-label">UltraVNC e AnyDesk neste computador</div>
          <p style="margin:0;font-size:13px;">O navegador não consegue abrir programas sozinho. Instale <b>uma vez</b> o <b>Conector do Parque</b>
            em cada computador que vai usar o sistema: ele encontra o UltraVNC e o AnyDesk instalados (qualquer versão) e abre já conectado no equipamento.
            Não precisa ser Administrador. Quem tem o Conector UltraVNC 1.3.2 instala este por cima.</p>
          <div><a class="pt-btn pt-btn--brand pt-btn--sm" id="r-connector" href="#"><i class="fa-solid fa-download"></i> Baixar o Conector do Parque</a></div>
          <p class="pt-muted" style="font-size:12px;margin:0;">No primeiro clique em UltraVNC e em AnyDesk o navegador pergunta se pode abrir o "ParqueConector": marque <b>Sempre permitir</b> e confirme.</p>
          <div class="pt-label" style="margin-top:6px;">Como cada opção abre</div>
          <dl class="pt-settings__facts" id="remote-help"></dl>
          <p class="pt-muted" style="font-size:12px;margin:0;">Cada conexão aberta fica registrada na Auditoria (quem, quando e em qual equipamento).</p>
        </aside>
      </div>
    </section>

    <!-- ALARME SONORO -->
    <section class="pt-settings__panel" id="sec-alarme" hidden>
      <header class="pt-settings__head"><h2>Alarme sonoro</h2><p>Toca em qualquer tela do Parque aberta quando um <b>servidor</b> ou <b>roteador/UTM</b> fica offline, ou quando o roteador/UTM de uma loja para de responder (loja sem comunicação com as demais).</p></header>
      <div class="pt-settings__cols">
        <form id="alarm-form" class="pt-card">
          <label class="pt-check"><input type="checkbox" id="al-enabled"> Tocar o alarme neste usuário</label>
          <div class="pt-field" style="margin-top:12px;"><label class="pt-label" for="al-volume">Volume: <span id="al-volume-out"></span>%</label>
            <input type="range" id="al-volume" min="5" max="100" step="5" style="max-width:320px;width:100%;"></div>
          <div class="pt-field"><label class="pt-label" for="al-repeat">Repetir enquanto não for silenciado</label>
            <select class="pt-select" id="al-repeat" style="max-width:260px;">
              <option value="0">Não repetir (toca uma vez)</option><option value="1">A cada 1 minuto</option><option value="2">A cada 2 minutos</option>
              <option value="5">A cada 5 minutos</option><option value="10">A cada 10 minutos</option><option value="30">A cada 30 minutos</option>
            </select></div>
          <div class="pt-settings__actions">
            <button type="submit" class="pt-btn pt-btn--brand"><i class="fa-solid fa-check"></i> Salvar</button>
            <button type="button" class="pt-btn pt-btn--ghost" id="btn-alarm-test"><i class="fa-solid fa-play"></i> Testar som</button>
          </div>
        </form>
        <aside class="pt-card pt-settings__aside">
          <div class="pt-label">Como funciona</div>
          <ol class="pt-steps">
            <li>Quando o monitor confirma a queda (algumas tentativas seguidas sem resposta), aparece uma faixa vermelha no topo das telas e o alarme toca.</li>
            <li><b>Silenciar</b> na faixa para o som até aquele equipamento voltar; se ele cair de novo, toca de novo.</li>
            <li>O navegador só libera som depois de um clique na página: se a faixa mostrar <b>Ativar som</b>, clique nela uma vez.</li>
            <li>Com várias abas abertas, o alarme toca uma vez só.</li>
          </ol>
        </aside>
      </div>
    </section>
  </div>
</div>

<script src="<?= h(url('/assets/js/remote.js')) ?>"></script>
<script>
const COLOR_LABELS = { brand: "Cor principal (marca)", accent: "Cor de destaque", base: "Fundo", surface: "Superfície (cartões)", line: "Linhas/bordas", ink: "Texto", mute: "Texto secundário" };
const HEX = /^#[0-9a-fA-F]{6}$/;
let defaultTheme = null, savedTheme = null;     // savedTheme = null -> usa o padrão

// ---------------------------------------------------------------- seções (#aparencia, #conexao, #alarme)
function showSection(name) {
  if (!document.getElementById("sec-" + name)) name = "aparencia";
  document.querySelectorAll(".pt-settings__panel").forEach((p) => { p.hidden = p.id !== "sec-" + name; });
  document.querySelectorAll("[data-section]").forEach((a) => {
    a.classList.toggle("active", a.dataset.section === name);
    if (a.dataset.section === name) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
}
window.addEventListener("hashchange", () => showSection(location.hash.slice(1)));
showSection(location.hash.slice(1));

// ---------------------------------------------------------------- aparência
function themeFromForm() {
  const theme = {};
  Object.keys(COLOR_LABELS).forEach((k) => { theme[k] = document.getElementById("t-" + k + "-hex").value.trim(); });
  return theme;
}

/** aplica as cores só dentro da miniatura (a página continua com as cores salvas até Salvar) */
function preview(theme) {
  const el = document.getElementById("theme-preview");
  Object.entries(theme).forEach(([k, v]) => { if (HEX.test(v)) el.style.setProperty("--tp-" + k, v); });
}

function renderThemeFields(theme) {
  document.getElementById("theme-fields").innerHTML = Object.keys(COLOR_LABELS).map((k) => `
    <div class="pt-color-field">
      <input type="color" id="t-${k}" value="${theme[k]}" aria-label="${COLOR_LABELS[k]}">
      <div><label class="pt-label" for="t-${k}-hex">${COLOR_LABELS[k]}</label>
        <input class="pt-input" id="t-${k}-hex" value="${theme[k]}" maxlength="7" spellcheck="false"></div>
    </div>`).join("");
  Object.keys(COLOR_LABELS).forEach((k) => {
    const picker = document.getElementById("t-" + k), hex = document.getElementById("t-" + k + "-hex");
    picker.addEventListener("input", () => { hex.value = picker.value; hex.classList.remove("pt-invalid"); preview(themeFromForm()); markPreset(themeFromForm()); });
    hex.addEventListener("input", () => {
      const ok = HEX.test(hex.value.trim());
      hex.classList.toggle("pt-invalid", !ok);
      if (ok) { picker.value = hex.value.trim(); preview(themeFromForm()); markPreset(themeFromForm()); }
    });
  });
  preview(theme);
  markPreset(theme);
}

function markPreset(theme) {
  const key = JSON.stringify(theme);
  document.querySelectorAll("[data-preset]").forEach((b) => b.classList.toggle("active", b.dataset.preset === key));
}

function renderThemeStatus() {
  document.getElementById("theme-status").innerHTML = savedTheme
    ? '<span class="pt-badge pt-badge--ok">Cores personalizadas</span>'
    : '<span class="pt-badge pt-badge--muted">Usando o tema padrão</span>';
}

async function saveTheme(theme) {
  const prefs = await PT.put("/api/auth/preferences", { theme });
  PT.session.user.preferences = prefs;
  savedTheme = prefs.theme || null;
  PT.applyTheme(savedTheme);         // vale na hora, nesta e nas próximas páginas
  renderThemeStatus();
}

async function loadTheme() {
  const pub = await PT.get("/api/settings/public");
  defaultTheme = pub.theme;
  savedTheme = (PT.session.user.preferences || {}).theme || null;
  document.getElementById("presets").innerHTML = Object.entries(pub.presets).map(([name, t]) => `
    <button type="button" class="pt-preset" data-preset='${JSON.stringify(t)}' title="${PT.esc(name)}">
      <span class="pt-preset__swatch" style="background:${t.base};border-color:${t.line};">
        <i style="background:${t.surface};"></i><i style="background:${t.brand};"></i><i style="background:${t.accent};"></i>
      </span>
      <span class="pt-preset__name">${PT.esc(name)}</span>
    </button>`).join("");
  renderThemeFields(savedTheme || defaultTheme);
  renderThemeStatus();
}

document.getElementById("presets").addEventListener("click", (e) => {
  const btn = e.target.closest("[data-preset]");
  if (btn) renderThemeFields(JSON.parse(btn.dataset.preset));
});
document.getElementById("theme-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const theme = themeFromForm();
  const bad = Object.keys(theme).filter((k) => !HEX.test(theme[k]));
  if (bad.length) { PT.toast("Cor inválida em: " + bad.map((k) => COLOR_LABELS[k]).join(", ") + " (use #RRGGBB).", "error"); return; }
  try { await saveTheme(theme); PT.toast("Suas cores foram salvas."); } catch (err) { PT.toast(PT.errMsg(err), "error"); }
});
document.getElementById("btn-undo").addEventListener("click", () => renderThemeFields(savedTheme || defaultTheme));
document.getElementById("btn-default").addEventListener("click", async () => {
  try { await saveTheme(null); renderThemeFields(defaultTheme); PT.toast("Voltou ao tema padrão."); } catch (err) { PT.toast(PT.errMsg(err), "error"); }
});

// ---------------------------------------------------------------- conexão remota
function renderRemote() {
  const p = PT.remote.prefs();
  document.getElementById("remote-methods").innerHTML = PT.remote.ORDER.map((m) => {
    const info = PT.remote.METHODS[m];
    return `<label class="pt-check" style="display:flex;gap:10px;align-items:center;padding:6px 0;">
      <input type="checkbox" value="${m}" ${p.methods.includes(m) ? "checked" : ""}>
      <i class="fa-solid ${info.icon}" style="width:16px;text-align:center;color:var(--pt-mute);"></i> ${PT.esc(info.label)}</label>`;
  }).join("");
  document.getElementById("r-ssh-user").value = p.ssh_user;
  const opts = (map, cur) => Object.entries(map).map(([k, label]) => `<option value="${k}" ${k === cur ? "selected" : ""}>${PT.esc(label)}</option>`).join("");
  document.getElementById("r-connector").href = PT.remote.CONNECTOR_URL;
  document.getElementById("r-anydesk").innerHTML = opts(PT.remote.ANYDESK_FORMATS, p.anydesk_format);
  document.getElementById("r-anydesk-prefix").value = p.anydesk_prefix;
  toggleAnydeskPrefix();
  document.getElementById("remote-help").innerHTML = PT.remote.ORDER.map((m) =>
    `<dt>${PT.esc(PT.remote.METHODS[m].label)}</dt><dd>${PT.esc(PT.remote.METHODS[m].hint)}</dd>`).join("");
}

function toggleAnydeskPrefix() {
  document.getElementById("r-anydesk-prefix-field").hidden = !["custom", "msi"].includes(document.getElementById("r-anydesk").value);
}
document.getElementById("r-anydesk").addEventListener("change", toggleAnydeskPrefix);

document.getElementById("remote-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const methods = [...document.querySelectorAll("#remote-methods input:checked")].map((i) => i.value);
  try {
    PT.session.user.preferences = await PT.put("/api/auth/preferences", {
      remote: { methods, ssh_user: document.getElementById("r-ssh-user").value.trim(),
                anydesk_format: document.getElementById("r-anydesk").value, anydesk_prefix: document.getElementById("r-anydesk-prefix").value.trim() } });
    PT.toast(methods.length ? "Programas de conexão salvos." : "Salvo: o menu Conectar ficará sem programas.");
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
});

// ---------------------------------------------------------------- alarme sonoro
function renderAlarm() {
  const a = PT.alarmPrefs();
  document.getElementById("al-enabled").checked = a.enabled;
  document.getElementById("al-volume").value = a.volume;
  document.getElementById("al-volume-out").textContent = a.volume;
  const sel = document.getElementById("al-repeat");
  if (![...sel.options].some((o) => Number(o.value) === a.repeat_min)) sel.add(new Option("A cada " + a.repeat_min + " minutos", a.repeat_min));
  sel.value = String(a.repeat_min);
}
document.getElementById("al-volume").addEventListener("input", (e) => { document.getElementById("al-volume-out").textContent = e.target.value; });
document.getElementById("btn-alarm-test").addEventListener("click", async () => {
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!PT._audio && Ctx) PT._audio = new Ctx();
  if (PT._audio && PT._audio.state !== "running") { try { await PT._audio.resume(); } catch (e) {} }
  if (!PT.playAlarm(Number(document.getElementById("al-volume").value))) PT.toast("Este navegador não liberou o som.", "error");
});
document.getElementById("alarm-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    PT.session.user.preferences = await PT.put("/api/auth/preferences", { alarm: {
      enabled: document.getElementById("al-enabled").checked, volume: Number(document.getElementById("al-volume").value),
      repeat_min: Number(document.getElementById("al-repeat").value) } });
    PT.toast(document.getElementById("al-enabled").checked ? "Alarme salvo." : "Alarme desligado para o seu usuário.");
  } catch (err) { PT.toast(PT.errMsg(err), "error"); }
});

document.addEventListener("pt:ready", () => { loadTheme().catch((err) => PT.toast(PT.errMsg(err), "error")); renderRemote(); renderAlarm(); });
</script>
<?php
parque_render_shell_end();
parque_page_foot();
