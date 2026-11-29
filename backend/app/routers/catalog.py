"""Lojas/filiais (nome + nº da loja + IP do roteador/UTM) e setores (nome + sigla)."""
import ipaddress
import re

from fastapi import APIRouter, Depends, Request
from psycopg2 import errors as pg_errors
from pydantic import BaseModel, Field

from .. import audit, db
from ..deps import equipment_editor, err, ready_user
from ..realtime import hub

router = APIRouter(prefix="/api", tags=["Lojas e setores"])


class StoreIn(BaseModel):
    code: str = Field(min_length=1, max_length=20, description="Nº da loja")
    name: str = Field(min_length=2, max_length=100)
    router_ip: str = Field(description="IP do roteador/UTM principal (endereço da loja)")


class StorePatch(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=20)
    name: str | None = Field(default=None, min_length=2, max_length=100)
    router_ip: str | None = None
    active: bool | None = None


class SectorIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    code: str | None = Field(default=None, max_length=10, description="Sigla do setor (ex.: FIN, COM): vira a árvore do setor no mapa")


def sector_code(value: str | None) -> str | None:
    code = (value or "").strip().upper()
    if not code:
        return None
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9._-]{0,9}", code):
        raise err(422, "invalid_sector_code", "Sigla inválida: use até 10 letras/números (ex.: FIN, COM).")
    return code


def _sector_conflict(exc: pg_errors.UniqueViolation):
    if "code" in str(exc):
        return err(409, "sector_code_exists", "Já existe um setor com esta sigla.")
    return err(409, "sector_exists", "Este setor já existe.")


def valid_ip(value: str) -> str:
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        raise err(422, "invalid_ip", f"Endereço IP inválido: {value!r}")


STORE_SELECT = """
SELECT s.id, s.code, s.name, s.router_ip, s.active, s.router_status, s.router_latency_ms, s.router_last_seen,
       COUNT(e.id) FILTER (WHERE e.adoption_status = 'adopted') AS equipment_total,
       COUNT(e.id) FILTER (WHERE e.adoption_status = 'adopted' AND e.status = 'online') AS equipment_online,
       COUNT(e.id) FILTER (WHERE e.adoption_status = 'adopted' AND e.status = 'offline') AS equipment_offline
  FROM stores s LEFT JOIN equipment e ON e.store_id = s.id
"""


@router.get("/stores", summary="Lista lojas com totais de equipamentos")
def list_stores(user: dict = Depends(ready_user)):
    return db.fetchall(STORE_SELECT + " GROUP BY s.id ORDER BY s.active DESC, s.code")


@router.post("/stores", status_code=201, summary="Cadastra loja (nome + nº + IP do roteador/UTM)")
def create_store(body: StoreIn, request: Request, user: dict = Depends(equipment_editor)):
    try:
        row = db.fetchone("INSERT INTO stores(code, name, router_ip) VALUES (%s,%s,%s) RETURNING id",
                          (body.code.strip(), body.name.strip(), valid_ip(body.router_ip)))
    except pg_errors.UniqueViolation:
        raise err(409, "store_exists", "Já existe uma loja com este número.")
    audit.record(request, user, "store_created", "store", row["id"], body.model_dump())
    hub.notify()
    return db.fetchone(STORE_SELECT + " WHERE s.id = %s GROUP BY s.id", (row["id"],))


@router.put("/stores/{store_id}", summary="Edita loja")
def update_store(store_id: int, body: StorePatch, request: Request, user: dict = Depends(equipment_editor)):
    changes = body.model_dump(exclude_unset=True)
    if "router_ip" in changes:
        changes["router_ip"] = valid_ip(changes["router_ip"])
        changes["router_status"] = "unknown"
    for k in ("code", "name"):
        if k in changes:
            changes[k] = changes[k].strip()
    if changes:
        sets = ", ".join(f"{k} = %s" for k in changes)
        try:
            n = db.execute(f"UPDATE stores SET {sets} WHERE id = %s", (*changes.values(), store_id))
        except pg_errors.UniqueViolation:
            raise err(409, "store_exists", "Já existe uma loja com este número.")
        if not n:
            raise err(404, "not_found", "Loja não encontrada.")
        audit.record(request, user, "store_updated", "store", store_id, changes)
        hub.notify()
    row = db.fetchone(STORE_SELECT + " WHERE s.id = %s GROUP BY s.id", (store_id,))
    if not row:
        raise err(404, "not_found", "Loja não encontrada.")
    return row


