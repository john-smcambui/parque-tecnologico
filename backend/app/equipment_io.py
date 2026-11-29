"""Exportação (CSV/XLSX) e importação (CSV/XLSX) do inventário de equipamentos.

As colunas exportadas são as mesmas aceitas na importação: dá para exportar, editar no Excel e importar
de volta. Linha com ID existente ATUALIZA o equipamento (só as células preenchidas); linha sem ID CRIA.
"""
import csv
import io
import unicodedata
from datetime import date, datetime

from . import db, equipment_service as svc
from .deps import err

# (chave do registro, título da coluna, chave usada na importação ou None = só exporta)
COLUMNS = [
    ("id", "ID", "id"),
    ("store_code", "Nº Loja", "store"),
    ("store_name", "Loja", "store_name"),
    ("sector_name", "Setor", "sector"),
    ("hostname", "Hostname", "hostname"),
    ("kind_label", "Tipo", "kind"),
    ("asset_tag", "Etiqueta", "asset_tag"),
    ("owner_name", "Pertence a", "owner_name"),
    ("ip_address", "IP", "ip_address"),
    ("ip_type_label", "Tipo IP", "ip_type"),
    ("mac_address", "MAC", "mac_address"),
    ("os_name", "Sistema", "os_name"),
    ("cpu", "CPU", "cpu"),
    ("ram", "RAM", "ram"),
    ("storage_type", "Disco", "storage_type"),
    ("storage_size", "Tamanho", "storage_size"),
    ("anydesk_id", "AnyDesk", "anydesk_id"),
    ("vnc_port", "Porta VNC", "vnc_port"),
    ("description", "Descrição", "description"),
    ("status", "Status", None),
]
IP_TYPE_LABELS = {"fixed": "Fixo", "dhcp": "DHCP"}
MAX_IMPORT_BYTES = 5 * 1024 * 1024
MAX_IMPORT_ROWS = 2000


def _norm(text) -> str:
    """minúsculas, sem acento, sem '*' e espaços extras: 'Nº Loja *' -> 'no loja'."""
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    return " ".join(text.replace("*", " ").lower().split())


# títulos aceitos na importação (além dos do COLUMNS): nome normalizado -> chave
HEADER_ALIASES = {_norm(title): key for _, title, key in COLUMNS if key}
HEADER_ALIASES.update({
    "n loja": "store", "no loja": "store", "numero da loja": "store", "codigo da loja": "store", "store": "store",
    "nome da loja": "store_name", "sector": "sector", "nome": "hostname", "equipamento": "hostname",
    "kind": "kind", "patrimonio": "asset_tag", "serie": "asset_tag", "dono": "owner_name", "responsavel": "owner_name",
    "endereco ip": "ip_address", "ip_type": "ip_type", "sistema operacional": "os_name", "memoria": "ram",
    "anydesk id": "anydesk_id", "vnc": "vnc_port", "descricao": "description", "observacao": "description",
})

# tipo aceito na importação: código (pdv), apelido (caixa) ou o rótulo exportado (PDV / Caixa)
KIND_LOOKUP = {**{_norm(k): v for k, v in svc.KIND_ALIASES.items()},
               **{_norm(label): k for k, label in svc.KIND_LABELS.items()}, **{k: k for k in svc.KINDS}}


# ---------------------------------------------------------------- exportação
def export_rows(rows: list[dict]) -> list[list]:
    out = []
    for r in rows:
        r = {**r, "ip_type_label": IP_TYPE_LABELS.get(r.get("ip_type"), r.get("ip_type"))}
        out.append([r.get(key) for key, _, _ in COLUMNS])
    return out


def to_csv(rows: list[dict]):
    def safe(v):        # evita "injeção de fórmula" quando o CSV é aberto no Excel
        s = "" if v is None else str(v)
        return "'" + s if s[:1] in ("=", "+", "-", "@") else s

    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow([title for _, title, _ in COLUMNS])
    yield "﻿" + buf.getvalue()
    for values in export_rows(rows):
        buf.seek(0), buf.truncate()
        w.writerow([safe(v) for v in values])
        yield buf.getvalue()


