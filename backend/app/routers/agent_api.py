"""Alternativa HTTP ao SNTP (para redes que só liberam web). Mesmo formato assinado do pacote SNTP.
Também entrega a versão nova do agente (atualização remota, ver agent_update.py)."""
from fastapi import APIRouter, Header, Request
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from .. import agent_ingest, agent_update, software
from ..deps import err

router = APIRouter(prefix="/api/agent", tags=["Agente (máquinas)"])


def _verified(body: bytes, signature: str, limit: int = 4096) -> dict:
    if len(body) > limit:
        raise err(413, "too_large", "Pacote grande demais.")
    try:
        return agent_ingest.verify_and_parse(body, bytes.fromhex(signature))
    except (agent_ingest.AgentAuthError, ValueError) as exc:
        raise err(401, "agent_auth_failed", f"Agente não autorizado: {exc}")


@router.post("/report", summary="Telemetria do agente via HTTP. Corpo = JSON; cabeçalho X-Agent-Signature = HMAC-SHA256 hex do corpo")
async def report(request: Request, x_agent_signature: str = Header(...)):
    payload = _verified(await request.body(), x_agent_signature)
    try:
        return agent_ingest.ingest(payload, request.state.ip)
    except agent_ingest.AgentAuthError as exc:
        raise err(401, "agent_auth_failed", f"Agente não autorizado: {exc}")


@router.post("/software", summary="Lista de programas instalados (agente 1.7.0+). Corpo assinado como no reporte: {agent_id, items: [{n, v, p}], ts, nonce}")
async def report_software(request: Request, x_agent_signature: str = Header(...)):
    payload = _verified(await request.body(), x_agent_signature, software.MAX_BODY_BYTES)
    return await run_in_threadpool(software.save, str(payload.get("agent_id", "")), payload.get("items"))


@router.post("/update", summary="Agente baixa a versão nova (corpo assinado como no reporte). Resposta = parque_agent.py, "
                                "com X-Agent-Signature = HMAC-SHA256 do arquivo e X-Agent-Version")
async def download_update(request: Request, x_agent_signature: str = Header(...)):
    payload = _verified(await request.body(), x_agent_signature)
    if not agent_ingest.AGENT_ID_RE.match(str(payload.get("agent_id", ""))):
        raise err(401, "agent_auth_failed", "Agente não autorizado: agent_id inválido")
    cur = agent_update.current()
    if not cur:
        raise err(404, "not_found", "Arquivo do agente não encontrado no servidor.")
    return Response(cur["data"], media_type="text/x-python",
                    headers={"X-Agent-Signature": agent_ingest.sign(cur["data"]).hex(), "X-Agent-Version": cur["version"],
                             "Cache-Control": "no-store"})
