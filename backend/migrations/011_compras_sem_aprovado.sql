-- =====================================================================
-- 011 - Lista de compras: o status "aprovado" deixa de existir.
-- Itens que estavam Aprovados voltam a Pendente e entram na fila da
-- planilha (sheet_sync = 'pendente'), que é reenviada na subida do sistema.
-- =====================================================================
ALTER TABLE purchase_items DROP CONSTRAINT IF EXISTS purchase_items_status_check;
UPDATE purchase_items
   SET status = 'pendente', updated_at = now(),
       sheet_sync = CASE WHEN sheet_sync IN ('ok', 'erro', 'pendente') THEN 'pendente' ELSE sheet_sync END
 WHERE status = 'aprovado';
ALTER TABLE purchase_items ADD CONSTRAINT purchase_items_status_check
    CHECK (status IN ('pendente', 'comprado', 'negado', 'recebido'));
