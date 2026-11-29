-- =====================================================================
-- 010 - Visualização → Visão em loja
-- Plantas de cada loja (imagem enviada pela tela ou importada das plantas
-- do DVRweb) e a posição de cada equipamento sobre elas, em % da imagem
-- (vale em qualquer tamanho de tela), como os pinos de câmera do DVRweb.
-- =====================================================================
CREATE TABLE IF NOT EXISTS store_plans (
    id         BIGSERIAL PRIMARY KEY,
    store_id   BIGINT NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
    name       TEXT   NOT NULL,                      -- ex.: "Loja", "ADM", "Depósito"
    mime       TEXT   NOT NULL CHECK (mime IN ('image/png', 'image/jpeg', 'image/webp')),
    image      BYTEA  NOT NULL,
    size       INT    NOT NULL,
    source     TEXT,                                 -- importada de: caminho dentro das plantas do DVRweb
    created_by BIGINT REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_store_plans_store ON store_plans(store_id, name);

CREATE TABLE IF NOT EXISTS plan_pins (
    id           BIGSERIAL PRIMARY KEY,
    plan_id      BIGINT NOT NULL REFERENCES store_plans(id) ON DELETE CASCADE,
    equipment_id BIGINT NOT NULL REFERENCES equipment(id) ON DELETE CASCADE,
    x_pct        REAL   NOT NULL CHECK (x_pct BETWEEN 0 AND 100),
    y_pct        REAL   NOT NULL CHECK (y_pct BETWEEN 0 AND 100),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (plan_id, equipment_id)                   -- um equipamento aparece uma vez em cada planta
);
CREATE INDEX IF NOT EXISTS ix_plan_pins_equipment ON plan_pins(equipment_id);
