"""Recebe a telemetria dos agentes (via SNTP ou HTTP), cria equipamentos "pendentes de adoção" e atualiza o estado.

Hardware: o agente coleta CPU, memória, disco e sistema no período definido na instalação (inventory_hours) e
manda a coleta em todo reporte. Quando ela não bate com o banco, o cadastro é atualizado e a mudança fica no
histórico do equipamento (evento hardware_changed; alerta quando muda depois da primeira coleta).
Conflitos (mesmo nome/IP de outro cadastro com dados diferentes): ver conflicts.py."""
import hashlib
import hmac
import json
import re
import threading
import time
from collections import OrderedDict

from psycopg2 import errors as pg_errors

from . import agent_update, alerts, conflicts, db, monitor
from .config import settings
from .equipment_service import norm_ip, norm_mac
from .realtime import hub

AGENT_ID_RE = re.compile(r"^[A-Za-z0-9._-]{5,64}$")
REPLAY_WINDOW_S = 120
ROW_COLS = """id, hostname, store_id, host(ip_address) AS ip, ip_type, status, adoption_status, mac_address,
              os_name, cpu, ram, storage_size, inventory_at, agent_version, agent_update_requested"""
_nonces: "OrderedDict[str, float]" = OrderedDict()
_nonce_lock = threading.Lock()


class AgentAuthError(Exception):
    pass


def sign(body: bytes) -> bytes:
    return hmac.new(settings.AGENT_KEY.encode(), body, hashlib.sha256).digest()


def verify_and_parse(body: bytes, signature: bytes) -> dict:
    """Confere HMAC, janela de tempo e nonce (anti-replay). Levanta AgentAuthError se algo falhar."""
    if not settings.AGENT_KEY:
        raise AgentAuthError("AGENT_KEY não configurada no servidor")
    if not hmac.compare_digest(sign(body), signature):
        raise AgentAuthError("assinatura inválida")
    try:
        data = json.loads(body.decode("utf-8"))
        ts, nonce = float(data["ts"]), str(data["nonce"])
    except Exception:
        raise AgentAuthError("payload inválido")
    now = time.time()
    if abs(now - ts) > REPLAY_WINDOW_S:
        raise AgentAuthError("horário do agente fora da janela (ajuste o relógio da máquina)")
    with _nonce_lock:
        while _nonces and next(iter(_nonces.values())) < now - REPLAY_WINDOW_S:
            _nonces.popitem(last=False)
        if nonce in _nonces:
            raise AgentAuthError("pacote repetido")
        _nonces[nonce] = ts
    return data


def _s(v, limit=200):
    v = (str(v).strip() if v is not None else "")
    return v[:limit] or None


