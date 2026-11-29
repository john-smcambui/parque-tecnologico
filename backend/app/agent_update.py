"""Atualização remota do agente: o servidor oferece a versão nova no recibo e o agente baixa o arquivo assinado.

A versão "do servidor" é o parque_agent.py do repositório (agent/, montado em AGENT_FILES_DIR). Quando um agente
1.5.0 ou mais novo reporta uma versão menor e a atualização está ligada (para todos, em Configurações → Agentes,
ou pedida só para ele na tela do equipamento), o recibo leva {"update": {"version", "sha256", "size"}}. O agente
pede o arquivo em POST /api/agent/update (corpo assinado, como o reporte) e só troca o próprio arquivo se o
SHA-256 bater com o do recibo (que já vem assinado pela AGENT_KEY).

Agentes até a 1.4.0 não têm esse código: ignoram o "update" do recibo e precisam ser reinstalados uma vez
com o instalador 1.5.0 (que mantém a configuração). Dali em diante se atualizam sozinhos."""
import hashlib
import os
import re
from pathlib import Path

from . import db

AGENT_FILE = Path(os.getenv("AGENT_FILES_DIR", "/app/agent_files")) / "parque_agent.py"
MIN_SELF_UPDATE = (1, 5, 0)          # primeira versão do agente que sabe se atualizar
_VERSION_RE = re.compile(rb'^AGENT_VERSION\s*=\s*"(\d+(?:\.\d+){1,3})"', re.M)
_cache: dict = {}


def parse_version(v) -> tuple | None:
    m = re.fullmatch(r"(\d+(?:\.\d+){0,3})", str(v or "").strip())
    return tuple(int(x) for x in m.group(1).split(".")) if m else None


def current() -> dict | None:
    """Versão, SHA-256 e conteúdo do agente oferecido (em cache por data/tamanho do arquivo)."""
    try:
        st = AGENT_FILE.stat()
    except OSError:
        return None
    key = (st.st_mtime_ns, st.st_size)
    if _cache.get("key") != key:
        data = AGENT_FILE.read_bytes()
        m = _VERSION_RE.search(data)
        _cache.clear()
        _cache.update(key=key, info={"version": m.group(1).decode(), "sha256": hashlib.sha256(data).hexdigest(),
                                     "size": len(data), "data": data} if m else None)
    return _cache["info"]


def auto_enabled() -> bool:
    row = db.fetchone("SELECT value FROM settings WHERE key = 'agent_update'")
    return bool(row and row["value"].get("auto"))


def state(version) -> str:
    """'current' (em dia), 'outdated' (se atualiza sozinho), 'manual' (anterior à 1.5: reinstalar uma vez) ou 'unknown'."""
    cur, v = current(), parse_version(version)
    if not cur or not v:
        return "unknown"
    if v >= parse_version(cur["version"]):
        return "current"
    return "outdated" if v >= MIN_SELF_UPDATE else "manual"


def offer(row: dict, version) -> dict | None:
    """O que vai no recibo: a versão nova quando este agente sabe se atualizar e a atualização está ligada para ele."""
    if state(version) != "outdated" or not (row.get("agent_update_requested") or auto_enabled()):
        return None
    cur = current()
    return {"version": cur["version"], "sha256": cur["sha256"], "size": cur["size"]}


def summary() -> dict:
    """Tela Configurações → Agentes: versão oferecida, atualização automática e os agentes por situação."""
    cur = current()
    rows = db.fetchall("""SELECT e.id, e.hostname, e.agent_version, e.agent_update_requested, e.status, e.last_seen, s.code AS store_code
                            FROM equipment e LEFT JOIN stores s ON s.id = e.store_id
                           WHERE e.agent_id IS NOT NULL ORDER BY e.hostname""")
    counts = {"current": 0, "outdated": 0, "manual": 0, "unknown": 0}
    for r in rows:
        r["update_state"] = state(r["agent_version"])
        counts[r["update_state"]] += 1
    return {"version": cur["version"] if cur else None, "sha256": cur["sha256"] if cur else None,
            "auto": auto_enabled(), "counts": counts, "agents": rows, "min_self_update": ".".join(map(str, MIN_SELF_UPDATE))}
