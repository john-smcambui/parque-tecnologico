"""Programas instalados nas máquinas com agente: o que existe no parque, onde está e o que cada máquina tem."""
from fastapi import APIRouter, Depends, Query

from .. import db
from ..deps import ready_user

router = APIRouter(prefix="/api", tags=["Programas instalados"])


@router.get("/software", summary="Programas do parque, com nº de máquinas e versões")
def list_software(q: str | None = None, store_id: int | None = None, limit: int = Query(500, ge=1, le=2000), user: dict = Depends(ready_user)):
    where, params = [], []
    if q:
        where.append("(sw.name ILIKE %s OR sw.publisher ILIKE %s)")
        params += [f"%{q.strip()}%"] * 2
    if store_id:
        where.append("e.store_id = %s")
        params.append(store_id)
    filters = " WHERE " + " AND ".join(where) if where else ""
    return db.fetchall(f"""SELECT sw.name, max(sw.publisher) AS publisher, count(DISTINCT sw.equipment_id) AS machines,
                                  array_agg(DISTINCT sw.version) AS versions, max(sw.last_seen) AS last_seen
                             FROM equipment_software sw JOIN equipment e ON e.id = sw.equipment_id{filters}
                            GROUP BY sw.name ORDER BY machines DESC, sw.name LIMIT %s""", (*params, limit))


@router.get("/software/summary", summary="Totais (cartões da tela)")
def summary(user: dict = Depends(ready_user)):
    return db.fetchone("""SELECT (SELECT count(DISTINCT name) FROM equipment_software) AS programs,
                                 count(*) FILTER (WHERE software_at IS NOT NULL) AS machines,
                                 count(*) FILTER (WHERE agent_id IS NOT NULL AND software_at IS NULL) AS waiting,
                                 max(software_at) AS last_at
                            FROM equipment""")


@router.get("/software/machines", summary="Máquinas que têm um programa")
def machines(name: str, store_id: int | None = None, user: dict = Depends(ready_user)):
    return db.fetchall("""SELECT e.id, e.hostname, e.kind, e.status, host(e.ip_address) AS ip_address, s.code AS store_code, s.name AS store_name,
                                 sw.version, sw.first_seen
                            FROM equipment_software sw JOIN equipment e ON e.id = sw.equipment_id LEFT JOIN stores s ON s.id = e.store_id
                           WHERE sw.name = %s AND (%s::bigint IS NULL OR e.store_id = %s) ORDER BY s.code NULLS LAST, e.hostname""",
                       (name, store_id, store_id))


@router.get("/equipment/{equipment_id}/software", summary="Programas de uma máquina")
def of_equipment(equipment_id: int, user: dict = Depends(ready_user)):
    return db.fetchall("SELECT name, version, publisher, first_seen FROM equipment_software WHERE equipment_id = %s ORDER BY lower(name)", (equipment_id,))
