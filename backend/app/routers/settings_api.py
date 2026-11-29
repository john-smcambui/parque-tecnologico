"""Identidade da plataforma (nome, autoria, versão), tema padrão e e-mail dos alertas.

As cores são escolhidas por cada usuário (Minhas preferências, /api/auth/preferences); aqui ficam só o
tema padrão (login e quem não personalizou) e as paletas prontas oferecidas na tela.
"""
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from .. import agent_update, alerts, audit, db
from ..themes import DEFAULT_THEME, PRESETS
from ..config import settings
from ..deps import admin_only, err
from .auth import clean_email

router = APIRouter(prefix="/api/settings", tags=["Aparência e plataforma"])

class SmtpIn(BaseModel):
    host: str = Field(default="", max_length=120, description="Vazio = desliga o e-mail configurado pela tela (volta ao .env)")
    port: int = Field(default=587, ge=1, le=65535)
    user: str = Field(default="", max_length=160)
    password: str | None = Field(default=None, max_length=200, description="Em branco = mantém a senha já salva")
    sender: str = Field(default="", max_length=160, description="Remetente; vazio = o próprio usuário")
    starttls: bool = True


class TestEmailIn(BaseModel):
    to: str | None = Field(default=None, max_length=160, description="Vazio = o e-mail do Administrador logado")


class AgentUpdateIn(BaseModel):
    auto: bool = Field(description="Ligado = todo agente 1.5.0+ desatualizado se atualiza no próximo reporte")


class PlatformIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    author: str = Field(min_length=2, max_length=80)


def get_setting(key: str, default):
    row = db.fetchone("SELECT value FROM settings WHERE key = %s", (key,))
    return row["value"] if row else default


def put_setting(key: str, value, user_id: int | None) -> None:
    db.execute("""INSERT INTO settings(key, value, updated_by) VALUES (%s,%s,%s)
                  ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_by = EXCLUDED.updated_by, updated_at = now()""",
               (key, db.jsonb(value), user_id))


def public_payload() -> dict:
    platform = get_setting("platform", {"name": settings.APP_NAME, "author": settings.APP_AUTHOR})
    return {"theme": DEFAULT_THEME, "platform": platform, "version": settings.VERSION, "presets": PRESETS}


@router.get("/public", summary="Tema, nome, autoria e versão (não exige login: usado na tela de login)")
def public():
    return public_payload()


def _smtp_public() -> dict:
    cfg = alerts.smtp_config()
    return {"host": cfg["host"], "port": cfg["port"], "user": cfg["user"], "sender": cfg["from"], "starttls": cfg["starttls"],
            "has_password": bool(cfg["password"]), "source": cfg["source"],      # a senha nunca sai da API
            "whatsapp_provider": settings.WHATSAPP_PROVIDER}


@router.get("/notifications", summary="Configuração de envio de e-mail (sem a senha) (Administrador)")
def get_notifications(user: dict = Depends(admin_only)):
    return _smtp_public()


@router.put("/notifications/smtp", summary="Salva o servidor de e-mail usado nos alertas (Administrador)")
def set_smtp(body: SmtpIn, request: Request, user: dict = Depends(admin_only)):
    current = get_setting("smtp", {})
    host = body.host.strip()
    value = {"host": host, "port": body.port, "user": body.user.strip(), "starttls": body.starttls,
             "from": clean_email(body.sender) or "", "password": current.get("password", "")}
    if body.password:
        value["password"] = body.password.replace(" ", "")      # senha de app do Google vem em blocos com espaço
    if not host:
        value = {}
    put_setting("smtp", value, user["id"])
    audit.record(request, user, "smtp_updated", "settings", "smtp", {"host": host, "port": body.port, "user": value.get("user")})
    return _smtp_public()


@router.post("/notifications/test-email", summary="Envia um e-mail de teste agora e devolve o resultado (Administrador)")
def test_email(body: TestEmailIn, request: Request, user: dict = Depends(admin_only)):
    to = clean_email(body.to) if body.to else user.get("email")
    if not to:
        raise err(422, "invalid_email", "Informe o destinatário (ou cadastre um e-mail no seu usuário).")
    status, error = alerts.send_email(to, f"[{settings.APP_NAME}] E-mail de teste",
                                      f"Teste enviado por {user['full_name']}. Se você recebeu, os alertas por e-mail estão funcionando.")
    audit.record(request, user, "smtp_test", "settings", "smtp", {"to": to, "status": status})
    return {"to": to, "status": status, "error": error}


@router.put("/platform", summary="Nome da plataforma e responsável (aparecem no rodapé)")
def set_platform(body: PlatformIn, request: Request, user: dict = Depends(admin_only)):
    put_setting("platform", {"name": body.name.strip(), "author": body.author.strip()}, user["id"])
    audit.record(request, user, "platform_updated", "settings", "platform", body.model_dump())
    return public_payload()


@router.get("/agents", summary="Versão do agente oferecida, atualização automática e os agentes por situação (Administrador)")
def get_agents(user: dict = Depends(admin_only)):
    return agent_update.summary()


@router.put("/agents", summary="Liga/desliga a atualização automática dos agentes (Administrador)")
def set_agents(body: AgentUpdateIn, request: Request, user: dict = Depends(admin_only)):
    put_setting("agent_update", {"auto": body.auto}, user["id"])
    audit.record(request, user, "agent_update_settings", "settings", "agent_update", {"auto": body.auto})
    return agent_update.summary()


@router.post("/agents/update-all", summary="Pede a atualização a todos os agentes 1.5.0+ desatualizados, uma vez (Administrador)")
def update_all_agents(request: Request, user: dict = Depends(admin_only)):
    ids = [a["id"] for a in agent_update.summary()["agents"] if a["update_state"] == "outdated"]
    if ids:
        db.execute("UPDATE equipment SET agent_update_requested = TRUE WHERE id = ANY(%s)", (ids,))
    audit.record(request, user, "agent_update_requested", "settings", "agent_update", {"count": len(ids)})
    return agent_update.summary() | {"requested": len(ids)}
