"""Dependências dos endpoints: IP real do cliente, sessão, papéis (níveis) e limite por usuário."""
import ipaddress
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request

from . import db
from .config import settings
from .ratelimit import limiter
from .security import browser_label, browser_signature, sha256_hex

SESSION_COOKIE = "pt_session"
BROWSER_COOKIE = "pt_bid"

ROLES = ["operacao", "encarregado", "supervisor", "diretor", "administrador"]   # do menor para o maior
ROLE_LABELS = {"administrador": "Administrador", "diretor": "Diretor", "supervisor": "Supervisor",
               "encarregado": "Encarregado", "operacao": "Operação"}
EQUIPMENT_EDITORS = ("administrador", "diretor")
INVENTORY_EDITORS = ("administrador", "diretor")    # quem cadastra/movimenta o almoxarifado (os demais só consultam)
PURCHASE_EDITORS = ("administrador", "diretor")     # quem mantém a lista de compras e dá o recebimento

_trusted = []
for _p in settings.TRUSTED_PROXIES:
    try:
        _trusted.append(ipaddress.ip_network(_p, strict=False))
    except ValueError:
        pass


def err(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message})


def _is_trusted(ip: str | None) -> bool:
    if not ip:
        return False
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(addr in net for net in _trusted)


def client_ip(request: Request) -> str:
    """IP real do cliente. X-Forwarded-For só é aceito se vier de um proxy confiável (Apache do compose).

    request.client pode existir como objeto mas trazer .host = None (observado atrás de alguns
    proxies/ASGI servers) — nesse caso NÃO é seguro tratá-lo como confiável, então caímos no valor
    neutro "0.0.0.0" em vez de deixar `peer` como None.
    """
    peer = request.client.host if (request.client and request.client.host) else "0.0.0.0"
    if _is_trusted(peer) or (peer == "0.0.0.0" and settings.TRUST_PROXY_HEADERS):
        chain = [x.strip() for x in request.headers.get("x-forwarded-for", "").split(",") if x.strip()]
        for candidate in reversed(chain):
            if not _is_trusted(candidate):
                return candidate
        if chain:
            return chain[0]
    return peer


def _session_row(token: str) -> dict | None:
    return db.fetchone(
        """SELECT s.id AS sid, s.browser_sig, s.last_seen, s.closing_at, s.created_at AS session_created, s.browser_label,
                  u.id, u.username, u.full_name, u.email, u.whatsapp, u.role, u.active, u.must_change_password, u.receives_alerts,
                  u.preferences
             FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = %s""", (sha256_hex(token),))


def is_mobile_session(row: dict) -> bool:
    """Celular/tablet (pelo navegador do login): ver MOBILE_IDLE_H."""
    return (row.get("browser_label") or "").endswith(("/ Android", "/ iOS"))


def _kill(sid: int) -> None:
    db.execute("DELETE FROM sessions WHERE id = %s", (sid,))


def resolve_session(request: Request, touch: bool = True) -> dict | None:
    """Valida o cookie de sessão. Devolve o usuário ou levanta 401 explicando o motivo.

    No computador a sessão NÃO expira por tempo. Ela só termina quando:
      - o usuário clica em Sair;
      - o navegador ou a página é fechado (aviso via sendBeacon + CLOSE_GRACE_S);
      - celular/tablet: em vez do aviso de fechamento (que dispara ao trocar de app),
        MOBILE_IDLE_H horas sem uso;
      - o navegador que usa o cookie é diferente do que fez o login;
      - o usuário é desativado ou troca a senha.
    """
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    row = _session_row(token)
    if not row:
        return None
    now = datetime.now(timezone.utc)
    reason = None
    if not row["active"]:
        reason = ("user_disabled", "Usuário desativado.")
    elif is_mobile_session(row) and now - row["last_seen"] > timedelta(hours=settings.MOBILE_IDLE_H):
        reason = ("session_expired", "Sessão encerrada por inatividade.")
    elif row["closing_at"] and not is_mobile_session(row) and now - row["closing_at"] > timedelta(seconds=settings.CLOSE_GRACE_S):
        reason = ("session_expired", "Sessão encerrada porque a página foi fechada.")
    else:
        ua = request.headers.get("user-agent", "")
        sig = browser_signature(ua, request.headers.get("accept-language", ""))
        if sig != row["browser_sig"]:
            reason = ("browser_mismatch", "Sessão iniciada em outro navegador. Faça login novamente.")
    if reason:
        _kill(row["sid"])
        raise err(401, reason[0], reason[1])
    if touch and (now - row["last_seen"] > timedelta(seconds=3) or row["closing_at"]):
        db.execute("UPDATE sessions SET last_seen = now(), closing_at = NULL WHERE id = %s", (row["sid"],))
    row["session_label"] = row["browser_label"]
    return row


def current_user(request: Request) -> dict:
    user = resolve_session(request)
    if not user:
        raise err(401, "not_authenticated", "Faça login para continuar.")
    ok, wait = limiter.hit(f"user:{user['id']}", settings.RATE_USER_PER_MIN, 60)
    if not ok:
        raise HTTPException(429, detail={"code": "rate_limited", "message": "Muitas requisições deste usuário. Aguarde alguns segundos."},
                            headers={"Retry-After": str(wait)})
    request.state.user = user
    request.state.browser_label = user.get("session_label")
    return user


def ready_user(user: dict = Depends(current_user)) -> dict:
    """Usuário logado que já trocou a senha provisória."""
    if user["must_change_password"]:
        raise err(403, "password_change_required", "Defina uma nova senha para continuar.")
    return user


def require_roles(*roles: str):
    allowed = set(roles)

    def dep(user: dict = Depends(ready_user)) -> dict:
        if user["role"] not in allowed:
            raise err(403, "forbidden", "Seu nível de acesso não permite esta ação.")
        return user
    return dep


def require_min_role(minimum: str):
    idx = ROLES.index(minimum)
    return require_roles(*ROLES[idx:])


admin_only = require_roles("administrador")
equipment_editor = require_roles(*EQUIPMENT_EDITORS)
inventory_editor = require_roles(*INVENTORY_EDITORS)
purchase_editor = require_roles(*PURCHASE_EDITORS)
