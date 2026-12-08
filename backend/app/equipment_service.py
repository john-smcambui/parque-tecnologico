"""Regras de negócio de equipamentos (usadas pela API, pelo agente SNTP e pelo importador legado)."""
import ipaddress
import re

from psycopg2 import errors as pg_errors

from . import db
from .deps import err

# categorias do levantamento (migração 016: "mobile" virou coletor/tablet/celular e o switch saiu do roteador)
KINDS = ("pdv", "desktop", "notebook", "server", "coletor", "tablet", "celular", "voip", "ramal", "fxs",
         "router", "switch", "unifi", "dvr", "camera", "tv", "roku", "balanca_prix3", "balanca_prix4", "balanca_prix5", "balanca_checkout", "balanca_plataforma", "etiquetadora", "printer", "peripheral")
KIND_LABELS = {"pdv": "PDV", "desktop": "Desktop", "notebook": "Laptop", "server": "Servidor",
               "coletor": "Coletor", "tablet": "Tablet", "celular": "Celular",
               "voip": "VoIP", "ramal": "Ramal", "fxs": "FXS",
               "router": "Roteador", "switch": "Switch", "unifi": "UniFi",
               "dvr": "DVR", "camera": "Câmera IP", "tv": "TV", "roku": "Roku Stick",
               "balanca_prix3": "Balança Prix 3 Fit / Plus", "balanca_prix4": "Balança Prix 4 Uno",
               "balanca_prix5": "Balança Prix 5 Plus", "balanca_checkout": "Balança de checkout (8217)",
               "balanca_plataforma": "Balança de plataforma (2099)", "etiquetadora": "Etiquetadora IT400M", "printer": "Impressora", "peripheral": "Periférico / Outro"}
# grupos do campo Tipo (ordem dos grupos e dos itens)
KIND_GROUPS = {"Computadores": ("pdv", "desktop", "notebook", "server"),
               "Móveis": ("coletor", "tablet", "celular"),
               "Telefonia": ("voip", "ramal", "fxs"),
               "Rede": ("router", "switch", "unifi"),
               "CFTV e telas": ("dvr", "camera", "tv", "roku"),
               "Balanças": ("balanca_prix3", "balanca_prix4", "balanca_prix5", "balanca_checkout", "balanca_plataforma", "etiquetadora"),
               "Impressão e outros": ("printer", "peripheral")}

# nomes usados em planilhas/importações -> tipo
KIND_ALIASES = {
    "server": "server", "servidor": "server", "desktop": "desktop", "mini-pc": "desktop", "mini pc": "desktop", "pc": "desktop",
    "notebook": "notebook", "laptop": "notebook", "coletor-android": "coletor", "coletor-windows": "coletor", "coletor": "coletor",
    "tablet": "tablet", "celular": "celular", "smartphone": "celular", "mobile": "coletor", "pdv": "pdv", "caixa": "pdv",
    "impressora": "printer", "impressoras": "printer", "printer": "printer", "roteador": "router", "router": "router",
    "switch": "switch", "ramal": "ramal", "unifi": "unifi", "access point": "unifi", "ap": "unifi",
    "tv": "tv", "televisao": "tv", "televisão": "tv", "roku": "roku", "roku stick": "roku", "roku_stick": "roku",
    "balança": "balanca_prix3", "balanca": "balanca_prix3", "prix 3": "balanca_prix3", "prix 4": "balanca_prix4",
    "prix 5": "balanca_prix5", "8217": "balanca_checkout", "2099": "balanca_plataforma", "it400m": "etiquetadora", "etiquetadora": "etiquetadora",
    # rótulos das planilhas exportadas antes da migração 016
    "pdv / caixa": "pdv", "telefone voip": "voip", "gateway fxs/fxo": "fxs", "roteador / switch": "router",
    "movel (coletor/tablet)": "coletor", "móvel (coletor/tablet)": "coletor",
    "outro": "peripheral", "periférico": "peripheral", "periferico": "peripheral", "peripheral": "peripheral",
    "camera": "camera", "câmera": "camera", "camera ip": "camera", "câmera ip": "camera", "dvr": "dvr", "nvr": "dvr",
    "voip": "voip", "telefone voip": "voip", "telefone ip": "voip", "fxs": "fxs", "fxo": "fxs", "gateway fxs": "fxs", "ata": "fxs",
}

