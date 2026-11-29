"""Visões agregadas: resumo (KPIs), grupos por loja/setor e dados do mapa topológico."""
import ipaddress

from fastapi import APIRouter, Depends

from .. import db
from ..deps import ready_user

router = APIRouter(prefix="/api", tags=["Resumo, grupos e mapa"])


@router.get("/summary", summary="KPIs gerais")
def summary(user: dict = Depends(ready_user)):
    row = db.fetchone("""SELECT COUNT(*) FILTER (WHERE adoption_status='adopted') AS total,
                                COUNT(*) FILTER (WHERE adoption_status='adopted' AND status='online') AS online,
                                COUNT(*) FILTER (WHERE adoption_status='adopted' AND status='offline') AS offline,
                                COUNT(*) FILTER (WHERE adoption_status='adopted' AND status='inactive') AS inactive,
                                COUNT(*) FILTER (WHERE adoption_status='pending') AS pending,
                                AVG(latency_ms) FILTER (WHERE adoption_status='adopted' AND status='online') AS avg_latency
                           FROM equipment""")
    by_kind = db.fetchall("SELECT kind, COUNT(*) AS total FROM equipment WHERE adoption_status='adopted' GROUP BY kind ORDER BY total DESC")
    stores = db.fetchone("""SELECT COUNT(*) FILTER (WHERE active) AS total,
                                   COUNT(*) FILTER (WHERE active AND router_status='offline') AS offline FROM stores""")
    alerts = db.fetchone("SELECT COUNT(*) AS open FROM alerts WHERE acknowledged_at IS NULL AND kind <> 'recovered' AND created_at > now() - interval '7 days'")
    conflicts = db.fetchone("SELECT COUNT(*) AS open FROM equipment_conflicts WHERE resolved_at IS NULL")
    return {**row, "by_kind": by_kind, "stores": stores, "open_alerts": alerts["open"], "open_conflicts": conflicts["open"]}


@router.get("/groups", summary="Agrupamento por unidade: lojas, setores e totais por tipo")
def groups(user: dict = Depends(ready_user)):
    stores = db.fetchall("""SELECT s.id, s.code, s.name, s.router_ip, s.router_status, s.active,
                                   COUNT(e.id) AS total,
                                   COUNT(e.id) FILTER (WHERE e.status='online') AS online,
                                   COUNT(e.id) FILTER (WHERE e.status='offline') AS offline,
                                   COUNT(e.id) FILTER (WHERE e.status='inactive') AS inactive
                              FROM stores s LEFT JOIN equipment e ON e.store_id = s.id AND e.adoption_status='adopted'
                             GROUP BY s.id ORDER BY s.active DESC, s.code""")
    kinds = db.fetchall("SELECT store_id, kind, COUNT(*) AS total FROM equipment WHERE adoption_status='adopted' AND store_id IS NOT NULL GROUP BY store_id, kind")
    sectors = db.fetchall("""SELECT e.store_id, sec.id AS sector_id, sec.name, COUNT(*) AS total FROM equipment e
                              JOIN sectors sec ON sec.id = e.sector_id WHERE e.adoption_status='adopted' AND e.store_id IS NOT NULL
                             GROUP BY e.store_id, sec.id ORDER BY sec.name""")
    for s in stores:
        s["kinds"] = {k["kind"]: k["total"] for k in kinds if k["store_id"] == s["id"]}
        s["sectors"] = [{"id": x["sector_id"], "name": x["name"], "total": x["total"]} for x in sectors if x["store_id"] == s["id"]]
    return stores


