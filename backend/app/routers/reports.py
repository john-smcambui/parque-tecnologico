"""Relatório da auditoria: o que aconteceu num período, resumido e comparado ao período anterior.

Junta a trilha de auditoria (ações das pessoas), os eventos dos equipamentos (agente e monitor),
os conflitos de dados, a lista de compras e o almoxarifado. Só leitura: nada é gravado aqui."""
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, Query

from .. import db
from ..config import settings
from ..deps import err, require_roles
from ..equipment_service import KIND_LABELS

router = APIRouter(prefix="/api", tags=["Alertas e auditoria"])

MAX_DAYS = 366
FIELD_LABELS = {
    "hostname": "Nome", "kind": "Tipo", "asset_tag": "Etiqueta/série", "ip_address": "IP", "ip_type": "Tipo de IP",
    "mac_address": "MAC", "store_id": "Loja", "sector_id": "Setor", "sector_name": "Setor", "owner_name": "A quem pertence",
    "owner_user_id": "Usuário dono", "parent_id": "Pai no mapa", "subnet": "Sub-rede", "anydesk_id": "AnyDesk", "vnc_port": "Porta VNC",
    "os_name": "Sistema", "cpu": "CPU", "ram": "RAM", "storage_type": "Tipo de disco", "storage_size": "Disco", "description": "Descrição",
}
INVENTORY_REASONS = {"esgotado": "Esgotado", "quebrado": "Quebrado", "descartado": "Descartado", "outro": "Outro"}


def _range(date_from: date, date_to: date) -> tuple[date, date, date, date]:
    if date_to < date_from:
        raise err(422, "invalid_period", "A data final é anterior à inicial.")
    days = (date_to - date_from).days + 1
    if days > MAX_DAYS:
        raise err(422, "invalid_period", f"Período máximo de {MAX_DAYS} dias.")
    prev_to = date_from - timedelta(days=1)
    return date_from, date_to, prev_to - timedelta(days=days - 1), prev_to


def _num(v):
    return float(v) if isinstance(v, Decimal) else (v or 0)


