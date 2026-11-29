#!/usr/bin/env python3
"""
=============================================================================
Parque Tecnológico - agente de telemetria (Windows e Linux)
=============================================================================
Roda em segundo plano na máquina e, a cada `interval` segundos, manda ao servidor
um pacote SNTP v4 comum (48 bytes) acrescido de um campo de extensão privado
(RFC 7822, tipo 0xF0A1) com um JSON assinado por HMAC-SHA256 usando a AGENT_KEY:
hostname, IP, MAC, CPU, RAM, disco, sistema operacional...

Coleta de hardware: CPU, memória, disco e sistema são consultados ao iniciar e de novo a cada
`inventory_hours` horas (definido na instalação; padrão 24). O servidor compara com o cadastro e
atualiza o que não bater. A tela também pode pedir uma coleta na hora ("Coletar agora"): o recibo
do servidor traz "collect" e o agente refaz a consulta no próximo envio.

O servidor (backend/app/ntp_gateway.py) escuta na porta UDP 58123 (fora do padrão
de propósito: a 123 já é usada por outra aplicação no servidor). Ele SEMPRE responde
como servidor de horário; quando o pacote vem assinado corretamente, devolve também
um "recibo" assinado. Com isso o agente sabe distinguir:

    código de saída 0  -> servidor confirmou o cadastro (recibo válido)
    código de saída 2  -> servidor respondeu, mas recusou o pacote (AGENT_KEY diferente)
    código de saída 1  -> sem resposta (IP errado, porta UDP 58123 bloqueada, firewall)

Se o UDP não tiver resposta (rede/UTM que bloqueia UDP fora do padrão), o agente manda o
MESMO pacote assinado por HTTP para a porta web do sistema (TCP 58080, /api/agent/report)
e passa a usar o caminho que funcionou. O teste (--once) mostra o resultado de cada caminho
e o motivo provável da falha.

Atualização remota (1.5.0+): quando o servidor tem uma versão mais nova e a atualização está ligada,
o recibo traz "update" {version, sha256, size}. O agente baixa o arquivo por HTTP (POST /api/agent/update,
pedido assinado), confere a assinatura HMAC e o SHA-256 do recibo, testa o arquivo novo (--version),
guarda o atual em parque_agent.py.bak e reinicia já na versão nova. Qualquer falha mantém a versão atual
e só tenta de novo depois de UPDATE_RETRY_S.

Troca de IP (1.6.0+): entre um reporte e outro o agente confere o IP a cada IP_WATCH_S. Se mudou (o
notebook foi levado para outra loja, trocou de cabo para Wi-Fi, renovou o DHCP), reporta na hora, sem
esperar o intervalo nem a espera de reconexão, e o servidor registra a troca (mesma faixa ou faixa de
outra loja, com alerta).

Programas instalados (1.7.0+): junto com a coleta de hardware (a cada `inventory_hours` ou com "Coletar agora"),
o agente manda a lista de programas por HTTP (POST /api/agent/software, assinado como o reporte; não cabe no pacote
SNTP). Windows: registro (chaves Uninstall). Linux: dpkg ou rpm. Falhou: tenta de novo depois de SOFTWARE_RETRY_S.

O agente NÃO altera o relógio da máquina: só mede a diferença (offset) e a informa.
Só usa a biblioteca padrão do Python (3.8+), para rodar até no Python "embeddable".

Uso:
    python parque_agent.py --config config.json            # modo serviço (laço infinito)
    python parque_agent.py --config config.json --once     # um envio só, para teste
    python parque_agent.py --server 192.168.10.5 --key CHAVE --once
    python parque_agent.py --version                       # só mostra a versão (usado para testar uma atualização)

config.json:
    {"server": "192.168.10.5", "port": 58123, "web_port": 58080, "key": "...", "interval": 60,
     "inventory_hours": 24, "store_code": "001", "kind": ""}
=============================================================================
"""
from __future__ import annotations

import argparse
import base64
import faulthandler
import hashlib
import hmac
import json
import logging
import logging.handlers
import os
import platform
import random
import re
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request
import uuid
from email.utils import parsedate_to_datetime
from pathlib import Path

AGENT_VERSION = "1.7.0"
DEFAULT_PORT = 58123
DEFAULT_WEB_PORT = 58080       # porta web do sistema: caminho alternativo (HTTP) quando o UDP não passa
DEFAULT_INTERVAL = 60
DEFAULT_INVENTORY_HOURS = 24   # coleta de hardware: de quantas em quantas horas (1 a 168)
MAX_BACKOFF_S = 180            # reconexão: espera cresce até no máximo 3 minutos
IP_WATCH_S = 5                 # entre um reporte e outro, confere o IP a cada 5 s: mudou (outra loja/rede), reporta na hora
UPDATE_RETRY_S = 900           # atualização remota que falhou: tenta a mesma versão de novo depois de 15 min
UPDATE_MAX_BYTES = 2_000_000
SOFTWARE_RETRY_S = 900         # lista de programas que não chegou ao servidor: tenta de novo depois de 15 min
TASK_NAME = "ParqueTecnologicoAgente"   # tarefa agendada do Windows (windows-installer/task_install.ps1)
NTP_DELTA = 2208988800         # segundos entre 1900 e 1970
EXT_TYPE = 0xF0A1              # campo de extensão privado do Parque Tecnológico
HEADER_FMT = "!BBbbII4sQQQQ"   # cabeçalho SNTP, 48 bytes

EXIT_OK, EXIT_NO_REPLY, EXIT_REFUSED = 0, 1, 2

IS_WINDOWS = os.name == "nt"
log = logging.getLogger("parque.agent")

_HW_CACHE: dict | None = None     # inventário de hardware muda raramente: consulta no início e a cada inventory_hours
_HW_TIME = 0.0                    # quando foi a última coleta (epoch)
_KIND_CACHE: str | None = None


# ---------------------------------------------------------------- protocolo SNTP
def to_ntp(ts: float) -> int:
    return (int(ts + NTP_DELTA) << 32) | int((ts % 1) * (2 ** 32))