# Tabelas de detalhe por tipo: tabela -> colunas permitidas
DETAIL_TABLES = {
    "server": ("servers", ("server_role", "virtualization", "services")),
    "desktop": ("desktops", ("form_factor", "monitor")),
    "notebook": ("notebooks", ("screen_size", "battery_health", "has_dock")),
    "coletor": ("mobile_devices", ("imei", "phone_number", "app_version")),
    "tablet": ("mobile_devices", ("imei", "phone_number", "app_version")),
    "celular": ("mobile_devices", ("imei", "phone_number", "app_version")),
    "camera": ("device_details", ("model", "serial")),
    "dvr": ("device_details", ("model", "serial", "channels")),
    "voip": ("device_details", ("model", "serial", "extension")),
    "fxs": ("device_details", ("model", "serial", "extension")),
    "ramal": ("device_details", ("model", "serial", "extension")),
    "switch": ("device_details", ("model", "serial")),
    "unifi": ("device_details", ("model", "serial")),
    "tv": ("device_details", ("model", "serial")),
    "roku": ("device_details", ("model", "serial")),
    "balanca_prix3": ("device_details", ("model", "serial")),
    "balanca_prix4": ("device_details", ("model", "serial")),
    "balanca_prix5": ("device_details", ("model", "serial")),
    "balanca_checkout": ("device_details", ("model", "serial")),
    "balanca_plataforma": ("device_details", ("model", "serial")),
    "etiquetadora": ("device_details", ("model", "serial")),
}

TEXT_FIELDS = ("hostname", "asset_tag", "mac_address", "subnet", "anydesk_id", "os_name", "cpu", "ram",
               "storage_type", "storage_size", "description", "owner_name")
PLAIN_FIELDS = TEXT_FIELDS + ("kind", "ip_address", "ip_type", "store_id", "owner_user_id", "parent_id", "vnc_port")

SELECT = """
SELECT e.id, e.kind, e.hostname, e.asset_tag, host(e.ip_address) AS ip_address, e.ip_type, e.mac_address,
       e.store_id, s.name AS store_name, s.code AS store_code, e.sector_id, sec.name AS sector_name, sec.code AS sector_code,
       e.owner_name, e.owner_user_id, e.parent_id, e.subnet, e.anydesk_id, e.vnc_port,
       e.os_name, e.cpu, e.ram, e.storage_type, e.storage_size, e.description,
       e.adoption_status, e.adopted_at, e.agent_id, e.agent_version, e.status, e.latency_ms, e.clock_offset_ms,
       e.last_seen, e.last_status_change, e.created_at, e.updated_at,
       e.inventory_at, e.inventory_interval_h, e.inventory_requested, e.agent_update_requested,
       host(e.previous_ip) AS previous_ip, e.ip_changed_at, e.software_at,
       (SELECT count(*) FROM equipment_software sw WHERE sw.equipment_id = e.id) AS software_count,
       regexp_replace(s.router_ip, '[.][0-9]+$', '') AS store_ip_range,          -- faixa da loja (192.168.20)
       (e.ip_address IS NOT NULL AND s.router_ip ~ '^[0-9.]+$'
        AND regexp_replace(host(e.ip_address), '[.][0-9]+$', '') <> regexp_replace(s.router_ip, '[.][0-9]+$', '')
        AND NOT EXISTS (SELECT 1 FROM router_ranges rr JOIN equipment r ON r.id = rr.router_id      -- faixas extras dos roteadores da loja
                         WHERE r.store_id = e.store_id AND e.ip_address <<= rr.cidr)) AS ip_outside_store,
       (SELECT count(*) FROM equipment_conflicts c
         WHERE c.resolved_at IS NULL AND (c.equipment_id = e.id OR c.other_id = e.id)) AS open_conflicts
  FROM equipment e
  LEFT JOIN stores s   ON s.id = e.store_id
  LEFT JOIN sectors sec ON sec.id = e.sector_id
"""


