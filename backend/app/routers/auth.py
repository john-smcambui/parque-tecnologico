"""Login (senha + caixa 'não sou um robô'), sessão, presença da página e troca de senha."""
import re

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from .. import audit, db
from ..config import settings
from ..deps import (EQUIPMENT_EDITORS, INVENTORY_EDITORS, PURCHASE_EDITORS, ROLE_LABELS, SESSION_COOKIE, current_user, err, ready_user, resolve_session)
from ..ratelimit import limiter
from ..security import (browser_label, browser_signature, consume_pass, hash_password, issue_challenge, new_token,
                        password_problems, sha256_hex, verify_challenge, verify_password)
from ..themes import clean_theme

router = APIRouter(prefix="/api/auth", tags=["Autenticação"])
_DUMMY_HASH = hash_password("dummy-password-to-equalize-timing")


class VerifyIn(BaseModel):
    token: str
    interactions: int = Field(ge=0, le=100000)
    website: str = ""            # campo-isca (honeypot): pessoas nunca preenchem


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=200)
    captcha: str = Field(min_length=1)


class PasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


# programas do menu "Conectar" (a lista com nomes e como abrir cada um fica em web/public/assets/js/remote.js)
REMOTE_METHODS = ("rdp", "anydesk", "vnc", "ssh", "http", "https", "copy_ip")


class RemotePrefsIn(BaseModel):
    methods: list[str] = Field(default_factory=lambda: list(REMOTE_METHODS), max_length=len(REMOTE_METHODS),
                               description="Programas exibidos no menu Conectar, na ordem: " + ", ".join(REMOTE_METHODS))
    ssh_user: str = Field(default="", max_length=32, description="Usuário padrão do SSH (vazio = perguntar ao programa)")
    anydesk_format: str = Field(default="connector", pattern="^(connector|standard|custom|msi)$",
                                description="connector = parque-anydesk:ID (Conector do Parque abre AnyDesk.exe ID); "
                                            "standard = anydesk:ID; custom = anydesk-<prefixo>:ID; msi = anydesk:AnyDesk-<prefixo>_msi:ID")
    anydesk_prefix: str = Field(default="", max_length=32, description="Prefixo do cliente AnyDesk personalizado (my.anydesk)")


class AlarmPrefsIn(BaseModel):
    enabled: bool = Field(default=True, description="Toca o alarme quando um servidor ou roteador/UTM fica offline")
    volume: int = Field(default=70, ge=5, le=100, description="Volume do alarme (%)")
    repeat_min: int = Field(default=2, ge=0, le=60, description="Repete a cada N minutos enquanto não for silenciado (0 = toca uma vez)")


class PreferencesIn(BaseModel):
    theme: dict | None = Field(default=None, description="7 cores #RRGGBB (brand, accent, base, surface, line, ink, mute); null = tema padrão")
    remote: RemotePrefsIn | None = None
    alarm: AlarmPrefsIn | None = None


class ProfileIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    email: str | None = Field(default=None, max_length=160)
    whatsapp: str | None = Field(default=None, max_length=30)


def public_user(u: dict) -> dict:
    return {
        "id": u["id"], "username": u["username"], "full_name": u["full_name"], "email": u["email"], "whatsapp": u["whatsapp"],
        "role": u["role"], "role_label": ROLE_LABELS[u["role"]], "must_change_password": u["must_change_password"],
        "receives_alerts": u["receives_alerts"],
        "preferences": u.get("preferences") or {},
        "permissions": {
            "edit_equipment": u["role"] in EQUIPMENT_EDITORS,
            "manage_inventory": u["role"] in INVENTORY_EDITORS,
            "manage_purchases": u["role"] in PURCHASE_EDITORS,
            "manage_users": u["role"] == "administrador",
            "manage_settings": u["role"] == "administrador",
            "view_audit": u["role"] in ("administrador", "diretor"),
            "view_audit_report": u["role"] in ("administrador", "diretor") and settings.AUDIT_REPORT_ENABLED,
            "ack_alerts": u["role"] in ("administrador", "diretor", "supervisor"),
            "restrito": not settings.RESTRITO_USUARIOS or u["username"].lower() in settings.RESTRITO_USUARIOS,
        },
    }


def clean_email(v: str | None) -> str | None:
    v = (v or "").strip()
    if not v:
        return None
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
        raise err(422, "invalid_email", "E-mail inválido.")
    return v.lower()