def _kpis(a: date, b: date) -> dict:
    """Números do período [a, b] (datas inclusivas). Mesmo cálculo para o período atual e o anterior."""
    p = (a, b)
    w = "created_at >= %s::date AND created_at < %s::date + 1"
    audit = db.fetchone(f"""SELECT count(*) FILTER (WHERE action = 'equipment_created') AS created,
                                   count(*) FILTER (WHERE action = 'equipment_adopted') AS adopted,
                                   count(*) FILTER (WHERE action = 'equipment_updated') AS manual_changes,
                                   count(DISTINCT entity_id) FILTER (WHERE action = 'equipment_updated') AS manual_changed_equipment,
                                   count(*) FILTER (WHERE action = 'equipment_deleted') AS deleted,
                                   count(*) FILTER (WHERE action = 'login') AS logins,
                                   count(*) FILTER (WHERE action IN ('login_failed', 'login_blocked_locked', 'login_rate_limited')) AS failed_logins,
                                   count(*) AS actions, count(DISTINCT user_id) AS active_users
                              FROM audit_log WHERE {w}""", p)
    events = db.fetchone(f"""SELECT count(*) FILTER (WHERE event_type = 'inactive') AS inactivated,
                                    count(*) FILTER (WHERE event_type = 'offline') AS offline_events,
                                    count(DISTINCT equipment_id) FILTER (WHERE event_type = 'offline') AS offline_equipment,
                                    count(*) FILTER (WHERE event_type = 'hardware_changed') AS agent_changes,
                                    count(*) FILTER (WHERE event_type IN ('ip_changed', 'ip_range_changed')) AS ip_changes,
                                    count(*) FILTER (WHERE event_type = 'ip_range_changed') AS ip_range_changes,
                                    count(DISTINCT equipment_id) FILTER (WHERE event_type IN ('hardware_changed', 'ip_changed', 'ip_range_changed')) AS agent_changed_equipment
                               FROM equipment_events WHERE {w}""", p)
    conflicts = db.fetchone("""SELECT count(*) FILTER (WHERE first_seen >= %s::date AND first_seen < %s::date + 1) AS opened,
                                      count(*) FILTER (WHERE resolved_at >= %s::date AND resolved_at < %s::date + 1) AS resolved
                                 FROM equipment_conflicts""", p + p)
    spend = db.fetchone("""SELECT coalesce(sum(total) FILTER (WHERE status = 'recebido' AND received_at >= %s::date AND received_at < %s::date + 1), 0) AS received_total,
                                  count(*) FILTER (WHERE status = 'recebido' AND received_at >= %s::date AND received_at < %s::date + 1) AS received_items,
                                  coalesce(sum(total) FILTER (WHERE created_at >= %s::date AND created_at < %s::date + 1 AND status <> 'negado'), 0) AS requested_total,
                                  count(*) FILTER (WHERE created_at >= %s::date AND created_at < %s::date + 1) AS requested_items,
                                  coalesce(sum(freight) FILTER (WHERE status = 'recebido' AND received_at >= %s::date AND received_at < %s::date + 1), 0) AS freight_total
                             FROM purchase_items""", p * 5)
    denied = db.fetchone("""SELECT count(*) AS n, coalesce(sum(pi.total), 0) AS total FROM audit_log a
                              JOIN purchase_items pi ON pi.id::text = a.entity_id
                             WHERE a.action = 'purchase_status' AND a.detail->>'to' = 'negado'
                               AND a.created_at >= %s::date AND a.created_at < %s::date + 1""", p)
    stock = db.fetchone(f"""SELECT count(*) FILTER (WHERE movement_type = 'entrada') AS entries,
                                   count(*) FILTER (WHERE movement_type = 'saida') AS exits,
                                   count(*) FILTER (WHERE movement_type = 'ajuste') AS adjustments
                              FROM inventory_movements WHERE {w}""", p)
    inv_inactive = db.fetchone("SELECT count(*) AS n FROM inventory_items WHERE inactivated_at >= %s::date AND inactivated_at < %s::date + 1", p)
    alerts = db.fetchone(f"""SELECT count(*) FILTER (WHERE kind NOT IN ('recovered', 'test')) AS alerts,
                                    count(*) FILTER (WHERE severity = 'critical') AS critical FROM alerts WHERE {w}""", p)
    out = {**audit, **events, "conflicts_opened": conflicts["opened"], "conflicts_resolved": conflicts["resolved"],
           **{k: _num(v) for k, v in spend.items()}, "denied_items": denied["n"], "denied_total": _num(denied["total"]),
           "stock_entries": stock["entries"], "stock_exits": stock["exits"], "stock_adjustments": stock["adjustments"],
           "inventory_inactivated": inv_inactive["n"], **alerts}
    out["changed_equipment"] = _changed_count(a, b)
    return out


def _changed_count(a: date, b: date) -> int:
    """Equipamentos distintos com alguma alteração (à mão ou pelo agente) no período."""
    return db.fetchone("""SELECT count(*) AS n FROM (
                              SELECT entity_id::bigint AS id FROM audit_log WHERE action = 'equipment_updated' AND entity_id ~ '^[0-9]+$'
                                 AND created_at >= %s::date AND created_at < %s::date + 1
                              UNION
                              SELECT equipment_id FROM equipment_events WHERE event_type IN ('hardware_changed', 'ip_changed', 'ip_range_changed')
                                 AND created_at >= %s::date AND created_at < %s::date + 1) x""", (a, b, a, b))["n"]


def _names() -> dict:
    return {"store_id": {r["id"]: f"{r['code']} - {r['name']}" for r in db.fetchall("SELECT id, code, name FROM stores")},
            "sector_id": {r["id"]: r["name"] for r in db.fetchall("SELECT id, name FROM sectors")},
            "parent_id": {r["id"]: r["hostname"] for r in db.fetchall("SELECT id, hostname FROM equipment")},
            "owner_user_id": {r["id"]: r["full_name"] for r in db.fetchall("SELECT id, full_name FROM users")},
            "kind": KIND_LABELS}


