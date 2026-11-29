"""Almoxarifado: itens (equipamentos e materiais), saldo, entradas/saídas e inativação com motivo."""
import csv
import io
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from psycopg2 import errors as pg_errors
from pydantic import BaseModel, ConfigDict, Field

from .. import alerts, audit, db
from ..deps import err, inventory_editor, ready_user
from ..realtime import hub

router = APIRouter(prefix="/api/inventory", tags=["Almoxarifado"])

ITEM_TYPES = ("equipamento", "material")
INACTIVE_REASONS = {"esgotado": "Esgotado", "quebrado": "Quebrado", "descartado": "Descartado", "outro": "Outro"}
MOVEMENT_TYPES = ("entrada", "saida", "ajuste")

ITEM_SELECT = """
SELECT i.id, i.code, i.name, i.item_type, i.category, i.unit, i.quantity, i.min_quantity, i.store_id,
       s.code AS store_code, s.name AS store_name, i.location, i.description, i.status, i.inactive_reason,
       i.inactive_note, i.inactivated_at, ui.full_name AS inactivated_by_name, i.created_at, i.updated_at,
       (i.status = 'ativo' AND i.quantity <= i.min_quantity) AS low_stock,
       (SELECT max(m.created_at) FROM inventory_movements m WHERE m.item_id = i.id) AS last_movement_at
  FROM inventory_items i
  LEFT JOIN stores s ON s.id = i.store_id
  LEFT JOIN users ui ON ui.id = i.inactivated_by
"""


class ItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=120)
    code: str | None = Field(default=None, max_length=40)
    item_type: str = Field(default="material", description="equipamento | material")
    category: str | None = Field(default=None, max_length=60)
    unit: str = Field(default="un", min_length=1, max_length=12)
    quantity: float = Field(default=0, ge=0, description="Saldo inicial (vira uma entrada 'Saldo inicial' no histórico)")
    min_quantity: float = Field(default=0, ge=0)
    store_id: int | None = Field(default=None, description="Onde está guardado (vazio = almoxarifado central)")
    location: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=500)


class ItemPatch(BaseModel):
    """Edição dos dados do item. O saldo NÃO muda aqui: use uma movimentação (entrada/saída/ajuste)."""
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=2, max_length=120)
    code: str | None = Field(default=None, max_length=40)
    item_type: str | None = None
    category: str | None = Field(default=None, max_length=60)
    unit: str | None = Field(default=None, min_length=1, max_length=12)
    min_quantity: float | None = Field(default=None, ge=0)
    store_id: int | None = None
    location: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=500)


class InactivateIn(BaseModel):
    reason: str = Field(description="esgotado | quebrado | descartado | outro")
    note: str | None = Field(default=None, max_length=300)


class MovementIn(BaseModel):
    movement_type: str = Field(description="entrada | saida | ajuste (ajuste = nova contagem física)")
    quantity: float = Field(ge=0)
    store_id: int | None = Field(default=None, description="Saída: loja de destino")
    counterpart: str | None = Field(default=None, max_length=120, description="Saída: quem retirou / Entrada: fornecedor")
    note: str | None = Field(default=None, max_length=300)


def _num(value) -> Decimal:
    try:
        n = Decimal(str(value)).quantize(Decimal("0.001"))
    except (InvalidOperation, ValueError):
        raise err(422, "invalid_quantity", "Quantidade inválida.")
    if n < 0:
        raise err(422, "invalid_quantity", "Quantidade não pode ser negativa.")
    return n


def _fmt(n) -> str:
    """Quantidade para mensagens: 2.000 -> '2', 6.500 -> '6,5'."""
    text = f"{Decimal(n).normalize():f}"
    return text.replace(".", ",")


def _clean_text(value, limit: int) -> str | None:
    value = (value or "").strip() if isinstance(value, str) else value
    return value[:limit] if value else None


def _clean_item(data: dict) -> dict:
    out = {}
    for key, value in data.items():
        if key == "item_type":
            if value not in ITEM_TYPES:
                raise err(422, "invalid_item_type", "Tipo deve ser 'equipamento' ou 'material'.")
            out[key] = value
        elif key in ("min_quantity", "quantity"):
            out[key] = _num(value)
        elif key == "store_id":
            if value:
                row = db.fetchone("SELECT active FROM stores WHERE id = %s", (value,))
                if not row:
                    raise err(422, "invalid_store", "Loja não encontrada.")
            out[key] = value or None
        elif key == "name":
            out[key] = value.strip()
        elif key == "unit":
            out[key] = value.strip().lower()
        else:
            out[key] = _clean_text(value, 500 if key == "description" else 120)
    return out


