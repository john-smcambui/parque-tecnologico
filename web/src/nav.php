<?php
/** Sidebar de navegação, compartilhada por todas as páginas internas. $active = slug da página atual. */
function parque_render_shell_start(string $active): void
{
    $items = [
        ['dashboard.php', 'fa-gauge-high', 'Painel', null],
        ['mapa.php', 'fa-eye', 'Visualização', null, [
            ['mapa.php', 'fa-diagram-project', 'Mapa Topológico'],
            ['loja.php', 'fa-map-location-dot', 'Visão em loja'],
        ]],
        ['equipamentos.php', 'fa-boxes-stacked', 'Equipamentos', null, [
            ['equipamentos.php', 'fa-list-ul', 'Levantamento'],
            ['programas.php', 'fa-list-check', 'Programas'],
            ['conflitos.php', 'fa-code-compare', 'Divergência'],
            ['adocao.php', 'fa-clipboard-check', 'Adoção'],
        ]],
        ['almoxarifado.php', 'fa-warehouse', 'Almoxarifado', null],
        ['compras.php', 'fa-cart-shopping', 'Lista de Compras', null],
        // sub-item: [página, ícone, nome, permissão]; o grupo some quando nenhum sub-item é permitido
        ['auditoria.php', 'fa-file-shield', 'Auditoria', null, [
            ['auditoria.php', 'fa-list-ul', 'Log', 'view_audit'],
            ['auditoria-relatorio.php', 'fa-chart-pie', 'Relatório', 'view_audit_report'],   // AUDIT_REPORT_ENABLED
            ['alertas.php', 'fa-bell', 'Alertas', null],
        ]],
        ['preferencias.php', 'fa-gear', 'Configurações', null, [
            ['preferencias.php', 'fa-user-gear', 'Minhas preferências', null],
            ['configuracoes.php', 'fa-sliders', 'Plataforma e Notificações', 'manage_settings'],
            ['lojas.php', 'fa-store', 'Filiais', 'edit_equipment'],
            ['setores.php', 'fa-people-group', 'Setores', 'edit_equipment'],
            ['downloads.php', 'fa-download', 'Downloads', null],
        ]],
    ];
    // Usuários e Níveis saiu do Parque: é uma aplicação própria no gateway (/usuarios/), como a documentação
    ?>
<script>
/* aplica a barra recolhida antes de desenhar (sem "piscar"); preferência salva neste navegador */
try { if (localStorage.getItem("pt_sidebar_collapsed") === "1") document.documentElement.classList.add("pt-collapsed"); } catch (e) {}
</script>
<div class="pt-shell">
    <aside class="pt-sidebar" id="pt-sidebar">
        <div class="pt-brand">
            <button type="button" class="pt-brand__icon pt-brand__toggle" id="pt-collapse-btn" title="Recolher/expandir menu" aria-label="Recolher ou expandir o menu"><i class="fa-solid fa-microchip"></i></button>
            <div class="pt-brand__text"><b>Parque Tecnológico</b><span>Central de Gestão de TI</span></div>
        </div>
        <nav class="pt-nav">
<?php foreach ($items as $item): [$href, $icon, $label, $perm] = $item; $sub = $item[4] ?? null; ?>
<?php if ($sub): $open = in_array($active, array_column($sub, 0), true); $gid = 'nav-' . pathinfo($href, PATHINFO_FILENAME); ?>
            <div class="pt-nav__group<?= $open ? ' open' : '' ?>" data-group="<?= h($gid) ?>"<?= $perm ? ' data-requires="' . h($perm) . '"' : '' ?>>
                <button type="button" class="pt-nav__head<?= $open ? ' active' : '' ?>" title="<?= h($label) ?>" aria-expanded="<?= $open ? 'true' : 'false' ?>">
                    <i class="fa-solid <?= h($icon) ?>"></i><span><?= h($label) ?></span><i class="fa-solid fa-chevron-down pt-nav__caret"></i>
                </button>
                <div class="pt-nav__sub">
<?php foreach ($sub as $s): [$shref, $sicon, $slabel] = $s; $sperm = $s[3] ?? null; ?>
                    <a href="<?= h(url('/' . $shref)) ?>" title="<?= h($label . ' · ' . $slabel) ?>" class="<?= $active === $shref ? 'active' : '' ?>"<?= $sperm ? ' data-requires="' . h($sperm) . '"' : '' ?>>
                        <i class="fa-solid <?= h($sicon) ?>"></i><span><?= h($slabel) ?></span>
                    </a>
<?php endforeach; ?>
                </div>
            </div>
<?php else: ?>
            <a href="<?= h(url('/' . $href)) ?>" title="<?= h($label) ?>" class="<?= $active === $href ? 'active' : '' ?>"<?= $perm ? ' data-requires="' . h($perm) . '"' : '' ?>>
                <i class="fa-solid <?= h($icon) ?>"></i><span><?= h($label) ?></span>
            </a>
<?php endif; ?>
<?php endforeach; ?>
        </nav>
        <div class="pt-sidebar__foot">
            <div class="pt-user">
                <div class="pt-user__avatar" data-user-initial>?</div>
                <div><div class="pt-user__name" data-user-name>—</div><div class="pt-user__role" data-user-role>—</div></div>
            </div>
            <button class="pt-logout" id="pt-logout-btn" title="Sair"><i class="fa-solid fa-right-from-bracket"></i><span>Sair</span></button>
        </div>
    </aside>
    <div class="pt-main">
<?php
}

