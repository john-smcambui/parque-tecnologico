-- =====================================================================
-- 006 - lista de compras
-- Cada linha é um item a comprar, no mesmo formato da planilha Google de
-- compras (STATUS - PRODUTO - QTD - VALOR UNIT - FRETE - VALOR TOTAL -
-- JUSTIFICATIVA - FORNECEDOR - LINK). Ao cadastrar, a linha é inserida na
-- planilha; ao receber, o item entra no almoxarifado (movimentação de
-- entrada) e a planilha passa para "Instalado / Finalizado".
-- =====================================================================
CREATE TABLE IF NOT EXISTS purchase_items (
    id                BIGSERIAL PRIMARY KEY,
    status            TEXT NOT NULL DEFAULT 'pendente' CHECK (status IN ('pendente', 'comprado', 'recebido', 'cancelado')),
    product           TEXT NOT NULL,
    quantity          NUMERIC(14,3) NOT NULL CHECK (quantity > 0),
    unit_price        NUMERIC(14,2) NOT NULL DEFAULT 0 CHECK (unit_price >= 0),
    freight           NUMERIC(14,2) NOT NULL DEFAULT 0 CHECK (freight >= 0),
    total             NUMERIC(16,2) GENERATED ALWAYS AS (round(quantity * unit_price + freight, 2)) STORED,   -- qtd x unit + frete
    justification     TEXT,
    supplier          TEXT,
    link              TEXT,
    -- recebimento: em qual item do almoxarifado entrou e por qual movimentação
    inventory_item_id BIGINT REFERENCES inventory_items(id) ON DELETE SET NULL,
    movement_id       BIGINT REFERENCES inventory_movements(id) ON DELETE SET NULL,
    received_quantity NUMERIC(14,3),
    received_at       TIMESTAMPTZ,
    received_by       BIGINT REFERENCES users(id) ON DELETE SET NULL,
    -- sincronização com a planilha Google
    sheet_row         INT,                                   -- linha na planilha (conferida pelo produto/link antes de usar)
    sheet_product     TEXT,                                  -- produto e link como estão na planilha (localizam a linha
    sheet_link        TEXT,                                  --   mesmo que linhas acima tenham sido inseridas/apagadas)
    sheet_sync        TEXT NOT NULL DEFAULT 'pendente' CHECK (sheet_sync IN ('pendente', 'ok', 'erro', 'desligado')),
    sheet_error       TEXT,
    sheet_synced_at   TIMESTAMPTZ,
    created_by        BIGINT REFERENCES users(id) ON DELETE SET NULL,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_purchase_items_status ON purchase_items(status, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_purchase_items_sync ON purchase_items(sheet_sync) WHERE sheet_sync <> 'ok';
