"""Monitoramento: ping (ICMP) de equipamentos e roteadores das lojas, controle de queda/volta e alertas."""
import ipaddress
import logging
import re
import shutil
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from . import alerts, db
from .config import settings
from .realtime import hub

log = logging.getLogger("parque.monitor")
_fail_counts: dict[str, int] = {}
_stop = threading.Event()
_PING = shutil.which("ping")
PATIENT_WAIT_S = 2        # 2ª tentativa: espera por resposta de cada pacote
PATIENT_DEADLINE_S = 5    # 2ª tentativa: tempo total máximo


def ping_host(ip: str, timeout_s: int = 1, patient: bool = True) -> tuple[bool, float | None]:
    """Ping ICMP. Se a 1ª tentativa (rápida) falhar e `patient`, tenta de novo com 3 pacotes e mais
    tempo de espera: celulares/notebooks em economia de energia (ex.: faixa DHCP/Wi-Fi) demoram a
    acordar e respondem com centenas de ms, perdendo o 1º pacote e às vezes também a resolução ARP."""
    try:
        ipaddress.ip_address(ip)          # nunca passa texto livre ao subprocess
    except ValueError:
        return False, None
    if not _PING:
        log.warning("Comando 'ping' não encontrado no sistema (instale iputils-ping)")
        return False, None
    attempts = [["-c", "1", "-W", str(timeout_s)]]
    if patient:
        attempts.append(["-c", "3", "-i", "0.5", "-W", str(PATIENT_WAIT_S), "-w", str(PATIENT_DEADLINE_S)])
    for args in attempts:
        try:
            out = subprocess.run([_PING, *args, ip], capture_output=True, text=True, timeout=PATIENT_DEADLINE_S + 3)
        except (subprocess.TimeoutExpired, OSError):
            continue
        if out.returncode == 0:
            m = re.search(r"time[=<]([\d.]+)\s*ms", out.stdout)
            return True, (float(m.group(1)) if m else None)
    return False, None


def _fails(key: str, ok: bool) -> int:
    _fail_counts[key] = 0 if ok else _fail_counts.get(key, 0) + 1
    return _fail_counts[key]


# ---------------------------------------------------------------- equipamentos
def apply_equipment_result(eq: dict, ok: bool, latency: float | None, source: str = "icmp") -> dict | None:
    """Atualiza o estado. Devolve um dict quando houve queda confirmada (para alertar)."""
    fails = _fails(f"eq:{eq['id']}", ok)
    old = eq["status"]
    if ok:
        db.execute("""UPDATE equipment SET status = 'online', latency_ms = COALESCE(%s, latency_ms), last_seen = now(),
                      last_status_change = CASE WHEN status <> 'online' THEN now() ELSE last_status_change END WHERE id = %s""", (latency, eq["id"]))
        if old != "online":
            db.execute("INSERT INTO equipment_events(equipment_id, store_id, event_type, detail) VALUES (%s,%s,'online',%s)", (eq["id"], eq["store_id"], source))
            if old in ("offline", "inactive"):
                _recovered(eq)
        return None
    if fails < settings.OFFLINE_CONFIRM_CHECKS or old in ("offline", "inactive"):   # inativo não volta a gerar alerta de queda
        return None
    db.execute("UPDATE equipment SET status = 'offline', latency_ms = NULL, last_status_change = now() WHERE id = %s", (eq["id"],))
    db.execute("INSERT INTO equipment_events(equipment_id, store_id, event_type, detail) VALUES (%s,%s,'offline',%s)", (eq["id"], eq["store_id"], source))
    return {"eq": eq, "was": old}


def _recovered(eq: dict) -> None:
    had_alert = db.fetchone("SELECT 1 FROM alerts WHERE kind IN ('offline','inactive') AND equipment_id = %s AND created_at > now() - interval '30 days'", (eq["id"],))
    if had_alert:
        alerts.raise_alert("recovered", f"{eq['hostname']} ({eq.get('ip') or 's/ IP'}) voltou a ficar online.", "info",
                           eq["id"], eq["store_id"], dedupe_key=f"recovered:{eq['id']}")


def recurrent_check(eq_id: int, store_id: int | None, hostname: str, event_type: str = "offline") -> None:
    n = db.fetchone("SELECT count(*) AS n FROM equipment_events WHERE equipment_id = %s AND event_type = %s AND created_at > now() - make_interval(mins => %s)",
                    (eq_id, event_type, settings.RECURRENT_WINDOW_MIN))["n"]
    if n >= settings.RECURRENT_EVENTS:
        label = "quedas" if event_type == "offline" else "erros"
        alerts.raise_alert("recurrent" if event_type == "offline" else "agent_error",
                           f"{hostname}: {n} {label} nos últimos {settings.RECURRENT_WINDOW_MIN} minutos (falha recorrente).", "critical",
                           eq_id, store_id, dedupe_key=f"recurrent:{event_type}:{eq_id}")


def process_down_events(downs: list[dict], offline_stores: set[int]) -> None:
    """Gera alertas de queda sem inundar: só alerta quem estava online, agrupa se forem muitos."""
    real = [d for d in downs if d["was"] == "online" and d["eq"]["store_id"] not in offline_stores]
    for d in downs:
        recurrent_check(d["eq"]["id"], d["eq"]["store_id"], d["eq"]["hostname"])
    if len(real) > 5:
        by_store: dict = {}
        for d in real:
            by_store.setdefault(d["eq"]["store_name"] or "sem loja", []).append(d["eq"]["hostname"])
        for store, names in by_store.items():
            alerts.raise_alert("offline", f"{len(names)} equipamentos ficaram offline em {store}: " + ", ".join(names[:8]) + ("..." if len(names) > 8 else ""),
                               "critical", dedupe_key=f"offline-group:{store}")
        return
    for d in real:
        eq = d["eq"]
        alerts.raise_alert("offline", f"{eq['hostname']} ({eq.get('ip') or 's/ IP'}) ficou OFFLINE" + (f" na {eq['store_name']}" if eq.get("store_name") else "") + ".",
                           "warning", eq["id"], eq["store_id"], dedupe_key=f"offline:{eq['id']}")