function parque_render_topbar(string $title, string $subtitle = ''): void
{
    ?>
        <header class="pt-topbar">
            <div style="display:flex;align-items:center;gap:12px;">
                <button class="pt-menu-toggle" id="pt-menu-toggle"><i class="fa-solid fa-bars"></i></button>
                <div><h1><?= h($title) ?></h1><?php if ($subtitle): ?><div class="pt-topbar__meta"><?= h($subtitle) ?></div><?php endif; ?></div>
            </div>
            <div class="pt-topbar__right">
            <div class="pt-bell" id="pt-bell">
                <button type="button" class="pt-bell__btn" id="pt-bell-btn" title="Notificações (alertas)" aria-label="Notificações" aria-haspopup="true" aria-expanded="false">
                    <i class="fa-solid fa-bell"></i><span class="pt-bell__badge" id="pt-bell-badge" hidden>0</span>
                </button>
                <div class="pt-bell__panel" id="pt-bell-panel" hidden>
                    <div class="pt-bell__head"><b>Notificações</b><a href="<?= h(url('/alertas.php')) ?>">Ver todos os alertas</a></div>
                    <div class="pt-bell__list" id="pt-bell-list"><div class="pt-bell__empty">Carregando...</div></div>
                </div>
            </div>
            <div class="pt-topbar__meta" id="pt-realtime-indicator"><span class="pt-dot" style="display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--pt-mute);margin-right:6px;"></span>conectando...</div>
            </div>
        </header>
        <div class="pt-content">
<?php
}

function parque_render_shell_end(): void
{
    ?>
        </div><!-- /.pt-content -->
<?php parque_render_footer(); ?>
    </div><!-- /.pt-main -->
</div><!-- /.pt-shell -->
<script>
document.getElementById("pt-menu-toggle")?.addEventListener("click", () => document.getElementById("pt-sidebar").classList.toggle("open"));
document.getElementById("pt-logout-btn")?.addEventListener("click", () => PT.logout());
// sub-menus (ex.: Auditoria → Log / Relatório): abrem e fecham no clique.
// Navegando pelo menu, os grupos abertos continuam abertos (só nesta aba, sessionStorage) e o grupo
// da página atual já vem aberto. Recarregar a página (F5 / Ctrl+F5), entrar de novo ou sair do Parque
// (Sair, hub, DVRweb, Usuários — o portal.js do gateway limpa) fecha todos.
(function () {
    const KEY = "pt_nav_open";
    let reload = false;
    try { reload = ["reload", "back_forward"].includes((performance.getEntriesByType("navigation")[0] || {}).type); } catch (e) {}
    let open = [];
    try {
        Object.keys(localStorage).filter((k) => k.startsWith("pt_nav-")).forEach((k) => localStorage.removeItem(k));   // versão anterior guardava para sempre
        if (reload) sessionStorage.removeItem(KEY);
        open = JSON.parse(sessionStorage.getItem(KEY) || "[]");
    } catch (e) {}
    const save = () => { try { sessionStorage.setItem(KEY, JSON.stringify([...document.querySelectorAll(".pt-nav__group.open")].map((g) => g.dataset.group))); } catch (e) {} };
    document.querySelectorAll(".pt-nav__group").forEach((g) => {
        if (reload) g.classList.remove("open");
        else if (open.includes(g.dataset.group)) g.classList.add("open");
        const head = g.querySelector(".pt-nav__head");
        head.setAttribute("aria-expanded", g.classList.contains("open") ? "true" : "false");
        head.addEventListener("click", () => {
            const on = g.classList.toggle("open");
            head.setAttribute("aria-expanded", on ? "true" : "false");
            save();
        });
    });
    save();
    // voltar pelo botão Voltar do navegador (página restaurada do cache, ex.: vindo do hub): também fecha
    window.addEventListener("pageshow", (e) => {
        if (!e.persisted) return;
        document.querySelectorAll(".pt-nav__group.open").forEach((g) => { g.classList.remove("open"); g.querySelector(".pt-nav__head").setAttribute("aria-expanded", "false"); });
        save();
    });
})();
// clique no ícone do topo da barra: no computador recolhe/expande (só ícones); no celular fecha o menu
document.getElementById("pt-collapse-btn")?.addEventListener("click", () => {
    if (window.matchMedia("(max-width: 880px)").matches) { document.getElementById("pt-sidebar").classList.remove("open"); return; }
    const on = document.documentElement.classList.toggle("pt-collapsed");
    try { localStorage.setItem("pt_sidebar_collapsed", on ? "1" : "0"); } catch (e) {}
    window.dispatchEvent(new Event("resize"));   // mapa e tabelas se reajustam à nova largura
});
document.addEventListener("DOMContentLoaded", async () => {
    const user = await PT.requireSession();
    if (!user) return;   // PT.requireSession() já redirecionou (login ou troca de senha obrigatória)
    const el = document.querySelector("[data-user-initial]");
    if (el) el.textContent = user.full_name.trim().charAt(0).toUpperCase();
    PT.onRealtimeChange(() => { document.dispatchEvent(new CustomEvent("pt:changed")); });
    PT.alertBell();
    PT.refreshConflicts = PT.conflictBanner();
    PT.downAlarm();      // servidor ou roteador/UTM offline: faixa vermelha + som
    document.dispatchEvent(new CustomEvent("pt:ready", { detail: user }));   // só agora as páginas podem buscar dados
    const ind = document.getElementById("pt-realtime-indicator");
    if (ind) {
        const dot = ind.querySelector("span");
        const setLive = (on) => { dot.style.background = on ? "var(--pt-accent)" : "var(--pt-mute)"; ind.lastChild.textContent = on ? " tempo real ativo" : " conectando..."; };
        window.addEventListener("pt:ws-open", () => setLive(true));
        window.addEventListener("pt:ws-close", () => setLive(false));
    }
});
</script>
<?php
}
