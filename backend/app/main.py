"""Parque Tecnológico v2 - servidor FastAPI (API + gateway SNTP + monitor)."""
import logging
import logging.handlers
import os
import time
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import db, monitor, ntp_gateway
from .config import settings
from .deps import client_ip
from .ratelimit import limiter
from .realtime import hub
from .routers import agent_api, auth, catalog, conflicts_api, equipment, inventory, downloads, ops, plans, purchases, reports, settings_api, software, users, views
from .seed import ensure_admin

Path(settings.LOG_DIR).mkdir(parents=True, exist_ok=True)
handler = logging.handlers.RotatingFileHandler(os.path.join(settings.LOG_DIR, "app.log"), maxBytes=5_000_000, backupCount=5, encoding="utf-8")
handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] [%(name)s] %(message)s"))
logging.basicConfig(level=logging.INFO, handlers=[handler, logging.StreamHandler()])
log = logging.getLogger("parque.main")

app = FastAPI(title="Parque Tecnológico API", version=settings.VERSION,
             description="API do Parque Tecnológico: cadastro/adoção de equipamentos, autenticação, lojas, alertas e telemetria de agentes.")

app.add_middleware(CORSMiddleware, allow_origins=[], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    request.state.ip = client_ip(request)
    ok, wait = limiter.hit(f"ip:{request.state.ip}", settings.RATE_IP_PER_MIN, 60)
    if not ok:
        return JSONResponse(status_code=429, headers={"Retry-After": str(wait)},
                            content={"detail": {"code": "rate_limited", "message": "Muitas requisições desta rede. Aguarde alguns segundos."}})
    bid = request.cookies.get("pt_bid")
    if bid:
        ok, wait = limiter.hit(f"bid:{bid}", settings.RATE_BROWSER_PER_MIN, 60)
        if not ok:
            return JSONResponse(status_code=429, headers={"Retry-After": str(wait)},
                                content={"detail": {"code": "rate_limited", "message": "Muitas requisições deste navegador. Aguarde alguns segundos."}})
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    if not bid and request.url.path.startswith("/api/"):
        response.set_cookie("pt_bid", os.urandom(12).hex(), max_age=3600 * 24 * 365, samesite="lax",
                            secure=settings.COOKIE_SECURE, httponly=False, path="/")
    return response


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Erro não tratado em %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": {"code": "internal_error", "message": "Erro interno. Consulte os logs do servidor."}})


for r in (auth.router, users.router, catalog.router, equipment.router, inventory.router, *((purchases.router,) if settings.COMPRAS_ENABLED else ()), views.router, settings_api.router, ops.router, reports.router, downloads.router, plans.router, software.router,
          agent_api.router, conflicts_api.router):
    app.include_router(r)




@app.get("/api/health", tags=["Sistema"], summary="Verifica se a API e o banco estão de pé")
def health():
    db.fetchone("SELECT 1")
    return {"ok": True, "version": settings.VERSION}


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await hub.connect(ws)
    try:
        while True:
            await ws.receive_text()   # o cliente não precisa enviar nada; só mantemos a conexão viva
    except WebSocketDisconnect:
        pass
    finally:
        hub.disconnect(ws)


@app.on_event("startup")
def on_startup():
    db.init_pool()
    applied = db.run_migrations()
    if applied:
        log.info("Migrations aplicadas: %s", ", ".join(applied))
    ensure_admin()
    from . import sheets
    if settings.COMPRAS_ENABLED and sheets.enabled() and (n := sheets.resume_pending()):
        log.info("Planilha de compras: %s item(ns) pendentes reenviados para a fila", n)
    if settings.BACKGROUND_ENABLED:
        monitor.start()
        if settings.NTP_ENABLED:
            if not settings.AGENT_KEY:
                log.warning("AGENT_KEY vazia: o gateway SNTP vai recusar toda telemetria de agentes até você defini-la no .env")
            ntp_gateway.gateway.start()
    log.info("Parque Tecnológico v%s iniciado", settings.VERSION)


@app.on_event("shutdown")
def on_shutdown():
    monitor.stop()
    ntp_gateway.gateway.stop()
    db.close_pool()
