"""Conflitos de dados entre o que o agente informa e o que está cadastrado.

Quando um agente reporta com o mesmo nome e/ou IP de OUTRO equipamento cadastrado e os dados não batem
(MAC, IP, nome, hardware ou outro agente), abre-se um conflito. Enquanto ele estiver em aberto, cada
reporte do agente reforça o aviso: alerta "data_conflict" repetido a cada CONFLICT_ALERT_REPEAT_MIN
minutos (e-mail/WhatsApp) e faixa de atenção em todas as telas. O conflito termina quando:
  - os dados passam a bater (alguém corrigiu o cadastro)       -> resolução "auto"
  - o usuário unifica os cadastros (é a mesma máquina)         -> "merged"
  - o usuário ignora (são máquinas diferentes)                 -> "ignored" (volta se as diferenças mudarem)
"""
import hashlib
import json
import re

from . import alerts, db
from .config import settings

# campo do equipamento, nome no pacote do agente, rótulo na tela
HW_FIELDS = (("os_name", "os", "Sistema"), ("cpu", "cpu", "Processador"), ("ram", "ram", "Memória RAM"), ("storage_size", "disk", "Disco"))
MATCH_LABELS = {"hostname": "o mesmo nome", "ip": "o mesmo IP", "hostname_ip": "o mesmo nome e IP"}


def same(a, b) -> bool:
    """Compara textos de inventário sem ligar para espaços e maiúsculas ("8GB" = "8 gb")."""
    norm = lambda v: re.sub(r"\s+", "", str(v)).lower()
    return norm(a) == norm(b)


