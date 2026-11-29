"""Lista de compras: itens a comprar sincronizados com a planilha Google; ao receber, entram no almoxarifado."""
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import PlainTextResponse
from psycopg2 import errors as pg_errors
from pydantic import BaseModel, ConfigDict, Field

from .. import audit, db, sheets
from ..deps import admin_only, err, purchase_editor, ready_user
from ..realtime import hub
from .inventory import _clean_item, _clean_text, _num

router = APIRouter(prefix="/api/purchases", tags=["Lista de compras"])

MANUAL_STATUSES = ("pendente", "comprado", "negado")   # troca livre pela tela; "recebido" só pelo recebimento
RECEIVABLE = ("pendente", "comprado")

PURCHASE_SELECT = """
SELECT p.id, p.status, p.product, p.quantity, p.unit_price, p.freight, p.total, p.justification, p.supplier, p.link,
       p.inventory_item_id, ii.name AS inventory_item_name, ii.unit AS inventory_unit, p.received_quantity, p.received_at,
       ur.full_name AS received_by_name, p.sheet_row, p.sheet_sync, p.sheet_error, p.sheet_synced_at,
       uc.full_name AS created_by_name, p.created_at, p.updated_at
  FROM purchase_items p
  LEFT JOIN inventory_items ii ON ii.id = p.inventory_item_id
  LEFT JOIN users ur ON ur.id = p.received_by
  LEFT JOIN users uc ON uc.id = p.created_by
"""


class PurchaseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product: str = Field(min_length=2, max_length=200)
    quantity: float = Field(gt=0)
    unit_price: float = Field(default=0, ge=0, description="Valor unitário (R$)")
    freight: float = Field(default=0, ge=0, description="Frete do item (R$, total, não por unidade)")
    justification: str | None = Field(default=None, max_length=500)
    supplier: str | None = Field(default=None, max_length=120)
    link: str | None = Field(default=None, max_length=1000)


class StatusIn(BaseModel):
    status: str = Field(description="pendente | comprado | negado (recebido só pelo recebimento)")


class NewItemIn(BaseModel):
    """Item novo do almoxarifado criado no recebimento (quando o produto ainda não existe lá)."""
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=120)
    code: str | None = Field(default=None, max_length=40)
    item_type: str = "material"
    category: str | None = Field(default=None, max_length=60)
    unit: str = Field(default="un", min_length=1, max_length=12)
    min_quantity: float = Field(default=0, ge=0)
    store_id: int | None = None
    location: str | None = Field(default=None, max_length=80)


class ReceiveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantity: float = Field(gt=0, description="Quantidade que chegou (entra no almoxarifado)")
    inventory_item_id: int | None = Field(default=None, description="Item já existente no almoxarifado")
    new_item: NewItemIn | None = Field(default=None, description="Ou: cadastra um item novo")
    note: str | None = Field(default=None, max_length=300)


class SheetConfigIn(BaseModel):
    url: str = Field(default="", max_length=300, description="URL do App da Web (termina em /exec); vazio = desliga")
    sheet_name: str = Field(default="", max_length=100, description="Aba da lista; vazio = primeira aba")
    enabled: bool = True


def _money(value) -> Decimal:
    try:
        n = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise err(422, "invalid_value", "Valor inválido.")
    if n < 0:
        raise err(422, "invalid_value", "Valor não pode ser negativo.")
    return n


def _clean(body: PurchaseIn) -> dict:
    product = body.product.strip()
    if len(product) < 2:
        raise err(422, "missing_field", "Informe o produto.")
    link = (body.link or "").strip() or None
    if link and not link.lower().startswith(("http://", "https://")):
        raise err(422, "invalid_link", "O link deve começar com http:// ou https://.")
    qty = _num(body.quantity)
    if qty == 0:
        raise err(422, "invalid_quantity", "Informe uma quantidade maior que zero.")
    return {"product": product, "quantity": qty, "unit_price": _money(body.unit_price), "freight": _money(body.freight),
            "justification": _clean_text(body.justification, 500), "supplier": _clean_text(body.supplier, 120), "link": link}


def _get(purchase_id: int) -> dict:
    row = db.fetchone(PURCHASE_SELECT + " WHERE p.id = %s", (purchase_id,))
    if not row:
        raise err(404, "not_found", "Item da lista de compras não encontrado.")
    return row


