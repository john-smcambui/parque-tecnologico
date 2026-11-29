"""Cria o administrador inicial se ainda não existir nenhum usuário."""
import logging
import secrets

from . import db
from .config import settings
from .security import generate_temp_password, hash_password

log = logging.getLogger("parque.seed")


def ensure_admin() -> None:
    if db.fetchone("SELECT 1 FROM users LIMIT 1"):
        return
    password = settings.INITIAL_ADMIN_PASSWORD or generate_temp_password()
    db.execute("INSERT INTO users(username, full_name, password_hash, role, must_change_password) VALUES (%s,%s,%s,'administrador',TRUE)",
              (settings.INITIAL_ADMIN_USER, "Administrador", hash_password(password)))
    log.warning("=" * 70)
    log.warning("USUÁRIO ADMINISTRADOR INICIAL CRIADO")
    log.warning("  Usuário: %s", settings.INITIAL_ADMIN_USER)
    log.warning("  Senha:   %s", password)
    log.warning("  Troque a senha no primeiro login. Esta mensagem só aparece uma vez.")
    log.warning("=" * 70)