def _show(field: str, value, names: dict):
    if value in (None, ""):
        return "—"
    lookup = names.get(field)
    if lookup is not None:
        try:
            return lookup.get(int(value) if field != "kind" else value, str(value))
        except (TypeError, ValueError):
            return str(value)
    return str(value)


def _manual_lines(detail: dict, names: dict) -> list[str]:
    """Linhas "campo: antes → depois". Registros antigos (antes da 1.6) só guardavam o valor novo."""
    detail = detail or {}
    lines = []
    if isinstance(detail.get("changes"), dict):
        for field, pair in detail["changes"].items():
            old, new = (pair + [None, None])[:2] if isinstance(pair, list) else (None, pair)
            lines.append(f"{FIELD_LABELS.get(field, field)}: {_show(field, old, names)} → {_show(field, new, names)}")
    else:
        for field, new in detail.items():
            if field in ("details", "ip_ranges", "hostname") or field not in FIELD_LABELS:
                continue
            lines.append(f"{FIELD_LABELS[field]}: → {_show(field, new, names)}")
    ranges = detail.get("ip_ranges") or {}
    if ranges.get("added"):
        lines.append("Faixas de IP adicionadas: " + ", ".join(ranges["added"]))
    if ranges.get("removed"):
        lines.append("Faixas de IP removidas: " + ", ".join(ranges["removed"]))
    return lines


def _changes(a: date, b: date, names: dict) -> list[dict]:
    """Equipamentos modificados: cada um com a lista do que mudou, quem mudou (pessoa ou agente) e quando."""
    manual = db.fetchall("""SELECT a.entity_id::bigint AS equipment_id, a.username, a.detail, a.created_at
                              FROM audit_log a WHERE a.action = 'equipment_updated' AND a.entity_id ~ '^[0-9]+$'
                               AND a.created_at >= %s::date AND a.created_at < %s::date + 1 ORDER BY a.created_at""", (a, b))
    agent = db.fetchall("""SELECT equipment_id, event_type, detail, created_at FROM equipment_events
                            WHERE event_type IN ('hardware_changed', 'ip_changed', 'ip_range_changed')
                              AND created_at >= %s::date AND created_at < %s::date + 1 ORDER BY created_at""", (a, b))
    entries: dict[int, list] = {}
    for m in manual:
        lines = _manual_lines(m["detail"], names)
        if lines:
            entries.setdefault(m["equipment_id"], []).append({"at": m["created_at"], "source": "manual", "by": m["username"], "lines": lines})
    label = {"hardware_changed": "Hardware (coleta do agente)", "ip_changed": "IP (mesma faixa)", "ip_range_changed": "IP mudou de faixa"}
    for e in agent:
        entries.setdefault(e["equipment_id"], []).append({"at": e["created_at"], "source": "agente", "by": "agente",
                                                          "lines": [f"{label[e['event_type']]}: {e['detail'] or ''}"],
                                                          "divergent": e["event_type"] == "ip_range_changed"})
    if not entries:
        return []
    eq = {r["id"]: r for r in db.fetchall("""SELECT e.id, e.hostname, e.kind, host(e.ip_address) AS ip_address, e.status,
                                                     s.code AS store_code, s.name AS store_name
                                                FROM equipment e LEFT JOIN stores s ON s.id = e.store_id WHERE e.id = ANY(%s)""",
                                          (list(entries),))}
    deleted = {int(r["entity_id"]): r["detail"] for r in db.fetchall(
        "SELECT entity_id, detail FROM audit_log WHERE action = 'equipment_deleted' AND entity_id = ANY(%s)", ([str(i) for i in entries],))}
    out = []
    for eid, items in entries.items():
        row = eq.get(eid) or {"id": eid, "hostname": (deleted.get(eid) or {}).get("hostname") or f"#{eid}", "kind": None,
                              "ip_address": (deleted.get(eid) or {}).get("ip"), "status": "excluído", "store_code": None, "store_name": None}
        out.append({**row, "kind_label": KIND_LABELS.get(row["kind"], "—"), "count": len(items), "last_at": items[-1]["at"],
                    "manual": sum(1 for i in items if i["source"] == "manual"), "agent": sum(1 for i in items if i["source"] == "agente"),
                    "entries": items[-30:]})
    out.sort(key=lambda r: (-r["count"], r["hostname"].lower()))
    return out[:500]