def clean_whatsapp(v: str | None) -> str | None:
    digits = re.sub(r"\D", "", v or "")
    if not digits:
        return None
    if not 10 <= len(digits) <= 15:
        raise err(422, "invalid_whatsapp", "WhatsApp inválido. Use DDI + DDD + número, ex.: +55 73 99999-9999.")
    return "+" + digits


@router.get("/challenge", summary="Gera o desafio da caixa 'Não sou um robô'")
def challenge(request: Request):
    return issue_challenge(request.state.ip)


@router.post("/challenge/verify", summary="Confirma a caixa 'Não sou um robô' e devolve o passe de login")
def challenge_verify(body: VerifyIn, request: Request):
    ok, message, passe = verify_challenge(body.token, request.state.ip, body.interactions, body.website)
    if not ok:
        raise err(400, "captcha_failed", message)
    return {"pass": passe}


@router.post("/login", summary="Login com usuário, senha e passe do captcha")
def login(body: LoginIn, request: Request, response: Response):
    ip = request.state.ip
    username = body.username.strip().lower()
    for key in (f"login-ip:{ip}", f"login-user:{username}"):
        allowed, wait = limiter.hit(key, settings.RATE_LOGIN_PER_5MIN, 300)
        if not allowed:
            audit.record(request, None, "login_rate_limited", "user", username, username=username)
            raise err(429, "rate_limited", f"Muitas tentativas de login. Aguarde {wait} segundos.")

    if not consume_pass(body.captcha, ip):
        raise err(400, "captcha_required", "Marque a caixa 'Não sou um robô' antes de entrar.")

    user = db.fetchone("SELECT * FROM users WHERE username = %s", (username,))
    if not user:
        verify_password(body.password, _DUMMY_HASH)         # mesmo tempo de resposta, sem revelar se o usuário existe
        audit.record(request, None, "login_failed", "user", username, {"reason": "unknown_user"}, username=username)
        raise err(401, "invalid_credentials", "Usuário ou senha inválidos.")

    if user["locked_until"] and user["locked_until"] > db.fetchone("SELECT now() AS n")["n"]:
        audit.record(request, user, "login_blocked_locked", "user", user["id"])
        raise err(423, "account_locked", f"Conta bloqueada temporariamente por tentativas inválidas. Tente em {settings.LOGIN_LOCK_MINUTES} minutos.")

    if not verify_password(body.password, user["password_hash"]) or not user["active"]:
        fails = user["failed_attempts"] + 1
        if fails >= settings.LOGIN_MAX_FAILS:
            db.execute("UPDATE users SET failed_attempts = 0, locked_until = now() + make_interval(mins => %s) WHERE id = %s",
                       (settings.LOGIN_LOCK_MINUTES, user["id"]))
        else:
            db.execute("UPDATE users SET failed_attempts = %s WHERE id = %s", (fails, user["id"]))
        audit.record(request, user, "login_failed", "user", user["id"], {"attempt": fails})
        raise err(401, "invalid_credentials", "Usuário ou senha inválidos.")

    ua = request.headers.get("user-agent", "")
    token = new_token()
    db.execute("UPDATE users SET failed_attempts = 0, locked_until = NULL, last_login_at = now() WHERE id = %s", (user["id"],))
    db.execute("INSERT INTO sessions(token_hash, user_id, browser_sig, browser_label, ip) VALUES (%s,%s,%s,%s,%s)",
               (sha256_hex(token), user["id"], browser_signature(ua, request.headers.get("accept-language", "")), browser_label(ua), ip))
    response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="strict", secure=settings.COOKIE_SECURE, path="/")
    request.state.browser_label = browser_label(ua)
    audit.record(request, user, "login", "user", user["id"])
    return {"user": public_user(user)}


@router.post("/logout", summary="Encerra a sessão")
def logout(request: Request, response: Response):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        row = db.fetchone("DELETE FROM sessions WHERE token_hash = %s RETURNING user_id", (sha256_hex(token),))
        if row:
            audit.record(request, {"id": row["user_id"]}, "logout", "user", row["user_id"])
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/me", summary="Usuário logado, permissões e assinatura do navegador")
def me(user: dict = Depends(current_user)):
    data = public_user(user)
    data["browser"] = user["session_label"]
    return data


@router.get("/gateway", status_code=204, summary="Checagem do gateway Nginx (auth_request) antes das outras aplicações")
def gateway_check(user: dict = Depends(ready_user)):
    """204 = sessão válida e senha provisória já trocada; 401/403 o gateway manda para o login/troca de senha.
    X-Auth-Role vai para as aplicações atrás do gateway (o DVRweb restringe o cadastro de DVRs por nível)."""
    return Response(status_code=204, headers={"X-Auth-User": user["username"], "X-Auth-Role": user["role"]})