def ingest(p: dict, source_ip: str = "") -> dict:
    agent_id = str(p.get("agent_id", ""))
    if not AGENT_ID_RE.match(agent_id):
        raise AgentAuthError("agent_id inválido")
    hostname = _s(p.get("hostname"), 120) or agent_id
    try:
        ip = norm_ip(p.get("ip")) or (source_ip or None)
    except Exception:
        ip = None
    try:
        mac = norm_mac(p.get("mac"))
    except Exception:
        mac = None
    kind_hint = p.get("kind") if p.get("kind") in ("desktop", "notebook", "server") else "desktop"
    interval = max(15, min(int(p.get("interval") or settings.AGENT_DEFAULT_INTERVAL_S), 3600))
    delay = p.get("delay_ms")
    offset = p.get("offset_ms")
    latency = float(delay) if isinstance(delay, (int, float)) and 0 <= delay < 60000 else None
    offset = float(offset) if isinstance(offset, (int, float)) and abs(offset) < 86400000 else None
    errors = [str(e)[:60] for e in (p.get("errors") or [])][:5]
    if offset is not None and abs(offset) > 5000:
        errors.append("relogio_desajustado")

    row = db.fetchone(f"SELECT {ROW_COLS} FROM equipment WHERE agent_id = %s", (agent_id,))
    created = False
    if not row:
        row = _link_existing(agent_id, hostname, mac)
    if not row:
        store = db.fetchone("SELECT id FROM stores WHERE code = %s AND active", (_s(p.get("store_code"), 20),)) if p.get("store_code") else None
        if not store and ip_range(ip):
            store = store_for_range(ip_range(ip))        # sem nº da loja na instalação: a loja dona da faixa do IP
        row_ip = ip
        if ip and store and db.fetchone("SELECT 1 FROM equipment WHERE store_id = %s AND ip_address = %s::inet", (store["id"], ip)):
            row_ip = None                                # IP já é de outro cadastro da loja: o conflito aparece na tela
        try:
            row = db.fetchone("""INSERT INTO equipment(kind, hostname, ip_address, ip_type, mac_address, store_id, os_name, cpu, ram, storage_size,
                                                       agent_id, agent_version, agent_interval_s, status, last_seen, last_status_change, adoption_status, description)
                                 VALUES (%s,%s,%s,'dhcp',%s,%s,%s,%s,%s,%s,%s,%s,%s,'unknown',now(),now(),'pending','Descoberto pelo agente')
                                 RETURNING """ + ROW_COLS,
                              (kind_hint, hostname, row_ip, mac, store["id"] if store else None, _s(p.get("os")), _s(p.get("cpu")), _s(p.get("ram"), 40),
                               _s(p.get("disk"), 40), agent_id, _s(p.get("version"), 30), interval))
        except pg_errors.UniqueViolation:
            row = db.fetchone(f"SELECT {ROW_COLS} FROM equipment WHERE agent_id = %s", (agent_id,))
        created = True
        db.execute("INSERT INTO equipment_events(equipment_id, store_id, event_type, detail) VALUES (%s,%s,'created','Descoberto pelo agente')", (row["id"], row["store_id"]))

    inv_at, inv_h = _inventory_meta(p)
    collect = _update_technical(row, ip, mac, p, interval, offset, inv_at, inv_h)
    conflicts.check(row["id"], row["store_id"], {"agent_id": agent_id, "hostname": hostname, "ip": ip, "mac": mac,
                                **{col: _s(p.get(key), HW_LIMITS[col]) for col, key, _ in conflicts.HW_FIELDS}})
    monitor.apply_equipment_result(row, True, latency, "agent")
    for code in errors:
        db.execute("INSERT INTO equipment_events(equipment_id, store_id, event_type, detail) VALUES (%s,%s,'error',%s)", (row["id"], row["store_id"], code))
    if errors and row["adoption_status"] == "adopted":
        monitor.recurrent_check(row["id"], row["store_id"], row["hostname"], "error")
    hub.notify()
    ack = {"ok": True, "state": row["adoption_status"], "name": row["hostname"], "interval": interval, "created": created}
    if collect:
        ack["collect"] = True          # "Coletar agora" pedido na tela: o agente refaz a coleta de hardware no próximo ciclo
    update = agent_update.offer(row, p.get("version"))
    if update:
        ack["update"] = update         # agente 1.5.0+ baixa a versão nova em /api/agent/update (agentes antigos ignoram)
    return ack


def _inventory_meta(p: dict) -> tuple[float | None, int | None]:
    """Quando o agente coletou o hardware (epoch) e de quanto em quanto tempo coleta (horas). Agentes < 1.4 não mandam."""
    inv_at, inv_h = p.get("inv_ts"), p.get("inv_h")
    inv_at = float(inv_at) if isinstance(inv_at, (int, float)) and abs(time.time() - inv_at) < 400 * 86400 else None
    inv_h = int(inv_h) if isinstance(inv_h, int) and 1 <= inv_h <= 168 else None
    return inv_at, inv_h