# ---------------------------------------------------------------- normalização
def norm_ip(value) -> str | None:
    value = (str(value).strip() if value is not None else "")
    if not value:
        return None
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        raise err(422, "invalid_ip", f"Endereço IP inválido: {value!r}")


def norm_mac(value) -> str | None:
    value = (str(value).strip() if value is not None else "")
    if not value:
        return None
    hexes = re.sub(r"[^0-9A-Fa-f]", "", value)
    if len(hexes) != 12:
        raise err(422, "invalid_mac", f"Endereço MAC inválido: {value!r}")
    return ":".join(hexes[i:i + 2] for i in range(0, 12, 2)).upper()


def norm_range(value) -> str:
    """Faixa de IP: aceita 192.168.30, 192.168.30.x, 192.168.30.0/24 ou 10.0.0.0/16 (vira a rede, ex.: 192.168.30.0/24)."""
    raw = str(value or "").strip().lower().replace(" ", "")
    if not raw:
        raise err(422, "invalid_range", "Informe a faixa de IP.")
    text = raw
    if "/" not in text:
        parts = [p for p in text.split(".") if p not in ("", "x", "*")]
        if not 1 <= len(parts) <= 4:
            raise err(422, "invalid_range", f"Faixa de IP inválida: {value!r}")
        text = ".".join(parts + ["0"] * (4 - len(parts))) + "/" + str(8 * len(parts) if len(parts) < 4 else 24)
    try:
        net = ipaddress.ip_network(text, strict=False)
    except ValueError:
        raise err(422, "invalid_range", f"Faixa de IP inválida: {value!r} (use, por exemplo, 192.168.30.0/24).")
    if net.version == 4 and not 8 <= net.prefixlen <= 30:
        raise err(422, "invalid_range", f"Faixa {net}: use uma máscara entre /8 e /30.")
    return str(net)


def clean_ranges(items) -> list[dict]:
    out, seen = [], set()
    for it in items or []:
        it = it if isinstance(it, dict) else {"cidr": it}
        cidr = norm_range(it.get("cidr"))
        if cidr in seen:
            raise err(422, "duplicate_range", f"A faixa {cidr} foi informada duas vezes.")
        seen.add(cidr)
        out.append({"cidr": cidr, "label": _text(it.get("label"), 80)})
    if len(out) > 50:
        raise err(422, "too_many_ranges", "No máximo 50 faixas por roteador.")
    return out


def save_ranges(cur, router_id: int, ranges: list[dict]) -> dict:
    """Troca as faixas do roteador pelas informadas; devolve o que entrou/saiu (para a auditoria)."""
    cur.execute("SELECT cidr::text AS cidr, label FROM router_ranges WHERE router_id = %s", (router_id,))
    before = {r["cidr"]: r["label"] for r in cur.fetchall()}
    after = {r["cidr"]: r["label"] for r in ranges}
    for cidr in before.keys() - after.keys():
        cur.execute("DELETE FROM router_ranges WHERE router_id = %s AND cidr = %s::cidr", (router_id, cidr))
    for cidr, label in after.items():
        cur.execute("""INSERT INTO router_ranges(router_id, cidr, label) VALUES (%s, %s::cidr, %s)
                       ON CONFLICT (router_id, cidr) DO UPDATE SET label = EXCLUDED.label""", (router_id, cidr, label))
    return {"added": sorted(after.keys() - before.keys()), "removed": sorted(before.keys() - after.keys())}


def _text(value, limit=200):
    if value is None:
        return None
    value = str(value).strip()
    if not value:
        return None
    if len(value) > limit:
        raise err(422, "too_long", f"Texto muito longo (máx. {limit} caracteres).")
    return value


