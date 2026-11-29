"""Programas instalados: o agente 1.7.0+ manda a lista completa (HTTP, grande demais para o pacote SNTP) a cada coleta.
A tabela guarda o estado atual; o que entrou ou saiu desde a coleta anterior fica no histórico do equipamento."""
from psycopg2.extras import execute_values

from . import db
from .deps import err
from .realtime import hub

MAX_BODY_BYTES = 2_000_000
MAX_ITEMS = 6000


def _clean(items) -> dict[tuple[str, str], str | None]:
    out: dict[tuple[str, str], str | None] = {}
    for it in (items if isinstance(items, list) else [])[:MAX_ITEMS]:
        if not isinstance(it, dict):
            continue
        name = str(it.get("n") or "").strip()[:200]
        if name:
            out[(name, str(it.get("v") or "").strip()[:80])] = str(it.get("p") or "").strip()[:120] or None
    return out


def save(agent_id: str, items) -> dict:
    programs = _clean(items)
    if not programs:                         # lista vazia é falha de coleta, não uma máquina sem programas
        raise err(422, "empty_list", "Lista de programas vazia.")
    eq = db.fetchone("SELECT id, store_id, software_at FROM equipment WHERE agent_id = %s", (agent_id,))
    if not eq:
        raise err(404, "not_found", "Agente sem cadastro.")
    with db.transaction() as cur:
        cur.execute("SELECT name, version FROM equipment_software WHERE equipment_id = %s", (eq["id"],))
        before = {(r["name"], r["version"]) for r in cur.fetchall()}
        removed, added = before - programs.keys(), programs.keys() - before
        if removed:
            cur.execute("DELETE FROM equipment_software WHERE equipment_id = %s AND (name, version) IN %s", (eq["id"], tuple(removed)))
        execute_values(cur, """INSERT INTO equipment_software(equipment_id, name, version, publisher) VALUES %s
                               ON CONFLICT (equipment_id, name, version) DO UPDATE SET publisher = EXCLUDED.publisher, last_seen = now()""",
                       [(eq["id"], name, version, publisher) for (name, version), publisher in programs.items()])
        cur.execute("UPDATE equipment SET software_at = now() WHERE id = %s", (eq["id"],))
        if eq["software_at"] and (added or removed):
            parts = []
            if added:
                parts.append("Instalados: " + ", ".join(f"{n} {v}".strip() for n, v in sorted(added)))
            if removed:
                parts.append("Removidos: " + ", ".join(f"{n} {v}".strip() for n, v in sorted(removed)))
            cur.execute("INSERT INTO equipment_events(equipment_id, store_id, event_type, detail) VALUES (%s,%s,'software_changed',%s)",
                        (eq["id"], eq["store_id"], "; ".join(parts)[:1000]))
    hub.notify()
    return {"ok": True, "total": len(programs), "added": len(added), "removed": len(removed)}
