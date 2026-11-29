-- =====================================================================
-- 005 - coleta periódica de hardware e conflitos de dados
-- O agente coleta o hardware (CPU, memória, disco, sistema) de tempos em
-- tempos (período escolhido na instalação) e o servidor atualiza o cadastro
-- quando a coleta não bate com o banco (registrando o que mudou).
-- Quando um agente informa nome/IP iguais aos de OUTRO equipamento cadastrado
-- com dados diferentes, abre-se um conflito, que gera aviso repetido até ser
-- resolvido (unificar os cadastros, ignorar ou corrigir o cadastro).
-- Mudança de IP: cada loja tem a própria faixa (ex.: 192.168.20.x); o agente
-- informa o IP e o servidor guarda o anterior, distinguindo troca dentro da faixa
-- da loja (só o final muda) de troca para a faixa de outra loja (alerta).
-- =====================================================================
ALTER TABLE equipment ADD COLUMN IF NOT EXISTS inventory_at          TIMESTAMPTZ;   -- quando o agente coletou o hardware pela última vez
ALTER TABLE equipment ADD COLUMN IF NOT EXISTS inventory_interval_h  INT;           -- período de coleta definido na instalação do agente
ALTER TABLE equipment ADD COLUMN IF NOT EXISTS inventory_requested   BOOLEAN NOT NULL DEFAULT FALSE;   -- "Coletar agora" pedido na tela
ALTER TABLE equipment ADD COLUMN IF NOT EXISTS previous_ip           INET;          -- IP antes da última troca informada pelo agente
ALTER TABLE equipment ADD COLUMN IF NOT EXISTS ip_changed_at         TIMESTAMPTZ;   -- quando o IP mudou pela última vez

CREATE TABLE IF NOT EXISTS equipment_conflicts (
    id           BIGSERIAL PRIMARY KEY,
    equipment_id BIGINT NOT NULL REFERENCES equipment(id) ON DELETE CASCADE,   -- equipamento do agente que reportou
    other_id     BIGINT NOT NULL REFERENCES equipment(id) ON DELETE CASCADE,   -- cadastro com o mesmo nome e/ou IP
    match_on     TEXT   NOT NULL CHECK (match_on IN ('hostname', 'ip', 'hostname_ip')),
    differences  JSONB  NOT NULL DEFAULT '[]'::jsonb,   -- [{"field": "mac", "label": "MAC", "agent": "...", "registered": "..."}]
    fingerprint  TEXT   NOT NULL,                       -- resumo das diferenças: "ignorar" vale até elas mudarem
    occurrences  INT    NOT NULL DEFAULT 1,             -- quantas vezes o agente reportou com o conflito
    first_seen   TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen    TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at  TIMESTAMPTZ,
    resolved_by  BIGINT REFERENCES users(id) ON DELETE SET NULL,
    resolution   TEXT CHECK (resolution IN ('merged', 'ignored', 'auto')),   -- auto = os dados passaram a bater
    CHECK (equipment_id <> other_id)
);
-- um conflito em aberto por par de equipamentos
CREATE UNIQUE INDEX IF NOT EXISTS equipment_conflicts_open_uq ON equipment_conflicts (equipment_id, other_id) WHERE resolved_at IS NULL;
CREATE INDEX IF NOT EXISTS equipment_conflicts_other_idx ON equipment_conflicts (other_id);