def _queued(purchase_id: int, only_status: bool = False) -> dict:
    """Marca para sincronizar e devolve na hora; a planilha é atualizada em segundo plano (sheets.enqueue)."""
    if sheets.enabled():
        db.execute("UPDATE purchase_items SET sheet_sync = 'pendente', sheet_error = NULL WHERE id = %s", (purchase_id,))
        sheets.enqueue(purchase_id, only_status=only_status)
    else:
        db.execute("UPDATE purchase_items SET sheet_sync = 'desligado', sheet_error = NULL WHERE id = %s", (purchase_id,))
    hub.notify()
    return _get(purchase_id)


# ---------------------------------------------------------------- consultas
@router.get("", summary="Lista de compras com filtros")
def list_purchases(status: str = Query("abertos", pattern="^(abertos|all|pendente|comprado|recebido|negado)$"),
                   q: str | None = None, user: dict = Depends(ready_user)):
    where, params = [], []
    if status == "abertos":
        where.append("p.status IN ('pendente', 'comprado')")
    elif status != "all":
        where.append("p.status = %s")
        params.append(status)
    if q:
        where.append("(p.product ILIKE %s OR p.supplier ILIKE %s OR p.justification ILIKE %s)")
        params += [f"%{q.strip()}%"] * 3
    sql = PURCHASE_SELECT + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY p.created_at DESC, p.id DESC"
    return db.fetchall(sql, params)


@router.get("/summary", summary="Totais da lista (cartões da tela)")
def summary(user: dict = Depends(ready_user)):
    row = db.fetchone("""SELECT COUNT(*) FILTER (WHERE status = 'pendente') AS pending,
                                COUNT(*) FILTER (WHERE status = 'comprado') AS bought,
                                COUNT(*) FILTER (WHERE status = 'recebido') AS received,
                                COALESCE(SUM(total) FILTER (WHERE status IN ('pendente', 'comprado')), 0) AS open_total,
                                COUNT(*) FILTER (WHERE sheet_sync = 'erro') AS sync_errors
                           FROM purchase_items""")
    row["sheet_enabled"] = sheets.enabled()
    return row


@router.get("/{purchase_id}", summary="Detalhe de um item da lista")
def get_purchase(purchase_id: int, user: dict = Depends(ready_user)):
    return _get(purchase_id)


# ---------------------------------------------------------------- alterações
@router.post("", status_code=201, summary="Adiciona item à lista e insere a linha na planilha Google")
def create_purchase(body: PurchaseIn, request: Request, user: dict = Depends(purchase_editor)):
    data = _clean(body)
    cols = list(data) + ["sheet_sync", "created_by"]
    row = db.fetchone(f"INSERT INTO purchase_items({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) RETURNING id",
                      (*data.values(), "pendente" if sheets.enabled() else "desligado", user["id"]))
    audit.record(request, user, "purchase_created", "purchase_item", row["id"],
                 {"product": data["product"], "quantity": str(data["quantity"]), "unit_price": str(data["unit_price"])})
    return _queued(row["id"])


@router.put("/{purchase_id}", summary="Edita o item (e a linha na planilha). Item recebido não muda.")
def update_purchase(purchase_id: int, body: PurchaseIn, request: Request, user: dict = Depends(purchase_editor)):
    current = _get(purchase_id)
    if current["status"] == "recebido":
        raise err(409, "purchase_received", "Item já recebido não pode ser editado.")
    data = _clean(body)
    sets = ", ".join(f"{k} = %s" for k in data)
    db.execute(f"UPDATE purchase_items SET {sets}, updated_at = now() WHERE id = %s", (*data.values(), purchase_id))
    audit.record(request, user, "purchase_updated", "purchase_item", purchase_id, {k: str(v) for k, v in data.items()})
    return _queued(purchase_id)


class BulkStatusIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=500, description="Itens marcados na lista")
    status: str = Field(description="pendente | comprado | negado")


