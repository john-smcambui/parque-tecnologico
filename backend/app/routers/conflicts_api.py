"""Conflitos de dados (agente x cadastro) e pedido de coleta de hardware."""
from fastapi import APIRouter, Depends, Query, Request

from .. import agent_update, audit, conflicts, db
from ..deps import equipment_editor, err, ready_user
from ..realtime import hub

router = APIRouter(prefix="/api", tags=["Conflitos de dados e coleta de hardware"])


@router.get("/conflicts", summary="Conflitos: agente com o mesmo nome/IP de outro cadastro e dados diferentes")
def list_conflicts(open_only: bool = Query(True), limit: int = Query(200, ge=1, le=500), user: dict = Depends(ready_user)):
    return conflicts.list_conflicts(open_only, limit)


@router.get("/conflicts/count", summary="Quantidade de conflitos em aberto (faixa de atenção das telas)")
def count(user: dict = Depends(ready_user)):
    return {"open": conflicts.open_count()}


def _open_conflict(conflict_id: int) -> dict:
    c = conflicts.get(conflict_id)
    if not c:
        raise err(404, "not_found", "Conflito não encontrado.")
    if c["resolved_at"]:
        raise err(409, "already_resolved", "Este conflito já foi resolvido.")
    return c


@router.post("/conflicts/{conflict_id}/ignore", summary="São máquinas diferentes: para de avisar (volta se as diferenças mudarem)")
def ignore(conflict_id: int, request: Request, user: dict = Depends(equipment_editor)):
    c = _open_conflict(conflict_id)
    conflicts.ignore(conflict_id, user["id"])
    audit.record(request, user, "conflict_ignored", "equipment", c["equipment_id"], {"conflict": conflict_id, "other_id": c["other_id"]})
    hub.notify()
    return {"ok": True}


@router.post("/conflicts/{conflict_id}/merge", summary="É a mesma máquina: liga o agente ao cadastro existente e apaga o descoberto pelo agente")
def merge(conflict_id: int, request: Request, user: dict = Depends(equipment_editor)):
    c = _open_conflict(conflict_id)
    try:
        kept = conflicts.merge(c, user)
    except ValueError as exc:
        raise err(409, "cannot_merge", f"Não dá para unificar: {exc}.")
    audit.record(request, user, "conflict_merged", "equipment", kept,
                 {"conflict": conflict_id, "removed_id": c["equipment_id"], "differences": c["differences"]})
    hub.notify()
    return {"ok": True, "equipment_id": kept}


@router.post("/equipment/{equipment_id}/collect", summary="Pede ao agente uma nova coleta de hardware no próximo reporte")
def collect_now(equipment_id: int, request: Request, user: dict = Depends(equipment_editor)):
    row = db.fetchone("SELECT hostname, agent_id, agent_interval_s FROM equipment WHERE id = %s", (equipment_id,))
    if not row:
        raise err(404, "not_found", "Equipamento não encontrado.")
    if not row["agent_id"]:
        raise err(422, "no_agent", "Este equipamento não tem o agente instalado: a coleta de hardware é feita pelo agente.")
    db.execute("UPDATE equipment SET inventory_requested = TRUE WHERE id = %s", (equipment_id,))
    audit.record(request, user, "inventory_requested", "equipment", equipment_id, {"hostname": row["hostname"]})
    return {"ok": True, "interval_s": row["agent_interval_s"]}


@router.post("/equipment/{equipment_id}/agent-update", summary="Pede ao agente (1.5.0+) que se atualize para a versão do servidor no próximo reporte")
def agent_update_now(equipment_id: int, request: Request, user: dict = Depends(equipment_editor)):
    row = db.fetchone("SELECT hostname, agent_id, agent_version, agent_interval_s FROM equipment WHERE id = %s", (equipment_id,))
    if not row:
        raise err(404, "not_found", "Equipamento não encontrado.")
    if not row["agent_id"]:
        raise err(422, "no_agent", "Este equipamento não tem o agente instalado.")
    st = agent_update.state(row["agent_version"])
    if st == "current":
        raise err(409, "up_to_date", f"O agente já está na versão do servidor ({row['agent_version']}).")
    if st == "manual":
        raise err(422, "manual_update", f"O agente {row['agent_version']} é anterior à {'.'.join(map(str, agent_update.MIN_SELF_UPDATE))} "
                                        "e não sabe se atualizar: reinstale uma vez com o instalador novo (a configuração é mantida).")
    db.execute("UPDATE equipment SET agent_update_requested = TRUE WHERE id = %s", (equipment_id,))
    audit.record(request, user, "agent_update_requested", "equipment", equipment_id,
                 {"hostname": row["hostname"], "from": row["agent_version"], "to": (agent_update.current() or {}).get("version")})
    return {"ok": True, "interval_s": row["agent_interval_s"]}