def _divergences(a: date, b: date) -> dict:
    conflicts = db.fetchall("""SELECT c.id, c.match_on, c.differences, c.occurrences, c.first_seen, c.last_seen, c.resolved_at, c.resolution,
                                      e.hostname, o.hostname AS other_hostname, s.code AS store_code, u.full_name AS resolved_by
                                 FROM equipment_conflicts c JOIN equipment e ON e.id = c.equipment_id JOIN equipment o ON o.id = c.other_id
                                 LEFT JOIN stores s ON s.id = e.store_id LEFT JOIN users u ON u.id = c.resolved_by
                                WHERE (c.first_seen >= %s::date AND c.first_seen < %s::date + 1)
                                   OR (c.resolved_at >= %s::date AND c.resolved_at < %s::date + 1)
                                   OR (c.resolved_at IS NULL AND c.first_seen < %s::date + 1)
                                ORDER BY c.resolved_at IS NULL DESC, c.first_seen DESC LIMIT 300""", (a, b, a, b, b))
    outside = db.fetchall("""SELECT e.id, e.hostname, host(e.ip_address) AS ip_address, s.code AS store_code, s.name AS store_name,
                                    regexp_replace(s.router_ip, '[.][0-9]+$', '') AS store_range
                               FROM equipment e JOIN stores s ON s.id = e.store_id
                              WHERE e.adoption_status = 'adopted' AND e.ip_address IS NOT NULL AND s.router_ip ~ '^[0-9.]+$'
                                AND regexp_replace(host(e.ip_address), '[.][0-9]+$', '') <> regexp_replace(s.router_ip, '[.][0-9]+$', '')
                                AND NOT EXISTS (SELECT 1 FROM router_ranges rr JOIN equipment r ON r.id = rr.router_id
                                                 WHERE r.store_id = e.store_id AND e.ip_address <<= rr.cidr)
                              ORDER BY s.code, e.hostname LIMIT 300""")
    incomplete = db.fetchall("""SELECT e.id, e.hostname, s.code AS store_code,
                                       array_remove(ARRAY[CASE WHEN e.sector_id IS NULL THEN 'setor' END,
                                                          CASE WHEN coalesce(e.owner_name, '') = '' THEN 'a quem pertence' END,
                                                          CASE WHEN e.ip_address IS NULL AND e.ip_type <> 'dhcp' THEN 'IP' END,
                                                          CASE WHEN coalesce(e.asset_tag, '') = '' THEN 'etiqueta/série' END], NULL) AS missing
                                  FROM equipment e LEFT JOIN stores s ON s.id = e.store_id
                                 WHERE e.adoption_status = 'adopted'
                                   AND (e.sector_id IS NULL OR coalesce(e.owner_name, '') = '' OR coalesce(e.asset_tag, '') = ''
                                        OR (e.ip_address IS NULL AND e.ip_type <> 'dhcp'))
                                 ORDER BY s.code NULLS LAST, e.hostname LIMIT 300""")
    pending = db.fetchone("SELECT count(*) AS n FROM equipment WHERE adoption_status = 'pending'")["n"]
    for c in conflicts:
        c["state"] = "aberto" if c["resolved_at"] is None else {"merged": "unificado", "ignored": "ignorado", "auto": "dados passaram a bater"}.get(c["resolution"], "resolvido")
    return {"conflicts": conflicts, "open_conflicts": sum(1 for c in conflicts if c["resolved_at"] is None),
            "ip_outside_store": outside, "incomplete": incomplete, "pending_adoption": pending}