@router.post("/status/bulk", summary="Define o mesmo status para vários itens marcados (os recebidos ficam como estão)")
def set_status_bulk(body: BulkStatusIn, request: Request, user: dict = Depends(purchase_editor)):
    if body.status not in MANUAL_STATUSES:
        raise err(422, "invalid_status", "Status deve ser pendente, comprado ou negado. Para recebido, use Receber.")
    ids = sorted(set(body.ids))
    with db.transaction() as cur:
        cur.execute("SELECT id, status FROM purchase_items WHERE id = ANY(%s) FOR UPDATE", (ids,))
        found = {r["id"]: r["status"] for r in cur.fetchall()}
        changed = [i for i, st in found.items() if st not in ("recebido", body.status)]
        if changed:
            cur.execute("UPDATE purchase_items SET status = %s, updated_at = now() WHERE id = ANY(%s)", (body.status, changed))
    for i in changed:
        audit.record(request, user, "purchase_status", "purchase_item", i, {"from": found[i], "to": body.status, "bulk": True})
    for i in changed:                                   # planilha em segundo plano, item a item (a fila junta repetições)
        if sheets.enabled():
            db.execute("UPDATE purchase_items SET sheet_sync = 'pendente', sheet_error = NULL WHERE id = %s", (i,))
            sheets.enqueue(i, only_status=True)
        else:
            db.execute("UPDATE purchase_items SET sheet_sync = 'desligado', sheet_error = NULL WHERE id = %s", (i,))
    if changed:
        hub.notify()
    return {"changed": len(changed), "unchanged": sum(1 for st in found.values() if st == body.status),
            "received_skipped": sum(1 for st in found.values() if st == "recebido"), "not_found": len(ids) - len(found)}


@router.post("/{purchase_id}/status", summary="Muda o status (pendente, comprado, negado) e atualiza a planilha")
def set_status(purchase_id: int, body: StatusIn, request: Request, user: dict = Depends(purchase_editor)):
    if body.status not in MANUAL_STATUSES:
        raise err(422, "invalid_status", "Status deve ser pendente, comprado ou negado. Para recebido, use Receber.")
    current = _get(purchase_id)
    if current["status"] == "recebido":
        raise err(409, "purchase_received", "Item já recebido: o status não muda mais.")
    if current["status"] != body.status:
        db.execute("UPDATE purchase_items SET status = %s, updated_at = now() WHERE id = %s", (body.status, purchase_id))
        audit.record(request, user, "purchase_status", "purchase_item", purchase_id, {"from": current["status"], "to": body.status})
    return _queued(purchase_id, only_status=True)


@router.post("/{purchase_id}/receive",
             summary="Recebe o item: entrada no almoxarifado e planilha como 'Instalado / Finalizado'")
def receive(purchase_id: int, body: ReceiveIn, request: Request, user: dict = Depends(purchase_editor)):
    if bool(body.inventory_item_id) == bool(body.new_item):
        raise err(422, "missing_field", "Escolha um item do almoxarifado OU cadastre um novo.")
    qty = _num(body.quantity)
    if qty == 0:
        raise err(422, "invalid_quantity", "Informe a quantidade recebida.")
    new_item = _clean_item(body.new_item.model_dump()) if body.new_item else None
    try:
        with db.transaction() as cur:
            cur.execute("SELECT id, status, product, supplier, quantity FROM purchase_items WHERE id = %s FOR UPDATE", (purchase_id,))
            p = cur.fetchone()
            if not p:
                raise err(404, "not_found", "Item da lista de compras não encontrado.")
            if p["status"] not in RECEIVABLE:
                raise err(409, "purchase_closed", f"Item {'já recebido' if p['status'] == 'recebido' else 'negado'}: não pode ser recebido."
                          + ("" if p["status"] == "recebido" else " Mude o status para Pendente ou Comprado antes."))
            if new_item:
                cols = list(new_item) + ["quantity", "created_by"]
                cur.execute(f"INSERT INTO inventory_items({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) RETURNING id",
                            (*new_item.values(), 0, user["id"]))
                item_id = cur.fetchone()["id"]
            else:
                item_id = body.inventory_item_id
            cur.execute("SELECT id, name, status, quantity FROM inventory_items WHERE id = %s FOR UPDATE", (item_id,))   # trava o saldo
            item = cur.fetchone()
            if not item:
                raise err(422, "invalid_item", "Item do almoxarifado não encontrado.")
            if item["status"] != "ativo":
                raise err(422, "item_inactive", "Item do almoxarifado está inativo. Reative-o ou escolha outro.")
            before = item["quantity"]
            after = before + qty
            cur.execute("UPDATE inventory_items SET quantity = %s, updated_at = now() WHERE id = %s", (after, item_id))
            note = f"Compra #{purchase_id}" + (f" · {_clean_text(body.note, 250)}" if _clean_text(body.note, 250) else "")
            cur.execute("""INSERT INTO inventory_movements(item_id, movement_type, quantity, balance_before, balance_after, counterpart, note, user_id)
                           VALUES (%s,'entrada',%s,%s,%s,%s,%s,%s) RETURNING id""",
                        (item_id, qty, before, after, p["supplier"], note, user["id"]))
            movement_id = cur.fetchone()["id"]
            cur.execute("""UPDATE purchase_items SET status = 'recebido', inventory_item_id = %s, movement_id = %s, received_quantity = %s,
                                  received_at = now(), received_by = %s, updated_at = now() WHERE id = %s""",
                        (item_id, movement_id, qty, user["id"], purchase_id))
    except pg_errors.UniqueViolation:
        raise err(409, "duplicate_code", "Já existe um item do almoxarifado com este código.")
    audit.record(request, user, "purchase_received", "purchase_item", purchase_id,
                 {"product": p["product"], "inventory_item_id": item_id, "quantity": str(qty), "new_item": bool(new_item)})
    audit.record(request, user, "inventory_movement", "inventory_item", item_id,
                 {"type": "entrada", "quantity": str(qty), "balance_after": str(after), "purchase_id": purchase_id})
    return _queued(purchase_id, only_status=True)