def clean(data: dict) -> dict:
    """Valida/normaliza somente as chaves presentes em `data`."""
    out = {}
    for key in PLAIN_FIELDS:
        if key not in data:
            continue
        v = data[key]
        if key == "kind":
            if v not in KINDS:
                raise err(422, "invalid_kind", "Tipo inválido. Use: " + ", ".join(KINDS))
            out[key] = v
        elif key == "ip_address":
            out[key] = norm_ip(v)
        elif key == "mac_address":
            out[key] = norm_mac(v)
        elif key == "ip_type":
            if v not in ("fixed", "dhcp"):
                raise err(422, "invalid_ip_type", "Tipo de IP deve ser 'fixed' ou 'dhcp'.")
            out[key] = v
        elif key == "vnc_port":
            try:
                port = int(v if v not in (None, "") else 5900)
            except (TypeError, ValueError):
                raise err(422, "invalid_port", "Porta inválida.")
            if not 1 <= port <= 65535:
                raise err(422, "invalid_port", "Porta VNC deve estar entre 1 e 65535.")
            out[key] = port
        elif key in ("store_id", "owner_user_id", "parent_id"):
            out[key] = int(v) if v not in (None, "") else None
        else:
            out[key] = _text(v, 500 if key == "description" else 200)
    return out


def resolve_sector(cur, sector_id=None, sector_name=None) -> int | None:
    if sector_id:
        cur.execute("SELECT id FROM sectors WHERE id = %s", (sector_id,))
        row = cur.fetchone()
        if not row:
            raise err(422, "invalid_sector", "Setor não encontrado.")
        return row["id"]
    name = _text(sector_name, 80)
    if not name:
        return None
    cur.execute("INSERT INTO sectors(name) VALUES (%s) ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name RETURNING id", (name,))
    return cur.fetchone()["id"]


def _check_parent(cur, equipment_id, parent_id, store_id):
    if parent_id is None:
        return
    if equipment_id is not None and parent_id == equipment_id:
        raise err(422, "invalid_parent", "O equipamento não pode ser pai de si mesmo.")
    cur.execute("SELECT id, store_id, parent_id FROM equipment WHERE id = %s", (parent_id,))
    parent = cur.fetchone()
    if not parent:
        raise err(422, "invalid_parent", "Servidor de origem não encontrado.")
    if store_id and parent["store_id"] and parent["store_id"] != store_id:
        raise err(422, "invalid_parent", "O servidor de origem precisa ser da mesma loja.")
    seen = {equipment_id}
    node = parent
    while node and node["parent_id"]:                      # evita ciclos na hierarquia
        if node["parent_id"] in seen:
            raise err(422, "invalid_parent", "A hierarquia formaria um ciclo.")
        seen.add(node["id"])
        cur.execute("SELECT id, parent_id FROM equipment WHERE id = %s", (node["parent_id"],))
        node = cur.fetchone()


def _check_store(cur, store_id):
    cur.execute("SELECT active FROM stores WHERE id = %s", (store_id,))
    row = cur.fetchone()
    if not row:
        raise err(422, "invalid_store", "Loja não encontrada.")
    if not row["active"]:
        raise err(422, "invalid_store", "A loja está desativada.")


def _upsert_details(cur, equipment_id: int, kind: str, details: dict | None):
    own_table = DETAIL_TABLES[kind][0] if kind in DETAIL_TABLES else None
    for table in {t for t, _ in DETAIL_TABLES.values()} - {own_table}:    # remove detalhes de tipos antigos (tabela pode ser de vários tipos)
        cur.execute(f"DELETE FROM {table} WHERE equipment_id = %s", (equipment_id,))
    if kind not in DETAIL_TABLES:
        return
    table, allowed = DETAIL_TABLES[kind]
    cols = {k: (_text(v) if not isinstance(v, bool) else v) for k, v in (details or {}).items() if k in allowed}
    if not cols:
        cur.execute(f"INSERT INTO {table}(equipment_id) VALUES (%s) ON CONFLICT DO NOTHING", (equipment_id,))
        return
    names = ", ".join(cols)
    marks = ", ".join(["%s"] * len(cols))
    sets = ", ".join(f"{c} = EXCLUDED.{c}" for c in cols)
    cur.execute(f"INSERT INTO {table}(equipment_id, {names}) VALUES (%s, {marks}) ON CONFLICT (equipment_id) DO UPDATE SET {sets}",
                (equipment_id, *cols.values()))


def _unique_error(exc: pg_errors.UniqueViolation):
    name = (exc.diag.constraint_name or "")
    if "store_ip" in name:
        return err(409, "duplicate_ip", "Já existe um equipamento com este IP nesta loja.")
    if "tag" in name:
        return err(409, "duplicate_tag", "Já existe um equipamento com esta etiqueta/série.")
    return err(409, "duplicate", "Registro duplicado.")


