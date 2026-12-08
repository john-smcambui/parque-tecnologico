"""Equipamentos: cadastro, adoção, busca com filtros/grupos, exportação e importação em lote."""
from datetime import date

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from .. import agent_update, audit, db, equipment_io, equipment_service as svc, monitor
from ..config import settings
from ..deps import equipment_editor, err, ready_user
from ..realtime import hub

router = APIRouter(prefix="/api", tags=["Equipamentos e adoção"])


class RangeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cidr: str = Field(max_length=50, description="Faixa de IP: 192.168.30.0/24 (ou 192.168.30)")
    label: str | None = Field(default=None, max_length=80, description="Descrição: câmeras, Wi-Fi...")


class EquipmentIn(BaseModel):
    """Cadastro. As 4 perguntas obrigatórias: loja, setor, a quem pertence e IP."""
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(description="pdv | printer | desktop | notebook | server | coletor | tablet | celular | voip | ramal | fxs | router | switch | unifi | dvr | camera | tv | roku | balanca_prix3 | balanca_prix4 | balanca_prix5 | balanca_checkout | balanca_plataforma | etiquetadora | peripheral")
    hostname: str = Field(min_length=1, max_length=120)
    store_id: int = Field(description="Qual loja?")
    sector_id: int | None = Field(default=None, description="Qual setor? (id) ...")
    sector_name: str | None = Field(default=None, description="...ou o nome (cria se não existir)")
    owner_name: str = Field(min_length=1, max_length=120, description="A quem pertence?")
    ip_address: str | None = Field(default=None, description="Qual endereço IP? (opcional só se ip_type=dhcp)")
    ip_type: str = "fixed"
    asset_tag: str | None = None
    mac_address: str | None = None
    owner_user_id: int | None = None
    parent_id: int | None = Field(default=None, description="Servidor de origem no mapa (mesma loja)")
    subnet: str | None = None
    anydesk_id: str | None = None
    vnc_port: int | None = None
    os_name: str | None = None
    cpu: str | None = None
    ram: str | None = None
    storage_type: str | None = None
    storage_size: str | None = None
    description: str | None = None
    details: dict | None = Field(default=None, description="Campos específicos do tipo (tabelas servers/desktops/notebooks/mobile_devices)")
    ip_ranges: list[RangeIn] | None = Field(default=None, max_length=50, description="Só roteador/UTM: faixas de IP atendidas (ramos no mapa)")


class EquipmentPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str | None = None
    hostname: str | None = Field(default=None, max_length=120)
    store_id: int | None = None
    sector_id: int | None = None
    sector_name: str | None = None
    owner_name: str | None = Field(default=None, max_length=120)
    ip_address: str | None = None
    ip_type: str | None = None
    asset_tag: str | None = None
    mac_address: str | None = None
    owner_user_id: int | None = None
    parent_id: int | None = None
    subnet: str | None = None
    anydesk_id: str | None = None
    vnc_port: int | None = None
    os_name: str | None = None
    cpu: str | None = None
    ram: str | None = None
    storage_type: str | None = None
    storage_size: str | None = None
    description: str | None = None
    details: dict | None = None
    ip_ranges: list[RangeIn] | None = None


class BulkIn(BaseModel):
    rows: list[dict] = Field(max_length=2000)


@router.get("/meta/kinds", summary="Tipos de equipamento")
def kinds(user: dict = Depends(ready_user)):
    group_of = {k: group for group, items in svc.KIND_GROUPS.items() for k in items}
    return [{"value": k, "label": v, "group": group_of[k], "has_details_table": k in svc.DETAIL_TABLES,
             "detail_fields": list(svc.DETAIL_TABLES[k][1]) if k in svc.DETAIL_TABLES else []} for k, v in svc.KIND_LABELS.items()]


@router.get("/equipment", summary="Lista equipamentos com filtros e agrupamento por loja/setor/tipo")
def list_equipment(store_id: str | None = Query(None, description="id(s) separados por vírgula"),
                   sector_id: str | None = None, kind: str | None = None, status: str | None = None,
                   adoption: str = Query("adopted", pattern="^(adopted|pending|all)$"), q: str | None = None,
                   limit: int = Query(2000, ge=1, le=5000), offset: int = Query(0, ge=0), user: dict = Depends(ready_user)):
    return svc.search(store_id, sector_id, kind, status, adoption, q, limit, offset)


XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _download_name(ext: str) -> str:
    return f'attachment; filename="inventario_{date.today().isoformat()}.{ext}"'


