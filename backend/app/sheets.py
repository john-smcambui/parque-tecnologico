"""Ponte com a planilha Google de compras (via Apps Script publicado como "App da Web").

Por que Apps Script e não a API do Google Sheets: não precisa de projeto no Google Cloud, conta de serviço
nem bibliotecas novas. O script roda DENTRO da planilha, com a conta de quem o implantou, e só aceita
pedidos que tragam o token gerado aqui (o token fica no código do script e nas configurações do Parque).

O script localiza as colunas pelo cabeçalho (Status, Produto, Qtd, Valor Unit, Frete, Valor Total,
Justificativa, Fornecedor, Link) — colunas extras ou em outra ordem não atrapalham. A linha de cada item é
achada pelo número guardado aqui e conferida pelo produto + link (linhas inseridas acima não confundem).
"""
import json
import logging
import re
import secrets
import queue
import threading
import urllib.error
import urllib.request

from . import db

log = logging.getLogger("parque.sheets")
SETTING_KEY = "purchases_sheet"
URL_RE = re.compile(r"^https://script\.google\.com/(macros|a/macros/[A-Za-z0-9.-]+)/s/[A-Za-z0-9_-]{20,}/exec$")
TIMEOUT_S = 30
_lock = threading.Lock()        # um pedido por vez: a planilha também trava (LockService), evita fila longa lá

# status do Parque -> texto na coluna STATUS da planilha
STATUS_LABELS = {"pendente": "Pendente", "comprado": "Comprado", "negado": "Negado",
                 "recebido": "Instalado / Finalizado"}


class SheetError(Exception):
    pass


def config() -> dict:
    row = db.fetchone("SELECT value FROM settings WHERE key = %s", (SETTING_KEY,))
    return (row["value"] if row else None) or {}


def save_config(value: dict, user_id: int | None) -> None:
    db.execute("""INSERT INTO settings(key, value, updated_by) VALUES (%s,%s,%s)
                  ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_by = EXCLUDED.updated_by, updated_at = now()""",
               (SETTING_KEY, db.jsonb(value), user_id))


def ensure_token(user_id: int | None) -> dict:
    cfg = config()
    if not cfg.get("token"):
        cfg["token"] = secrets.token_urlsafe(24)
        save_config(cfg, user_id)
    return cfg


def enabled() -> bool:
    cfg = config()
    return bool(cfg.get("url") and cfg.get("token") and cfg.get("enabled", True))