def to_xlsx(rows: list[dict], sheet_title: str = "Equipamentos", with_help: bool = False) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title
    ws.append([title for _, title, _ in COLUMNS])
    for values in export_rows(rows):
        ws.append(values)
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            # texto começando com "=" seria gravado como FÓRMULA pelo openpyxl: força texto
            if isinstance(cell.value, str) and cell.value.startswith("="):
                cell.data_type = "s"
    head_fill = PatternFill("solid", fgColor="1E293B")
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = head_fill
    widths = {"ID": 7, "Nº Loja": 9, "Tipo IP": 9, "Porta VNC": 10, "Status": 10, "Descrição": 40}
    for i, (_, title, _) in enumerate(COLUMNS, start=1):
        ws.column_dimensions[get_column_letter(i)].width = widths.get(title, 18)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    if with_help:
        _help_sheet(wb)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _help_sheet(wb) -> None:
    """Aba "Instruções" do modelo: o que vai em cada coluna, tipos aceitos e lojas cadastradas."""
    from openpyxl.styles import Font

    ws = wb.create_sheet("Instruções")
    lines = [
        ("Como preencher", None),
        ("Uma linha por equipamento. Deixe a coluna ID em branco para CADASTRAR; com o ID de um equipamento existente, "
         "a linha ATUALIZA só as células preenchidas.", None),
        ("Obrigatórios para cadastrar: Nº Loja (ou Loja), Setor, Hostname, Tipo, Pertence a e IP (o IP pode ficar vazio se Tipo IP = DHCP).", None),
        ("Setor que não existir é criado. Status e Loja (nome) são só informativos na exportação.", None),
        ("", None),
        ("Tipos aceitos (coluna Tipo)", None),
        *[(label, None) for label in svc.KIND_LABELS.values()],
        ("", None),
        ("Tipo IP: Fixo ou DHCP. Porta VNC: número (padrão 5900).", None),
        ("", None),
        ("Lojas cadastradas (Nº Loja — nome)", None),
        *[(f"{s['code']} — {s['name']}", None) for s in db.fetchall("SELECT code, name FROM stores WHERE active ORDER BY code")],
    ]
    for text, _ in lines:
        ws.append([text])
    for cell in ws["A"]:
        if cell.value in ("Como preencher", "Tipos aceitos (coluna Tipo)", "Lojas cadastradas (Nº Loja — nome)"):
            cell.font = Font(bold=True)
    ws.column_dimensions["A"].width = 120


def template_rows() -> list[dict]:
    """Linha de exemplo do modelo de importação."""
    store = db.fetchone("SELECT code, name FROM stores WHERE active ORDER BY code LIMIT 1") or {"code": "001", "name": "Loja exemplo"}
    return [{"store_code": store["code"], "store_name": store["name"], "sector_name": "Frente de caixa", "hostname": "PDV-01",
             "kind_label": svc.KIND_LABELS["pdv"], "owner_name": "Caixa 1", "ip_address": "192.168.1.101", "ip_type": "fixed",
             "vnc_port": 5900}]


# ---------------------------------------------------------------- leitura do arquivo
def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "sim" if v else "não"
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    s = str(v).strip()
    if s[:2] in ("'=", "'+", "'-", "'@"):        # proteção contra fórmula colocada pela nossa exportação CSV
        s = s[1:]
    return s


def read_table(filename: str, data: bytes) -> list[list[str]]:
    """Lê .xlsx ou .csv e devolve as linhas (cada uma, lista de textos)."""
    if len(data) > MAX_IMPORT_BYTES:
        raise err(413, "too_large", "Arquivo grande demais (máximo 5 MB).")
    name = (filename or "").lower()
    if data[:4] == b"PK\x03\x04" or name.endswith(".xlsx"):
        from openpyxl import load_workbook
        try:
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception:
            raise err(422, "invalid_file", "Não foi possível abrir a planilha. Salve como .xlsx (Pasta de Trabalho do Excel) ou .csv.")
        ws = wb["Equipamentos"] if "Equipamentos" in wb.sheetnames else wb.worksheets[0]
        rows = [[_cell(v) for v in row] for row in ws.iter_rows(values_only=True)]
        wb.close()
        return rows
    if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" or name.endswith(".xls"):
        raise err(422, "invalid_file", "Formato .xls antigo não é aceito: no Excel, use Salvar como → Pasta de Trabalho do Excel (.xlsx).")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")      # CSV salvo pelo Excel em português
    first = text.split("\n", 1)[0]
    delimiter = max((";", ",", "\t"), key=first.count)
    return [[_cell(v) for v in row] for row in csv.reader(io.StringIO(text), delimiter=delimiter)]


