-- =====================================================================
-- 012 - setores ganham sigla (ex.: Financeiro = FIN, Comercial = COM).
-- No mapa (Agrupar por setor) cada setor vira uma árvore própria,
-- identificada pela sigla. A sigla é opcional e única (sem diferenciar
-- maiúsculas/minúsculas).
-- =====================================================================
ALTER TABLE sectors ADD COLUMN IF NOT EXISTS code TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS ux_sectors_code ON sectors (upper(code)) WHERE code IS NOT NULL;
