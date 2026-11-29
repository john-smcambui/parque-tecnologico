"""Visualização → Visão em loja: plantas das lojas com os equipamentos posicionados sobre elas.

Inspirada na aba "Câmeras Em Loja" do DVRweb: a planta é uma imagem e cada equipamento é um pino
em % da imagem (x_pct/y_pct), então a posição vale em qualquer tamanho de tela. A planta pode ser
enviada pela tela ou importada das plantas que o DVRweb já usa (pastas "Mapas" de cada loja em
STORE_PLANS_SOURCE_DIR, montada somente leitura). Ver, todos; montar/editar, quem edita equipamentos."""
import os
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .. import audit, db
from ..deps import equipment_editor, err, ready_user
from ..equipment_service import KIND_LABELS
from ..realtime import hub

router = APIRouter(prefix="/api", tags=["Visão em loja"])

SOURCE_DIR = Path(os.getenv("STORE_PLANS_SOURCE_DIR", "/app/store_plans_source"))
MAX_BYTES = 15 * 1024 * 1024
IMAGE_EXT = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


def _mime(data: bytes) -> str:
    """Tipo pela assinatura do arquivo (não pela extensão informada)."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    raise err(422, "invalid_image", "Envie uma imagem PNG, JPG ou WebP.")


def _store(store_id: int) -> dict:
    row = db.fetchone("SELECT id, code, name FROM stores WHERE id = %s", (store_id,))
    if not row:
        raise err(404, "not_found", "Loja não encontrada.")
    return row


def _plan(plan_id: int) -> dict:
    row = db.fetchone("SELECT id, store_id, name, mime, size, source, updated_at FROM store_plans WHERE id = %s", (plan_id,))
    if not row:
        raise err(404, "not_found", "Planta não encontrada.")
    return row


def _name(value: str | None, fallback: str) -> str:
    value = (value or "").strip() or fallback
    return value[:80]


def _save(request, user, store_id: int, name: str, data: bytes, source: str | None) -> dict:
    if len(data) > MAX_BYTES:
        raise err(413, "too_large", "Imagem muito grande (máx. 15 MB).")
    mime = _mime(data)
    row = db.fetchone("""INSERT INTO store_plans(store_id, name, mime, image, size, source, created_by)
                         VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id""", (store_id, name, mime, data, len(data), source, user["id"]))
    audit.record(request, user, "store_plan_created", "store", store_id, {"plan": row["id"], "name": name, "source": source})
    hub.notify()
    return _plan(row["id"])


@router.get("/plans", summary="Plantas de uma loja (sem a imagem), com quantos equipamentos estão posicionados")
def list_plans(store_id: int, user: dict = Depends(ready_user)):
    return db.fetchall("""SELECT p.id, p.store_id, p.name, p.size, p.source, p.updated_at,
                                 (SELECT count(*) FROM plan_pins x WHERE x.plan_id = p.id) AS pins
                            FROM store_plans p WHERE p.store_id = %s ORDER BY p.name, p.id""", (store_id,))


@router.get("/plans/sources", summary="Plantas do DVRweb que podem ser importadas (pastas Mapas de cada loja)")
def plan_sources(user: dict = Depends(equipment_editor)):
    if not SOURCE_DIR.is_dir():
        return []
    out = []
    for f in sorted(SOURCE_DIR.rglob("*")):
        rel = f.relative_to(SOURCE_DIR)
        if f.is_file() and f.suffix.lower() in IMAGE_EXT and any(part.lower() == "mapas" for part in rel.parts[:-1]):
            out.append({"path": rel.as_posix(), "folder": rel.parts[0], "name": f.stem, "size": f.stat().st_size})
    return out


class ImportIn(BaseModel):
    store_id: int
    path: str = Field(max_length=500)
    name: str | None = Field(default=None, max_length=80)


@router.post("/plans/import", status_code=201, summary="Importa uma planta do DVRweb para a loja")
def import_plan(body: ImportIn, request: Request, user: dict = Depends(equipment_editor)):
    _store(body.store_id)
    allowed = {s["path"] for s in plan_sources(user)}            # só caminhos da lista: nada de "../"
    if body.path not in allowed:
        raise err(404, "not_found", "Planta não encontrada nas plantas do DVRweb.")
    data = (SOURCE_DIR / body.path).read_bytes()
    return _save(request, user, body.store_id, _name(body.name, Path(body.path).stem), data, body.path)


@router.post("/plans", status_code=201, summary="Envia a imagem de uma planta da loja (PNG, JPG ou WebP, até 15 MB)")
async def upload_plan(request: Request, store_id: int = Form(...), name: str = Form(""), file: UploadFile = File(...),
                      user: dict = Depends(equipment_editor)):
    _store(store_id)
    data = await file.read(MAX_BYTES + 1)
    return _save(request, user, store_id, _name(name, Path(file.filename or "Planta").stem), data, None)


@router.get("/plans/{plan_id}/image", summary="Imagem da planta")
def plan_image(plan_id: int, request: Request, user: dict = Depends(ready_user)):
    meta = _plan(plan_id)
    etag = f'"{plan_id}-{int(meta["updated_at"].timestamp())}"'
    headers = {"ETag": etag, "Cache-Control": "private, max-age=3600"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    row = db.fetchone("SELECT image FROM store_plans WHERE id = %s", (plan_id,))
    return Response(bytes(row["image"]), media_type=meta["mime"], headers=headers)


class PlanPatch(BaseModel):
    name: str = Field(min_length=1, max_length=80)


@router.put("/plans/{plan_id}", summary="Renomeia a planta")
def rename_plan(plan_id: int, body: PlanPatch, request: Request, user: dict = Depends(equipment_editor)):
    plan = _plan(plan_id)
    db.execute("UPDATE store_plans SET name = %s WHERE id = %s", (body.name.strip(), plan_id))
    audit.record(request, user, "store_plan_updated", "store", plan["store_id"], {"plan": plan_id, "name": body.name.strip()})
    hub.notify()
    return _plan(plan_id)


@router.delete("/plans/{plan_id}", summary="Exclui a planta (e as posições dos equipamentos nela)")
def delete_plan(plan_id: int, request: Request, user: dict = Depends(equipment_editor)):
    plan = _plan(plan_id)
    db.execute("DELETE FROM store_plans WHERE id = %s", (plan_id,))
    audit.record(request, user, "store_plan_deleted", "store", plan["store_id"], {"plan": plan_id, "name": plan["name"]})
    hub.notify()
    return {"ok": True}


@router.get("/plans/{plan_id}/pins", summary="Equipamentos posicionados na planta, com o status atual")
def plan_pins(plan_id: int, user: dict = Depends(ready_user)):
    _plan(plan_id)
    rows = db.fetchall("""SELECT x.equipment_id AS id, x.x_pct, x.y_pct, e.hostname, e.kind, host(e.ip_address) AS ip_address,
                                 e.status, e.latency_ms, e.last_seen, e.owner_name, sec.name AS sector_name, e.anydesk_id, e.vnc_port
                            FROM plan_pins x JOIN equipment e ON e.id = x.equipment_id LEFT JOIN sectors sec ON sec.id = e.sector_id
                           WHERE x.plan_id = %s ORDER BY e.hostname""", (plan_id,))
    for r in rows:
        r["kind_label"] = KIND_LABELS.get(r["kind"], r["kind"])
    return rows


class PinIn(BaseModel):
    x_pct: float = Field(ge=0, le=100)
    y_pct: float = Field(ge=0, le=100)


@router.put("/plans/{plan_id}/pins/{equipment_id}", summary="Posiciona (ou move) um equipamento na planta")
def put_pin(plan_id: int, equipment_id: int, body: PinIn, request: Request, user: dict = Depends(equipment_editor)):
    plan = _plan(plan_id)
    eq = db.fetchone("SELECT id, hostname, store_id FROM equipment WHERE id = %s", (equipment_id,))
    if not eq:
        raise err(404, "not_found", "Equipamento não encontrado.")
    if eq["store_id"] != plan["store_id"]:
        raise err(422, "other_store", "O equipamento é de outra loja.")
    db.execute("""INSERT INTO plan_pins(plan_id, equipment_id, x_pct, y_pct) VALUES (%s,%s,%s,%s)
                  ON CONFLICT (plan_id, equipment_id) DO UPDATE SET x_pct = EXCLUDED.x_pct, y_pct = EXCLUDED.y_pct, updated_at = now()""",
               (plan_id, equipment_id, round(body.x_pct, 3), round(body.y_pct, 3)))
    hub.notify()
    return {"ok": True}


@router.delete("/plans/{plan_id}/pins/{equipment_id}", summary="Tira o equipamento da planta")
def delete_pin(plan_id: int, equipment_id: int, user: dict = Depends(equipment_editor)):
    _plan(plan_id)
    db.execute("DELETE FROM plan_pins WHERE plan_id = %s AND equipment_id = %s", (plan_id, equipment_id))
    hub.notify()
    return {"ok": True}