@router.get("/map", summary="Dados do mapa: loja -> roteador/UTM -> equipamentos (map_parent), faixas, setores e a intranet entre os roteadores principais")
def topology(store_id: int | None = None, user: dict = Depends(ready_user)):
    where, params = ["e.adoption_status = 'adopted'"], []
    if store_id:
        where.append("e.store_id = %s")
        params.append(store_id)
    equipment = db.fetchall(f"""SELECT e.id, e.hostname, e.kind, host(e.ip_address) AS ip_address, e.status, e.latency_ms, e.store_id, e.parent_id,
                                       e.sector_id, sec.name AS sector_name, sec.code AS sector_code, e.owner_name
                                  FROM equipment e LEFT JOIN sectors sec ON sec.id = e.sector_id WHERE {' AND '.join(where)} ORDER BY e.hostname""", params)
    stores = db.fetchall("SELECT id, code, name, router_ip, router_status, router_latency_ms FROM stores WHERE active" + (" AND id = %s" if store_id else "") + " ORDER BY code",
                         (store_id,) if store_id else ())
    # --- raiz da topologia: o roteador/UTM da loja ------------------------------
    # Regra: por loja, o roteador escolhido é o que NÃO tem pai (é a borda da rede);
    # havendo empate, o de menor id. Equipamento com parent_id explícito mantém o pai.
    router_root: dict[int, dict] = {}
    for e in equipment:
        if e["kind"] != "router" or not e["store_id"]:
            continue
        current = router_root.get(e["store_id"])
        if current is None:
            router_root[e["store_id"]] = e
            continue
        cur_has_parent = current["parent_id"] is not None
        new_has_parent = e["parent_id"] is not None
        if (cur_has_parent and not new_has_parent) or (cur_has_parent == new_has_parent and e["id"] < current["id"]):
            router_root[e["store_id"]] = e
    router_root_id = {store: r["id"] for store, r in router_root.items()}
    for e in equipment:
        if e["parent_id"] is not None:
            e["map_parent"] = e["parent_id"]          # pai definido à mão manda
        else:
            root_id = router_root_id.get(e["store_id"])
            e["map_parent"] = root_id if (root_id and e["id"] != root_id) else None

    ranges = _range_branches(equipment, router_root_id, store_id)

    # --- intranet: os roteadores/UTM principais das lojas se comunicam entre si -----
    # Um ponto por loja ativa: o roteador raiz cadastrado como equipamento; sem ele, o próprio
    # router_ip da loja (nó da loja no mapa). O status do ponto é o do ping desse roteador.
    intranet = []
    for s in stores:
        root = router_root.get(s["id"])
        if root:
            intranet.append({"store_id": s["id"], "node": root["id"], "label": root["hostname"], "status": root["status"]})
        elif s["router_ip"]:
            intranet.append({"store_id": s["id"], "node": f"store-{s['id']}", "label": s["router_ip"], "status": s["router_status"]})
    # setores (para "Agrupar por setor": uma árvore por setor, identificada pela sigla)
    sectors = db.fetchall("SELECT id, name, code FROM sectors ORDER BY COALESCE(code, name), name")
    return {"stores": stores, "equipment": equipment, "intranet": intranet, "ranges": ranges, "sectors": sectors}


def _range_branches(equipment: list[dict], router_root_id: dict[int, int], store_id: int | None) -> list[dict]:
    """Faixas de IP dos roteadores viram ramos do mapa: roteador -> faixa (-> sub-faixa) -> equipamentos da faixa.

    Quem fica num ramo: equipamento pendurado no roteador (pai definido à mão ou, sem pai, a raiz da loja)
    cujo IP está numa faixa daquele roteador; sem pai definido, vale a faixa mais específica de qualquer
    roteador da mesma loja. Equipamento pendurado à mão num servidor continua no servidor. O ramo
    é identificado por "range-<id>" em map_parent."""
    rows = db.fetchall("""SELECT rr.id, rr.router_id, rr.cidr::text AS cidr, rr.label, r.store_id
                            FROM router_ranges rr JOIN equipment r ON r.id = rr.router_id
                           WHERE r.adoption_status = 'adopted'""" + (" AND r.store_id = %s" if store_id else "") + " ORDER BY rr.cidr",
                       (store_id,) if store_id else ())
    if not rows:
        return []
    by_id = {e["id"]: e for e in equipment}
    for r in rows:
        r["net"] = ipaddress.ip_network(r["cidr"], strict=False)
    by_router: dict[int, list] = {}
    for r in rows:
        by_router.setdefault(r["router_id"], []).append(r)

    def best(candidates, ip):
        inside = [r for r in candidates if r["net"].version == ip.version and ip in r["net"]]
        return max(inside, key=lambda r: r["net"].prefixlen) if inside else None

    # sub-faixa: a faixa maior do mesmo roteador que a contém (a mais específica); senão, o próprio roteador
    for r in rows:
        bigger = [o for o in by_router[r["router_id"]] if o is not r and o["net"].version == r["net"].version
                  and r["net"].subnet_of(o["net"]) and o["net"].prefixlen < r["net"].prefixlen]
        parent = max(bigger, key=lambda o: o["net"].prefixlen) if bigger else None
        r["map_parent"] = f"range-{parent['id']}" if parent else (r["router_id"] if r["router_id"] in by_id else None)

    roots = set(router_root_id.values())
    for e in equipment:
        if not e["ip_address"] or e["id"] in roots:
            continue
        ip = ipaddress.ip_address(e["ip_address"])
        own = [r for r in rows if r["router_id"] != e["id"]]      # um roteador nunca entra no próprio ramo
        if e["parent_id"] is not None:
            parent = by_id.get(e["parent_id"])
            hit = best([r for r in own if r["router_id"] == e["parent_id"]], ip) if parent and parent["kind"] == "router" else None
        else:
            hit = best([r for r in own if r["store_id"] == e["store_id"]], ip)
        if hit:
            e["map_parent"] = f"range-{hit['id']}"
            e["range_id"] = hit["id"]
    counts: dict[int, int] = {}
    for e in equipment:
        if e.get("range_id"):
            counts[e["range_id"]] = counts.get(e["range_id"], 0) + 1
    return [{"id": r["id"], "router_id": r["router_id"], "store_id": r["store_id"], "cidr": r["cidr"], "label": r["label"],
             "map_parent": r["map_parent"], "equipment_count": counts.get(r["id"], 0)} for r in rows]