def promote_stale_to_inactive() -> None:
    """Equipamento offline sem interrupção por mais de INACTIVE_AFTER_DAYS dias vira
    'inactive' (cinza no mapa) e gera alerta uma única vez."""
    rows = db.fetchall("""UPDATE equipment SET status = 'inactive', latency_ms = NULL, last_status_change = now()
                           WHERE adoption_status = 'adopted' AND status = 'offline'
                             AND last_status_change IS NOT NULL
                             AND last_status_change < now() - make_interval(days => %s)
                          RETURNING id, hostname, store_id""", (settings.INACTIVE_AFTER_DAYS,))
    for r in rows:
        db.execute("INSERT INTO equipment_events(equipment_id, store_id, event_type, detail) VALUES (%s,%s,'inactive',%s)",
                   (r["id"], r["store_id"], f"offline por mais de {settings.INACTIVE_AFTER_DAYS} dias"))
        alerts.raise_alert("inactive",
                           f"{r['hostname']} está offline há mais de {settings.INACTIVE_AFTER_DAYS} dias e foi marcado como INATIVO.",
                           "warning", r["id"], r["store_id"], dedupe_key=f"inactive:{r['id']}")
    if rows:
        log.info("%s equipamento(s) promovido(s) a inativo", len(rows))


# ---------------------------------------------------------------- lojas (roteador/UTM)
def check_stores() -> set[int]:
    offline: set[int] = set()
    stores = db.fetchall("SELECT id, code, name, router_ip, router_status FROM stores WHERE active AND router_ip IS NOT NULL")
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda s: (s, ping_host(s["router_ip"])), stores))
    for s, (ok, latency) in results:
        fails = _fails(f"store:{s['id']}", ok)
        if ok:
            db.execute("UPDATE stores SET router_status = 'online', router_latency_ms = %s, router_last_seen = now() WHERE id = %s", (latency, s["id"]))
            if s["router_status"] == "offline":
                alerts.raise_alert("recovered", f"Loja {s['code']} - {s['name']}: roteador/UTM {s['router_ip']} voltou a responder.", "info",
                                   store_id=s["id"], dedupe_key=f"store-recovered:{s['id']}")
        elif fails >= settings.OFFLINE_CONFIRM_CHECKS:
            offline.add(s["id"])
            if s["router_status"] != "offline":
                db.execute("UPDATE stores SET router_status = 'offline', router_latency_ms = NULL WHERE id = %s", (s["id"],))
                if s["router_status"] == "online":
                    alerts.raise_alert("store_offline", f"Loja {s['code']} - {s['name']} SEM COMUNICAÇÃO: roteador/UTM {s['router_ip']} não responde.", "critical",
                                       store_id=s["id"], dedupe_key=f"store-offline:{s['id']}")
    return offline


# ---------------------------------------------------------------- ciclo principal
def run_cycle() -> None:
    promote_stale_to_inactive()
    offline_stores = check_stores() if settings.MONITOR_ICMP else set()
    rows = db.fetchall("""SELECT e.id, e.hostname, e.store_id, s.name AS store_name, host(e.ip_address) AS ip, e.status, e.agent_id,
                                 e.agent_interval_s, e.last_seen, now() AS db_now
                            FROM equipment e LEFT JOIN stores s ON s.id = e.store_id
                           WHERE e.adoption_status = 'adopted'""")
    downs, targets = [], []
    for eq in rows:
        interval = eq["agent_interval_s"] or settings.AGENT_DEFAULT_INTERVAL_S
        agent_fresh = bool(eq["agent_id"] and eq["last_seen"] and (eq["db_now"] - eq["last_seen"]).total_seconds() < interval * 3)
        if agent_fresh:
            _fails(f"eq:{eq['id']}", True)      # o próprio agente é a prova de vida
            continue
        if settings.MONITOR_ICMP and eq["ip"]:
            targets.append(eq)
        elif eq["agent_id"] and eq["status"] == "online":       # agente parou de reportar e não há ICMP
            d = apply_equipment_result(eq, False, None, "agent-silent")
            if d:
                downs.append(d)
    if targets:
        with ThreadPoolExecutor(max_workers=16) as pool:
            results = list(pool.map(lambda e: (e, ping_host(e["ip"])), targets))
        for eq, (ok, latency) in results:
            d = apply_equipment_result(eq, ok, latency)
            if d:
                downs.append(d)
    if downs:
        process_down_events(downs, offline_stores)
    hub.notify()


def _loop() -> None:
    log.info("Monitor iniciado (intervalo %ss, ICMP=%s)", settings.MONITOR_INTERVAL_S, settings.MONITOR_ICMP)
    while not _stop.wait(settings.MONITOR_INTERVAL_S):
        try:
            run_cycle()
        except Exception:
            log.exception("Erro no ciclo de monitoramento")


def start() -> None:
    threading.Thread(target=_loop, daemon=True, name="monitor").start()


def stop() -> None:
    _stop.set()
