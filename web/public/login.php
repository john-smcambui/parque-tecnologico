<?php
require_once __DIR__ . '/../src/bootstrap.php';
parque_page_head('Entrar', ['user_theme' => false]);
?>
<div class="pt-login-wrap">
  <div class="pt-login-card">
    <div class="pt-login-logo">
      <div class="pt-brand__icon"><i class="fa-solid fa-microchip"></i></div>
      <div><b style="font-size:17px;"><?= h(parque_public_settings()['platform']['name']) ?></b><br>
        <span class="pt-muted" style="font-size:12px;">Acesso restrito</span></div>
    </div>

    <div id="pt-login-alert"></div>

    <form id="pt-login-form" autocomplete="on">
      <div class="pt-field">
        <label class="pt-label" for="f-user">Usuário</label>
        <input class="pt-input" id="f-user" name="username" autocomplete="username" required autofocus>
      </div>
      <div class="pt-field">
        <label class="pt-label" for="f-pass">Senha</label>
        <div class="pt-password-field">
          <input class="pt-input" id="f-pass" name="password" type="password" autocomplete="current-password" required style="padding-right:38px;">
          <button type="button" class="pt-password-toggle" id="f-pass-toggle" aria-label="Mostrar senha" tabindex="-1"><i class="fa-solid fa-eye"></i></button>
        </div>
      </div>

      <!-- campo-isca: pessoas nunca preenchem isto; se vier preenchido, é automação -->
      <div class="pt-honeypot" aria-hidden="true">
        <label>Não preencha este campo<input type="text" id="f-website" name="website" tabindex="-1" autocomplete="off"></label>
      </div>

      <label class="pt-checkbox-row" id="pt-captcha-row">
        <input type="checkbox" id="f-captcha" tabindex="-1" disabled>
        <span id="pt-captcha-label">Não sou um robô</span>
        <i class="fa-solid fa-circle-notch pt-spin pt-spinner" style="margin-left:auto;"></i>
      </label>

      <button type="submit" class="pt-btn pt-btn--brand" style="width:100%;justify-content:center;" id="pt-login-submit" disabled>
        <i class="fa-solid fa-right-to-bracket"></i> Entrar
      </button>
    </form>
  </div>
</div>

<script>
try { sessionStorage.removeItem("pt_nav_open"); } catch (e) {}   // entrar de novo: menus do Parque começam fechados
(function () {
  let challengeToken = null, captchaPass = null, interactions = 0, verifying = false;

  function countInteraction() { interactions++; }
  ["mousemove", "keydown", "touchstart", "click"].forEach((ev) => document.addEventListener(ev, countInteraction, { passive: true }));

  async function loadChallenge() {
    challengeToken = null; captchaPass = null;
    try {
      const ch = await PT.get("/api/auth/challenge");
      challengeToken = ch.token;
    } catch (e) {
      PT.toast("Não foi possível carregar a verificação. Recarregue a página.", "error");
    }
  }

  const box = document.getElementById("f-captcha");
  const row = document.getElementById("pt-captcha-row");
  const label = document.getElementById("pt-captcha-label");
  const submitBtn = document.getElementById("pt-login-submit");

  box.addEventListener("change", async function () {
    if (!box.checked) { captchaPass = null; submitBtn.disabled = true; return; }
    if (!challengeToken || verifying) { box.checked = false; return; }
    verifying = true;
    row.classList.add("checking");
    label.textContent = "Verificando...";
    try {
      const res = await PT.post("/api/auth/challenge/verify", { token: challengeToken, interactions, website: document.getElementById("f-website").value });
      captchaPass = res.pass;
      label.textContent = "Verificado";
      submitBtn.disabled = false;
    } catch (err) {
      box.checked = false;
      label.textContent = "Não sou um robô";
      PT.toast(PT.errMsg(err), "error");
      await loadChallenge();
    } finally {
      verifying = false;
      row.classList.remove("checking");
    }
  });

  document.getElementById("f-pass-toggle").addEventListener("click", function () {
    const input = document.getElementById("f-pass");
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    this.innerHTML = '<i class="fa-solid ' + (show ? "fa-eye-slash" : "fa-eye") + '"></i>';
  });

  document.getElementById("pt-login-form").addEventListener("submit", async function (e) {
    e.preventDefault();
    const alertBox = document.getElementById("pt-login-alert");
    alertBox.innerHTML = "";
    if (!captchaPass) { PT.toast("Marque a caixa 'Não sou um robô'.", "error"); return; }
    submitBtn.disabled = true;
    submitBtn.innerHTML = '<i class="fa-solid fa-circle-notch pt-spin"></i> Entrando...';
    try {
      await PT.post("/api/auth/login", {
        username: document.getElementById("f-user").value.trim(),
        password: document.getElementById("f-pass").value,
        captcha: captchaPass,
      });
      const params = new URLSearchParams(location.search);
      location.href = PT.safeNext(params.get("next") && PT.url(params.get("next")), "/dashboard.php");
    } catch (err) {
      alertBox.innerHTML = '<div class="pt-field-error" style="margin-bottom:12px;">' + PT.esc(PT.errMsg(err)) + "</div>";
      box.checked = false; captchaPass = null;
      label.textContent = "Não sou um robô";
      await loadChallenge();
    } finally {
      submitBtn.disabled = !captchaPass;
      submitBtn.innerHTML = '<i class="fa-solid fa-right-to-bracket"></i> Entrar';
    }
  });

  loadChallenge().then(() => { box.disabled = false; row.querySelector(".pt-spinner").style.display = "none"; });
})();
</script>
<?php parque_render_footer(); ?>
<?php parque_page_foot(); ?>