def _link_existing(agent_id: str, hostname: str, mac: str | None):
    """Liga o agente a um equipamento já cadastrado (mesmo MAC ou mesmo hostname único)."""
    row = None
    if mac:
        rows = db.fetchall(f"SELECT {ROW_COLS} FROM equipment WHERE mac_address = %s AND agent_id IS NULL", (mac,))
        row = rows[0] if len(rows) == 1 else None
    if not row and hostname:
        # pelo nome só quando o MAC não contradiz: nome igual com MAC diferente vira conflito para o usuário decidir
        rows = db.fetchall(f"""SELECT {ROW_COLS} FROM equipment WHERE lower(hostname) = lower(%s) AND agent_id IS NULL
                                 AND (mac_address IS NULL OR %s::text IS NULL OR mac_address = %s)""", (hostname, mac, mac))
        row = rows[0] if len(rows) == 1 else None
    if row:
        db.execute("UPDATE equipment SET agent_id = %s WHERE id = %s", (agent_id, row["id"]))
        db.execute("INSERT INTO equipment_events(equipment_id, store_id, event_type, detail) VALUES (%s,%s,'agent_linked','Agente vinculado ao cadastro existente')", (row["id"], row["store_id"]))
    return row


HW_LIMITS = {"os_name": 200, "cpu": 200, "ram": 40, "storage_size": 40}


def _update_technical(row: dict, ip, mac, p: dict, interval: int, offset, inv_at, inv_h) -> bool:
    """Grava os dados técnicos do reporte. Devolve True se a tela pediu uma coleta de hardware agora."""
    sets = ["agent_version = %s", "agent_interval_s = %s", "clock_offset_ms = %s", "updated_at = now()"]
    params: list = [_s(p.get("version"), 30), interval, offset]
    changes = []
    for col, key, label in conflicts.HW_FIELDS:
        value = _s(p.get(key), HW_LIMITS[col])
        if not value or (row.get(col) and conflicts.same(row[col], value)):
            continue
        sets.append(f"{col} = %s")
        params.append(value)
        if row.get(col):
            changes.append(f"{label}: {row[col]} -> {value}")
    if changes:
        detail = "; ".join(changes)
        db.execute("INSERT INTO equipment_events(equipment_id, store_id, event_type, detail) VALUES (%s,%s,'hardware_changed',%s)",
                   (row["id"], row["store_id"], detail[:1000]))
        # na primeira coleta o agente só acerta o que foi digitado à mão; depois disso, mudança de hardware vira alerta
        if row.get("inventory_at") and row["adoption_status"] == "adopted":
            alerts.raise_alert("hardware_changed", f"Hardware de {row['hostname']} mudou (coleta do agente): {detail}."[:1000], "info",
                               row["id"], row["store_id"], dedupe_key=f"hw:{row['id']}:{hashlib.sha256(detail.encode()).hexdigest()[:16]}")
    if inv_at is not None:
        sets.append("inventory_at = to_timestamp(%s)")
        params.append(inv_at)
    if inv_h is not None:
        sets.append("inventory_interval_h = %s")
        params.append(inv_h)
    _version_changed(row, _s(p.get("version"), 30))
    collect = bool(db.fetchone("UPDATE equipment SET inventory_requested = FALSE WHERE id = %s AND inventory_requested RETURNING id", (row["id"],)))
    if mac:
        sets.append("mac_address = COALESCE(mac_address, %s)")
        params.append(mac)
    try:
        if ip and ip != row["ip"]:
            # IP anterior só é guardado quando havia um (a primeira vez não é "troca")
            db.execute(f"""UPDATE equipment SET {', '.join(sets)}, ip_address = %s,
                                  previous_ip = COALESCE(ip_address, previous_ip),
                                  ip_changed_at = CASE WHEN ip_address IS NULL THEN ip_changed_at ELSE now() END
                            WHERE id = %s""", (*params, ip, row["id"]))
            if row["ip"]:
                _ip_changed(row, row["ip"], ip)
        else:
            db.execute(f"UPDATE equipment SET {', '.join(sets)} WHERE id = %s", (*params, row["id"]))
    except pg_errors.UniqueViolation:       # IP já usado por outro equipamento da loja: mantém o antigo (vira conflito de IP)
        db.execute(f"UPDATE equipment SET {', '.join(sets)} WHERE id = %s", (*params, row["id"]))
    return collect