def from_ntp(value: int) -> float:
    return (value >> 32) - NTP_DELTA + (value & 0xFFFFFFFF) / 2 ** 32


def build_extension(payload: bytes, signature: bytes) -> bytes:
    """Mesmo formato do servidor: tipo(2) | tamanho(2) | tamanho_json(2) | HMAC(32) | json | preenchimento."""
    value = struct.pack("!H", len(payload)) + signature + payload
    total = 4 + len(value)
    pad = (-total) % 4
    total += pad
    if total < 16:
        pad += 16 - total
        total = 16
    return struct.pack("!HH", EXT_TYPE, total) + value + b"\x00" * pad


def parse_extension(data: bytes) -> tuple[bytes, bytes] | None:
    if len(data) < 48 + 16:
        return None
    ext_type, ext_len = struct.unpack("!HH", data[48:52])
    if ext_type != EXT_TYPE or ext_len < 16 or 48 + ext_len > len(data):
        return None
    value = data[52:48 + ext_len]
    (jlen,) = struct.unpack("!H", value[:2])
    if 2 + 32 + jlen > len(value):
        return None
    return value[34:34 + jlen], value[2:34]


def sign(key: str, body: bytes) -> bytes:
    return hmac.new(key.encode(), body, hashlib.sha256).digest()


# ---------------------------------------------------------------- utilitários do sistema
def _run(cmd: list[str], timeout: int = 15) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return out.stdout.strip() if out.returncode == 0 else ""


def _powershell(script: str) -> str:
    """Roda um comando PowerShell e devolve a saída limpa (vazio em qualquer falha)."""
    for exe in ("powershell.exe", "pwsh.exe"):
        try:
            out = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command", script],
                                 capture_output=True, text=True, errors="replace", timeout=25,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired):
            continue
        if out.returncode == 0:
            return out.stdout.strip()
    return ""


