<?php
/**
 * Parque Tecnológico - bootstrap do frontend PHP.
 *
 * Este frontend é deliberadamente fino: toda a lógica de negócio (auth,
 * equipamentos, alertas...) já vive na API FastAPI. O PHP aqui cuida de:
 *   - layout compartilhado (header/footer/tema) nos moldes do intranet.exemplo.com.br
 *   - buscar no servidor as cores/identidade atuais (para não "piscar" ao carregar)
 *   - servir os arquivos estáticos das páginas, que falam com a API via fetch()
 *
 * Não há sessão PHP própria: a sessão de verdade é o cookie httponly
 * emitido pela API (mesma origem, graças ao proxy reverso do Apache).
 */
declare(strict_types=1);

define('PARQUE_ROOT', dirname(__DIR__, 2));
define('PARQUE_VERSION', trim((string) @file_get_contents(PARQUE_ROOT . '/VERSION')) ?: '0.0.0');
/** Caminho base quando o app é publicado sob um prefixo no gateway Nginx (ex.: "/parq"); vazio = raiz. */
define('PARQUE_BASE', rtrim((string) getenv('BASE_PATH'), '/'));
/** Tela de aplicações do gateway (ex.: "/"): quando definida, o botão Sair volta para ela em vez de encerrar a sessão. */
define('PARQUE_PORTAL', (string) getenv('PORTAL_URL'));
define('PARQUE_COMPRAS', getenv('COMPRAS_ENABLED') !== '0');   // produção: desligada até a liderança aprovar

/** URL interna do app com o caminho base: url('/dashboard.php') -> "/parq/dashboard.php". */
function url(string $path): string
{
    return PARQUE_BASE . $path;
}

/** Chama a API interna (mesma rede docker) para pegar tema/identidade sem depender do navegador. */
function parque_public_settings(): array
{
    static $cache = null;
    if ($cache !== null) {
        return $cache;
    }
    $default = [
        'theme' => ['brand' => '#1f64c8', 'accent' => '#0f7a8a', 'base' => '#e3e5e7', 'surface' => '#f4f5f6',   // = DEFAULT_THEME (backend/app/themes.py)
                    'line' => '#cfd3d6', 'ink' => '#1d2023', 'mute' => '#5a6168'],
        'platform' => ['name' => 'Parque Tecnológico', 'author' => 'Equipe de TI'],
        'version' => PARQUE_VERSION,
    ];
    $base = getenv('BACKEND_INTERNAL_URL') ?: 'http://backend:8000';
    $ctx = stream_context_create(['http' => ['timeout' => 2]]);
    $raw = @file_get_contents($base . '/api/settings/public', false, $ctx);
    if ($raw === false) {
        return $cache = $default;
    }
    $data = json_decode($raw, true);
    return $cache = is_array($data) ? array_replace_recursive($default, $data) : $default;
}

function h(?string $value): string
{
    return htmlspecialchars($value ?? '', ENT_QUOTES, 'UTF-8');
}

/** Página exige que o navegador já tenha um usuário logado; a checagem REAL acontece via JS + /api/auth/me.
 *  $opts: head_extra (HTML extra no <head>), user_theme (false = ignora as cores do usuário, ex.: tela de login). */
function parque_page_head(string $title, array $opts = []): void
{
    $settings = parque_public_settings();
    $theme = $settings['theme'];
    $platform = $settings['platform'];
    ?>
<!DOCTYPE html>
<html lang="pt-BR" data-no-terms>
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<title><?= h($title) ?> · Parque</title>
<link rel="icon" type="image/png" href="/inova/favicon.png">
<link rel="stylesheet" href="<?= h(url('/assets/css/styles.css')) ?>?v=<?= h($settings['version']) ?>">
<link rel="stylesheet" href="/_portal/inova-apps.css">
<link rel="stylesheet" href="<?= h(url('/assets/css/inova.css')) ?>?v=<?= h($settings['version']) ?>">
<link rel="preload" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css" as="style" onload="this.onload=null;this.rel='stylesheet'">
<noscript><link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css"></noscript>
<style>
:root {
    --pt-brand: <?= h($theme['brand']) ?>;
    --pt-accent: <?= h($theme['accent']) ?>;
    --pt-base: <?= h($theme['base']) ?>;
    --pt-surface: <?= h($theme['surface']) ?>;
    --pt-line: <?= h($theme['line']) ?>;
    --pt-ink: <?= h($theme['ink']) ?>;
    --pt-mute: <?= h($theme['mute']) ?>;
}
</style>
<script>window.PT_BASE = <?= json_encode(PARQUE_BASE, JSON_UNESCAPED_SLASHES | JSON_HEX_TAG) ?>; window.PT_PORTAL = <?= json_encode(PARQUE_PORTAL, JSON_UNESCAPED_SLASHES | JSON_HEX_TAG) ?>;</script>
<?php if (($opts['user_theme'] ?? true) !== false): ?>
<script>
/* cores escolhidas pelo usuário (Minhas preferências), aplicadas antes de desenhar; a API confirma depois */
try { var t = JSON.parse(localStorage.getItem("pt_user_theme") || "null");
  if (t) ["brand","accent","base","surface","line","ink","mute"].forEach(function (k) {
    if (/^#[0-9a-fA-F]{6}$/.test(t[k] || "")) document.documentElement.style.setProperty("--pt-" + k, t[k]); }); } catch (e) {}
</script>
<?php endif; ?>
<?php if (!empty($opts['head_extra'])): echo $opts['head_extra']; endif; ?>
</head>
<body class="pt-body">
<script src="<?= h(url('/assets/js/common.js')) ?>?v=<?= h($settings['version']) ?>"></script>
<?php
}

/** Rodapé fixo no fim da página: nome da plataforma, versão e autor. */
function parque_render_footer(): void
{
    $settings = parque_public_settings();
    ?>
<footer class="pt-app-footer">
    <span><?= h($settings['platform']['name']) ?> &middot; versão <?= h($settings['version']) ?></span>
    <span>Desenvolvido por <?= h($settings['platform']['author']) ?></span>
</footer>
<?php
}

function parque_page_foot(array $opts = []): void
{
    $settings = parque_public_settings();
    if (!empty($opts['scripts'])) {
        foreach ($opts['scripts'] as $src) {
            echo '<script src="' . h(url($src)) . '?v=' . h($settings['version']) . '"></script>' . "\n";
        }
    }
    echo "</body>\n</html>\n";
}