def _post(url: str, payload: dict) -> dict:
    """POST no App da Web. O Google responde 302 para script.googleusercontent.com; o urllib segue o
    redirecionamento como GET (é o que o Google espera) e lá vem o JSON devolvido pelo script."""
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            raw = resp.read(200_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        raise SheetError(f"A planilha respondeu HTTP {exc.code}. Confira a URL e se o App da Web está implantado.")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SheetError(f"Sem conexão com o Google: {getattr(exc, 'reason', exc)}")
    try:
        data = json.loads(raw)
    except ValueError:
        # página HTML = normalmente login do Google: o App da Web não está liberado para "Qualquer pessoa"
        raise SheetError('Resposta inesperada do Google. Na implantação, use "Quem pode acessar: Qualquer pessoa".')
    if not data.get("ok"):
        code = data.get("error") or "erro"
        if code == "token_invalido":
            raise SheetError("Token recusado pela planilha: gere o script de novo e cole o código atualizado no Apps Script.")
        raise SheetError(f"Erro na planilha: {code}")
    return data


def call(action: str, **payload) -> dict:
    cfg = config()
    if not (cfg.get("url") and cfg.get("token")):
        raise SheetError("Planilha de compras não configurada.")
    with _lock:
        return _post(cfg["url"], {"token": cfg["token"], "action": action, **payload})


def _num(v) -> float:
    return float(v) if v is not None else 0.0


def row_data(p: dict) -> dict:
    """Linha da planilha no padrão dela: STATUS, PRODUTO, QTD, VALOR UNIT, FRETE, VALOR TOTAL, JUSTIFICATIVA, FORNECEDOR, LINK."""
    return {"status": STATUS_LABELS.get(p["status"], p["status"]), "produto": p["product"], "qtd": _num(p["quantity"]),
            "unit": _num(p["unit_price"]), "frete": _num(p["freight"]), "total": _num(p["total"]),
            "justificativa": p.get("justification") or "", "fornecedor": p.get("supplier") or "", "link": p.get("link") or ""}


def sync_purchase(purchase_id: int, only_status: bool = False) -> dict:
    """Envia o item para a planilha e grava o resultado (ok/erro) no próprio item. Nunca levanta exceção."""
    p = db.fetchone("SELECT * FROM purchase_items WHERE id = %s", (purchase_id,))
    if not p:
        return {"sheet_sync": "erro", "sheet_error": "item não encontrado"}
    if not enabled():
        db.execute("UPDATE purchase_items SET sheet_sync = 'desligado', sheet_error = NULL WHERE id = %s", (purchase_id,))
        return {"sheet_sync": "desligado", "sheet_error": None}
    data = row_data(p)
    # já está na planilha: localiza pela linha guardada + produto/link de lá; senão, insere linha nova
    match = {"produto": p["sheet_product"], "link": p["sheet_link"] or ""} if p["sheet_product"] else None
    try:
        res = None
        if only_status and match:
            try:
                res = call("status", row=p["sheet_row"], match=match, status=data["status"])
            except SheetError as exc:
                if "not_found" not in str(exc):
                    raise
        if res is None:
            res = call("upsert", row=p["sheet_row"], match=match, data=data)
    except SheetError as exc:
        db.execute("UPDATE purchase_items SET sheet_sync = 'erro', sheet_error = %s WHERE id = %s", (str(exc)[:300], purchase_id))
        log.warning("Planilha de compras: item %s não sincronizado: %s", purchase_id, exc)
        return {"sheet_sync": "erro", "sheet_error": str(exc)}
    except Exception as exc:     # a planilha nunca pode derrubar a operação principal
        log.exception("Planilha de compras: falha inesperada no item %s", purchase_id)
        db.execute("UPDATE purchase_items SET sheet_sync = 'erro', sheet_error = %s WHERE id = %s", (str(exc)[:300], purchase_id))
        return {"sheet_sync": "erro", "sheet_error": str(exc)}
    db.execute("""UPDATE purchase_items SET sheet_sync = 'ok', sheet_error = NULL, sheet_synced_at = now(), sheet_row = %s,
                  sheet_product = %s, sheet_link = %s WHERE id = %s""",
               (res.get("row"), data["produto"], data["link"], purchase_id))
    return {"sheet_sync": "ok", "sheet_error": None, "sheet_row": res.get("row")}


# ---------------------------------------------------------------- fila em segundo plano
# A tela não espera o Google (1-5 s por pedido): o item é salvo, a resposta volta na hora e a planilha é
# atualizada por esta fila. Ao terminar, o WebSocket avisa as telas e a coluna "Planilha" se atualiza.
_queue: "queue.Queue[int]" = queue.Queue()
_pending: dict[int, bool] = {}          # id -> só status? (pedido completo prevalece sobre "só status")
_pending_lock = threading.Lock()
_worker: threading.Thread | None = None


def enqueue(purchase_id: int, only_status: bool = False) -> None:
    with _pending_lock:
        if purchase_id in _pending:
            _pending[purchase_id] = _pending[purchase_id] and only_status
            return
        _pending[purchase_id] = only_status
    _queue.put(purchase_id)
    _start_worker()


def _start_worker() -> None:
    global _worker
    with _pending_lock:
        if _worker and _worker.is_alive():
            return
        _worker = threading.Thread(target=_run, daemon=True, name="sheets")
        _worker.start()


def _run() -> None:
    from .realtime import hub
    while True:
        purchase_id = _queue.get()
        with _pending_lock:
            only_status = _pending.pop(purchase_id, False)
        try:
            sync_purchase(purchase_id, only_status=only_status)   # lê o estado ATUAL do item: mudanças em sequência se juntam
        except Exception:
            log.exception("Planilha de compras: falha na fila (item %s)", purchase_id)
        hub.notify()


def resume_pending() -> int:
    """Na subida do servidor: reenvia o que ficou na fila quando ele parou."""
    ids = [r["id"] for r in db.fetchall("SELECT id FROM purchase_items WHERE sheet_sync = 'pendente' ORDER BY id")]
    for i in ids:
        enqueue(i)
    return len(ids)


def script_source(token: str, sheet_name: str = "") -> str:
    return APPS_SCRIPT.replace("__TOKEN__", token).replace("__SHEET__", sheet_name.replace("\\", "\\\\").replace('"', '\\"'))


APPS_SCRIPT = r'''/**
 * Parque Tecnológico - ponte com a planilha de compras.
 *
 * Instalação (uma vez):
 *  1. Na planilha: Extensões > Apps Script. Apague o conteúdo e cole este código. Salve.
 *  2. Implantar > Nova implantação > tipo "App da Web".
 *     Executar como: Eu  |  Quem pode acessar: Qualquer pessoa.  Autorize o acesso.
 *  3. Copie a URL do App da Web (termina em /exec) e cole no Parque:
 *     Plataforma e Notificações > Planilha de compras.
 * Ao mudar o código depois: Implantar > Gerenciar implantações > editar > Nova versão (a URL não muda).
 * O TOKEN abaixo é a senha do Parque para esta planilha: não compartilhe este código.
 */
var TOKEN = "__TOKEN__";
var SHEET_NAME = "__SHEET__";   // aba da lista de compras; vazio = primeira aba

// colunas procuradas no cabeçalho (sem acento/espaço; vale o começo do texto)
var FIELDS = {
  status: ["status"], produto: ["produto"], qtd: ["qtd", "qtde", "quantidade"],
  unit: ["valorunit", "vlrunit", "unitario"], frete: ["frete"], total: ["valortotal", "vlrtotal", "total"],
  justificativa: ["justificativa"], fornecedor: ["fornecedor", "fornecedo"], link: ["link"]
};
// sem cabeçalho reconhecível: posições da planilha original (G fica vazia)
var FALLBACK = { status: 1, produto: 2, qtd: 3, unit: 4, frete: 5, total: 6, justificativa: 8, fornecedor: 9, link: 10 };

function norm_(v) {
  return String(v == null ? "" : v).toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]/g, "");
}

function json_(o) {
  return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
}

function sheet_() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sh = SHEET_NAME ? ss.getSheetByName(SHEET_NAME) : ss.getSheets()[0];
  if (!sh) throw new Error("Aba '" + SHEET_NAME + "' não encontrada");
  return sh;
}

function layout_(sh) {
  var rows = Math.min(10, Math.max(sh.getLastRow(), 1)), width = Math.max(sh.getLastColumn(), 10);
  var top = sh.getRange(1, 1, rows, width).getValues();
  for (var r = 0; r < top.length; r++) {
    var cols = {};
    for (var c = 0; c < top[r].length; c++) {
      var h = norm_(top[r][c]);
      if (!h) continue;
      for (var f in FIELDS) {
        if (cols[f]) continue;
        if (FIELDS[f].some(function (p) { return h.indexOf(p) === 0; })) { cols[f] = c + 1; break; }
      }
    }
    if (cols.status && cols.produto) return { header: r + 1, cols: cols, found: true };
  }
  return { header: 1, cols: FALLBACK, found: false };
}

function lastDataRow_(sh, L) {
  var n = sh.getLastRow();
  if (n <= L.header) return L.header;
  var vals = sh.getRange(L.header + 1, L.cols.produto, n - L.header, 1).getValues();
  for (var i = vals.length - 1; i >= 0; i--) if (String(vals[i][0]).trim() !== "") return L.header + 1 + i;
  return L.header;
}

// linha do item: a guardada pelo Parque se o produto/link ainda batem; senão procura de baixo para cima
function findRow_(sh, L, hint, match) {
  if (!match || !match.produto) return 0;
  var p = norm_(match.produto), k = String(match.link || "").trim();
  var n = sh.getLastRow();
  if (n <= L.header) return 0;
  var prods = sh.getRange(L.header + 1, L.cols.produto, n - L.header, 1).getValues();
  var links = L.cols.link ? sh.getRange(L.header + 1, L.cols.link, n - L.header, 1).getValues() : null;
  var same = function (i) { return norm_(prods[i][0]) === p && (!links || String(links[i][0]).trim() === k); };
  var h = hint ? hint - L.header - 1 : -1;
  if (h >= 0 && h < prods.length && same(h)) return hint;
  for (var i = prods.length - 1; i >= 0; i--) if (same(i)) return L.header + 1 + i;
  return 0;
}

// linha nova logo abaixo da última com produto, com a formatação (e a fórmula do total) da linha de cima
function newRow_(sh, L) {
  var row = lastDataRow_(sh, L) + 1;
  if (row > sh.getMaxRows()) sh.insertRowAfter(sh.getMaxRows());
  if (row - 1 > L.header) {
    var width = sh.getLastColumn();
    sh.getRange(row - 1, 1, 1, width).copyTo(sh.getRange(row, 1, 1, width), SpreadsheetApp.CopyPasteType.PASTE_FORMAT, false);
    if (L.cols.total && sh.getRange(row - 1, L.cols.total).getFormula()) sh.getRange(row - 1, L.cols.total).copyTo(sh.getRange(row, L.cols.total));
  }
  return row;
}

function write_(sh, L, row, d) {
  var keepTotal = L.cols.total && sh.getRange(row, L.cols.total).getFormula();   // total por fórmula: a planilha calcula
  for (var f in L.cols) {
    if (d[f] === undefined || (f === "total" && keepTotal)) continue;
    sh.getRange(row, L.cols[f]).setValue(d[f]);
  }
}

function doPost(e) {
  var lock = LockService.getScriptLock(), out;
  try {
    var req = JSON.parse(e.postData.contents);
    if (req.token !== TOKEN) return json_({ ok: false, error: "token_invalido" });
    lock.waitLock(20000);
    var sh = sheet_(), L = layout_(sh);
    if (req.action === "ping") {
      out = { ok: true, sheet: sh.getName(), spreadsheet: SpreadsheetApp.getActiveSpreadsheet().getName(),
              header_row: L.header, header_found: L.found, columns: L.cols, last_row: lastDataRow_(sh, L) };
    } else if (req.action === "upsert") {
      var row = findRow_(sh, L, req.row, req.match), created = false;
      if (!row) { row = newRow_(sh, L); created = true; }
      write_(sh, L, row, req.data || {});
      out = { ok: true, row: row, created: created };
    } else if (req.action === "status") {
      var r2 = findRow_(sh, L, req.row, req.match);
      if (!r2) out = { ok: false, error: "not_found" };
      else { sh.getRange(r2, L.cols.status).setValue(req.status); out = { ok: true, row: r2 }; }
    } else {
      out = { ok: false, error: "acao_invalida" };
    }
    SpreadsheetApp.flush();
  } catch (err) {
    out = { ok: false, error: String((err && err.message) || err) };
  } finally {
    try { lock.releaseLock(); } catch (x) {}
  }
  return json_(out);
}

function doGet() {
  return json_({ ok: true, app: "parque-compras" });
}
'''
