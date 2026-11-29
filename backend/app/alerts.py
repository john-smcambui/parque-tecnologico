"""Alertas: registra o alerta, evita repetição (cooldown) e envia por e-mail e WhatsApp."""
import base64
import json
import logging
import smtplib
import threading
import urllib.parse
import urllib.request
from email.message import EmailMessage

from . import db
from .config import settings
from .realtime import hub

log = logging.getLogger("parque.alerts")


# ----------------------------------------------------------------------------
# Canais
# ----------------------------------------------------------------------------
def smtp_config() -> dict:
    """Configuração SMTP efetiva: a salva pela tela (settings 'smtp') vale sobre a do .env."""
    cfg = {"host": settings.SMTP_HOST, "port": settings.SMTP_PORT, "user": settings.SMTP_USER,
           "password": settings.SMTP_PASSWORD, "starttls": settings.SMTP_STARTTLS, "from": settings.SMTP_FROM, "source": "env"}
    try:
        row = db.fetchone("SELECT value FROM settings WHERE key = 'smtp'")
    except Exception:
        row = None
    if row and row["value"].get("host"):
        cfg.update({k: v for k, v in row["value"].items() if k in cfg})
        cfg["source"] = "tela"
    if not cfg.get("from") or cfg["from"].endswith("@localhost"):
        cfg["from"] = cfg.get("user") or cfg.get("from")      # Gmail exige remetente = conta autenticada
    return cfg


def send_email(to: str, subject: str, body: str) -> tuple[str, str | None]:
    cfg = smtp_config()
    if not cfg["host"]:
        return "skipped", "E-mail não configurado (Aparência e Plataforma > Notificações por e-mail)"
    try:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = cfg["from"], to, subject
        msg.set_content(body)
        port = int(cfg["port"] or 587)
        if port == 465:                                        # SSL direto (ex.: smtp.gmail.com:465)
            smtp = smtplib.SMTP_SSL(cfg["host"], port, timeout=15)
        else:
            smtp = smtplib.SMTP(cfg["host"], port, timeout=15)
        with smtp:
            if port != 465 and cfg["starttls"]:
                smtp.starttls()
            if cfg["user"]:
                smtp.login(cfg["user"], cfg["password"])
            smtp.send_message(msg)
        return "sent", None
    except smtplib.SMTPAuthenticationError:
        return "failed", ("Usuário/senha do e-mail recusados. No Gmail use uma 'senha de app' "
                          "(Conta Google > Segurança > Verificação em duas etapas > Senhas de app).")
    except Exception as exc:
        return "failed", str(exc)[:300]


def send_whatsapp(number: str, text: str) -> tuple[str, str | None]:
    provider = settings.WHATSAPP_PROVIDER
    if provider in ("", "none"):
        return "skipped", "WhatsApp não configurado (WHATSAPP_PROVIDER=none)"
    try:
        if provider == "twilio":
            url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_SID}/Messages.json"
            data = urllib.parse.urlencode({"From": f"whatsapp:{settings.TWILIO_WHATSAPP_FROM}", "To": f"whatsapp:{number}", "Body": text}).encode()
            req = urllib.request.Request(url, data=data, method="POST")
            auth = base64.b64encode(f"{settings.TWILIO_SID}:{settings.TWILIO_TOKEN}".encode()).decode()
            req.add_header("Authorization", f"Basic {auth}")
        elif provider == "webhook":
            body = json.dumps({"to": number, "message": text}).encode()
            req = urllib.request.Request(settings.WHATSAPP_WEBHOOK_URL, data=body, method="POST")
            req.add_header("Content-Type", "application/json")
            if settings.WHATSAPP_WEBHOOK_TOKEN:
                req.add_header("Authorization", f"Bearer {settings.WHATSAPP_WEBHOOK_TOKEN}")
        else:
            return "failed", f"Provedor desconhecido: {provider}"
        with urllib.request.urlopen(req, timeout=15) as resp:
            if 200 <= resp.status < 300:
                return "sent", None
            return "failed", f"HTTP {resp.status}"
    except Exception as exc:
        return "failed", str(exc)[:300]


# ----------------------------------------------------------------------------
# Registro e envio
# ----------------------------------------------------------------------------
def recipients() -> list[dict]:
    return db.fetchall("SELECT id, full_name, email, whatsapp FROM users WHERE active AND receives_alerts ORDER BY id")


def deliver(alert_id: int) -> list[dict]:
    """Envia o alerta a todos os destinatários e grava o resultado. Devolve as entregas."""
    alert = db.fetchone("SELECT * FROM alerts WHERE id = %s", (alert_id,))
    if not alert:
        return []
    icon = {"critical": "🔴", "warning": "⚠️", "info": "ℹ️"}.get(alert["severity"], "⚠️")
    text = f"{icon} [{settings.APP_NAME}] {alert['message']}"
    results = []
    users = recipients()
    if not users:
        db.execute("INSERT INTO alert_deliveries(alert_id, user_id, channel, status, error) VALUES (%s,NULL,'email','skipped',%s)",
                   (alert_id, "Nenhum usuário marcado para receber alertas"))
        return [{"channel": "email", "status": "skipped", "error": "Nenhum usuário marcado para receber alertas"}]
    for u in users:
        for channel, target, sender in (("email", u["email"], lambda t: send_email(t, f"[{settings.APP_NAME}] {alert['kind']}", text)),
                                        ("whatsapp", u["whatsapp"], lambda t: send_whatsapp(t, text))):
            if not target:
                continue
            status, error = sender(target)
            db.execute("INSERT INTO alert_deliveries(alert_id, user_id, channel, status, error) VALUES (%s,%s,%s,%s,%s)",
                       (alert_id, u["id"], channel, status, error))
            results.append({"user": u["full_name"], "channel": channel, "status": status, "error": error})
            if status == "failed":
                log.warning("Falha ao enviar alerta %s por %s para %s: %s", alert_id, channel, u["full_name"], error)
    return results


def raise_alert(kind: str, message: str, severity: str = "warning", equipment_id: int | None = None, store_id: int | None = None,
                dedupe_key: str | None = None, sync: bool = False, cooldown_min: int | None = None):
    """Cria o alerta (respeitando o cooldown por dedupe_key) e dispara o envio em segundo plano."""
    if dedupe_key:
        recent = db.fetchone("SELECT 1 FROM alerts WHERE dedupe_key = %s AND created_at > now() - make_interval(mins => %s)",
                             (dedupe_key, cooldown_min if cooldown_min is not None else settings.ALERT_COOLDOWN_MIN))
        if recent:
            return None
    row = db.fetchone("INSERT INTO alerts(kind, severity, equipment_id, store_id, message, dedupe_key) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                      (kind, severity, equipment_id, store_id, message, dedupe_key))
    hub.notify({"type": "alert", "id": row["id"]})
    if sync:
        return {"id": row["id"], "deliveries": deliver(row["id"])}
    threading.Thread(target=deliver, args=(row["id"],), daemon=True, name=f"alert-{row['id']}").start()
    return {"id": row["id"]}