# ---------------------------------------------------------------- importação
def _store_lookup() -> tuple[dict, list[dict]]:
    stores = db.fetchall("SELECT id, code, name FROM stores WHERE active")
    by_key = {}
    for s in stores:
        by_key[_norm(s["code"])] = s["id"]
        by_key[_norm(s["name"])] = s["id"]
    return by_key, stores


def _find_store(value: str, by_key: dict, stores: list[dict]) -> int | None:
    if not value:
        return None
    found = by_key.get(_norm(value))
    if found:
        return found
    if value.isdigit():         # Excel transforma "001" em 1: compara como número
        for s in stores:
            if s["code"].isdigit() and int(s["code"]) == int(value):
                return s["id"]
    return None


def parse_rows(table: list[list[str]]) -> tuple[list[tuple[int, dict]], list[str]]:
    """Linha de títulos -> chaves. Devolve ([(nº da linha na planilha, {chave: valor})], títulos ignorados)."""
    start = next((i for i, r in enumerate(table) if any(c for c in r)), None)
    if start is None:
        raise err(422, "empty_file", "A planilha está vazia.")
    header = table[start]
    keys = [HEADER_ALIASES.get(_norm(h)) for h in header]
    if "hostname" not in keys and "id" not in keys:
        raise err(422, "invalid_header", "Não encontrei a coluna Hostname (nem ID) na primeira linha. Use o modelo de importação.")
    ignored = [h for h, k in zip(header, keys) if h and not k and _norm(h) not in ("status",)]
    out = []
    for offset, row in enumerate(table[start + 1:], start=start + 2):
        values = {k: (row[i] if i < len(row) else "") for i, k in enumerate(keys) if k}
        if any(values.values()):
            out.append((offset, values))
    if len(out) > MAX_IMPORT_ROWS:
        raise err(422, "too_many_rows", f"Máximo de {MAX_IMPORT_ROWS} linhas por importação (o arquivo tem {len(out)}).")
    return out, ignored


def _kind(value: str) -> str:
    kind = KIND_LOOKUP.get(_norm(value))
    if not kind:
        raise err(422, "invalid_kind", f"Tipo desconhecido: {value!r}. Use um dos tipos da aba Instruções do modelo.")
    return kind


def _ip_type(value: str) -> str:
    v = _norm(value)
    if v in ("fixo", "fixed", "estatico", "static"):
        return "fixed"
    if v in ("dhcp", "dinamico", "dynamic"):
        return "dhcp"
    raise err(422, "invalid_ip_type", f"Tipo IP inválido: {value!r} (use Fixo ou DHCP).")


def row_to_data(values: dict, by_key: dict, stores: list[dict]) -> tuple[int | None, dict]:
    """Converte a linha da planilha no formato do equipment_service. Devolve (id ou None, dados só com o que veio preenchido)."""
    data = {}
    eq_id = None
    if values.get("id"):
        try:
            eq_id = int(values["id"])
        except ValueError:
            raise err(422, "invalid_id", f"ID inválido: {values['id']!r}.")
    store_value = values.get("store") or values.get("store_name")
    if store_value:
        store_id = _find_store(values.get("store") or "", by_key, stores) or _find_store(values.get("store_name") or "", by_key, stores)
        if not store_id:
            raise err(422, "invalid_store", f"Loja não encontrada: {store_value!r} (use o nº ou o nome cadastrado em Lojas/Filiais).")
        data["store_id"] = store_id
    if values.get("sector"):
        data["sector_name"] = values["sector"]
    if values.get("kind"):
        data["kind"] = _kind(values["kind"])
    if values.get("ip_type"):
        data["ip_type"] = _ip_type(values["ip_type"])
    for key in ("hostname", "asset_tag", "owner_name", "ip_address", "mac_address", "os_name", "cpu", "ram",
                "storage_type", "storage_size", "anydesk_id", "vnc_port", "description"):
        if values.get(key):
            data[key] = values[key]
    return eq_id, data


