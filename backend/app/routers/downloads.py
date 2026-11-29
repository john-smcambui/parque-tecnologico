"""Downloads: instaladores do agente e do Conector, e o agente Linux, para qualquer usuário logado.

Os instaladores ficam numa pasta do servidor (parq/instaladores/clientes, montada somente leitura
em DOWNLOADS_DIR); o agente Linux sai dos arquivos do repositório (agent/, em AGENT_FILES_DIR),
empacotado num .zip na hora. Nenhum instalador leva a chave dos agentes: ela é pedida na instalação."""
import hashlib
import io
import os
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, Response

from .. import audit
from ..deps import err, ready_user

router = APIRouter(prefix="/api", tags=["Downloads"])

DOWNLOADS_DIR = Path(os.getenv("DOWNLOADS_DIR", "/app/downloads"))
AGENT_FILES_DIR = Path(os.getenv("AGENT_FILES_DIR", "/app/agent_files"))

# produtos baixáveis: o arquivo mais novo (maior versão) é o "atual"; os outros ficam como versões anteriores
PRODUCTS = [
    {"key": "agente-windows", "name": "Agente do Parque (Windows)", "icon": "fa-brands fa-windows",
     "pattern": r"ParqueAgente-Setup-(\d+(?:\.\d+)*)\.exe",
     "desc": "Instalador do agente para Windows: envia o inventário e o status do computador ao Parque. "
             "Na instalação, informe o IP do servidor, a chave dos agentes (AGENT_KEY) e o nº da loja."},
    {"key": "conector", "name": "Conector do Parque (Windows)", "icon": "fa-solid fa-plug",
     "pattern": r"ParqueConector-Setup-(\d+(?:\.\d+)*)\.exe",
     "desc": "Instale uma vez no computador de quem usa o Parque: faz o botão Conectar abrir o AnyDesk e o "
             "UltraVNC já conectando no equipamento. Não precisa ser Administrador."},
]
LINUX_FILES = ("install_linux.sh", "parque_agent.py", "uninstall_linux.sh")
_sha_cache: dict[tuple, str] = {}


def _version_key(v: str) -> tuple:
    return tuple(int(x) for x in v.split("."))


def _sha256(path: Path) -> str:
    """Usa o .sha256 gerado no build; sem ele, calcula (guardado em memória por arquivo/tamanho/data)."""
    side = path.with_name(path.name + ".sha256")
    if side.is_file():
        text = side.read_text(errors="ignore").split()
        if text and re.fullmatch(r"[0-9a-fA-F]{64}", text[0]):
            return text[0].lower()
    st = path.stat()
    key = (path.name, st.st_size, st.st_mtime)
    if key not in _sha_cache:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        _sha_cache[key] = h.hexdigest()
    return _sha_cache[key]


def _files() -> list[Path]:
    if not DOWNLOADS_DIR.is_dir():
        return []
    return [p for p in DOWNLOADS_DIR.iterdir() if p.is_file() and not p.name.startswith(".")]


def _entry(path: Path, version: str) -> dict:
    st = path.stat()
    return {"file": path.name, "version": version, "size": st.st_size, "sha256": _sha256(path),
            "date": datetime.fromtimestamp(st.st_mtime, timezone.utc)}


def _catalog() -> list[dict]:
    files = _files()
    out = []
    for p in PRODUCTS:
        versions = []
        for f in files:
            m = re.fullmatch(p["pattern"], f.name)
            if m:
                versions.append((m.group(1), f))
        versions.sort(key=lambda x: _version_key(x[0]), reverse=True)
        entries = [_entry(f, v) for v, f in versions]
        out.append({k: p[k] for k in ("key", "name", "icon", "desc")} | {"latest": entries[0] if entries else None, "older": entries[1:]})
    linux = [AGENT_FILES_DIR / n for n in LINUX_FILES]
    if all(f.is_file() for f in linux):
        out.append({"key": "agente-linux", "name": "Agente do Parque (Linux)", "icon": "fa-brands fa-linux",
                    "desc": "Pacote .zip com o agente e os scripts de instalação/remoção. Instale com "
                            "sudo ./install_linux.sh --server IP --key CHAVE --store-code 001.",
                    "latest": {"file": "parque-agente-linux.zip", "version": None, "size": None, "sha256": None,
                               "date": datetime.fromtimestamp(max(f.stat().st_mtime for f in linux), timezone.utc)},
                    "older": []})
    return out


@router.get("/downloads", summary="Arquivos para baixar: instaladores do agente e do Conector (versão atual e anteriores)")
def list_downloads(user: dict = Depends(ready_user)):
    return _catalog()


def _send(request: Request, user: dict, path: Path):
    audit.record(request, user, "file_downloaded", "download", None, {"file": path.name})
    return FileResponse(path, filename=path.name, media_type="application/octet-stream")


@router.get("/downloads/latest/{key}", summary="Baixa a versão atual de um produto (ex.: conector, agente-windows)")
def download_latest(key: str, request: Request, user: dict = Depends(ready_user)):
    if key == "agente-linux":
        return download_file("parque-agente-linux.zip", request, user)
    item = next((p for p in _catalog() if p["key"] == key), None)
    if not item or not item["latest"]:
        raise err(404, "not_found", "Arquivo ainda não disponível no servidor.")
    return _send(request, user, DOWNLOADS_DIR / item["latest"]["file"])


@router.get("/downloads/file/{name}", summary="Baixa um arquivo da lista")
def download_file(name: str, request: Request, user: dict = Depends(ready_user)):
    if name == "parque-agente-linux.zip":
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for n in LINUX_FILES:
                f = AGENT_FILES_DIR / n
                if not f.is_file():
                    raise err(404, "not_found", "Arquivos do agente Linux não encontrados no servidor.")
                info = zipfile.ZipInfo("parque-agente-linux/" + n, datetime.fromtimestamp(f.stat().st_mtime).timetuple()[:6])
                info.external_attr = (0o755 if n.endswith(".sh") else 0o644) << 16    # scripts já saem executáveis
                z.writestr(info, f.read_bytes(), zipfile.ZIP_DEFLATED)
        audit.record(request, user, "file_downloaded", "download", None, {"file": name})
        return Response(buf.getvalue(), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})
    # só nomes que estão na lista (nada de caminhos): o arquivo precisa ser de um produto conhecido
    allowed = {e["file"] for p in _catalog() if p["key"] != "agente-linux" for e in ([p["latest"]] if p["latest"] else []) + p["older"]}
    if name not in allowed:
        raise err(404, "not_found", "Arquivo não encontrado.")
    return _send(request, user, DOWNLOADS_DIR / name)
