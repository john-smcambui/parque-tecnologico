-- =====================================================================
-- 007 - lista de compras: "Cancelado" passa a ser "Negado" e entra o
-- status "Aprovado". Fluxo livre entre pendente, aprovado, comprado e
-- negado (ex.: negado -> aprovado); "recebido" só pelo recebimento.
-- =====================================================================
ALTER TABLE purchase_items DROP CONSTRAINT IF EXISTS purchase_items_status_check;
UPDATE purchase_items SET status = 'negado' WHERE status = 'cancelado';
ALTER TABLE purchase_items ADD CONSTRAINT purchase_items_status_check
    CHECK (status IN ('pendente', 'aprovado', 'comprado', 'negado', 'recebido'));