@router.post("/heartbeat", summary="Batimento da página aberta (mantém a sessão viva)")
def heartbeat(user: dict = Depends(current_user)):
    return {"ok": True}


@router.post("/closing", summary="A página avisa que está fechando (usado via sendBeacon)")
async def closing(request: Request):
    try:
        row = resolve_session(request, touch=False)
        if row:
            db.execute("UPDATE sessions SET closing_at = now() WHERE id = %s", (row["sid"],))
    except Exception:
        pass
    return {"ok": True}


@router.post("/change-password", summary="Troca a própria senha (encerra todas as sessões em seguida)")
def change_password(body: PasswordIn, request: Request, response: Response, user: dict = Depends(current_user)):
    row = db.fetchone("SELECT password_hash FROM users WHERE id = %s", (user["id"],))
    if not verify_password(body.current_password, row["password_hash"]):
        audit.record(request, user, "password_change_failed", "user", user["id"])
        raise err(400, "wrong_password", "A senha atual está incorreta.")
    problems = password_problems(body.new_password, user["username"])
    if problems:
        raise err(422, "weak_password", "Senha inválida: " + ", ".join(problems) + ".")
    db.execute("UPDATE users SET password_hash = %s, must_change_password = FALSE, failed_attempts = 0, updated_at = now() WHERE id = %s",
               (hash_password(body.new_password), user["id"]))
    db.execute("DELETE FROM sessions WHERE user_id = %s", (user["id"],))     # logoff em todos os navegadores
    audit.record(request, user, "password_changed", "user", user["id"])
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True, "relogin": True}


@router.put("/preferences", summary="Salva as preferências do próprio usuário (cores do tema e programas de conexão remota)")
def update_preferences(body: PreferencesIn, request: Request, user: dict = Depends(ready_user)):
    prefs = dict(user.get("preferences") or {})
    if "theme" in body.model_fields_set:
        if body.theme:
            prefs["theme"] = clean_theme(body.theme)
        else:
            prefs.pop("theme", None)
    if body.remote is not None:
        unknown = [m for m in body.remote.methods if m not in REMOTE_METHODS]
        if unknown:
            raise err(422, "invalid_method", "Programa desconhecido: " + ", ".join(unknown))
        ssh_user = body.remote.ssh_user.strip()
        if ssh_user and not re.fullmatch(r"[A-Za-z0-9._-]{1,32}", ssh_user):
            raise err(422, "invalid_ssh_user", "Usuário SSH: use só letras, números, ponto, hífen e sublinhado.")
        prefix = body.remote.anydesk_prefix.strip()
        needs_prefix = body.remote.anydesk_format in ("custom", "msi")
        if needs_prefix and not re.fullmatch(r"[A-Za-z0-9]{1,32}", prefix):
            raise err(422, "invalid_anydesk_prefix", "Informe o prefixo do cliente AnyDesk personalizado (só letras e números).")
        prefs["remote"] = {"methods": list(dict.fromkeys(body.remote.methods)), "ssh_user": ssh_user,
                           "anydesk_format": body.remote.anydesk_format,
                           "anydesk_prefix": prefix if needs_prefix else ""}
    if body.alarm is not None:
        prefs["alarm"] = body.alarm.model_dump()
    db.execute("UPDATE users SET preferences = %s, updated_at = now() WHERE id = %s", (db.jsonb(prefs), user["id"]))
    audit.record(request, user, "preferences_updated", "user", user["id"], {"fields": sorted(body.model_fields_set)})
    return prefs


@router.put("/profile", summary="Atualiza o próprio nome, e-mail e WhatsApp")
def update_profile(body: ProfileIn, request: Request, user: dict = Depends(ready_user)):
    fields = {}
    if body.full_name is not None:
        fields["full_name"] = body.full_name.strip()
    if body.email is not None:
        fields["email"] = clean_email(body.email)
    if body.whatsapp is not None:
        fields["whatsapp"] = clean_whatsapp(body.whatsapp)
    if fields:
        sets = ", ".join(f"{k} = %s" for k in fields)
        db.execute(f"UPDATE users SET {sets}, updated_at = now() WHERE id = %s", (*fields.values(), user["id"]))
        audit.record(request, user, "profile_updated", "user", user["id"], {"fields": list(fields)})
    return public_user(db.fetchone("SELECT * FROM users WHERE id = %s", (user["id"],)))
