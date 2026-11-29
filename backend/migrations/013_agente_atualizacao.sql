-- =====================================================================
-- 013 - atualização remota do agente
-- "Atualizar agente" na tela do equipamento: o próximo recibo oferece a
-- versão nova (agentes 1.5.0+). Volta a FALSE quando o agente reporta a
-- versão do servidor. A atualização para todos fica em settings
-- (key 'agent_update', {"auto": true|false}).
-- =====================================================================
ALTER TABLE equipment ADD COLUMN IF NOT EXISTS agent_update_requested BOOLEAN NOT NULL DEFAULT FALSE;
