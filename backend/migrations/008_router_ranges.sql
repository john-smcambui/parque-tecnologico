-- =====================================================================
-- 008 - faixas de IP por roteador/UTM
-- Um roteador pode atender várias faixas (ex.: 192.168.20.0/24 da loja e
-- 10.10.5.0/24 das câmeras). No mapa, cada faixa vira um ramo abaixo do
-- roteador e os equipamentos com IP dentro dela ficam pendurados nesse ramo,
-- em linha, por ordem de IP. Uma faixa contida em outra do mesmo roteador
-- (sub-faixa) vira ramo abaixo da faixa maior.
-- =====================================================================
CREATE TABLE IF NOT EXISTS router_ranges (
    id         BIGSERIAL PRIMARY KEY,
    router_id  BIGINT NOT NULL REFERENCES equipment(id) ON DELETE CASCADE,
    cidr       CIDR   NOT NULL,
    label      TEXT,                                   -- ex.: "Câmeras", "Wi-Fi visitantes"
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (router_id, cidr)
);
CREATE INDEX IF NOT EXISTS ix_router_ranges_router ON router_ranges(router_id);