def _version_changed(row: dict, version: str | None) -> None:
    """Agente com outra versão (atualizado remotamente ou reinstalado): fica no histórico; em dia, o pedido de atualização é atendido."""
    if version and row.get("agent_version") and version != row["agent_version"]:
        db.execute("INSERT INTO equipment_events(equipment_id, store_id, event_type, detail) VALUES (%s,%s,'agent_updated',%s)",
                   (row["id"], row["store_id"], f"Agente {row['agent_version']} -> {version}"))
    if row.get("agent_update_requested") and agent_update.state(version) == "current":
        db.execute("UPDATE equipment SET agent_update_requested = FALSE WHERE id = %s", (row["id"],))
        row["agent_update_requested"] = False


def ip_range(ip: str | None) -> str | None:
    """Faixa da loja = os três primeiros números do IP (cada loja tem a sua: 192.168.20.x)."""
    return ip.rsplit(".", 1)[0] if ip and ip.count(".") == 3 else None


def store_for_range(prefix: str) -> dict | None:
    """Loja dona da faixa: a do roteador/UTM nessa faixa, a que tem a faixa cadastrada num roteador (faixas extras)
    ou, sem nenhum dos dois, a que tem mais equipamentos nela."""
    like = prefix + ".%"                   # só dígitos e pontos: nada a escapar no LIKE
    store = db.fetchone("SELECT id, code, name FROM stores WHERE active AND router_ip LIKE %s ORDER BY id LIMIT 1", (like,))
    store = store or db.fetchone("""SELECT s.id, s.code, s.name FROM router_ranges rr JOIN equipment r ON r.id = rr.router_id
                                      JOIN stores s ON s.id = r.store_id
                                     WHERE s.active AND %s::inet <<= rr.cidr ORDER BY masklen(rr.cidr) DESC LIMIT 1""", (prefix + ".1",))
    return store or db.fetchone("""SELECT s.id, s.code, s.name FROM equipment e JOIN stores s ON s.id = e.store_id
                                    WHERE host(e.ip_address) LIKE %s GROUP BY s.id ORDER BY count(*) DESC LIMIT 1""", (like,))


def _ip_changed(row: dict, old: str, new: str) -> None:
    """Registra a troca de IP diferenciando: mesma faixa da loja (só o final muda) x faixa de outra loja (alerta)."""
    old_range, new_range = ip_range(old), ip_range(new)
    if old_range == new_range:
        db.execute("INSERT INTO equipment_events(equipment_id, store_id, event_type, detail) VALUES (%s,%s,'ip_changed',%s)",
                   (row["id"], row["store_id"], f"{old} -> {new} (mesma faixa {new_range}.x)"))
        return
    owner = store_for_range(new_range) if new_range else None
    where = (f"faixa da loja {owner['code']} - {owner['name']}" if owner else f"faixa {new_range}.x, sem loja conhecida") if new_range else "outra faixa"
    db.execute("INSERT INTO equipment_events(equipment_id, store_id, event_type, detail) VALUES (%s,%s,'ip_range_changed',%s)",
               (row["id"], row["store_id"], f"{old} -> {new} ({where})"))
    if row["adoption_status"] == "adopted" and not (owner and owner["id"] == row["store_id"]):
        alerts.raise_alert("ip_range_changed",
                           f"{row['hostname']} mudou de faixa de IP: {old} -> {new} ({where}). Confira se o equipamento mudou de loja.",
                           "warning", row["id"], row["store_id"], dedupe_key=f"iprange:{row['id']}:{new}")
