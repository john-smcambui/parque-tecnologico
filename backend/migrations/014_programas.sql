-- =====================================================================
-- 014 - programas instalados informados pelo agente 1.7.0
-- O agente manda a lista completa a cada coleta (POST /api/agent/software);
-- aqui fica o estado atual e o que mudou vai para equipment_events.
-- IF NOT EXISTS: o ambiente de teste já criou estas estruturas na 015.
-- =====================================================================
ALTER TABLE equipment ADD COLUMN IF NOT EXISTS software_at TIMESTAMPTZ;   -- última lista recebida

CREATE TABLE IF NOT EXISTS equipment_software (
    equipment_id BIGINT NOT NULL REFERENCES equipment(id) ON DELETE CASCADE,
    name         TEXT NOT NULL,
    version      TEXT NOT NULL DEFAULT '',
    publisher    TEXT,
    first_seen   TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (equipment_id, name, version)
);
CREATE INDEX IF NOT EXISTS ix_software_name ON equipment_software(lower(name));
