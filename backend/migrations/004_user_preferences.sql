-- =====================================================================
-- 004 - preferências por usuário
-- Cada usuário guarda a própria aparência (cores do tema) e as opções de
-- conexão remota (programas exibidos no menu "Conectar", usuário do SSH).
-- Formato (JSON):
--   {"theme": {"brand": "#4f46e5", ...} | ausente = tema padrão,
--    "remote": {"methods": ["rdp", "anydesk", ...], "ssh_user": "root"}}
-- =====================================================================
ALTER TABLE users ADD COLUMN IF NOT EXISTS preferences JSONB NOT NULL DEFAULT '{}'::jsonb;
