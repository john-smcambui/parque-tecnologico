-- =====================================================================
-- 002 - status "inactive": equipamento offline por mais de N dias
-- (ver INACTIVE_AFTER_DAYS, padrão 10) deixa de ser "queda" e passa a
-- ser "equipamento inativo" (cinza no mapa).
-- =====================================================================
ALTER TABLE equipment DROP CONSTRAINT IF EXISTS equipment_status_check;
ALTER TABLE equipment ADD CONSTRAINT equipment_status_check
    CHECK (status IN ('online', 'offline', 'inactive', 'unknown'));

-- acelera a varredura diária que promove offline -> inactive
CREATE INDEX IF NOT EXISTS ix_equipment_status_change
    ON equipment(status, last_status_change) WHERE adoption_status = 'adopted';