def _spending(a: date, b: date) -> dict:
    received = db.fetchall("""SELECT p.id, p.product, p.quantity, p.unit_price, p.freight, p.total, p.supplier, p.justification,
                                     p.received_at, u.full_name AS received_by
                                FROM purchase_items p LEFT JOIN users u ON u.id = p.received_by
                               WHERE p.status = 'recebido' AND p.received_at >= %s::date AND p.received_at < %s::date + 1
                               ORDER BY p.total DESC""", (a, b))
    by_supplier = db.fetchall("""SELECT coalesce(nullif(supplier, ''), '(sem fornecedor)') AS supplier, count(*) AS items, sum(total) AS total
                                   FROM purchase_items WHERE status = 'recebido' AND received_at >= %s::date AND received_at < %s::date + 1
                                  GROUP BY 1 ORDER BY total DESC""", (a, b))
    by_status = db.fetchall("""SELECT status, count(*) AS items, coalesce(sum(total), 0) AS total FROM purchase_items
                                WHERE created_at >= %s::date AND created_at < %s::date + 1 GROUP BY status""", (a, b))
    open_now = db.fetchone("""SELECT count(*) AS items, coalesce(sum(total), 0) AS total FROM purchase_items
                               WHERE status IN ('pendente', 'comprado')""")
    denied = db.fetchall("""SELECT DISTINCT ON (p.id) p.id, p.product, p.total, p.justification, p.supplier, p.status AS status_now, a.username, a.created_at
                              FROM audit_log a JOIN purchase_items p ON p.id::text = a.entity_id
                             WHERE a.action = 'purchase_status' AND a.detail->>'to' = 'negado'
                               AND a.created_at >= %s::date AND a.created_at < %s::date + 1
                             ORDER BY p.id, a.created_at DESC""", (a, b))
    consumption = db.fetchall("""SELECT i.name, i.unit, coalesce(s.code || ' - ' || s.name, 'Sem loja') AS store, sum(m.quantity) AS quantity, count(*) AS exits
                                   FROM inventory_movements m JOIN inventory_items i ON i.id = m.item_id LEFT JOIN stores s ON s.id = m.store_id
                                  WHERE m.movement_type = 'saida' AND m.created_at >= %s::date AND m.created_at < %s::date + 1
                                  GROUP BY i.name, i.unit, 3 ORDER BY sum(m.quantity) DESC LIMIT 30""", (a, b))
    return {"received": received, "by_supplier": by_supplier, "by_status": by_status, "open_now": open_now,
            "denied": denied, "consumption": consumption}


