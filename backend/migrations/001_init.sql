-- =====================================================================
-- Parque Tecnológico v2 - esquema inicial (PostgreSQL 14+)
-- Cada arquivo em migrations/ roda uma única vez, em ordem alfabética.
-- Para alterar o banco: crie 002_xxx.sql, NUNCA edite um arquivo já aplicado.
-- =====================================================================

CREATE TABLE users (
    id                   BIGSERIAL PRIMARY KEY,
    username             TEXT        NOT NULL UNIQUE CHECK (username = lower(username)),
    full_name            TEXT        NOT NULL,
    email                TEXT,
    whatsapp             TEXT,                               -- formato internacional, ex.: +5573999999999
    password_hash        TEXT        NOT NULL,
    role                 TEXT        NOT NULL CHECK (role IN ('administrador','diretor','supervisor','encarregado','operacao')),
    active               BOOLEAN     NOT NULL DEFAULT TRUE,
    must_change_password BOOLEAN     NOT NULL DEFAULT TRUE,
    receives_alerts      BOOLEAN     NOT NULL DEFAULT FALSE, -- recebe alertas por e-mail/WhatsApp
    failed_attempts      INT         NOT NULL DEFAULT 0,
    locked_until         TIMESTAMPTZ,
    last_login_at        TIMESTAMPTZ,
    created_by           BIGINT REFERENCES users(id) ON DELETE SET NULL,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE sessions (
    id             BIGSERIAL PRIMARY KEY,
    token_hash     TEXT        NOT NULL UNIQUE,              -- sha256 do token do cookie
    user_id        BIGINT      NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    browser_sig    TEXT        NOT NULL,                     -- assinatura do navegador que fez o login
    browser_label  TEXT,                                     -- ex.: "Chrome 126 / Windows"
    ip             TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen      TIMESTAMPTZ NOT NULL DEFAULT now(),
    closing_at     TIMESTAMPTZ                               -- preenchido quando a página avisa que está fechando
);
CREATE INDEX ix_sessions_user ON sessions(user_id);

CREATE TABLE stores (
    id                BIGSERIAL PRIMARY KEY,
    code              TEXT NOT NULL UNIQUE,                  -- nº da loja
    name              TEXT NOT NULL,
    router_ip         TEXT,                                  -- IP do roteador/UTM principal = endereço da loja
    active            BOOLEAN NOT NULL DEFAULT TRUE,
    router_status     TEXT NOT NULL DEFAULT 'unknown' CHECK (router_status IN ('online','offline','unknown')),
    router_latency_ms REAL,
    router_last_seen  TIMESTAMPTZ,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE sectors (
    id   BIGSERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

-- Tabela base de todo equipamento. Detalhes específicos ficam nas tabelas por tipo (abaixo).
CREATE TABLE equipment (
    id                 BIGSERIAL PRIMARY KEY,
    kind               TEXT NOT NULL CHECK (kind IN ('server','desktop','notebook','mobile','pdv','printer','router','peripheral')),
    hostname           TEXT NOT NULL,
    asset_tag          TEXT,                                 -- etiqueta / nº de série do patrimônio
    ip_address         INET,
    ip_type            TEXT NOT NULL DEFAULT 'fixed' CHECK (ip_type IN ('fixed','dhcp')),
    mac_address        TEXT,
    store_id           BIGINT REFERENCES stores(id),
    sector_id          BIGINT REFERENCES sectors(id),
    owner_name         TEXT,                                 -- a quem pertence / quem usa
    owner_user_id      BIGINT REFERENCES users(id) ON DELETE SET NULL,
    parent_id          BIGINT REFERENCES equipment(id) ON DELETE SET NULL,   -- servidor de origem no mapa
    subnet             TEXT,
    anydesk_id         TEXT,
    vnc_port           INT NOT NULL DEFAULT 5900,
    os_name            TEXT,
    cpu                TEXT,
    ram                TEXT,
    storage_type       TEXT,
    storage_size       TEXT,
    description        TEXT,
    adoption_status    TEXT NOT NULL DEFAULT 'pending' CHECK (adoption_status IN ('pending','adopted')),
    adopted_by         BIGINT REFERENCES users(id) ON DELETE SET NULL,
    adopted_at         TIMESTAMPTZ,
    agent_id           TEXT UNIQUE,                          -- preenchido quando o equipamento tem o serviço instalado
    agent_version      TEXT,
    agent_interval_s   INT,
    status             TEXT NOT NULL DEFAULT 'unknown' CHECK (status IN ('online','offline','unknown')),
    latency_ms         REAL,
    clock_offset_ms    REAL,
    last_seen          TIMESTAMPTZ,
    last_status_change TIMESTAMPTZ,
    created_by         BIGINT REFERENCES users(id) ON DELETE SET NULL,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_equipment_store  ON equipment(store_id);
CREATE INDEX ix_equipment_sector ON equipment(sector_id);
CREATE INDEX ix_equipment_kind   ON equipment(kind);
CREATE INDEX ix_equipment_parent ON equipment(parent_id);
-- O mesmo IP privado pode existir em lojas diferentes, mas não duas vezes na mesma loja.
CREATE UNIQUE INDEX ux_equipment_store_ip ON equipment(store_id, ip_address) WHERE store_id IS NOT NULL AND ip_address IS NOT NULL;
CREATE UNIQUE INDEX ux_equipment_tag ON equipment(asset_tag) WHERE asset_tag IS NOT NULL AND asset_tag <> '';

-- Tabelas por tipo de equipamento (1:1 com equipment)
CREATE TABLE servers (
    equipment_id   BIGINT PRIMARY KEY REFERENCES equipment(id) ON DELETE CASCADE,
    server_role    TEXT,        -- ex.: arquivos, banco de dados, PDV central
    virtualization TEXT,        -- físico, VMware, Hyper-V, Proxmox...
    services       TEXT
);
CREATE TABLE desktops (
    equipment_id BIGINT PRIMARY KEY REFERENCES equipment(id) ON DELETE CASCADE,
    form_factor  TEXT,          -- torre, mini-PC, all-in-one
    monitor      TEXT
);
CREATE TABLE notebooks (
    equipment_id   BIGINT PRIMARY KEY REFERENCES equipment(id) ON DELETE CASCADE,
    screen_size    TEXT,
    battery_health TEXT,
    has_dock       BOOLEAN
);
CREATE TABLE mobile_devices (
    equipment_id BIGINT PRIMARY KEY REFERENCES equipment(id) ON DELETE CASCADE,
    device_type  TEXT,          -- coletor, tablet, smartphone
    imei         TEXT,
    phone_number TEXT,
    app_version  TEXT
);

CREATE TABLE equipment_events (
    id           BIGSERIAL PRIMARY KEY,
    equipment_id BIGINT REFERENCES equipment(id) ON DELETE CASCADE,
    store_id     BIGINT REFERENCES stores(id) ON DELETE CASCADE,
    event_type   TEXT NOT NULL,          -- online, offline, error, ip_changed, adopted...
    detail       TEXT,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_events_equipment ON equipment_events(equipment_id, created_at DESC);

CREATE TABLE alerts (
    id              BIGSERIAL PRIMARY KEY,
    kind            TEXT NOT NULL,       -- offline, recurrent, agent_error, store_offline, recovered, test
    severity        TEXT NOT NULL DEFAULT 'warning' CHECK (severity IN ('info','warning','critical')),
    equipment_id    BIGINT REFERENCES equipment(id) ON DELETE SET NULL,
    store_id        BIGINT REFERENCES stores(id) ON DELETE SET NULL,
    message         TEXT NOT NULL,
    dedupe_key      TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    acknowledged_by BIGINT REFERENCES users(id) ON DELETE SET NULL,
    acknowledged_at TIMESTAMPTZ
);
CREATE INDEX ix_alerts_dedupe ON alerts(dedupe_key, created_at DESC);

CREATE TABLE alert_deliveries (
    id         BIGSERIAL PRIMARY KEY,
    alert_id   BIGINT NOT NULL REFERENCES alerts(id) ON DELETE CASCADE,
    user_id    BIGINT REFERENCES users(id) ON DELETE SET NULL,
    channel    TEXT NOT NULL CHECK (channel IN ('email','whatsapp')),
    status     TEXT NOT NULL CHECK (status IN ('sent','failed','skipped')),
    error      TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE audit_log (
    id            BIGSERIAL PRIMARY KEY,
    user_id       BIGINT REFERENCES users(id) ON DELETE SET NULL,
    username      TEXT,
    action        TEXT NOT NULL,
    entity        TEXT,
    entity_id     TEXT,
    detail        JSONB,
    ip            TEXT,
    browser_label TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_audit_created ON audit_log(created_at DESC);

CREATE TABLE settings (
    key        TEXT PRIMARY KEY,
    value      JSONB NOT NULL,
    updated_by BIGINT REFERENCES users(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
