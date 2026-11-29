"""Trilha de auditoria: quem fez o quê, de onde e com qual navegador."""
import logging

from . import db

log = logging.getLogger("parque.audit")


def record(request, user: dict | None, action: str, entity: str | None = None, entity_id=None, detail: dict | None = None,
           username: str | None = None) -> None:
    try:
        ip = getattr(getattr(request, "state", None), "ip", None) if request is not None else None
        label = getattr(getattr(request, "state", None), "browser_label", None) if request is not None else None
        db.execute(
            "INSERT INTO audit_log(user_id, username, action, entity, entity_id, detail, ip, browser_label) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            (user["id"] if user else None, (user or {}).get("username") or username, action, entity,
             None if entity_id is None else str(entity_id), db.jsonb(detail or {}), ip, label))
    except Exception:   # a auditoria nunca pode derrubar a operação principal
        log.exception("Falha ao gravar auditoria (%s)", action)
