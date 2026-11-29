<?php
require_once __DIR__ . '/../src/bootstrap.php';
parque_page_head('Trocar senha');
?>
<div class="pt-login-wrap">
  <div class="pt-login-card">
    <div class="pt-login-logo">
      <div class="pt-brand__icon"><i class="fa-solid fa-key"></i></div>
      <div><b style="font-size:17px;">Defina uma nova senha</b><br>
        <span class="pt-muted" style="font-size:12px;">É necessário trocar a senha provisória antes de continuar</span></div>
    </div>
    <div id="pt-alert"></div>
    <form id="pt-form">
      <div class="pt-field">
        <label class="pt-label" for="f-cur">Senha atual</label>
        <div class="pt-password-field">
          <input class="pt-input" id="f-cur" type="password" autocomplete="current-password" required style="padding-right:38px;">
          <button type="button" class="pt-password-toggle" data-toggle="f-cur" tabindex="-1"><i class="fa-solid fa-eye"></i></button>
        </div>
      </div>
      <div class="pt-field">
        <label class="pt-label" for="f-new">Nova senha</label>
        <div class="pt-password-field">
          <input class="pt-input" id="f-new" type="password" autocomplete="new-password" required minlength="4" style="padding-right:38px;">
          <button type="button" class="pt-password-toggle" data-toggle="f-new" tabindex="-1"><i class="fa-solid fa-eye"></i></button>
        </div>
        <div class="pt-field-help">Mínimo 4 caracteres, qualquer combinação. Só não pode ser a senha padrão (troque@agora).</div>
      </div>
      <div class="pt-field">
        <label class="pt-label" for="f-conf">Confirmar nova senha</label>
        <div class="pt-password-field">
          <input class="pt-input" id="f-conf" type="password" autocomplete="new-password" required style="padding-right:38px;">
          <button type="button" class="pt-password-toggle" data-toggle="f-conf" tabindex="-1"><i class="fa-solid fa-eye"></i></button>
        </div>
      </div>
      <button type="submit" class="pt-btn pt-btn--brand" style="width:100%;justify-content:center;" id="pt-submit">
        <i class="fa-solid fa-check"></i> Salvar e entrar novamente
      </button>
    </form>
  </div>
</div>
<script>
document.querySelectorAll("[data-toggle]").forEach(function (btn) {
  btn.addEventListener("click", function () {
    const input = document.getElementById(btn.dataset.toggle);
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    btn.innerHTML = '<i class="fa-solid ' + (show ? "fa-eye-slash" : "fa-eye") + '"></i>';
  });
});
document.getElementById("pt-form").addEventListener("submit", async function (e) {
  e.preventDefault();
  const alertBox = document.getElementById("pt-alert");
  alertBox.innerHTML = "";
  const cur = document.getElementById("f-cur").value;
  const nw = document.getElementById("f-new").value;
  const conf = document.getElementById("f-conf").value;
  if (nw !== conf) { alertBox.innerHTML = '<div class="pt-field-error" style="margin-bottom:12px;">As senhas não coincidem.</div>'; return; }
  const btn = document.getElementById("pt-submit");
  btn.disabled = true;
  try {
    await PT.post("/api/auth/change-password", { current_password: cur, new_password: nw });
    PT.toast("Senha alterada. Faça login novamente.");
    location.href = PT.url("/login.php");
  } catch (err) {
    alertBox.innerHTML = '<div class="pt-field-error" style="margin-bottom:12px;">' + PT.esc(PT.errMsg(err)) + "</div>";
  } finally {
    btn.disabled = false;
  }
});
// se a pessoa nem estiver logada, manda para o login
PT.get("/api/auth/me").catch(() => { location.href = PT.url("/login.php"); });
</script>
<?php parque_render_footer(); ?>
<?php parque_page_foot(); ?>
