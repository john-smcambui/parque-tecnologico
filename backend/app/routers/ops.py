"""Alertas e trilha de auditoria."""
from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from .. import alerts, audit, db
from ..deps import admin_only, err, ready_user, require_min_role, require_roles

router = APIRouter(prefix="/api", tags=["Alertas e auditoria"])


@router.get("/alerts", summary="Lista alertas (com o resultado dos envios por e-mail/WhatsApp)")
def list_alerts(open_only: bool = Query(False), limit: int = Query(100, ge=1, le=500), user: dict = Depends(ready_user)):
    where = "WHERE a.acknowledged_at IS NULL" if open_only else ""
    rows = db.fetchall(f"""SELECT a.id, a.kind, a.severity, a.message, a.created_at, a.acknowledged_at, a.equipment_id, a.store_id,
                                  e.hostname, s.name AS store_name, u.full_name AS acknowledged_by_name
                             FROM alerts a LEFT JOIN equipment e ON e.id = a.equipment_id LEFT JOIN stores s ON s.id = a.store_id
                             LEFT JOIN users u ON u.id = a.acknowledged_by {where} ORDER BY a.created_at DESC LIMIT %s""", (limit,))
    if rows:
        deliveries = db.fetchall("SELECT alert_id, channel, status, error FROM alert_deliveries WHERE alert_id = ANY(%s)", ([r["id"] for r in rows],))
        for r in rows:
            r["deliveries"] = [{"channel": d["channel"], "status": d["status"], "error": d["error"]}
                               for d in deliveries if d["alert_id"] == r["id"]]
    return rows


@router.get("/alerts/unread", summary="Sino do topo: quantos alertas chegaram desde a última vez que o usuário viu, e os mais recentes")
def unread_alerts(limit: int = Query(8, ge=1, le=30), user: dict = Depends(ready_user)):
    seen = db.fetchone("SELECT alerts_seen_at FROM users WHERE id = %s", (user["id"],))["alerts_seen_at"]
    count = db.fetchone("SELECT count(*) AS n FROM alerts WHERE created_at > coalesce(%s, '-infinity'::timestamptz)", (seen,))["n"]
    items = db.fetchall("""SELECT a.id, a.kind, a.severity, a.message, a.created_at, a.acknowledged_at, e.hostname, s.name AS store_name,
                                  a.created_at > coalesce(%s, '-infinity'::timestamptz) AS unread
                             FROM alerts a LEFT JOIN equipment e ON e.id = a.equipment_id LEFT JOIN stores s ON s.id = a.store_id
                            ORDER BY a.created_at DESC LIMIT %s""", (seen, limit))
    return {"count": count, "items": items, "seen_at": seen}


@router.get("/alerts/critical-down", summary="Alarme sonoro: servidores e roteadores/UTM adotados que estão offline agora, e lojas cujo roteador/UTM não responde")
def critical_down(user: dict = Depends(ready_user)):
    """Cada item tem uma chave estável (eq-<id> / store-<id>) e o início da queda (since): a tela toca o alarme
    quando aparece uma chave nova, ou a mesma com outro início (caiu de novo depois de voltar)."""
    items = db.fetchall("""SELECT 'eq-' || e.id AS key, e.kind, e.hostname AS name, host(e.ip_address) AS ip, e.last_status_change AS since,
                                  s.code AS store_code, s.name AS store_name
                             FROM equipment e LEFT JOIN stores s ON s.id = e.store_id
                            WHERE e.adoption_status = 'adopted' AND e.status = 'offline' AND e.kind IN ('server', 'router')
                            ORDER BY e.last_status_change DESC NULLS LAST""")
    # roteador/UTM principal da loja (stores.router_ip) sem resposta; sem repetir quando ele já está na lista como equipamento
    items += db.fetchall("""SELECT 'store-' || s.id AS key, 'store' AS kind, 'Roteador/UTM da loja ' || s.code AS name, s.router_ip AS ip,
                                   s.router_last_seen AS since, s.code AS store_code, s.name AS store_name
                              FROM stores s
                             WHERE s.active AND s.router_ip IS NOT NULL AND s.router_status = 'offline'
                               AND NOT EXISTS (SELECT 1 FROM equipment e WHERE e.store_id = s.id AND e.kind = 'router' AND e.status = 'offline'
                                                  AND e.adoption_status = 'adopted' AND host(e.ip_address) = s.router_ip)
                             ORDER BY s.code""")
    return {"items": items}


@router.post("/alerts/seen", summary="Marca os alertas como vistos por este usuário (zera a bolinha do sino)")
def mark_alerts_seen(user: dict = Depends(ready_user)):
    db.execute("UPDATE users SET alerts_seen_at = now() WHERE id = %s", (user["id"],))
    return {"ok": True}


class BulkAckIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=500, description="Alertas marcados na lista")


@router.post("/alerts/ack/bulk", summary="Marca vários alertas como resolvidos de uma vez (Supervisor ou acima); os já resolvidos ficam como estão")
def ack_alerts_bulk(body: BulkAckIn, request: Request, user: dict = Depends(require_min_role("supervisor"))):
    ids = sorted(set(body.ids))
    with db.transaction() as cur:
        cur.execute("UPDATE alerts SET acknowledged_by = %s, acknowledged_at = now() WHERE id = ANY(%s) AND acknowledged_at IS NULL RETURNING id",
                    (user["id"], ids))
        changed = [r["id"] for r in cur.fetchall()]
        cur.execute("SELECT count(*) AS n FROM alerts WHERE id = ANY(%s)", (ids,))
        found = cur.fetchone()["n"]
    for i in changed:
        audit.record(request, user, "alert_acknowledged", "alert", i, {"bulk": True})
    return {"changed": len(changed), "unchanged": found - len(changed), "not_found": len(ids) - found}


@router.post("/alerts/{alert_id}/ack", summary="Marca o alerta como resolvido (Supervisor ou acima)")
def ack_alert(alert_id: int, request: Request, user: dict = Depends(require_min_role("supervisor"))):
    n = db.execute("UPDATE alerts SET acknowledged_by = %s, acknowledged_at = now() WHERE id = %s AND acknowledged_at IS NULL", (user["id"], alert_id))
    if not n and not db.fetchone("SELECT 1 FROM alerts WHERE id = %s", (alert_id,)):
        raise err(404, "not_found", "Alerta não encontrado.")
    audit.record(request, user, "alert_acknowledged", "alert", alert_id)
    return {"ok": True}


@router.post("/alerts/test", summary="Envia um alerta de teste aos usuários marcados para receber alertas (Administrador)")
def test_alert(request: Request, user: dict = Depends(admin_only)):
    result = alerts.raise_alert("test", f"Alerta de TESTE enviado por {user['full_name']}. Se você recebeu esta mensagem, o canal está funcionando.",
                                "info", sync=True)
    audit.record(request, user, "alert_test", "alert", result["id"])
    return result


@router.get("/audit", summary="Trilha de auditoria paginada, com filtros (Administrador e Diretor)")
def audit_log(page: int = Query(1, ge=1, description="Página (começa em 1)"),
              per_page: int = Query(50, ge=10, le=200, description="Registros por página"),
              action: str | None = Query(None, max_length=60),
              username: str | None = Query(None, max_length=64, description="Parte do nome de usuário"),
              q: str | None = Query(None, max_length=100, description="Busca em item, IP, navegador e detalhes"),
              date_from: date | None = Query(None, description="AAAA-MM-DD (inclusive)"),
              date_to: date | None = Query(None, description="AAAA-MM-DD (inclusive)"),
              user: dict = Depends(require_roles("administrador", "diretor"))):
    """Só a página pedida sai do banco: a tela não carrega a trilha inteira de uma vez."""
    where, params = [], []
    if action:
        where.append("action = %s")
        params.append(action)
    if username:
        where.append("username ILIKE %s")
        params.append(f"%{username.strip()}%")
    if q:
        where.append("(entity ILIKE %s OR entity_id ILIKE %s OR ip ILIKE %s OR browser_label ILIKE %s OR detail::text ILIKE %s)")
        params += [f"%{q.strip()}%"] * 5
    if date_from:
        where.append("created_at >= %s::date")
        params.append(date_from)
    if date_to:
        where.append("created_at < %s::date + 1")          # inclui o dia inteiro
        params.append(date_to)
    clause = ("WHERE " + " AND ".join(where)) if where else ""
    total = db.fetchone(f"SELECT count(*) AS n FROM audit_log {clause}", params)["n"]
    pages = max(1, -(-total // per_page))
    page = min(page, pages)
    items = db.fetchall(f"""SELECT id, username, action, entity, entity_id, detail, ip, browser_label, created_at
                              FROM audit_log {clause} ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s""",
                        (*params, per_page, (page - 1) * per_page))
    return {"items": items, "total": total, "page": page, "per_page": per_page, "pages": pages}


@router.get("/audit/actions", summary="Ações existentes na trilha (para o filtro da tela)")
def audit_actions(user: dict = Depends(require_roles("administrador", "diretor"))):
    return [r["action"] for r in db.fetchall("SELECT DISTINCT action FROM audit_log ORDER BY action")]