@router.post("/{purchase_id}/sync", summary="Reenvia o item para a planilha (após erro ou com a planilha recém-configurada)")
def resync(purchase_id: int, user: dict = Depends(purchase_editor)):
    _get(purchase_id)
    return _queued(purchase_id)


@router.post("/sync/pending", summary="Reenvia para a planilha todos os itens com erro ou ainda não enviados")
def resync_pending(user: dict = Depends(purchase_editor)):
    if not sheets.enabled():
        raise err(409, "sheet_disabled", "Planilha de compras não configurada (Plataforma e Notificações > Planilha de compras).")
    ids = [r["id"] for r in db.fetchall("SELECT id FROM purchase_items WHERE sheet_sync <> 'ok' ORDER BY id LIMIT 200")]
    for i in ids:
        _queued(i)
    return {"queued": len(ids)}


# ---------------------------------------------------------------- configuração da planilha (Administrador)
def _sheet_public() -> dict:
    cfg = sheets.config()
    return {"url": cfg.get("url", ""), "sheet_name": cfg.get("sheet_name", ""), "enabled": cfg.get("enabled", True),
            "configured": sheets.enabled(), "has_token": bool(cfg.get("token"))}


@router.get("/sheet/config", summary="Configuração da planilha de compras (sem o token) (Administrador)")
def get_sheet_config(user: dict = Depends(admin_only)):
    return _sheet_public()


@router.put("/sheet/config", summary="Salva a URL do App da Web da planilha (Administrador)")
def set_sheet_config(body: SheetConfigIn, request: Request, user: dict = Depends(admin_only)):
    url = body.url.strip()
    if url and not sheets.URL_RE.match(url):
        raise err(422, "invalid_url", "Use a URL do App da Web do Apps Script (https://script.google.com/macros/s/.../exec).")
    cfg = sheets.ensure_token(user["id"])
    cfg.update({"url": url, "sheet_name": body.sheet_name.strip(), "enabled": body.enabled})
    sheets.save_config(cfg, user["id"])
    audit.record(request, user, "purchase_sheet_updated", "settings", sheets.SETTING_KEY,
                 {"url": url, "sheet_name": cfg["sheet_name"], "enabled": body.enabled})
    return _sheet_public()


@router.get("/sheet/script", response_class=PlainTextResponse,
            summary="Código do Apps Script para colar na planilha (contém o token) (Administrador)")
def sheet_script(request: Request, user: dict = Depends(admin_only)):
    cfg = sheets.ensure_token(user["id"])
    audit.record(request, user, "purchase_sheet_script_viewed", "settings", sheets.SETTING_KEY, {})
    return sheets.script_source(cfg["token"], cfg.get("sheet_name", ""))


@router.post("/sheet/token", summary="Gera um token novo (o script antigo para de funcionar) (Administrador)")
def rotate_token(request: Request, user: dict = Depends(admin_only)):
    cfg = sheets.config()
    cfg["token"] = None
    sheets.save_config(cfg, user["id"])
    sheets.ensure_token(user["id"])
    audit.record(request, user, "purchase_sheet_token_rotated", "settings", sheets.SETTING_KEY, {})
    return _sheet_public()


@router.post("/sheet/test", summary="Testa a conexão com a planilha e mostra as colunas encontradas (Administrador)")
def test_sheet(user: dict = Depends(admin_only)):
    try:
        res = sheets.call("ping")
    except sheets.SheetError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "spreadsheet": res.get("spreadsheet"), "sheet": res.get("sheet"), "header_row": res.get("header_row"),
            "header_found": res.get("header_found"), "columns": res.get("columns"), "last_row": res.get("last_row")}
