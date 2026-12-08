-- =====================================================================
-- 017 - categoria Balanças (ícones do pacote zabbix-retro-icons v1.2)
-- * tipos novos: balanca_prix3, balanca_prix4, balanca_prix5,
--   balanca_checkout, balanca_plataforma, etiquetadora (IT400M);
-- * detalhes (modelo e série) em device_details, como os outros dispositivos.
-- =====================================================================
ALTER TABLE equipment DROP CONSTRAINT IF EXISTS equipment_kind_check;
ALTER TABLE equipment ADD CONSTRAINT equipment_kind_check
    CHECK (kind IN ('server','desktop','notebook','mobile','pdv','printer','router','peripheral','camera','dvr','voip','fxs',
                    'coletor','tablet','celular','ramal','unifi','switch','tv','roku',
                    'balanca_prix3','balanca_prix4','balanca_prix5','balanca_checkout','balanca_plataforma','etiquetadora'));
