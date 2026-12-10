"""Configuração central: tudo vem de variáveis de ambiente (arquivo .env no Docker)."""
import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # pasta backend/ (dentro do container: /app)
VERSION_FILE = next((p for p in (ROOT / "VERSION", ROOT.parent / "VERSION") if p.exists()), None)


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "sim", "on")


def _database_url() -> str:
    if os.getenv("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    return "postgresql://{u}:{p}@{h}:{port}/{d}".format(
        u=os.getenv("POSTGRES_USER", "parque"), p=os.getenv("POSTGRES_PASSWORD", ""),
        h=os.getenv("POSTGRES_HOST", "db"), port=os.getenv("POSTGRES_PORT", "5432"),
        d=os.getenv("POSTGRES_DB", "parque"))


class Settings:
    # --- banco -----------------------------------------------------------
    DATABASE_URL = _database_url()

    # --- segurança -------------------------------------------------------
    SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_hex(32)   # assina captcha; sem valor fixo, reinicia a cada boot
    AGENT_KEY = os.getenv("AGENT_KEY", "")                          # chave compartilhada dos agentes (HMAC)
    COOKIE_SECURE = _bool("COOKIE_SECURE", False)                   # true quando houver HTTPS
    # login único do INOVA-SO: chave do gateway que assina o X-Inova-Auth (vazia = desligado)
    GATEWAY_KEY_FILE = os.getenv("GATEWAY_KEY_FILE", "")
    CLOSE_GRACE_S = _int("CLOSE_GRACE_S", 10)   # computador: tempo após "página fechando" antes de encerrar
    # celular/tablet: trocar de app ou bloquear a tela parece "fechar a página", então ali a sessão
    # não termina ao fechar; termina após este tempo sem uso (ou em Sair)
    MOBILE_IDLE_H = _int("MOBILE_IDLE_H", 12)

    # --- funções que podem ficar desligadas num ambiente -----------------
    COMPRAS_ENABLED = _bool("COMPRAS_ENABLED", True)             # Lista de Compras (desligada na produção até a liderança aprovar)
    # telas restritas (Visão em loja, Programas, Log, Plataforma e Notificações): só estes logins; vazio = todos
    RESTRITO_USUARIOS = {u.strip().lower() for u in os.getenv("RESTRITO_USUARIOS", "").split(",") if u.strip()}
    AUDIT_REPORT_ENABLED = _bool("AUDIT_REPORT_ENABLED", True)   # Auditoria → Relatório (desligado na produção por enquanto)
    LOGIN_MAX_FAILS = _int("LOGIN_MAX_FAILS", 5)
    LOGIN_LOCK_MINUTES = _int("LOGIN_LOCK_MINUTES", 5)
    # Só os proxies de verdade: loopback e as redes docker (Apache do compose; o gateway Nginx chega pelo
    # docker-proxy). NÃO incluir as redes da LAN: o Apache acrescenta o IP real do cliente da LAN ao
    # X-Forwarded-For, e se esse IP fosse "confiável" o valor anterior (escrito pelo próprio cliente) seria
    # aceito como IP de origem -> IP falso na auditoria e nos limites por IP.
    TRUSTED_PROXIES = [p.strip() for p in os.getenv("TRUSTED_PROXIES", "127.0.0.1,172.16.0.0/12").split(",") if p.strip()]
    # No docker-compose enviado, o backend só é alcançável (1) pelo container "web" (Apache) na rede
    # interna, e (2) em 127.0.0.1:58800 (porta do host) para depuração local — nunca diretamente da LAN/Internet. Nesse
    # desenho, confiar em X-Forwarded-For mesmo sem confirmar o IP do peer (que alguns proxies/ASGI
    # servers não repassam) é seguro. Desative (false) se o backend for exposto publicamente sem um
    # proxy reverso na frente.
    TRUST_PROXY_HEADERS = _bool("TRUST_PROXY_HEADERS", True)

    # --- limite de requisições (anti-DoS por aplicação) -------------------
    RATE_IP_PER_MIN = _int("RATE_IP_PER_MIN", 300)          # por máquina (IP)
    RATE_BROWSER_PER_MIN = _int("RATE_BROWSER_PER_MIN", 240)  # por navegador (cookie pt_bid)
    RATE_USER_PER_MIN = _int("RATE_USER_PER_MIN", 240)      # por usuário logado
    RATE_LOGIN_PER_5MIN = _int("RATE_LOGIN_PER_5MIN", 10)   # tentativas de login por IP e por usuário

    # --- conta inicial ---------------------------------------------------
    INITIAL_ADMIN_USER = os.getenv("INITIAL_ADMIN_USER", "admin").lower()
    INITIAL_ADMIN_PASSWORD = os.getenv("INITIAL_ADMIN_PASSWORD", "")
    # senha provisória padrão: usada ao redefinir a senha de um usuário e ao criar usuário sem senha.
    # O usuário é sempre obrigado a trocá-la no primeiro login.
    DEFAULT_TEMP_PASSWORD = os.getenv("DEFAULT_TEMP_PASSWORD", "troque@agora")

    # --- monitoramento / SNTP -------------------------------------------
    BACKGROUND_ENABLED = _bool("BACKGROUND_ENABLED", True)
    MONITOR_ICMP = _bool("MONITOR_ICMP", True)
    MONITOR_INTERVAL_S = _int("MONITOR_INTERVAL_S", 30)
    OFFLINE_CONFIRM_CHECKS = _int("OFFLINE_CONFIRM_CHECKS", 3)     # falhas seguidas antes de declarar offline/alertar
    RECURRENT_EVENTS = _int("RECURRENT_EVENTS", 3)                 # nº de quedas...
    RECURRENT_WINDOW_MIN = _int("RECURRENT_WINDOW_MIN", 30)        # ...dentro desta janela = "erro recorrente"
    ALERT_COOLDOWN_MIN = _int("ALERT_COOLDOWN_MIN", 30)
    CONFLICT_ALERT_REPEAT_MIN = _int("CONFLICT_ALERT_REPEAT_MIN", 60)   # conflito de dados em aberto: repete o aviso a cada N min
    NTP_ENABLED = _bool("NTP_ENABLED", True)
    NTP_BIND = os.getenv("NTP_BIND", "0.0.0.0")
    NTP_PORT = _int("NTP_PORT", 58123)   # porta fora do padrão: a 123 já é usada por outra aplicação
    NTP_RATE_PER_MIN = _int("NTP_RATE_PER_MIN", 30)
    AGENT_DEFAULT_INTERVAL_S = _int("AGENT_DEFAULT_INTERVAL_S", 60)
    INACTIVE_AFTER_DAYS = _int("INACTIVE_AFTER_DAYS", 10)   # dias offline até virar "inativo"

    # --- alertas: e-mail e WhatsApp ---------------------------------------
    SMTP_HOST = os.getenv("SMTP_HOST", "")
    SMTP_PORT = _int("SMTP_PORT", 587)
    SMTP_USER = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    SMTP_STARTTLS = _bool("SMTP_STARTTLS", True)
    SMTP_FROM = os.getenv("SMTP_FROM", "parque@localhost")
    WHATSAPP_PROVIDER = os.getenv("WHATSAPP_PROVIDER", "none").lower()   # none | twilio | webhook
    TWILIO_SID = os.getenv("TWILIO_SID", "")
    TWILIO_TOKEN = os.getenv("TWILIO_TOKEN", "")
    TWILIO_WHATSAPP_FROM = os.getenv("TWILIO_WHATSAPP_FROM", "")          # ex.: +14155238886
    WHATSAPP_WEBHOOK_URL = os.getenv("WHATSAPP_WEBHOOK_URL", "")
    WHATSAPP_WEBHOOK_TOKEN = os.getenv("WHATSAPP_WEBHOOK_TOKEN", "")

    # --- identidade da plataforma ----------------------------------------
    APP_AUTHOR = os.getenv("APP_AUTHOR", "Equipe de TI")
    APP_NAME = os.getenv("APP_NAME", "Parque Tecnológico")
    LOG_DIR = os.getenv("LOG_DIR", str(ROOT / "logs"))

    @property
    def VERSION(self) -> str:
        try:
            return VERSION_FILE.read_text().strip() if VERSION_FILE else "0.0.0"
        except OSError:
            return "0.0.0"


settings = Settings()
