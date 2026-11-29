"""Senhas, tokens, captcha "não sou um robô" e assinatura do navegador."""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time

from .config import settings

# ----------------------------------------------------------------------------
# Senhas (scrypt da biblioteca padrão: sem dependências externas)
# ----------------------------------------------------------------------------
_N, _R, _P = 2 ** 14, 8, 1


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return "scrypt${}${}${}${}${}".format(_N, _R, _P, base64.b64encode(salt).decode(), base64.b64encode(dk).decode())


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt_b64, hash_b64 = stored.split("$")
        expected = base64.b64decode(hash_b64)
        dk = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt_b64), n=int(n), r=int(r), p=int(p), dklen=len(expected))
        return hmac.compare_digest(dk, expected)
    except Exception:
        return False


PASSWORD_MIN = 4


def password_problems(password: str, username: str = "") -> list[str]:
    """Regra simples, a pedido: no mínimo 4 caracteres, qualquer combinação. Só a senha provisória
    padrão (conhecida por todos) é recusada, senão a troca obrigatória do 1º login não teria efeito."""
    problems = []
    if len(password) < PASSWORD_MIN:
        problems.append(f"mínimo de {PASSWORD_MIN} caracteres")
    if password == settings.DEFAULT_TEMP_PASSWORD:
        problems.append("não pode ser a senha provisória padrão")
    return problems


def temp_password_problems(password: str) -> list[str]:
    """Regras da senha PROVISÓRIA digitada pelo Administrador (o usuário troca no 1º login)."""
    return [f"mínimo de {PASSWORD_MIN} caracteres"] if len(password) < PASSWORD_MIN else []


def generate_temp_password() -> str:
    alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(12))
        if re.search(r"\d", pw) and re.search(r"[a-z]", pw) and re.search(r"[A-Z]", pw):
            return pw


# ----------------------------------------------------------------------------
# Tokens de sessão (o banco guarda só o hash)
# ----------------------------------------------------------------------------
def new_token() -> str:
    return secrets.token_urlsafe(32)


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


# ----------------------------------------------------------------------------
# Assinatura do navegador
# ----------------------------------------------------------------------------
def browser_signature(user_agent: str, accept_language: str) -> str:
    raw = f"{settings.SECRET_KEY}|{user_agent or ''}|{accept_language or ''}"
    return hashlib.sha256(raw.encode()).hexdigest()


def browser_label(user_agent: str) -> str:
    ua = user_agent or ""
    browser = "Navegador desconhecido"
    for name, pattern in (("Edge", r"Edg/([\d.]+)"), ("Opera", r"OPR/([\d.]+)"), ("Chrome", r"Chrome/([\d.]+)"),
                          ("Firefox", r"Firefox/([\d.]+)"), ("Safari", r"Version/([\d.]+).*Safari")):
        m = re.search(pattern, ua)
        if m:
            browser = f"{name} {m.group(1).split('.')[0]}"
            break
    system = "SO desconhecido"
    for name, pattern in (("Android", "Android"), ("iOS", r"iPhone|iPad"), ("Windows", "Windows"),
                          ("macOS", "Macintosh"), ("Linux", "Linux")):
        if re.search(pattern, ua):
            system = name
            break
    return f"{browser} / {system}"


# ----------------------------------------------------------------------------
# Captcha "Não sou um robô" (checkbox validado no servidor)
#
# 1) /auth/challenge entrega um token assinado com o horário e o IP.
# 2) O usuário marca a caixa; a página envia o token + nº de interações reais
#    (mouse/teclado/toque) + campo-isca (honeypot) vazio.
# 3) O servidor confere: assinatura, IP, tempo mínimo desde a emissão, interações
#    e honeypot. Se passar, devolve um "passe" que vale 2 minutos e UM único login.
# ----------------------------------------------------------------------------
CAPTCHA_MIN_WAIT_MS = 700
CAPTCHA_MAX_AGE_MS = 10 * 60 * 1000
CAPTCHA_PASS_TTL_S = 120
_used_nonces: dict[str, float] = {}
_nonce_lock = threading.Lock()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _pack(payload: dict) -> str:
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    sig = hmac.new(settings.SECRET_KEY.encode(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def _unpack(token: str) -> dict | None:
    try:
        body, sig = token.split(".", 1)
        good = hmac.new(settings.SECRET_KEY.encode(), body.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good):
            return None
        return json.loads(_unb64(body))
    except Exception:
        return None


def issue_challenge(ip: str) -> dict:
    token = _pack({"k": "c", "n": secrets.token_hex(8), "t": int(time.time() * 1000), "ip": ip})
    return {"token": token, "min_wait_ms": CAPTCHA_MIN_WAIT_MS}


def verify_challenge(token: str, ip: str, interactions: int, honeypot: str) -> tuple[bool, str, str | None]:
    data = _unpack(token or "")
    if not data or data.get("k") != "c":
        return False, "Desafio inválido. Recarregue a página.", None
    if data.get("ip") != ip:
        return False, "Desafio emitido para outra rede. Recarregue a página.", None
    age = int(time.time() * 1000) - int(data.get("t", 0))
    if age < CAPTCHA_MIN_WAIT_MS:
        return False, "Verificação rápida demais. Tente novamente.", None
    if age > CAPTCHA_MAX_AGE_MS:
        return False, "Desafio expirado. Recarregue a página.", None
    if honeypot:
        return False, "Falha na verificação.", None
    if interactions < 1:
        return False, "Não foi possível confirmar que você é uma pessoa.", None
    passe = _pack({"k": "p", "n": data["n"], "exp": int(time.time()) + CAPTCHA_PASS_TTL_S, "ip": ip})
    return True, "ok", passe


def consume_pass(token: str, ip: str) -> bool:
    """Valida e gasta o passe (uso único)."""
    data = _unpack(token or "")
    if not data or data.get("k") != "p" or data.get("ip") != ip or data.get("exp", 0) < time.time():
        return False
    now = time.time()
    with _nonce_lock:
        for k in [k for k, exp in _used_nonces.items() if exp < now]:
            del _used_nonces[k]
        if data["n"] in _used_nonces:
            return False
        _used_nonces[data["n"]] = data["exp"]
    return True