def _inactivations(a: date, b: date) -> dict:
    auto = db.fetchall("""SELECT ev.equipment_id AS id, ev.detail, ev.created_at, e.hostname, e.kind, host(e.ip_address) AS ip_address,
                                 e.status AS status_now, e.last_seen, s.code AS store_code, s.name AS store_name, sec.name AS sector_name, e.owner_name
                            FROM equipment_events ev JOIN equipment e ON e.id = ev.equipment_id
                            LEFT JOIN stores s ON s.id = e.store_id LEFT JOIN sectors sec ON sec.id = e.sector_id
                           WHERE ev.event_type = 'inactive' AND ev.created_at >= %s::date AND ev.created_at < %s::date + 1
                           ORDER BY ev.created_at DESC LIMIT 500""", (a, b))
    for r in auto:
        r["kind_label"] = KIND_LABELS.get(r["kind"], r["kind"])
        r["reason"] = (f"Sem responder há mais de {settings.INACTIVE_AFTER_DAYS} dias"
                       + (f" (visto pela última vez em {r['last_seen']:%d/%m/%Y %H:%M})" if r["last_seen"] else " (nunca respondeu)"))
        r["back_online"] = r["status_now"] == "online"
    deleted = db.fetchall("""SELECT entity_id AS id, username, detail, created_at FROM audit_log
                              WHERE action = 'equipment_deleted' AND created_at >= %s::date AND created_at < %s::date + 1
                              ORDER BY created_at DESC LIMIT 500""", (a, b))
    for r in deleted:
        d = r.pop("detail") or {}
        r.update(hostname=d.get("hostname") or f"#{r['id']}", ip_address=d.get("ip"), kind_label=KIND_LABELS.get(d.get("kind"), "—"),
                 store=d.get("store"), reason=d.get("reason") or "Motivo não informado")
    stock = db.fetchall("""SELECT i.id, i.name, i.item_type, i.inactive_reason, i.inactive_note, i.inactivated_at, i.quantity, i.unit,
                                  u.full_name AS inactivated_by
                             FROM inventory_items i LEFT JOIN users u ON u.id = i.inactivated_by
                            WHERE i.inactivated_at >= %s::date AND i.inactivated_at < %s::date + 1 ORDER BY i.inactivated_at DESC""", (a, b))
    for r in stock:
        r["reason"] = INVENTORY_REASONS.get(r["inactive_reason"], r["inactive_reason"] or "—") + (f": {r['inactive_note']}" if r["inactive_note"] else "")
        r["still_inactive"] = True
    reactivated = {int(x["entity_id"]) for x in db.fetchall("SELECT entity_id FROM audit_log WHERE action = 'inventory_item_reactivated' AND created_at >= %s::date",
                                                               (a,)) if (x["entity_id"] or "").isdigit()}
    for r in stock:
        r["still_inactive"] = r["id"] not in reactivated
    return {"equipment": auto, "deleted": deleted, "inventory": stock}


def _availability(a: date, b: date) -> list[dict]:
    rows = db.fetchall("""SELECT e.id, e.hostname, e.kind, s.code AS store_code, e.status, count(*) AS drops, max(ev.created_at) AS last_drop
                            FROM equipment_events ev JOIN equipment e ON e.id = ev.equipment_id LEFT JOIN stores s ON s.id = e.store_id
                           WHERE ev.event_type = 'offline' AND ev.created_at >= %s::date AND ev.created_at < %s::date + 1
                           GROUP BY e.id, s.code ORDER BY count(*) DESC, e.hostname LIMIT 15""", (a, b))
    for r in rows:
        r["kind_label"] = KIND_LABELS.get(r["kind"], r["kind"])
    return rows


def _people(a: date, b: date) -> list[dict]:
    return db.fetchall("""SELECT coalesce(username, '(sistema)') AS username, count(*) AS actions,
                                 count(*) FILTER (WHERE action LIKE 'equipment_%%') AS equipment,
                                 count(*) FILTER (WHERE action LIKE 'purchase_%%') AS purchases,
                                 count(*) FILTER (WHERE action LIKE 'inventory_%%') AS inventory,
                                 count(*) FILTER (WHERE action = 'login') AS logins,
                                 max(created_at) AS last_at
                            FROM audit_log WHERE created_at >= %s::date AND created_at < %s::date + 1
                           GROUP BY 1 ORDER BY count(*) DESC LIMIT 30""", (a, b))


def _pct(now, before):
    """Variação em % (None quando o período anterior foi zero: não há base para comparar)."""
    now, before = float(now or 0), float(before or 0)
    if before == 0:
        return None
    return round((now - before) / before * 100, 1)


def _vs(d, prev_text: str) -> str:
    if d is None:
        return " (nada no período anterior)"
    return f" ({'+' if d > 0 else ''}{str(d).replace('.', ',')}% em relação ao período anterior{prev_text})"