def _get(item_id: int) -> dict:
    row = db.fetchone(ITEM_SELECT + " WHERE i.id = %s", (item_id,))
    if not row:
        raise err(404, "not_found", "Item não encontrado.")
    return row


def _duplicate(exc: pg_errors.UniqueViolation):
    return err(409, "duplicate_code", "Já existe um item com este código.")


def _check_low_stock(item: dict) -> None:
    """Saldo chegou no mínimo (ou zerou): avisa os destinatários de alertas, sem repetir dentro do cooldown."""
    if item["status"] != "ativo" or item["quantity"] > item["min_quantity"]:
        return
    if item["quantity"] == 0:
        msg = f"Almoxarifado: '{item['name']}' ACABOU (saldo 0 {item['unit']})."
    else:
        msg = (f"Almoxarifado: '{item['name']}' abaixo do mínimo "
               f"({_fmt(item['quantity'])} {item['unit']}; mínimo {_fmt(item['min_quantity'])}).")
    alerts.raise_alert("stock_low", msg, "warning", store_id=item["store_id"], dedupe_key=f"stock_low:{item['id']}")


# ---------------------------------------------------------------- consultas
@router.get("/items", summary="Lista itens do almoxarifado com filtros")
def list_items(status: str = Query("ativo", pattern="^(ativo|inativo|all)$"), q: str | None = None,
               category: str | None = None, item_type: str | None = None, store_id: int | None = None,
               low: bool = Query(False, description="só itens no estoque mínimo ou abaixo"), user: dict = Depends(ready_user)):
    where, params = [], []
    if status != "all":
        where.append("i.status = %s")
        params.append(status)
    if q:
        where.append("(i.name ILIKE %s OR i.code ILIKE %s OR i.category ILIKE %s OR i.location ILIKE %s OR i.description ILIKE %s)")
        params += [f"%{q.strip()}%"] * 5
    if category:
        where.append("i.category = %s")
        params.append(category)
    if item_type in ITEM_TYPES:
        where.append("i.item_type = %s")
        params.append(item_type)
    if store_id:
        where.append("i.store_id = %s")
        params.append(store_id)
    if low:
        where.append("i.status = 'ativo' AND i.quantity <= i.min_quantity")
    sql = ITEM_SELECT + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY i.status, i.name"
    return db.fetchall(sql, params)


@router.get("/summary", summary="Totais do almoxarifado (cartões da tela)")
def summary(user: dict = Depends(ready_user)):
    row = db.fetchone("""SELECT COUNT(*) FILTER (WHERE status = 'ativo') AS active,
                                COUNT(*) FILTER (WHERE status = 'inativo') AS inactive,
                                COUNT(*) FILTER (WHERE status = 'ativo' AND quantity <= min_quantity) AS low_stock
                           FROM inventory_items""")
    row["movements_today"] = db.fetchone(
        "SELECT COUNT(*) AS n FROM inventory_movements WHERE created_at >= date_trunc('day', now())")["n"]
    return row


@router.get("/categories", summary="Categorias já usadas (sugestões do formulário)")
def categories(user: dict = Depends(ready_user)):
    return [r["category"] for r in db.fetchall(
        "SELECT DISTINCT category FROM inventory_items WHERE category IS NOT NULL ORDER BY category")]


@router.get("/meta", summary="Tipos, motivos de inativação e tipos de movimentação")
def meta(user: dict = Depends(ready_user)):
    return {"item_types": list(ITEM_TYPES), "inactive_reasons": INACTIVE_REASONS, "movement_types": list(MOVEMENT_TYPES)}


@router.get("/items/{item_id}", summary="Detalhe de um item")
def get_item(item_id: int, user: dict = Depends(ready_user)):
    return _get(item_id)


@router.get("/items/{item_id}/movements", summary="Histórico de movimentações de um item")
def item_movements(item_id: int, limit: int = Query(200, ge=1, le=1000), user: dict = Depends(ready_user)):
    _get(item_id)
    return db.fetchall("""SELECT m.id, m.movement_type, m.quantity, m.balance_before, m.balance_after, m.counterpart, m.note,
                                 m.created_at, u.full_name AS user_name, s.code AS store_code, s.name AS store_name
                            FROM inventory_movements m LEFT JOIN users u ON u.id = m.user_id LEFT JOIN stores s ON s.id = m.store_id
                           WHERE m.item_id = %s ORDER BY m.created_at DESC, m.id DESC LIMIT %s""", (item_id, limit))


