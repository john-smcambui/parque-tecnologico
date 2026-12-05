-- =====================================================================
-- 016 - categorias de equipamento do levantamento
-- * tipos novos: coletor, tablet, celular (antes todos "mobile"), ramal,
--   unifi, switch (antes junto do roteador), tv e roku (Roku Stick);
-- * os "mobile" existentes viram coletor/tablet/celular pelo campo Tipo
--   do detalhe (mobile_devices.device_type); sem pista, coletor.
--   "mobile" continua aceito pelo banco só por compatibilidade.
-- =====================================================================
ALTER TABLE equipment DROP CONSTRAINT IF EXISTS equipment_kind_check;
ALTER TABLE equipment ADD CONSTRAINT equipment_kind_check
    CHECK (kind IN ('server','desktop','notebook','mobile','pdv','printer','router','peripheral','camera','dvr','voip','fxs',
                    'coletor','tablet','celular','ramal','unifi','switch','tv','roku'));

-- detalhes de camera/dvr/voip/fxs/ramal/switch/unifi/tv/roku (no teste já criada pela 015)
CREATE TABLE IF NOT EXISTS device_details (
    equipment_id BIGINT PRIMARY KEY REFERENCES equipment(id) ON DELETE CASCADE,
    model        TEXT,
    serial       TEXT,
    channels     TEXT,                   -- DVR: nº de canais
    extension    TEXT                    -- VoIP/FXS/ramal: ramal ou linhas
);

UPDATE equipment e SET kind = CASE
        WHEN md.device_type ILIKE '%tablet%' THEN 'tablet'
        WHEN md.device_type ILIKE '%celul%' OR md.device_type ILIKE '%smart%' OR md.device_type ILIKE '%phone%' THEN 'celular'
        ELSE 'coletor' END
  FROM equipment e2 LEFT JOIN mobile_devices md ON md.equipment_id = e2.id
 WHERE e.id = e2.id AND e.kind = 'mobile';