def _read(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def _human_bytes(n: float) -> str:
    gb = n / (1024 ** 3)
    if gb >= 1000:
        return f"{gb / 1024:.1f} TB"
    return f"{gb:.0f} GB" if gb >= 10 else f"{gb:.1f} GB"


def norm_mac(value: str) -> str | None:
    hexes = re.sub(r"[^0-9A-Fa-f]", "", value or "")
    if len(hexes) != 12 or hexes in ("000000000000", "FFFFFFFFFFFF", "ffffffffffff"):
        return None
    return ":".join(hexes[i:i + 2] for i in range(0, 12, 2)).upper()


# ---------------------------------------------------------------- rede (IP e MAC da interface que fala com o servidor)
def local_ip_for(server: str, port: int) -> str | None:
    """IP local da interface usada para chegar ao servidor (connect em UDP não envia nada)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect((server, port))
            ip = s.getsockname()[0]
            return None if ip.startswith("0.") else ip
    except OSError:
        return None


def _linux_iface_ipv4(name: str) -> str | None:
    import fcntl   # só existe no Linux/Unix
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            packed = fcntl.ioctl(s.fileno(), 0x8915, struct.pack("256s", name[:15].encode()))   # SIOCGIFADDR
            return socket.inet_ntoa(packed[20:24])
    except OSError:
        return None


def mac_for_ip(ip: str | None) -> str | None:
    if IS_WINDOWS:
        if ip and re.fullmatch(r"[\d.]+", ip):
            out = _powershell(f"(Get-NetAdapter -InterfaceIndex (Get-NetIPAddress -IPAddress '{ip}' "
                              f"-ErrorAction Stop | Select-Object -First 1).InterfaceIndex).MacAddress")
            mac = norm_mac(out)
            if mac:
                return mac
        node = uuid.getnode()
        return None if (node >> 40) & 1 else norm_mac(f"{node:012x}")   # bit "multicast" = MAC inventado pelo Python
    # Linux: interface escolhida pela rota até o servidor, MAC em /sys/class/net/<if>/address
    net = Path("/sys/class/net")
    candidates = sorted(p.name for p in net.iterdir()) if net.exists() else []
    if ip:
        for name in candidates:
            if _linux_iface_ipv4(name) == ip:
                mac = norm_mac(_read(f"/sys/class/net/{name}/address"))
                if mac:
                    return mac
    for name in candidates:     # sem rota identificada: primeira interface física
        if name == "lo" or not Path(f"/sys/class/net/{name}/device").exists():
            continue
        mac = norm_mac(_read(f"/sys/class/net/{name}/address"))
        if mac:
            return mac
    return None


# ---------------------------------------------------------------- inventário de hardware
_NOTEBOOK_CHASSIS = {8, 9, 10, 11, 12, 14, 18, 21, 30, 31, 32}
_SERVER_CHASSIS = {17, 23, 28}


def _os_fallback() -> str:
    """Nome do SO sem WMI: no Python 3.12+ o platform.release() do Windows consulta o WMI, que trava ou
    derruba o processo em máquinas com o serviço WMI com defeito (e no Wine)."""
    if IS_WINDOWS:
        try:
            v = sys.getwindowsversion()
            return f"Windows {'11' if v.major == 10 and v.build >= 22000 else v.major} (build {v.build})"
        except Exception:
            return "Windows"
    return f"{platform.system()} {platform.release()}"


def _windows_hardware() -> dict:
    # wmic foi removido do Windows 11 recente: tudo via CIM (Get-CimInstance), numa só chamada
    script = r"""
$o = @{}
try { $o.cpu = (Get-CimInstance Win32_Processor | Select-Object -First 1).Name } catch {}
try { $o.ram = [string](Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory } catch {}
try { $o.os = (Get-CimInstance Win32_OperatingSystem).Caption } catch {}
try { $o.disks = @(Get-CimInstance Win32_DiskDrive | Select-Object Size, MediaType) } catch {}
try { $o.media = @(Get-PhysicalDisk | ForEach-Object { [string]$_.MediaType }) } catch {}
try { $o.battery = @((Get-CimInstance Win32_Battery).BatteryStatus) } catch {}
try { $o.chassis = @((Get-CimInstance Win32_SystemEnclosure).ChassisTypes) } catch {}
$o | ConvertTo-Json -Compress -Depth 4
"""
    try:
        data = json.loads(_powershell(script) or "{}")
    except ValueError:
        data = {}
    hw: dict = {"os": data.get("os") or _os_fallback(), "cpu": (data.get("cpu") or "").strip() or None}
    try:
        hw["ram"] = _human_bytes(int(data.get("ram") or 0)) if data.get("ram") else None
    except ValueError:
        hw["ram"] = None
    disks = data.get("disks") or []
    if isinstance(disks, dict):
        disks = [disks]
    total = sum(int(d.get("Size") or 0) for d in disks
                if "removable" not in str(d.get("MediaType") or "").lower() and "external" not in str(d.get("MediaType") or "").lower())
    media = [str(m).upper() for m in (data.get("media") or []) if m]
    tipo = "SSD" if "SSD" in media else ("HDD" if "HDD" in media else "")
    hw["disk"] = (f"{tipo} {_human_bytes(total)}".strip()) if total else None
    chassis = {int(c) for c in (data.get("chassis") or []) if str(c).isdigit()}
    has_battery = bool([b for b in (data.get("battery") or []) if b is not None])
    if "server" in (hw["os"] or "").lower() or chassis & _SERVER_CHASSIS:
        hw["kind"] = "server"
    elif has_battery or chassis & _NOTEBOOK_CHASSIS:
        hw["kind"] = "notebook"
    else:
        hw["kind"] = "desktop"
    return hw


def _linux_hardware() -> dict:
    os_name = ""
    for line in _read("/etc/os-release").splitlines():
        if line.startswith("PRETTY_NAME="):
            os_name = line.split("=", 1)[1].strip().strip('"')
    cpu = ""
    for line in _read("/proc/cpuinfo").splitlines():
        if line.lower().startswith(("model name", "hardware", "processor\t: arm")):
            cpu = line.split(":", 1)[1].strip()
            break
    ram = None
    m = re.search(r"MemTotal:\s+(\d+)\s*kB", _read("/proc/meminfo"))
    if m:
        ram = _human_bytes(int(m.group(1)) * 1024)
    total, rotational = 0, set()
    block = Path("/sys/block")
    for dev in (block.iterdir() if block.exists() else []):
        if dev.name.startswith(("loop", "ram", "zram", "sr", "fd", "dm-", "md")) or _read(f"{dev}/removable") == "1":
            continue
        try:
            total += int(_read(f"{dev}/size") or 0) * 512
        except ValueError:
            continue
        rotational.add(_read(f"{dev}/queue/rotational"))
    tipo = "HDD" if "1" in rotational else ("SSD" if "0" in rotational else "")
    chassis = _read("/sys/class/dmi/id/chassis_type")
    chassis_n = int(chassis) if chassis.isdigit() else 0
    has_battery = any(p.name.startswith("BAT") for p in Path("/sys/class/power_supply").glob("*")) \
        if Path("/sys/class/power_supply").exists() else False
    if chassis_n in _SERVER_CHASSIS:
        kind = "server"
    elif has_battery or chassis_n in _NOTEBOOK_CHASSIS:
        kind = "notebook"
    else:
        kind = "desktop"
    return {"os": os_name or f"{platform.system()} {platform.release()}", "cpu": cpu or platform.processor() or None,
            "ram": ram, "disk": (f"{tipo} {_human_bytes(total)}".strip() if total else None), "kind": kind}


def hardware_info(max_age_s: float = DEFAULT_INVENTORY_HOURS * 3600, force: bool = False) -> dict:
    """Inventário (CPU, RAM, disco, SO, tipo de máquina). Em cache: só refaz a consulta quando a coleta
    tem mais de max_age_s segundos (período definido na instalação) ou quando o servidor pede (force)."""
    global _HW_CACHE, _HW_TIME, _KIND_CACHE
    if _HW_CACHE is None or force or time.time() - _HW_TIME >= max_age_s:
        try:
            hw = _windows_hardware() if IS_WINDOWS else _linux_hardware()
        except Exception:
            log.exception("Falha ao coletar inventário de hardware")
            hw = dict(_HW_CACHE or {"os": _os_fallback()})          # mantém a coleta anterior; tenta de novo no próximo período
        _KIND_CACHE = hw.pop("kind", None) or _KIND_CACHE or "desktop"
        if _HW_CACHE is not None and hw != _HW_CACHE:
            log.info("Hardware mudou desde a última coleta: %s", {k: v for k, v in hw.items() if _HW_CACHE.get(k) != v})
        _HW_CACHE, _HW_TIME = hw, time.time()
        log.debug("Coleta de hardware: %s", _HW_CACHE)
    return dict(_HW_CACHE)


def _windows_software() -> list[dict]:
    # base64: a saída do PowerShell vem na página de código do Windows e estragaria os acentos
    script = r"""
$keys = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*'
$list = @(Get-ItemProperty $keys -ErrorAction SilentlyContinue |
  Where-Object { $_.DisplayName -and -not $_.SystemComponent -and -not $_.ParentKeyName } |
  ForEach-Object { @{ n = [string]$_.DisplayName; v = [string]$_.DisplayVersion; p = [string]$_.Publisher } })
[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -InputObject $list -Compress)))
"""
    raw = _powershell(script)
    return json.loads(base64.b64decode(raw).decode("utf-8")) if raw else []


def _linux_software() -> list[dict]:
    out = _run(["dpkg-query", "-W", "-f=${Package}\t${Version}\t${Maintainer}\n"], timeout=30) \
        or _run(["rpm", "-qa", "--qf", "%{NAME}\t%{VERSION}-%{RELEASE}\t%{VENDOR}\n"], timeout=30)
    items = []
    for line in out.splitlines():
        parts = (line.split("\t") + ["", ""])[:3]
        items.append({"n": parts[0], "v": parts[1], "p": parts[2].split("<")[0].strip()})
    return items


def software_info() -> list[dict]:
    """Programas instalados: [{n: nome, v: versão, p: fabricante}]. Vazio em qualquer falha."""
    try:
        return _windows_software() if IS_WINDOWS else _linux_software()
    except Exception:
        log.exception("Falha ao coletar os programas instalados")
        return []


# ---------------------------------------------------------------- identidade estável
def load_agent_id(base_dir: Path, mac: str | None) -> str:
    """agent_id estável: derivado do MAC e persistido em agent_id.txt (sobrevive a troca de placa/IP)."""
    path = base_dir / "agent_id.txt"
    saved = _read(str(path))
    if re.fullmatch(r"[A-Za-z0-9._-]{5,64}", saved or ""):
        return saved
    agent_id = ("pt-" + mac.replace(":", "").lower()) if mac else ("pt-" + uuid.uuid4().hex[:20])
    try:
        path.write_text(agent_id, encoding="utf-8")
    except OSError:
        log.warning("Não foi possível gravar %s; o agent_id será recalculado na próxima execução", path)
    return agent_id


def _net_error(exc) -> str:
    """Erro de rede em português, com o que ele costuma significar."""
    if isinstance(exc, socket.gaierror):
        return "nome do servidor não encontrado"
    if isinstance(exc, (socket.timeout, TimeoutError)) or "timed out" in str(exc).lower():
        return "tempo esgotado (nada respondeu)"
    if isinstance(exc, ConnectionRefusedError) or getattr(exc, "winerror", None) == 10061:
        return "o computador nesse IP recusou a conexão (porta fechada)"
    if getattr(exc, "winerror", None) in (10051, 10065) or getattr(exc, "errno", None) in (101, 113):
        return "servidor inalcançável (sem rota)"
    if getattr(exc, "winerror", None) == 10054 or isinstance(exc, ConnectionResetError):
        return "conexão recusada (porta fechada ou bloqueada)"
    return str(exc) or exc.__class__.__name__


def _version_tuple(v) -> tuple:
    m = re.fullmatch(r"(\d+(?:\.\d+){0,3})", str(v or "").strip())
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def _python_console() -> str:
    """Python para testar o arquivo novo: no Windows o python.exe ao lado do pythonw.exe (este não tem saída)."""
    exe = Path(sys.executable)
    if IS_WINDOWS and exe.name.lower() == "pythonw.exe" and exe.with_name("python.exe").is_file():
        return str(exe.with_name("python.exe"))
    return sys.executable


def restart_self() -> None:
    """Reinicia o agente para carregar o arquivo novo. Linux: exec no mesmo processo (o systemd nem percebe).
    Windows: um cmd separado roda a tarefa agendada de novo assim que este processo termina."""
    logging.shutdown()
    if not IS_WINDOWS:
        os.execv(sys.executable, [sys.executable] + sys.argv)
    # a tarefa ignora um novo início enquanto a instância atual roda: espera ~5 s, tenta, e confirma ~1 min depois
    cmd = (f'ping -n 6 127.0.0.1 >nul & schtasks /Run /TN "{TASK_NAME}" >nul 2>&1 & '
           f'ping -n 61 127.0.0.1 >nul & schtasks /Run /TN "{TASK_NAME}" >nul 2>&1')
    base = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    for flags in (base | 0x01000000, base):          # 0x01000000 = CREATE_BREAKAWAY_FROM_JOB (sai do "job" da tarefa)
        try:
            subprocess.Popen(["cmd.exe", "/c", cmd], creationflags=flags, close_fds=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            break
        except OSError:
            continue
    os._exit(0)


def _ok_line(ack: dict | None) -> str:
    ack = ack or {}
    return f"Servidor confirmou o cadastro (estado: {ack.get('state') or '-'}, nome: {ack.get('name') or '-'})."


# ---------------------------------------------------------------- agente
class Agent:
    def __init__(self, cfg: dict, base_dir: Path):
        self.server = str(cfg["server"]).strip()
        self.port = int(cfg.get("port") or DEFAULT_PORT)
        self.web_port = int(cfg.get("web_port") or DEFAULT_WEB_PORT)
        self.transport = "udp"          # caminho que funcionou por último: "udp" ou "http"
        self.detail = ""                # motivo da última falha/recusa (para o teste e o log)
        self.key = str(cfg["key"])
        self.interval = max(15, min(int(cfg.get("interval") or DEFAULT_INTERVAL), 3600))
        self.inventory_hours = max(1, min(int(cfg.get("inventory_hours") or DEFAULT_INVENTORY_HOURS), 168))
        self.collect_now = False        # o servidor pediu uma coleta de hardware ("Coletar agora" na tela)
        self.software_due = 0.0         # quando mandar a lista de programas (epoch); 0 = no próximo reporte
        self.store_code = str(cfg.get("store_code") or "").strip()
        self.kind = str(cfg.get("kind") or "").strip()
        self.base_dir = base_dir
        self.offset_s = 0.0             # diferença servidor - máquina, medida na última troca
        self.delay_ms: float | None = None
        self.errors: list[str] = []
        self.update_blocked: dict[str, float] = {}     # versão -> quando pode tentar de novo (atualização que falhou)
        ip = local_ip_for(self.server, self.port)
        self.agent_id = load_agent_id(base_dir, mac_for_ip(ip))
        self.last_ip = ip               # IP do último reporte (troca de IP => reporte imediato)

    def payload(self) -> bytes:
        ip = local_ip_for(self.server, self.port)
        self.last_ip = ip or self.last_ip
        hw = hardware_info(self.inventory_hours * 3600, force=self.collect_now)
        self.collect_now = False
        data = {
            "agent_id": self.agent_id, "hostname": socket.gethostname(), "ip": ip, "mac": mac_for_ip(ip),
            "kind": self.kind or _KIND_CACHE, "interval": self.interval, "version": AGENT_VERSION,
            "store_code": self.store_code or None, "os": hw.get("os"), "cpu": hw.get("cpu"),
            "ram": hw.get("ram"), "disk": hw.get("disk"),
            "inv_ts": round(_HW_TIME + self.offset_s), "inv_h": self.inventory_hours,
            "delay_ms": self.delay_ms, "offset_ms": round(self.offset_s * 1000, 1),
            "errors": self.errors[:5],
            "ts": time.time() + self.offset_s,     # já corrigido pelo relógio do servidor (janela anti-replay de 120 s)
            "nonce": secrets.token_hex(12),
        }
        return json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

    def exchange_udp(self, timeout: float = 4.0) -> tuple[int, dict | None]:
        """Uma troca SNTP. Devolve (código de saída, recibo)."""
        self.detail = ""
        body = self.payload()
        t1 = time.time()
        header = struct.pack(HEADER_FMT, (4 << 3) | 3, 0, 0, 0, 0, 0, b"\x00" * 4, 0, 0, 0, to_ntp(t1))
        packet = header + build_extension(body, sign(self.key, body))
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.settimeout(timeout)
                s.sendto(packet, (self.server, self.port))
                while True:
                    data, addr = s.recvfrom(4096)
                    if len(data) >= 48 and data[24:32] == header[40:48]:     # resposta a ESTE pedido
                        break
        except socket.timeout:
            self.detail = f"tempo esgotado ({timeout:.0f} s sem resposta)"
            return EXIT_NO_REPLY, None
        except OSError as exc:
            self.detail = _net_error(exc)
            log.warning("Erro de rede ao falar com %s:%s/udp: %s", self.server, self.port, exc)
            return EXIT_NO_REPLY, None
        t4 = time.time()
        fields = struct.unpack(HEADER_FMT, data[:48])
        t2, t3 = from_ntp(fields[9]), from_ntp(fields[10])
        self.offset_s = ((t2 - t1) + (t3 - t4)) / 2
        self.delay_ms = round(max(0.0, (t4 - t1) - (t3 - t2)) * 1000, 2)
        ext = parse_extension(data)
        refused = "chave (AGENT_KEY) diferente da do servidor ou relógio da máquina muito errado"
        if not ext:
            self.detail = refused
            return EXIT_REFUSED, None
        ack_body, ack_sig = ext
        if not hmac.compare_digest(sign(self.key, ack_body), ack_sig):
            self.detail = refused
            return EXIT_REFUSED, None
        try:
            return EXIT_OK, json.loads(ack_body.decode("utf-8"))
        except ValueError:
            self.detail = "recibo ilegível"
            return EXIT_REFUSED, None

    def exchange_http(self, timeout: float = 8.0) -> tuple[int, dict | None]:
        """Mesmo pacote assinado, por HTTP na porta web (POST /api/agent/report). Devolve (código, recibo)."""
        self.detail = ""
        body = self.payload()
        req = urllib.request.Request(
            f"http://{self.server}:{self.web_port}/api/agent/report", data=body, method="POST",
            headers={"Content-Type": "application/json", "X-Agent-Signature": sign(self.key, body).hex(),
                     "User-Agent": f"ParqueAgente/{AGENT_VERSION}"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # rede local: ignora proxy do sistema
        t1 = time.time()
        try:
            with opener.open(req, timeout=timeout) as resp:
                t4 = time.time()
                self._clock_from_http(resp.headers.get("Date"), t1, t4)
                self.delay_ms = round((t4 - t1) * 1000, 2)
                return EXIT_OK, json.loads(resp.read(65536).decode("utf-8"))
        except urllib.error.HTTPError as exc:
            self._clock_from_http(exc.headers.get("Date") if exc.headers else None, t1, time.time())
            try:
                msg = json.loads(exc.read(4096).decode("utf-8"))["detail"]["message"]
            except Exception:
                msg = exc.reason
            self.detail = f"HTTP {exc.code}: {msg}"
            if exc.code in (401, 403):
                return EXIT_REFUSED, None
            if exc.code == 404:
                self.detail += " (nesse IP/porta existe um site, mas não é o Parque Tecnológico)"
            return EXIT_NO_REPLY, None
        except urllib.error.URLError as exc:
            self.detail = _net_error(exc.reason)
            return EXIT_NO_REPLY, None
        except (OSError, ValueError) as exc:
            self.detail = _net_error(exc)
            return EXIT_NO_REPLY, None

    def send_software(self) -> None:
        """Manda a lista de programas por HTTP e agenda o próximo envio (junto com a coleta de hardware)."""
        items = software_info()
        self.software_due = time.time() + SOFTWARE_RETRY_S
        if not items:
            log.warning("Lista de programas vazia: nova tentativa em %s min", SOFTWARE_RETRY_S // 60)
            return
        body = json.dumps({"agent_id": self.agent_id, "items": items, "ts": time.time() + self.offset_s, "nonce": secrets.token_hex(12)},
                          separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"http://{self.server}:{self.web_port}/api/agent/software", data=body, method="POST",
            headers={"Content-Type": "application/json", "X-Agent-Signature": sign(self.key, body).hex(),
                     "User-Agent": f"ParqueAgente/{AGENT_VERSION}"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=30) as resp:
                ack = json.loads(resp.read(4096).decode("utf-8"))
        except (OSError, ValueError) as exc:
            log.warning("Lista de programas não chegou ao servidor (%s): nova tentativa em %s min", exc, SOFTWARE_RETRY_S // 60)
            return
        self.software_due = time.time() + self.inventory_hours * 3600
        log.info("Lista de programas enviada: %s itens (%s novos, %s removidos)", ack.get("total"), ack.get("added"), ack.get("removed"))

    def try_update(self, offer) -> bool:
        """Atualização remota: baixa a versão oferecida no recibo, confere, troca o arquivo e reinicia.
        Devolve False (e mantém a versão atual) em qualquer falha."""
        if not isinstance(offer, dict):
            return False
        version, sha = str(offer.get("version") or ""), str(offer.get("sha256") or "").lower()
        if not _version_tuple(version) or _version_tuple(version) <= _version_tuple(AGENT_VERSION) \
                or not re.fullmatch(r"[0-9a-f]{64}", sha) or self.update_blocked.get(version, 0) > time.time():
            return False
        target = Path(__file__).resolve()
        new, backup = target.with_name(target.name + ".new"), target.with_name(target.name + ".bak")
        log.info("Servidor oferece o agente %s (atual %s): baixando", version, AGENT_VERSION)
        try:
            data = self._download_update(version)
            if hashlib.sha256(data).hexdigest() != sha:
                raise ValueError("SHA-256 do arquivo baixado não confere com o do recibo")
            if f'AGENT_VERSION = "{version}"'.encode() not in data:
                raise ValueError("arquivo baixado não é a versão oferecida")
            new.write_bytes(data)
            test = subprocess.run([_python_console(), str(new), "--version"], capture_output=True, text=True, errors="replace",
                                  timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if test.returncode != 0 or version not in (test.stdout + test.stderr):
                raise ValueError(f"a versão nova não passou no teste (código {test.returncode}): {(test.stderr or test.stdout).strip()[-300:]}")
            shutil.copy2(target, backup)
            os.replace(new, target)
        except Exception as exc:
            self.update_blocked[version] = time.time() + UPDATE_RETRY_S
            log.warning("Atualização para %s falhou, continuando na %s (nova tentativa em %s min): %s",
                        version, AGENT_VERSION, UPDATE_RETRY_S // 60, exc)
            try:
                new.unlink()
            except OSError:
                pass
            return False
        log.info("Agente atualizado %s -> %s (anterior guardado em %s); reiniciando", AGENT_VERSION, version, backup.name)
        restart_self()
        return True

    def _download_update(self, version: str) -> bytes:
        body = json.dumps({"agent_id": self.agent_id, "version": AGENT_VERSION, "want": version,
                           "ts": time.time() + self.offset_s, "nonce": secrets.token_hex(12)}, separators=(",", ":")).encode()
        req = urllib.request.Request(
            f"http://{self.server}:{self.web_port}/api/agent/update", data=body, method="POST",
            headers={"Content-Type": "application/json", "X-Agent-Signature": sign(self.key, body).hex(),
                     "User-Agent": f"ParqueAgente/{AGENT_VERSION}"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=30) as resp:
            data = resp.read(UPDATE_MAX_BYTES + 1)
            signature = resp.headers.get("X-Agent-Signature") or ""
        if len(data) > UPDATE_MAX_BYTES:
            raise ValueError("arquivo grande demais")
        try:
            ok = hmac.compare_digest(sign(self.key, data), bytes.fromhex(signature))
        except ValueError:
            ok = False
        if not ok:
            raise ValueError("assinatura do arquivo inválida")
        return data

    def _clock_from_http(self, date_header: str | None, t1: float, t4: float) -> None:
        """Mede a diferença de relógio pelo cabeçalho Date da resposta (precisão de ~1 s, basta para a janela de 120 s)."""
        try:
            server_ts = parsedate_to_datetime(date_header).timestamp()
        except Exception:
            return
        local_mid = (t1 + t4) / 2
        if abs(server_ts - local_mid) > 2:
            self.offset_s = server_ts - local_mid

    def report_via(self, transport: str) -> tuple[int, dict | None]:
        exchange = self.exchange_udp if transport == "udp" else self.exchange_http
        before = self.offset_s
        code, ack = exchange()
        if code == EXIT_REFUSED and abs(self.offset_s) > 60 and abs(self.offset_s - before) > 1:
            # recusa pode ser só o relógio da máquina fora da janela: tenta de novo já corrigido
            log.info("Relógio da máquina difere %.0f s do servidor; reenviando com horário corrigido", self.offset_s)
            code, ack = exchange()
        return code, ack

    def report(self) -> tuple[int, dict | None]:
        """Tenta pelo caminho que funcionou por último e, sem resposta, pelo outro (UDP <-> HTTP)."""
        code, ack = EXIT_NO_REPLY, None
        for transport in [self.transport] + [t for t in ("udp", "http") if t != self.transport]:
            code, ack = self.report_via(transport)
            if code == EXIT_NO_REPLY:
                log.debug("Sem resposta por %s: %s", transport, self.detail)
                continue
            if code == EXIT_OK and transport != self.transport:
                log.info("Comunicação passou a usar %s", "HTTP (porta %s/tcp)" % self.web_port if transport == "http"
                         else "SNTP (porta %s/udp)" % self.port)
                self.transport = transport
            break
        if code == EXIT_OK and ack:
            try:
                self.interval = max(15, min(int(ack.get("interval") or self.interval), 3600))
            except (TypeError, ValueError):
                pass
            if ack.get("collect"):
                log.info("Servidor pediu uma nova coleta de hardware")
                self.collect_now = True
                self.software_due = 0.0
        return code, ack

    def diagnose(self) -> tuple[int, list[str]]:
        """Teste do instalador (--once): tenta os dois caminhos e explica o resultado em português."""
        local = local_ip_for(self.server, self.port)
        lines = [f"Servidor: {self.server}   (este computador: {local or 'sem rota para o servidor'})", ""]

        code_udp, ack = EXIT_NO_REPLY, None
        for _ in range(2):
            code_udp, ack = self.report_via("udp")
            if code_udp != EXIT_NO_REPLY:
                break
        udp_detail = self.detail
        lines.append(f"1) SNTP  porta {self.port}/udp:  " + {EXIT_OK: "OK", EXIT_REFUSED: "RECUSADO - " + udp_detail}
                     .get(code_udp, "SEM RESPOSTA - " + udp_detail))
        if code_udp == EXIT_OK:
            return EXIT_OK, lines + ["", _ok_line(ack), self._inventory_line()]
        if code_udp == EXIT_REFUSED:
            return EXIT_REFUSED, lines + ["", "O servidor respondeu, mas não aceitou o pacote.",
                                          "Confira a chave dos agentes (AGENT_KEY do .env do servidor) e a data/hora deste computador."]

        code_http, ack = self.report_via("http")
        http_detail = self.detail
        lines.append(f"2) HTTP  porta {self.web_port}/tcp:  " + {EXIT_OK: "OK", EXIT_REFUSED: "RECUSADO - " + http_detail}
                     .get(code_http, "FALHOU - " + http_detail))
        lines.append("")
        if code_http == EXIT_OK:
            self.transport = "http"
            return EXIT_OK, lines + [_ok_line(ack), self._inventory_line(),
                                     f"A porta UDP {self.port} está bloqueada no caminho até o servidor; o agente vai usar",
                                     f"a porta web {self.web_port}/tcp (funciona normalmente). Para usar o UDP, libere-o no roteador/UTM."]
        if code_http == EXIT_REFUSED:
            return EXIT_REFUSED, lines + ["O servidor respondeu pela porta web, mas não aceitou o pacote.",
                                          "Confira a chave dos agentes (AGENT_KEY do .env do servidor) e a data/hora deste computador."]
        low = http_detail.lower()
        if "recusou a conexão" in low or "não é o parque" in low:
            hint = (f"Existe uma máquina em {self.server}, mas ela não é o servidor do Parque Tecnológico. "
                    "Confira o IP do servidor (o mesmo usado para abrir o sistema no navegador).")
        elif "nome" in low and "não encontrado" in low:
            hint = "O nome do servidor não foi encontrado. Use o IP do servidor."
        elif not local or "sem rota" in low or "inalcançável" in low:
            hint = "Este computador não tem rota até o servidor. Confira o IP, o cabo/rede e o gateway."
        else:
            hint = (f"Nada respondeu em {self.server}. Confira se esse é o IP do servidor (teste abrindo "
                    f"http://{self.server}:{self.web_port} no navegador) e se o roteador/UTM da loja libera o acesso.")
        return EXIT_NO_REPLY, lines + [hint, "O agente fica instalado e continua tentando sozinho."]

    def _inventory_line(self) -> str:
        hw = hardware_info(self.inventory_hours * 3600)
        found = ", ".join(f"{label} {hw[k]}" for k, label in (("cpu", "CPU"), ("ram", "RAM"), ("disk", "disco")) if hw.get(k))
        return f"Coleta de hardware a cada {self.inventory_hours} h" + (f" ({found})." if found else ".")

    def wait_or_ip_change(self, seconds: float) -> bool:
        """Espera até o próximo reporte. Devolve True (antes do tempo) se o IP da máquina mudou."""
        end = time.monotonic() + seconds
        while True:
            left = end - time.monotonic()
            if left <= 0:
                return False
            time.sleep(min(IP_WATCH_S, left))
            ip = local_ip_for(self.server, self.port)
            if ip and self.last_ip and ip != self.last_ip:      # sem rede (None) não é troca: espera o IP novo
                log.info("IP da máquina mudou: %s -> %s; informando o servidor agora", self.last_ip, ip)
                return True

    def run_forever(self) -> None:
        log.info("Agente %s iniciado: servidor %s:%s/udp, intervalo %ss, coleta de hardware a cada %s h, agent_id %s",
                 AGENT_VERSION, self.server, self.port, self.interval, self.inventory_hours, self.agent_id)
        backoff = 5
        while True:
            try:
                code, ack = self.report()
            except Exception:
                log.exception("Falha inesperada no envio")
                code, ack = EXIT_NO_REPLY, None
            if code == EXIT_OK:
                log.info("Recibo do servidor: estado=%s nome=%s", ack.get("state"), ack.get("name"))
                if ack.get("update"):
                    try:
                        self.try_update(ack["update"])      # deu certo: reinicia aqui mesmo na versão nova
                    except Exception:
                        log.exception("Falha inesperada na atualização do agente")
                if time.time() >= self.software_due:
                    try:
                        self.send_software()
                    except Exception:
                        log.exception("Falha inesperada ao enviar a lista de programas")
                backoff = 5
                wait = self.interval
            else:
                if code == EXIT_REFUSED:
                    log.warning("Servidor respondeu mas recusou o pacote: confira a chave (AGENT_KEY) e o relógio da máquina")
                else:
                    log.warning("Sem resposta de %s (UDP %s nem HTTP %s): %s", self.server, self.port, self.web_port, self.detail)
                wait = min(backoff, MAX_BACKOFF_S)
                backoff = min(backoff * 2, MAX_BACKOFF_S)
            if self.wait_or_ip_change(wait + random.uniform(0, 2)):
                backoff = 5                 # rede nova: reconexão recomeça da espera mínima


# ---------------------------------------------------------------- linha de comando
def setup_logging(base_dir: Path, to_file: bool, verbose: bool) -> None:
    # pythonw.exe (tarefa agendada, sem janela) não tem console: sys.stderr é None
    handlers: list[logging.Handler] = [logging.StreamHandler()] if sys.stderr is not None else []
    if to_file:
        try:
            (base_dir / "logs").mkdir(parents=True, exist_ok=True)
            handlers.append(logging.handlers.RotatingFileHandler(base_dir / "logs" / "agent.log", maxBytes=1_000_000,
                                                                 backupCount=3, encoding="utf-8"))
        except OSError:
            pass
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, handlers=handlers,
                        format="%(asctime)s [%(levelname)s] %(message)s")


def read_config_text(path: Path) -> str:
    """Lê o config.json (utf-8-sig: aceita BOM). Arquivo momentaneamente travado por outro programa
    (antivírus, a tarefa do agente iniciando) dá o mesmo PermissionError: tenta algumas vezes."""
    for attempt in range(5):
        try:
            return path.read_text(encoding="utf-8-sig")
        except PermissionError as exc:
            if attempt == 4 or getattr(exc, "winerror", None) not in (32, 33):     # 32/33 = arquivo em uso
                raise
            time.sleep(0.5)
    raise AssertionError("inalcançável")


def config_access_report(path: Path, exc: OSError) -> str:
    """Explica por que o config.json não pôde ser lido (vai para a tela de teste do instalador)."""
    winerror = getattr(exc, "winerror", None)
    lines = [f"Não foi possível ler {path}: {exc}"]
    if winerror in (32, 33):
        lines.append("O arquivo está aberto/travado por outro programa (provavelmente o antivírus). Clique em Testar novamente.")
    else:
        lines.append("As permissões do arquivo não deixam este processo lê-lo. Execute o instalador de novo como Administrador;"
                     " ele refaz as permissões da pasta.")
    if IS_WINDOWS:
        try:
            import ctypes
            admin = bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            admin = None
        lines.append(f"Processo com direitos de Administrador: {'sim' if admin else 'não' if admin is False else 'desconhecido'}"
                     f" (usuário: {os.environ.get('USERNAME', '?')})")
        acl = _run(["icacls", str(path)])
        if acl:
            lines += ["", "Permissões atuais (icacls):", acl]
    return "\n".join(lines)


def write_result(path: str | None, text: str) -> None:
    """Relatório do teste (--once --result-file): o instalador (Inno Setup) lê na página de código do Windows."""
    if not path:
        return
    try:
        Path(path).write_text(text, encoding="cp1252" if IS_WINDOWS else "utf-8", errors="replace")
    except OSError as exc:
        print(f"não foi possível gravar {path}: {exc}", file=sys.stderr)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):     # console do Windows em cp1252 quebrava com acentos
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="Agente de telemetria do Parque Tecnológico (SNTP, porta UDP 58123).")
    ap.add_argument("--config", help="caminho do config.json (padrão: config.json ao lado deste arquivo)")
    ap.add_argument("--server", help="IP ou nome do servidor do Parque")
    ap.add_argument("--port", type=int, help=f"porta UDP do servidor (padrão {DEFAULT_PORT})")
    ap.add_argument("--web-port", type=int, help=f"porta web (TCP) do sistema, caminho alternativo (padrão {DEFAULT_WEB_PORT})")
    ap.add_argument("--key", help="AGENT_KEY (a mesma do .env do servidor)")
    ap.add_argument("--interval", type=int, help=f"segundos entre envios (padrão {DEFAULT_INTERVAL})")
    ap.add_argument("--inventory-hours", type=int, help=f"coleta de hardware a cada N horas, 1 a 168 (padrão {DEFAULT_INVENTORY_HOURS})")
    ap.add_argument("--store-code", help="nº da loja (opcional; adianta a adoção)")
    ap.add_argument("--kind", choices=["desktop", "notebook", "server"], help="força o tipo da máquina")
    ap.add_argument("--once", action="store_true", help="teste: tenta UDP e HTTP, explica o resultado e sai com 0 (ok), 2 (chave recusada) ou 1 (sem resposta)")
    ap.add_argument("--result-file", help="com --once: grava também o relatório do teste neste arquivo")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--version", action="version", version=AGENT_VERSION)
    args = ap.parse_args()

    config_path = Path(args.config) if args.config else Path(__file__).resolve().with_name("config.json")
    cfg: dict = {}
    if config_path.exists():
        try:
            cfg = json.loads(read_config_text(config_path))
        except OSError as exc:
            msg = config_access_report(config_path, exc)
            print(msg, file=sys.stderr)
            if args.once:
                write_result(args.result_file, "RESULTADO: SEM ACESSO À CONFIGURAÇÃO\n\n" + msg)
            return EXIT_NO_REPLY
        except ValueError as exc:
            msg = f"config.json inválido ({config_path}): {exc}"
            print(msg, file=sys.stderr)
            if args.once:
                write_result(args.result_file, "RESULTADO: ERRO NA CONFIGURAÇÃO\n\n" + msg + "\nExecute o instalador de novo.")
            return EXIT_NO_REPLY
    # argumento só sobrepõe o config.json quando vier explicitamente na linha de comando
    for key, value in (("server", args.server), ("port", args.port), ("web_port", args.web_port), ("key", args.key), ("interval", args.interval),
                       ("inventory_hours", args.inventory_hours), ("store_code", args.store_code), ("kind", args.kind)):
        if value is not None:
            cfg[key] = value
    if not cfg.get("server") or not cfg.get("key"):
        msg = "Informe o servidor e a chave (--server/--key ou config.json)."
        print(msg, file=sys.stderr)
        if args.once:
            write_result(args.result_file, "RESULTADO: ERRO NA CONFIGURAÇÃO\n\n" + msg + f"\nArquivo lido: {config_path}"
                         "\nExecute o instalador de novo informando o IP do servidor e a chave dos agentes.")
        return EXIT_NO_REPLY

    base_dir = config_path.resolve().parent if config_path.exists() else Path(__file__).resolve().parent
    setup_logging(base_dir, to_file=not args.once, verbose=args.verbose)

    if args.once:
        # falha "dura" do processo (ex.: WMI com defeito derrubando o Python) não passa pelo except:
        # o faulthandler deixa a pilha em logs/teste_falha.log para o suporte
        crash_file = None
        try:
            (base_dir / "logs").mkdir(parents=True, exist_ok=True)
            crash_file = open(base_dir / "logs" / "teste_falha.log", "w", encoding="utf-8")
            faulthandler.enable(crash_file)
        except OSError:
            pass
        try:
            agent = Agent(cfg, base_dir)
            code, lines = agent.diagnose()
            lines.insert(0, {EXIT_OK: "RESULTADO: OK", EXIT_REFUSED: "RESULTADO: CHAVE RECUSADA"}.get(code, "RESULTADO: SEM RESPOSTA"))
            text = "\n".join(lines)
        except Exception as exc:
            code = EXIT_NO_REPLY
            text = ("RESULTADO: ERRO NO AGENTE\n\n"
                    f"O agente falhou antes de concluir o teste: {exc.__class__.__name__}: {exc}\n"
                    f"Envie este texto ao suporte. Versão do agente: {AGENT_VERSION}, Python {platform.python_version()}.\n\n"
                    + traceback.format_exc())
        print(text)
        write_result(args.result_file, text)
        if crash_file:
            faulthandler.disable()
            crash_file.close()
        return code

    agent = Agent(cfg, base_dir)
    agent.run_forever()
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