def missing_for_adoption(row: dict) -> list[str]:
    missing = []
    if not row.get("store_id"):
        missing.append("loja")
    if not row.get("sector_id"):
        missing.append("setor")
    if not row.get("owner_name"):
        missing.append("a quem pertence")
    if not row.get("ip_address") and row.get("ip_type") != "dhcp":
        missing.append("endereço IP")
    return missing


# ---------------------------------------------------------------- operações
def create(data: dict, user_id: int | None, adopt: bool = True) -> int:
    fields = clean(data)
    for required in ("kind", "hostname"):
        if not fields.get(required):
            raise err(422, "missing_field", f"Campo obrigatório: {required}.")
    fields.setdefault("ip_type", "fixed")
    try:
        with db.transaction() as cur:
            sector_id = resolve_sector(cur, data.get("sector_id"), data.get("sector_name"))
            if fields.get("store_id"):
                _check_store(cur, fields["store_id"])
            _check_parent(cur, None, fields.get("parent_id"), fields.get("store_id"))
            candidate = {**fields, "sector_id": sector_id}
            if adopt:
                missing = missing_for_adoption(candidate)
                if missing:
                    raise err(422, "adoption_incomplete", "Informe: " + ", ".join(missing) + ".")
            cols = list(fields) + ["sector_id", "adoption_status", "created_by"]
            vals = list(fields.values()) + [sector_id, "adopted" if adopt else "pending", user_id]
            if adopt:
                cols += ["adopted_by", "adopted_at"]
                vals += [user_id, None]
            marks = ", ".join("now()" if c == "adopted_at" else "%s" for c in cols)
            params = [v for c, v in zip(cols, vals) if c != "adopted_at"]
            cur.execute(f"INSERT INTO equipment({', '.join(cols)}) VALUES ({marks}) RETURNING id", params)
            new_id = cur.fetchone()["id"]
            _upsert_details(cur, new_id, fields["kind"], data.get("details"))
            if fields["kind"] == "router" and data.get("ip_ranges"):
                save_ranges(cur, new_id, clean_ranges(data["ip_ranges"]))
            cur.execute("INSERT INTO equipment_events(equipment_id, store_id, event_type, detail) VALUES (%s,%s,%s,%s)",
                        (new_id, fields.get("store_id"), "adopted" if adopt else "created", "Cadastro manual" if adopt else "Descoberto"))
            return new_id
    except pg_errors.UniqueViolation as exc:
        raise _unique_error(exc)


def update(equipment_id: int, data: dict, adopt_by: int | None = None) -> dict:
    """Atualiza campos informados. Se `adopt_by` vier preenchido, conclui a adoção (exige loja/setor/dono/IP).
    Devolve {"before": valores anteriores dos campos enviados, "ranges": faixas que entraram/saíram}."""
    fields = clean(data)
    result: dict = {}
    try:
        with db.transaction() as cur:
            cur.execute("SELECT * FROM equipment WHERE id = %s FOR UPDATE", (equipment_id,))
            current = cur.fetchone()
            if not current:
                raise err(404, "not_found", "Equipamento não encontrado.")
            sector_touched = "sector_id" in data or "sector_name" in data
            sector_id = resolve_sector(cur, data.get("sector_id"), data.get("sector_name")) if sector_touched else current["sector_id"]
            merged = {**current, **fields, "sector_id": sector_id}
            merged["ip_address"] = fields.get("ip_address", current["ip_address"] and str(current["ip_address"]))
            if "store_id" in fields and fields["store_id"]:
                _check_store(cur, fields["store_id"])
            _check_parent(cur, equipment_id, merged.get("parent_id"), merged.get("store_id"))
            if "hostname" in fields and not fields["hostname"]:
                raise err(422, "missing_field", "O nome/hostname não pode ficar vazio.")
            if adopt_by is not None or current["adoption_status"] == "adopted":
                missing = missing_for_adoption(merged)
                if missing:
                    raise err(422, "adoption_incomplete", "Informe: " + ", ".join(missing) + ".")
            cols = dict(fields)
            if sector_touched:
                cols["sector_id"] = sector_id
            extra = ""
            params = []
            if adopt_by is not None:
                cols["adoption_status"] = "adopted"
                cols["adopted_by"] = adopt_by
                extra = ", adopted_at = now()"
            if cols:
                sets = ", ".join(f"{k} = %s" for k in cols)
                cur.execute(f"UPDATE equipment SET {sets}{extra}, updated_at = now() WHERE id = %s", (*cols.values(), equipment_id))
            kind = merged["kind"]
            if "details" in data or "kind" in fields:
                _upsert_details(cur, equipment_id, kind, data.get("details"))
            if kind != "router":
                cur.execute("DELETE FROM router_ranges WHERE router_id = %s", (equipment_id,))
            elif data.get("ip_ranges") is not None:
                result["ranges"] = save_ranges(cur, equipment_id, clean_ranges(data["ip_ranges"]))
            result["before"] = {k: current.get(k) for k in fields}
            if sector_touched:
                result["before"]["sector_id"] = current["sector_id"]
            if adopt_by is not None:
                cur.execute("INSERT INTO equipment_events(equipment_id, store_id, event_type, detail) VALUES (%s,%s,'adopted','Adotado')",
                            (equipment_id, merged.get("store_id")))
        return result
    except pg_errors.UniqueViolation as exc:
        raise _unique_error(exc)