def _brl(v) -> str:
    return "R$ " + f"{float(v or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _highlights(cur: dict, prev: dict, div: dict, inact: dict, spend: dict) -> list[dict]:
    """Pontos de atenção em frases curtas: o que mudou em relação ao período anterior e o que precisa de ação."""
    out = []

    def add(level, text):
        out.append({"level": level, "text": text})

    d = _pct(cur["received_total"], prev["received_total"])
    if cur["received_total"]:
        add("info" if d is None or d <= 20 else "warn",
            f"Gasto com compras recebidas: {_brl(cur['received_total'])}" + _vs(d, f", {_brl(prev['received_total'])}") + ".")
    elif prev["received_total"]:
        add("info", f"Nenhuma compra recebida no período (no anterior foram {_brl(prev['received_total'])}).")
    if spend["open_now"]["items"]:
        add("info", f"{spend['open_now']['items']} compra(s) ainda em aberto, somando {_brl(spend['open_now']['total'])}.")
    if cur["denied_items"]:
        add("info", f"{cur['denied_items']} pedido(s) de compra negado(s) ({_brl(cur['denied_total'])}).")
    n_inact = len(inact["equipment"])
    if n_inact:
        back = sum(1 for r in inact["equipment"] if r["back_online"])
        add("warn", f"{n_inact} equipamento(s) inativado(s) por ficar sem responder"
            + (f"; {back} já voltou(aram) a responder" if back else "; nenhum voltou ainda") + ".")
    if inact["deleted"]:
        no_reason = sum(1 for r in inact["deleted"] if r["reason"] == "Motivo não informado")
        add("warn" if no_reason else "info", f"{len(inact['deleted'])} equipamento(s) excluído(s) do cadastro"
            + (f", {no_reason} sem motivo informado" if no_reason else "") + ".")
    if div["open_conflicts"]:
        add("bad", f"{div['open_conflicts']} conflito(s) de dados em aberto: cadastros com o mesmo nome/IP e informações diferentes.")
    if cur["ip_range_changes"]:
        add("warn", f"{cur['ip_range_changes']} troca(s) de IP para outra faixa: confira se o equipamento mudou de loja.")
    if div["ip_outside_store"]:
        add("warn", f"{len(div['ip_outside_store'])} equipamento(s) com IP fora das faixas da loja cadastrada.")
    if div["pending_adoption"]:
        add("info", f"{div['pending_adoption']} equipamento(s) descoberto(s) aguardando adoção.")
    d = _pct(cur["offline_events"], prev["offline_events"])
    if cur["offline_events"]:
        add("warn" if d is None or d > 20 else "info", f"{cur['offline_events']} queda(s) em {cur['offline_equipment']} equipamento(s)"
            + _vs(d, f", {prev['offline_events']}") + ".")
    if cur["failed_logins"]:
        add("warn" if cur["failed_logins"] >= 10 else "info", f"{cur['failed_logins']} tentativa(s) de login sem sucesso.")
    if cur["changed_equipment"]:
        add("info", f"{cur['changed_equipment']} equipamento(s) tiveram o cadastro alterado ({cur['manual_changes']} alteração(ões) à mão, "
                    f"{cur['agent_changes'] + cur['ip_changes']} pelo agente).")
    if not out:
        add("ok", "Nada fora do normal no período.")
    return out


@router.get("/audit/report", summary="Relatório do período: alterações, divergências, gastos, inativações (Administrador e Diretor)")
def audit_report(date_from: date = Query(..., description="AAAA-MM-DD (inclusive)"),
                 date_to: date = Query(..., description="AAAA-MM-DD (inclusive)"),
                 user: dict = Depends(require_roles("administrador", "diretor"))):
    if not settings.AUDIT_REPORT_ENABLED:
        raise err(404, "disabled", "O relatório da auditoria não está disponível neste ambiente.")
    a, b, pa, pb = _range(date_from, date_to)
    names = _names()
    cur, prev = _kpis(a, b), _kpis(pa, pb)
    div, inact, spend = _divergences(a, b), _inactivations(a, b), _spending(a, b)
    return {
        "period": {"from": a, "to": b, "days": (b - a).days + 1, "previous_from": pa, "previous_to": pb},
        "kpis": cur, "previous": prev,
        "highlights": _highlights(cur, prev, div, inact, spend),
        "changes": _changes(a, b, names),
        "divergences": div,
        "spending": spend,
        "inactivations": inact,
        "availability": _availability(a, b),
        "people": _people(a, b),
        "inactive_after_days": settings.INACTIVE_AFTER_DAYS,
    }
