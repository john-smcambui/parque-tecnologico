<?php
// Usuários e Níveis saiu do Parque: virou uma aplicação própria no gateway (/usuarios/), como a
// documentação. Links e favoritos antigos para esta página vão para lá.
header('Location: /usuarios/', true, 301);
exit;