@router.get("/equipment/export.csv", summary="Exporta o inventário em CSV (abre no Excel; mesmas colunas da importação)")
def export_csv(store_id: str | None = None, sector_id: str | None = None, kind: str | None = None, status: str | None = None,
               q: str | None = None, user: dict = Depends(ready_user)):
    rows = svc.search(store_id, sector_id, kind, status, "adopted", q, 5000, 0)
    return StreamingResponse(equipment_io.to_csv(rows), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": _download_name("csv")})


@router.get("/equipment/export.xlsx", summary="Exporta o inventário em Excel (.xlsx; mesmas colunas da importação)")
def export_xlsx(store_id: str | None = None, sector_id: str | None = None, kind: str | None = None, status: str | None = None,
                q: str | None = None, user: dict = Depends(ready_user)):
    rows = svc.search(store_id, sector_id, kind, status, "adopted", q, 5000, 0)
    return Response(equipment_io.to_xlsx(rows), media_type=XLSX_TYPE, headers={"Content-Disposition": _download_name("xlsx")})


@router.get("/equipment/import-template.xlsx", summary="Modelo de planilha para importação (com aba de instruções)")
def import_template(user: dict = Depends(ready_user)):
    return Response(equipment_io.to_xlsx(equipment_io.template_rows(), with_help=True), media_type=XLSX_TYPE,
                    headers={"Content-Disposition": 'attachment; filename="modelo_importacao_equipamentos.xlsx"'})


@router.post("/equipment/import", summary="Importa planilha .xlsx/.csv: dry_run=true só valida (pré-visualização); false grava")
async def import_file(request: Request, file: UploadFile = File(...), dry_run: bool = Query(True),
                      user: dict = Depends(equipment_editor)):
    data = await file.read(equipment_io.MAX_IMPORT_BYTES + 1)
    # leitura da planilha e gravação são síncronas (openpyxl/psycopg2): fora do laço de eventos
    table = await run_in_threadpool(equipment_io.read_table, file.filename, data)
    result = await run_in_threadpool(equipment_io.run_import, table, user["id"], dry_run)
    if not dry_run:
        audit.record(request, user, "equipment_import", "equipment", None,
                     {"file": file.filename, "rows": result["rows"], "created": result["create"],
                      "updated": result["update"], "failed": result["error"]})
        hub.notify()
    return result


@router.get("/equipment/{equipment_id}", summary="Detalhe de um equipamento")
def get_equipment(equipment_id: int, user: dict = Depends(ready_user)):
    row = svc.get(equipment_id)
    if not row:
        raise err(404, "not_found", "Equipamento não encontrado.")
    if row["agent_id"]:
        cur = agent_update.current()
        row["agent_update_state"] = agent_update.state(row["agent_version"])     # current / outdated / manual / unknown
        row["agent_server_version"] = cur["version"] if cur else None
    return row


@router.post("/equipment", status_code=201, summary="Cadastra e adota um equipamento (loja, setor, dono e IP)")
def create_equipment(body: EquipmentIn, request: Request, user: dict = Depends(equipment_editor)):
    new_id = svc.create(body.model_dump(exclude_unset=True), user["id"], adopt=True)
    audit.record(request, user, "equipment_created", "equipment", new_id, {"hostname": body.hostname, "store_id": body.store_id})
    hub.notify()
    return svc.get(new_id)


@router.put("/equipment/{equipment_id}", summary="Altera dados do equipamento (Administrador e Diretor)")
def update_equipment(equipment_id: int, body: EquipmentPatch, request: Request, user: dict = Depends(equipment_editor)):
    changes = body.model_dump(exclude_unset=True)
    result = svc.update(equipment_id, changes)
    audit.record(request, user, "equipment_updated", "equipment", equipment_id, _diff(equipment_id, result, changes))
    hub.notify()
    return svc.get(equipment_id)


def _diff(equipment_id: int, result: dict, changes: dict) -> dict:
    """Detalhe da auditoria: só o que realmente mudou, com o valor anterior e o novo ({"changes": {campo: [antes, depois]}})."""
    row = db.fetchone("SELECT e.*, host(e.ip_address) AS ip_host FROM equipment e WHERE e.id = %s", (equipment_id,)) or {}
    out = {}
    for key, old in (result.get("before") or {}).items():
        new = row.get("ip_host") if key == "ip_address" else row.get(key)
        old = str(old).split("/")[0] if key == "ip_address" and old else old
        if (old or None) != (new or None):
            out[key] = [v if v is None or isinstance(v, (str, int, float, bool)) else str(v) for v in (old, new)]
    detail = {"hostname": row.get("hostname"), "changes": out}
    ranges = result.get("ranges") or {}
    if ranges.get("added") or ranges.get("removed"):
        detail["ip_ranges"] = ranges
    return detail


@router.delete("/equipment/{equipment_id}", summary="Exclui o equipamento (o motivo vai para a auditoria e o relatório)")
def delete_equipment(equipment_id: int, request: Request, reason: str | None = Query(None, max_length=300),
                     user: dict = Depends(equipment_editor)):
    row = svc.get(equipment_id)
    if not row:
        raise err(404, "not_found", "Equipamento não encontrado.")
    db.execute("DELETE FROM equipment WHERE id = %s", (equipment_id,))
    audit.record(request, user, "equipment_deleted", "equipment", equipment_id, {"hostname": row["hostname"], "ip": row["ip_address"], "kind": row["kind"],
                  "store": row["store_name"], "reason": (reason or "").strip() or None})
    hub.notify()
    return {"ok": True}


@router.get("/adoption/pending", summary="Equipamentos descobertos aguardando adoção (loja e setor)")
def pending(user: dict = Depends(ready_user)):
    return svc.search(adoption="pending", limit=1000)


@router.post("/equipment/{equipment_id}/adopt", summary="Adota o equipamento: define loja, setor, dono e IP")
def adopt(equipment_id: int, body: EquipmentPatch, request: Request, user: dict = Depends(equipment_editor)):
    svc.update(equipment_id, body.model_dump(exclude_unset=True), adopt_by=user["id"])
    audit.record(request, user, "equipment_adopted", "equipment", equipment_id)
    hub.notify()
    return svc.get(equipment_id)


@router.post("/equipment/{equipment_id}/ping", summary="Testa o equipamento agora (ICMP)")
def ping_now(equipment_id: int, user: dict = Depends(ready_user)):
    row = db.fetchone("""SELECT id, hostname, store_id, host(ip_address) AS ip, status,
                                (agent_id IS NOT NULL AND last_seen > now() - make_interval(secs => 3 * COALESCE(agent_interval_s, %s))) AS agent_fresh
                           FROM equipment WHERE id = %s""", (settings.AGENT_DEFAULT_INTERVAL_S, equipment_id))
    if not row:
        raise err(404, "not_found", "Equipamento não encontrado.")
    if not row["ip"]:
        raise err(422, "no_ip", "Equipamento sem endereço IP cadastrado (DHCP).")
    ok, latency = monitor.ping_host(row["ip"])
    # agente reportando é prova de vida: Windows com firewall bloqueando ICMP não pode cair por causa do teste
    if ok or not row["agent_fresh"]:
        status = "online" if ok else "offline"
        db.execute("UPDATE equipment SET status = %s, latency_ms = %s, last_seen = CASE WHEN %s THEN now() ELSE last_seen END, "
                   "last_status_change = CASE WHEN status <> %s THEN now() ELSE last_status_change END WHERE id = %s",
                   (status, latency, ok, status, equipment_id))
        if row["status"] != status:
            db.execute("INSERT INTO equipment_events(equipment_id, store_id, event_type, detail) VALUES (%s,%s,%s,'teste manual')",
                       (equipment_id, row["store_id"], status))
        hub.notify()
    return {"ip": row["ip"], "ping_success": ok, "latency_ms": latency, "agent_alive": bool(row["agent_fresh"])}


class ConnectIn(BaseModel):
    method: str = Field(pattern="^(rdp|anydesk|vnc|ssh|http|https|copy_ip)$")


@router.post("/equipment/{equipment_id}/connect", summary="Registra na auditoria que o usuário abriu uma conexão remota")
def connect_log(equipment_id: int, body: ConnectIn, request: Request, user: dict = Depends(ready_user)):
    row = db.fetchone("SELECT hostname, host(ip_address) AS ip FROM equipment WHERE id = %s", (equipment_id,))
    if not row:
        raise err(404, "not_found", "Equipamento não encontrado.")
    audit.record(request, user, "remote_connect", "equipment", equipment_id, {"method": body.method, **row})
    return {"ok": True}


@router.get("/equipment/{equipment_id}/events", summary="Histórico de eventos (quedas, voltas, erros)")
def events(equipment_id: int, user: dict = Depends(ready_user)):
    return db.fetchall("SELECT id, event_type, detail, created_at FROM equipment_events WHERE equipment_id = %s ORDER BY created_at DESC LIMIT 100", (equipment_id,))


@router.post("/equipment/bulk", summary="Cadastro em lote (planilha): cada linha é validada individualmente")
def bulk(body: BulkIn, request: Request, user: dict = Depends(equipment_editor)):
    stores = {}
    for s in db.fetchall("SELECT id, code, name FROM stores WHERE active"):
        stores[s["code"].lower()] = s["id"]
        stores[s["name"].lower()] = s["id"]
    results, ok_count = [], 0
    for i, raw in enumerate(body.rows, start=1):
        try:
            row = {k: v for k, v in raw.items() if v not in (None, "")}
            kind = svc.KIND_ALIASES.get(str(row.get("kind", "desktop")).strip().lower())
            store_id = stores.get(str(row.pop("store", "")).strip().lower())
            if not kind:
                raise err(422, "invalid_kind", f"Tipo desconhecido: {raw.get('kind')!r}")
            if not store_id:
                raise err(422, "invalid_store", "Loja não encontrada (use o nº ou o nome cadastrado).")
            sector = row.pop("sector", None)
            row.update(kind=kind, store_id=store_id, sector_name=sector)
            new_id = svc.create({k: v for k, v in row.items() if k in svc.PLAIN_FIELDS or k in ("sector_name", "details")}, user["id"])
            results.append({"row": i, "ok": True, "id": new_id})
            ok_count += 1
        except Exception as exc:
            detail = getattr(exc, "detail", None)
            results.append({"row": i, "ok": False, "error": (detail or {}).get("message") if isinstance(detail, dict) else str(exc)})
    audit.record(request, user, "equipment_bulk", "equipment", None, {"rows": len(body.rows), "created": ok_count})
    hub.notify()
    return {"created": ok_count, "failed": len(body.rows) - ok_count, "results": results}
