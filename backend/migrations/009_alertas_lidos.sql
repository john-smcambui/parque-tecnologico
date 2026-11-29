-- =====================================================================
-- 009 - sino de notificações: até quando cada usuário já viu os alertas.
-- A bolinha vermelha do sino mostra quantos alertas chegaram depois disso
-- (abrir o sino ou a tela de Alertas marca como vistos).
-- =====================================================================
ALTER TABLE users ADD COLUMN IF NOT EXISTS alerts_seen_at TIMESTAMPTZ DEFAULT now();
UPDATE users SET alerts_seen_at = now() WHERE alerts_seen_at IS NULL;   -- quem já existe não começa com o histórico todo "novo"
CREATE INDEX IF NOT EXISTS ix_alerts_created ON alerts(created_at DESC);