def _check_row(eq_id: int | None, data: dict, seen_ips: dict, seen_tags: dict, line: int) -> str:
    """Validação sem gravar (pré-visualização). Devolve a ação: 'create' ou 'update'."""
    fields = svc.clean({k: v for k, v in data.items() if k != "sector_name"})
    if eq_id is not None:
        current = db.fetchone("SELECT id, store_id, host(ip_address) AS ip, asset_tag, ip_type, sector_id, owner_name, hostname "
                              "FROM equipment WHERE id = %s", (eq_id,))
        if not current:
            raise err(404, "not_found", f"ID {eq_id} não existe (apague a coluna ID desta linha para cadastrar como novo).")
        merged = {**current, **fields}
        merged.setdefault("ip_address", current["ip"])
        action = "update"
    else:
        merged = {**fields, "sector_id": 1 if data.get("sector_name") else None}
        merged.setdefault("ip_type", "fixed")
        for required, label in (("hostname", "Hostname"), ("kind", "Tipo")):
            if not merged.get(required):
                raise err(422, "missing_field", f"Campo obrigatório: {label}.")
        missing = svc.missing_for_adoption(merged)
        if missing:
            raise err(422, "adoption_incomplete", "Informe: " + ", ".join(missing) + ".")
        action = "create"
    ip = merged.get("ip_address") if "ip_address" in fields or eq_id is None else None
    store_id = merged.get("store_id")
    if ip and store_id:
        dup = db.fetchone("SELECT hostname FROM equipment WHERE store_id = %s AND ip_address = %s AND id <> %s",
                          (store_id, ip, eq_id or 0))
        if dup:
            raise err(409, "duplicate_ip", f"O IP {ip} já é do equipamento {dup['hostname']} nesta loja.")
        if (store_id, ip) in seen_ips:
            raise err(409, "duplicate_ip", f"IP {ip} repetido na linha {seen_ips[(store_id, ip)]} da planilha.")
        seen_ips[(store_id, ip)] = line
    tag = fields.get("asset_tag")
    if tag:
        dup = db.fetchone("SELECT hostname FROM equipment WHERE asset_tag = %s AND id <> %s", (tag, eq_id or 0))
        if dup:
            raise err(409, "duplicate_tag", f"A etiqueta {tag} já é do equipamento {dup['hostname']}.")
        if tag in seen_tags:
            raise err(409, "duplicate_tag", f"Etiqueta {tag} repetida na linha {seen_tags[tag]} da planilha.")
        seen_tags[tag] = line
    return action


def run_import(table: list[list[str]], user_id: int, dry_run: bool) -> dict:
    rows, ignored = parse_rows(table)
    by_key, stores = _store_lookup()
    results, seen_ips, seen_tags = [], {}, {}
    counts = {"create": 0, "update": 0, "error": 0}
    for line, values in rows:
        item = {"row": line, "hostname": values.get("hostname") or "", "id": values.get("id") or None}
        try:
            eq_id, data = row_to_data(values, by_key, stores)
            if dry_run:
                item["action"] = _check_row(eq_id, data, seen_ips, seen_tags, line)
            elif eq_id is not None:
                if not data:
                    raise err(422, "empty_row", "Nenhuma célula preenchida para atualizar.")
                svc.update(eq_id, data)
                item["action"] = "update"
            else:
                item["id"] = svc.create(data, user_id, adopt=True)
                item["action"] = "create"
            item["ok"] = True
            counts[item["action"]] += 1
        except Exception as exc:
            detail = getattr(exc, "detail", None)
            item.update(ok=False, action="error",
                        error=detail.get("message") if isinstance(detail, dict) else str(exc))
            counts["error"] += 1
        results.append(item)
    return {"dry_run": dry_run, "rows": len(rows), "ignored_columns": ignored, **counts, "results": results}
