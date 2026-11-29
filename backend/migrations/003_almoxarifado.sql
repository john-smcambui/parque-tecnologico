-- =====================================================================
-- 003 - almoxarifado / inventário de estoque
-- Itens (equipamentos e materiais) com saldo, estoque mínimo e local,
-- e o histórico de toda entrada, saída e ajuste de contagem.
-- Itens não são apagados: quando acabam, quebram ou são descartados,
-- são INATIVADOS com motivo (o histórico continua consultável).
-- =====================================================================

-- Itens do almoxarifado (um registro por tipo de item, ex.: "Mouse USB", "Cabo de rede Cat6")
CREATE TABLE IF NOT EXISTS inventory_items (
    id              BIGSERIAL PRIMARY KEY,
    code            TEXT,                                   -- código interno / SKU (opcional, único)
    name            TEXT NOT NULL,
    item_type       TEXT NOT NULL DEFAULT 'material' CHECK (item_type IN ('equipamento', 'material')),
    category        TEXT,                                   -- livre: periféricos, cabos, peças, limpeza...
    unit            TEXT NOT NULL DEFAULT 'un',             -- un, m, cx, kg, rolo...
    quantity        NUMERIC(14,3) NOT NULL DEFAULT 0 CHECK (quantity >= 0),   -- saldo atual
    min_quantity    NUMERIC(14,3) NOT NULL DEFAULT 0 CHECK (min_quantity >= 0), -- abaixo disso: alerta
    store_id        BIGINT REFERENCES stores(id) ON DELETE SET NULL,          -- onde está guardado (NULL = almoxarifado central)
    location        TEXT,                                   -- prateleira/armário
    description     TEXT,
    status          TEXT NOT NULL DEFAULT 'ativo' CHECK (status IN ('ativo', 'inativo')),
    inactive_reason TEXT CHECK (inactive_reason IN ('esgotado', 'quebrado', 'descartado', 'outro')),
    inactive_note   TEXT,
    inactivated_by  BIGINT REFERENCES users(id) ON DELETE SET NULL,
    inactivated_at  TIMESTAMPTZ,
    created_by      BIGINT REFERENCES users(id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (status = 'ativo' OR inactive_reason IS NOT NULL)   -- inativo sempre tem motivo
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_inventory_code ON inventory_items(lower(code)) WHERE code IS NOT NULL AND code <> '';
CREATE INDEX IF NOT EXISTS ix_inventory_status ON inventory_items(status, name);

-- Movimentações: toda alteração de saldo passa por aqui (nunca se edita o saldo direto)
CREATE TABLE IF NOT EXISTS inventory_movements (
    id             BIGSERIAL PRIMARY KEY,
    item_id        BIGINT NOT NULL REFERENCES inventory_items(id) ON DELETE CASCADE,
    movement_type  TEXT NOT NULL CHECK (movement_type IN ('entrada', 'saida', 'ajuste')),
    quantity       NUMERIC(14,3) NOT NULL CHECK (quantity >= 0),   -- entrada/saída: quanto; ajuste: nova contagem
    balance_before NUMERIC(14,3) NOT NULL,
    balance_after  NUMERIC(14,3) NOT NULL,
    store_id       BIGINT REFERENCES stores(id) ON DELETE SET NULL, -- saída: loja de destino
    counterpart    TEXT,                                            -- saída: quem retirou / entrada: fornecedor
    note           TEXT,
    user_id        BIGINT REFERENCES users(id) ON DELETE SET NULL,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_inventory_movements_item ON inventory_movements(item_id, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_inventory_movements_created ON inventory_movements(created_at DESC);