@router.get("/movements", summary="Últimas movimentações de todos os itens")
def recent_movements(limit: int = Query(100, ge=1, le=1000), user: dict = Depends(ready_user)):
    return db.fetchall("""SELECT m.id, m.item_id, i.name AS item_name, i.unit, m.movement_type, m.quantity, m.balance_after,
                                 m.counterpart, m.note, m.created_at, u.full_name AS user_name, s.code AS store_code, s.name AS store_name
                            FROM inventory_movements m JOIN inventory_items i ON i.id = m.item_id
                            LEFT JOIN users u ON u.id = m.user_id LEFT JOIN stores s ON s.id = m.store_id
                           ORDER BY m.created_at DESC, m.id DESC LIMIT %s""", (limit,))


@router.get("/export.csv", summary="Exporta os itens do almoxarifado em CSV (abre no Excel)")
def export_csv(status: str = Query("all", pattern="^(ativo|inativo|all)$"), user: dict = Depends(ready_user)):
    rows = list_items(status=status, q=None, category=None, item_type=None, store_id=None, low=False, user=user)
    cols = [("code", "Código"), ("name", "Item"), ("item_type", "Tipo"), ("category", "Categoria"), ("quantity", "Saldo"),
            ("unit", "Unidade"), ("min_quantity", "Mínimo"), ("store_name", "Loja"), ("location", "Local"),
            ("status", "Situação"), ("inactive_reason", "Motivo inativação"), ("description", "Descrição")]

    def safe(v):        # evita "injeção de fórmula" quando o CSV é aberto no Excel
        if isinstance(v, Decimal):
            v = f"{v:f}".rstrip("0").rstrip(".").replace(".", ",")
        s = "" if v is None else str(v)
        return "'" + s if s[:1] in ("=", "+", "-", "@") else s

    def gen():
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";")
        w.writerow([c[1] for c in cols])
        yield "﻿" + buf.getvalue()
        for r in rows:
            buf.seek(0), buf.truncate()
            w.writerow([safe(r.get(c[0])) for c in cols])
            yield buf.getvalue()
    return StreamingResponse(gen(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="almoxarifado.csv"'})


# ---------------------------------------------------------------- alterações
@router.post("/items", status_code=201, summary="Cadastra item (o saldo inicial vira uma entrada no histórico)")
def create_item(body: ItemIn, request: Request, user: dict = Depends(inventory_editor)):
    data = _clean_item(body.model_dump())
    qty = data.pop("quantity")
    try:
        with db.transaction() as cur:
            cols = list(data) + ["quantity", "created_by"]
            cur.execute(f"INSERT INTO inventory_items({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) RETURNING id",
                        (*data.values(), qty, user["id"]))
            item_id = cur.fetchone()["id"]
            if qty > 0:
                cur.execute("""INSERT INTO inventory_movements(item_id, movement_type, quantity, balance_before, balance_after, note, user_id)
                               VALUES (%s,'entrada',%s,0,%s,'Saldo inicial',%s)""", (item_id, qty, qty, user["id"]))
    except pg_errors.UniqueViolation as exc:
        raise _duplicate(exc)
    audit.record(request, user, "inventory_item_created", "inventory_item", item_id, {"name": data["name"], "quantity": str(qty)})
    hub.notify()
    return _get(item_id)


@router.put("/items/{item_id}", summary="Edita os dados do item (não altera o saldo)")
def update_item(item_id: int, body: ItemPatch, request: Request, user: dict = Depends(inventory_editor)):
    changes = _clean_item(body.model_dump(exclude_unset=True))
    if "name" in changes and not changes["name"]:
        raise err(422, "missing_field", "O nome do item não pode ficar vazio.")
    if "unit" in changes and not changes["unit"]:
        raise err(422, "missing_field", "Informe a unidade.")
    _get(item_id)
    if changes:
        sets = ", ".join(f"{k} = %s" for k in changes)
        try:
            db.execute(f"UPDATE inventory_items SET {sets}, updated_at = now() WHERE id = %s", (*changes.values(), item_id))
        except pg_errors.UniqueViolation as exc:
            raise _duplicate(exc)
        audit.record(request, user, "inventory_item_updated", "inventory_item", item_id, {k: str(v) for k, v in changes.items()})
        hub.notify()
    item = _get(item_id)
    if "min_quantity" in changes:
        _check_low_stock(item)
    return item


@router.post("/items/{item_id}/inactivate", summary="Inativa o item (acabou, quebrou, descartado...) — o histórico é mantido")
def inactivate(item_id: int, body: InactivateIn, request: Request, user: dict = Depends(inventory_editor)):
    if body.reason not in INACTIVE_REASONS:
        raise err(422, "invalid_reason", "Motivo inválido. Use: " + ", ".join(INACTIVE_REASONS))
    item = _get(item_id)
    if item["status"] == "inativo":
        raise err(409, "item_inactive", "O item já está inativo.")
    db.execute("""UPDATE inventory_items SET status = 'inativo', inactive_reason = %s, inactive_note = %s,
                  inactivated_by = %s, inactivated_at = now(), updated_at = now() WHERE id = %s""",
               (body.reason, _clean_text(body.note, 300), user["id"], item_id))
    audit.record(request, user, "inventory_item_inactivated", "inventory_item", item_id, {"name": item["name"], "reason": body.reason})
    hub.notify()
    return _get(item_id)


@router.post("/items/{item_id}/reactivate", summary="Reativa um item inativo")
def reactivate(item_id: int, request: Request, user: dict = Depends(inventory_editor)):
    item = _get(item_id)
    if item["status"] == "ativo":
        return item
    db.execute("""UPDATE inventory_items SET status = 'ativo', inactive_reason = NULL, inactive_note = NULL,
                  inactivated_by = NULL, inactivated_at = NULL, updated_at = now() WHERE id = %s""", (item_id,))
    audit.record(request, user, "inventory_item_reactivated", "inventory_item", item_id, {"name": item["name"]})
    hub.notify()
    return _get(item_id)


@router.post("/items/{item_id}/movements", status_code=201,
             summary="Entrada, saída ou ajuste de contagem. Saída não pode deixar saldo negativo.")
def move(item_id: int, body: MovementIn, request: Request, user: dict = Depends(inventory_editor)):
    if body.movement_type not in MOVEMENT_TYPES:
        raise err(422, "invalid_movement", "Movimentação deve ser 'entrada', 'saida' ou 'ajuste'.")
    qty = _num(body.quantity)
    if body.movement_type != "ajuste" and qty == 0:
        raise err(422, "invalid_quantity", "Informe uma quantidade maior que zero.")
    if body.store_id and not db.fetchone("SELECT 1 FROM stores WHERE id = %s", (body.store_id,)):
        raise err(422, "invalid_store", "Loja de destino não encontrada.")
    with db.transaction() as cur:
        cur.execute("SELECT id, name, status, quantity FROM inventory_items WHERE id = %s FOR UPDATE", (item_id,))   # trava o saldo
        item = cur.fetchone()
        if not item:
            raise err(404, "not_found", "Item não encontrado.")
        if item["status"] != "ativo":
            raise err(422, "item_inactive", "Item inativo não movimenta estoque. Reative-o primeiro.")
        before = item["quantity"]
        if body.movement_type == "entrada":
            after = before + qty
        elif body.movement_type == "saida":
            if qty > before:
                raise err(409, "insufficient_stock", f"Saldo insuficiente: há {_fmt(before)} e a saída pede {_fmt(qty)}.")
            after = before - qty
        else:
            after = qty
        cur.execute("UPDATE inventory_items SET quantity = %s, updated_at = now() WHERE id = %s", (after, item_id))
        cur.execute("""INSERT INTO inventory_movements(item_id, movement_type, quantity, balance_before, balance_after,
                                                       store_id, counterpart, note, user_id)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                    (item_id, body.movement_type, qty, before, after, body.store_id,
                     _clean_text(body.counterpart, 120), _clean_text(body.note, 300), user["id"]))
        movement_id = cur.fetchone()["id"]
    audit.record(request, user, "inventory_movement", "inventory_item", item_id,
                 {"type": body.movement_type, "quantity": str(qty), "balance_after": str(after)})
    hub.notify()
    result = _get(item_id)
    if body.movement_type != "entrada":
        _check_low_stock(result)
    return {"movement_id": movement_id, "item": result}