@router.delete("/stores/{store_id}", summary="Exclui loja sem equipamentos (senão, desative)")
def delete_store(store_id: int, request: Request, user: dict = Depends(equipment_editor)):
    if db.fetchone("SELECT 1 FROM equipment WHERE store_id = %s LIMIT 1", (store_id,)):
        raise err(409, "store_in_use", "A loja possui equipamentos. Desative-a em vez de excluir.")
    if not db.execute("DELETE FROM stores WHERE id = %s", (store_id,)):
        raise err(404, "not_found", "Loja não encontrada.")
    audit.record(request, user, "store_deleted", "store", store_id)
    hub.notify()
    return {"ok": True}


@router.get("/sectors", summary="Lista setores (nome, sigla e equipamentos)")
def list_sectors(user: dict = Depends(ready_user)):
    return db.fetchall("""SELECT s.id, s.name, s.code, COUNT(e.id) FILTER (WHERE e.adoption_status = 'adopted') AS equipment_total,
                                 COUNT(e.id) FILTER (WHERE e.adoption_status = 'adopted' AND e.status = 'online') AS equipment_online,
                                 COUNT(e.id) AS equipment_all
                            FROM sectors s LEFT JOIN equipment e ON e.sector_id = s.id GROUP BY s.id ORDER BY s.name""")


@router.post("/sectors", status_code=201, summary="Cadastra setor")
def create_sector(body: SectorIn, request: Request, user: dict = Depends(equipment_editor)):
    try:
        row = db.fetchone("INSERT INTO sectors(name, code) VALUES (%s, %s) RETURNING id, name, code", (body.name.strip(), sector_code(body.code)))
    except pg_errors.UniqueViolation as exc:
        raise _sector_conflict(exc)
    audit.record(request, user, "sector_created", "sector", row["id"], {"name": row["name"], "code": row["code"]})
    hub.notify()
    return row


@router.put("/sectors/{sector_id}", summary="Edita setor (nome e sigla)")
def rename_sector(sector_id: int, body: SectorIn, request: Request, user: dict = Depends(equipment_editor)):
    before = db.fetchone("SELECT name, code FROM sectors WHERE id = %s", (sector_id,))
    if not before:
        raise err(404, "not_found", "Setor não encontrado.")
    code = sector_code(body.code) if "code" in body.model_fields_set else before["code"]
    try:
        row = db.fetchone("UPDATE sectors SET name = %s, code = %s WHERE id = %s RETURNING id, name, code", (body.name.strip(), code, sector_id))
    except pg_errors.UniqueViolation as exc:
        raise _sector_conflict(exc)
    changes = {k: [before[k], row[k]] for k in ("name", "code") if before[k] != row[k]}
    audit.record(request, user, "sector_renamed", "sector", sector_id, {"name": row["name"], "code": row["code"], "changes": changes})
    hub.notify()
    return row


@router.delete("/sectors/{sector_id}", summary="Exclui setor sem equipamentos")
def delete_sector(sector_id: int, request: Request, user: dict = Depends(equipment_editor)):
    if db.fetchone("SELECT 1 FROM equipment WHERE sector_id = %s LIMIT 1", (sector_id,)):
        raise err(409, "sector_in_use", "O setor possui equipamentos.")
    if not db.execute("DELETE FROM sectors WHERE id = %s", (sector_id,)):
        raise err(404, "not_found", "Setor não encontrado.")
    audit.record(request, user, "sector_deleted", "sector", sector_id)
    hub.notify()
    return {"ok": True}