def _fingerprint(match_on: str, differences: list[dict]) -> str:
    raw = json.dumps([match_on] + [[d["field"], d["agent"], d["registered"]] for d in differences], ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def _differences(agent: dict, other: dict, match_on: str) -> list[dict]:
    diffs = []

    def add(field, label, agent_value, registered_value):
        diffs.append({"field": field, "label": label, "agent": agent_value, "registered": registered_value})

    if match_on == "ip" and agent["hostname"] and other["hostname"] and not same(agent["hostname"], other["hostname"]):
        add("hostname", "Nome", agent["hostname"], other["hostname"])
    if match_on == "hostname" and agent["ip"] and other["ip"] and agent["ip"] != other["ip"]:
        add("ip", "IP", agent["ip"], other["ip"])
    if agent["mac"] and other["mac_address"] and agent["mac"] != other["mac_address"]:
        add("mac", "MAC", agent["mac"], other["mac_address"])
    for col, _key, label in HW_FIELDS:
        if agent.get(col) and other.get(col) and not same(agent[col], other[col]):
            add(col, label, agent[col], other[col])
    if other["agent_id"]:
        add("agent", "Agente", agent["agent_id"], other["agent_id"])
    return diffs


def check(row_id: int, store_id: int | None, agent: dict) -> None:
    """Procura cadastros com o mesmo nome/IP do agente; abre, atualiza ou encerra os conflitos deste equipamento.

    agent = {"agent_id", "hostname", "ip", "mac", "os_name", "cpu", "ram", "storage_size"} (o que o agente informou).
    IP igual só conta na mesma loja (lojas diferentes podem usar a mesma faixa de IPs internos) ou sem loja definida.
    """
    conds, params = ["lower(e.hostname) = lower(%s)"], [agent["hostname"]]
    if agent["ip"]:
        conds.append("(e.ip_address = %s::inet AND (%s::bigint IS NULL OR e.store_id IS NULL OR e.store_id = %s))")
        params += [agent["ip"], store_id, store_id]
    others = db.fetchall(f"""SELECT e.id, e.hostname, host(e.ip_address) AS ip, e.mac_address, e.os_name, e.cpu, e.ram, e.storage_size,
                                    e.agent_id, e.store_id, s.code AS store_code, s.name AS store_name
                               FROM equipment e LEFT JOIN stores s ON s.id = e.store_id
                              WHERE e.id <> %s AND ({' OR '.join(conds)})""", (row_id, *params))
    found: set[int] = set()
    for other in others:
        by_name = same(other["hostname"], agent["hostname"])
        by_ip = bool(agent["ip"] and other["ip"] == agent["ip"] and (store_id is None or other["store_id"] in (None, store_id)))
        match_on = "hostname_ip" if by_name and by_ip else ("hostname" if by_name else "ip")
        diffs = _differences(agent, other, match_on)
        fp = _fingerprint(match_on, diffs)
        if db.fetchone("SELECT 1 FROM equipment_conflicts WHERE equipment_id = %s AND other_id = %s AND resolution = 'ignored' AND fingerprint = %s",
                       (row_id, other["id"], fp)):
            continue                                   # o usuário já disse que são máquinas diferentes (e nada mudou)
        found.add(other["id"])
        conflict = db.fetchone("""UPDATE equipment_conflicts SET match_on = %s, differences = %s, fingerprint = %s,
                                         occurrences = occurrences + 1, last_seen = now()
                                   WHERE equipment_id = %s AND other_id = %s AND resolved_at IS NULL RETURNING id""",
                               (match_on, db.jsonb(diffs), fp, row_id, other["id"]))
        if not conflict:
            conflict = db.fetchone("""INSERT INTO equipment_conflicts(equipment_id, other_id, match_on, differences, fingerprint)
                                      VALUES (%s,%s,%s,%s,%s)
                                      ON CONFLICT (equipment_id, other_id) WHERE resolved_at IS NULL DO UPDATE SET last_seen = now()
                                      RETURNING id""", (row_id, other["id"], match_on, db.jsonb(diffs), fp))
            db.execute("INSERT INTO equipment_events(equipment_id, store_id, event_type, detail) VALUES (%s,%s,'conflict',%s)",
                       (row_id, other["store_id"], f"Mesmo {'nome' if by_name else 'IP'} do cadastro #{other['id']} ({other['hostname']})"))
        _warn(conflict["id"], row_id, agent, other, match_on, diffs)
    # conflitos deste equipamento que não aparecem mais: os dados passaram a bater (ou o outro cadastro mudou)
    db.execute("""UPDATE equipment_conflicts SET resolved_at = now(), resolution = 'auto'
                   WHERE equipment_id = %s AND resolved_at IS NULL AND NOT (other_id = ANY(%s))""", (row_id, list(found)))


def _warn(conflict_id: int, row_id: int, agent: dict, other: dict, match_on: str, diffs: list[dict]) -> None:
    where = f" (loja {other['store_code']})" if other.get("store_code") else ""
    if diffs:
        detail = "; ".join(f"{d['label']}: agente {d['agent']} x cadastro {d['registered']}" for d in diffs)
        text = f"não batem — {detail}"
    else:
        text = "com os mesmos dados: possível cadastro duplicado"
    message = (f"Conflito de dados: o agente de {agent['hostname']} ({agent['ip'] or 'sem IP'}) tem {MATCH_LABELS[match_on]} "
               f"do equipamento cadastrado \"{other['hostname']}\"{where}, {text}. Resolva em Equipamentos → Divergência.")
    alerts.raise_alert("data_conflict", message[:1000], "warning", row_id, other["store_id"],
                       dedupe_key=f"conflict:{conflict_id}", cooldown_min=settings.CONFLICT_ALERT_REPEAT_MIN)


# ---------------------------------------------------------------- consulta e resolução (tela)
_EQ_COLS = """id, hostname, host(ip_address) AS ip, mac_address, kind, os_name, cpu, ram, storage_size, agent_id, agent_version,
              adoption_status, status, store_id, owner_name, last_seen, inventory_at"""
_EQ_LIST = """SELECT e.id, e.hostname, host(e.ip_address) AS ip, e.mac_address, e.kind, e.os_name, e.cpu, e.ram, e.storage_size,
                     e.agent_id, e.agent_version, e.adoption_status, e.status, e.store_id, e.owner_name, e.last_seen, e.inventory_at,
                     s.code AS store_code, s.name AS store_name
                FROM equipment e LEFT JOIN stores s ON s.id = e.store_id WHERE e.id = ANY(%s)"""


def open_count() -> int:
    return db.fetchone("SELECT count(*) AS n FROM equipment_conflicts WHERE resolved_at IS NULL")["n"]


def list_conflicts(open_only: bool = True, limit: int = 200) -> list[dict]:
    rows = db.fetchall(f"""SELECT c.id, c.equipment_id, c.other_id, c.match_on, c.differences, c.occurrences, c.first_seen, c.last_seen,
                                  c.resolved_at, c.resolution, u.full_name AS resolved_by_name
                             FROM equipment_conflicts c LEFT JOIN users u ON u.id = c.resolved_by
                            {'WHERE c.resolved_at IS NULL' if open_only else ''}
                            ORDER BY c.resolved_at IS NULL DESC, c.last_seen DESC LIMIT %s""", (limit,))
    ids = {r["equipment_id"] for r in rows} | {r["other_id"] for r in rows}
    eqs = {e["id"]: e for e in db.fetchall(_EQ_LIST, (list(ids),))} if ids else {}
    for r in rows:
        r["agent_equipment"] = eqs.get(r["equipment_id"])
        r["registered_equipment"] = eqs.get(r["other_id"])
        r["can_merge"] = can_merge(r["agent_equipment"], r["registered_equipment"]) is None
    return rows


def can_merge(agent_eq: dict | None, other: dict | None) -> str | None:
    """Motivo pelo qual não dá para unificar (texto) ou None se pode."""
    if not agent_eq or not other:
        return "um dos equipamentos não existe mais"
    if agent_eq["adoption_status"] != "pending":
        return "o equipamento do agente já foi adotado: corrija ou exclua o cadastro repetido em Equipamentos"
    if other["agent_id"]:
        return "o outro cadastro já tem um agente próprio (são duas máquinas com o mesmo nome/IP)"
    return None


def get(conflict_id: int) -> dict | None:
    return db.fetchone("SELECT * FROM equipment_conflicts WHERE id = %s", (conflict_id,))


def ignore(conflict_id: int, user_id: int) -> bool:
    return bool(db.execute("UPDATE equipment_conflicts SET resolved_at = now(), resolved_by = %s, resolution = 'ignored' WHERE id = %s AND resolved_at IS NULL",
                           (user_id, conflict_id)))


def merge(conflict: dict, user: dict) -> int:
    """É a mesma máquina: o agente passa para o cadastro existente (que mantém loja, setor, dono...) e o
    equipamento "descoberto pelo agente" (pendente) é apagado. Devolve o id do cadastro que ficou."""
    with db.transaction() as cur:
        cur.execute(f"SELECT {_EQ_COLS} FROM equipment WHERE id = %s FOR UPDATE", (conflict["equipment_id"],))
        agent_eq = cur.fetchone()
        cur.execute(f"SELECT {_EQ_COLS} FROM equipment WHERE id = %s FOR UPDATE", (conflict["other_id"],))
        other = cur.fetchone()
        why = can_merge(agent_eq, other)
        if why:
            raise ValueError(why)
        cur.execute("DELETE FROM equipment WHERE id = %s", (agent_eq["id"],))     # libera agent_id e IP (únicos)
        cur.execute("""UPDATE equipment SET agent_id = %s, agent_version = %s, mac_address = COALESCE(%s, mac_address),
                              os_name = COALESCE(%s, os_name), cpu = COALESCE(%s, cpu), ram = COALESCE(%s, ram),
                              storage_size = COALESCE(%s, storage_size), inventory_at = %s, last_seen = COALESCE(%s, last_seen),
                              updated_at = now()
                        WHERE id = %s""",
                    (agent_eq["agent_id"], agent_eq["agent_version"], agent_eq["mac_address"], agent_eq["os_name"], agent_eq["cpu"],
                     agent_eq["ram"], agent_eq["storage_size"], agent_eq["inventory_at"], agent_eq["last_seen"], other["id"]))
        cur.execute("INSERT INTO equipment_events(equipment_id, store_id, event_type, detail) VALUES (%s,%s,'agent_linked',%s)",
                    (other["id"], other["store_id"], f"Agente vinculado ao cadastro (conflito unificado por {user['full_name']})"))
    return other["id"]