def _attach_details(rows: list[dict]) -> list[dict]:
    by_kind: dict[str, list[int]] = {}
    for r in rows:
        if r["kind"] in DETAIL_TABLES:
            by_kind.setdefault(r["kind"], []).append(r["id"])
    found: dict[int, dict] = {}
    for kind, ids in by_kind.items():
        table, cols = DETAIL_TABLES[kind]
        for d in db.fetchall(f"SELECT equipment_id, {', '.join(cols)} FROM {table} WHERE equipment_id = ANY(%s)", (ids,)):
            found[d.pop("equipment_id")] = d
    ranges: dict[int, list] = {}
    routers = [r["id"] for r in rows if r["kind"] == "router"]
    if routers:
        for rr in db.fetchall("SELECT id, router_id, cidr::text AS cidr, label FROM router_ranges WHERE router_id = ANY(%s) ORDER BY cidr",
                              (routers,)):
            ranges.setdefault(rr.pop("router_id"), []).append(rr)
    for r in rows:
        r["details"] = found.get(r["id"], {})
        if r["kind"] == "router":
            r["ip_ranges"] = ranges.get(r["id"], [])
        r["kind_label"] = KIND_LABELS.get(r["kind"], r["kind"])
    return rows


def get(equipment_id: int) -> dict | None:
    rows = db.fetchall(SELECT + " WHERE e.id = %s", (equipment_id,))
    return _attach_details(rows)[0] if rows else None


def search(store_id=None, sector_id=None, kind=None, status=None, adoption="adopted", q=None, limit=2000, offset=0) -> list[dict]:
    where, params = [], []
    if store_id:
        where.append("e.store_id = ANY(%s)")
        params.append([int(x) for x in str(store_id).split(",") if x.strip().isdigit()])
    if sector_id:
        where.append("e.sector_id = ANY(%s)")
        params.append([int(x) for x in str(sector_id).split(",") if x.strip().isdigit()])
    if kind:
        where.append("e.kind = ANY(%s)")
        params.append([k for k in str(kind).split(",") if k in KINDS])
    if status in ("online", "offline", "inactive", "unknown"):
        where.append("e.status = %s")
        params.append(status)
    if adoption in ("adopted", "pending"):
        where.append("e.adoption_status = %s")
        params.append(adoption)
    if q:
        like = f"%{q.strip()}%"
        where.append("(e.hostname ILIKE %s OR host(e.ip_address) ILIKE %s OR e.asset_tag ILIKE %s OR e.owner_name ILIKE %s OR e.os_name ILIKE %s OR sec.name ILIKE %s OR s.name ILIKE %s)")
        params += [like] * 7
    sql = SELECT + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY s.code NULLS LAST, sec.name NULLS LAST, e.hostname LIMIT %s OFFSET %s"
    return _attach_details(db.fetchall(sql, (*params, min(int(limit), 5000), int(offset))))
