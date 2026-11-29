"""Gestão de usuários e níveis de acesso (somente Administrador)."""
import re

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from .. import audit, db
from ..deps import ROLE_LABELS, ROLES, admin_only, err
from ..config import settings
from ..security import hash_password, temp_password_problems
from .auth import clean_email, clean_whatsapp

router = APIRouter(prefix="/api", tags=["Usuários e níveis"])
COLUMNS = "id, username, full_name, email, whatsapp, role, active, must_change_password, receives_alerts, last_login_at, created_at"


class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    full_name: str = Field(min_length=2, max_length=120)
    email: str | None = None
    whatsapp: str | None = None
    role: str
    receives_alerts: bool = False
    password: str | None = Field(default=None, max_length=200,
                                 description="Senha provisória definida pelo Administrador. Em branco = senha padrão (DEFAULT_TEMP_PASSWORD).")


class UserPatch(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    email: str | None = None
    whatsapp: str | None = None
    role: str | None = None
    active: bool | None = None
    receives_alerts: bool | None = None


def _check_role(role: str) -> None:
    if role not in ROLES:
        raise err(422, "invalid_role", "Nível inválido. Use: " + ", ".join(sorted(ROLES)))


def _other_active_admins(exclude_id: int) -> int:
    return db.fetchone("SELECT count(*) AS n FROM users WHERE role = 'administrador' AND active AND id <> %s", (exclude_id,))["n"]


@router.get("/meta/roles", summary="Lista os níveis de acesso")
def roles():
    return [{"value": r, "label": ROLE_LABELS[r], "edit_equipment": r in ("administrador", "diretor")} for r in reversed(ROLES)]


@router.get("/users", summary="Lista usuários")
def list_users(user: dict = Depends(admin_only)):
    return db.fetchall(f"SELECT {COLUMNS} FROM users ORDER BY active DESC, username")


@router.post("/users", status_code=201, summary="Cadastra um usuário e define o nível")
def create_user(body: UserIn, request: Request, admin: dict = Depends(admin_only)):
    username = body.username.strip().lower()
    if not re.fullmatch(r"[a-z0-9._-]{3,32}", username):
        raise err(422, "invalid_username", "Usuário: 3 a 32 caracteres (letras minúsculas, números, ponto, hífen ou sublinhado).")
    _check_role(body.role)
    if db.fetchone("SELECT 1 FROM users WHERE username = %s", (username,)):
        raise err(409, "username_taken", "Já existe um usuário com este nome.")
    temp = body.password or settings.DEFAULT_TEMP_PASSWORD
    problems = temp_password_problems(temp)
    if problems:
        raise err(422, "weak_password", "Senha provisória inválida: " + ", ".join(problems) + ".")
    row = db.fetchone(
        f"""INSERT INTO users(username, full_name, email, whatsapp, password_hash, role, receives_alerts, must_change_password, created_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s,TRUE,%s) RETURNING {COLUMNS}""",
        (username, body.full_name.strip(), clean_email(body.email), clean_whatsapp(body.whatsapp), hash_password(temp),
         body.role, body.receives_alerts, admin["id"]))
    audit.record(request, admin, "user_created", "user", row["id"], {"username": username, "role": body.role})
    row["temporary_password"] = temp          # mostrada ao Administrador; o usuário será obrigado a trocar no 1º login
    return row


@router.put("/users/{user_id}", summary="Altera dados, nível ou situação de um usuário")
def update_user(user_id: int, body: UserPatch, request: Request, admin: dict = Depends(admin_only)):
    target = db.fetchone("SELECT * FROM users WHERE id = %s", (user_id,))
    if not target:
        raise err(404, "not_found", "Usuário não encontrado.")
    changes = body.model_dump(exclude_unset=True)
    if "role" in changes:
        _check_role(changes["role"])
    losing_admin = target["role"] == "administrador" and target["active"] and (
        changes.get("role", target["role"]) != "administrador" or changes.get("active", True) is False)
    if losing_admin and _other_active_admins(user_id) == 0:
        raise err(409, "last_admin", "Não é possível remover o único administrador ativo.")
    if "email" in changes:
        changes["email"] = clean_email(changes["email"])
    if "whatsapp" in changes:
        changes["whatsapp"] = clean_whatsapp(changes["whatsapp"])
    if "full_name" in changes:
        changes["full_name"] = changes["full_name"].strip()
    if changes:
        sets = ", ".join(f"{k} = %s" for k in changes)
        db.execute(f"UPDATE users SET {sets}, updated_at = now() WHERE id = %s", (*changes.values(), user_id))
        if changes.get("active") is False:
            db.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))
        audit.record(request, admin, "user_updated", "user", user_id, {k: v for k, v in changes.items()})
    return db.fetchone(f"SELECT {COLUMNS} FROM users WHERE id = %s", (user_id,))


@router.post("/users/{user_id}/reset-password", summary="Redefine a senha para a provisória padrão (o usuário deverá trocá-la)")
def reset_password(user_id: int, request: Request, admin: dict = Depends(admin_only)):
    if not db.fetchone("SELECT 1 FROM users WHERE id = %s", (user_id,)):
        raise err(404, "not_found", "Usuário não encontrado.")
    temp = settings.DEFAULT_TEMP_PASSWORD
    db.execute("UPDATE users SET password_hash = %s, must_change_password = TRUE, failed_attempts = 0, locked_until = NULL, updated_at = now() WHERE id = %s",
               (hash_password(temp), user_id))
    db.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))
    audit.record(request, admin, "password_reset", "user", user_id)
    return {"temporary_password": temp}
