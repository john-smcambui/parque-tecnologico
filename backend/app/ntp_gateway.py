"""
Gateway SNTP/NTP (UDP).

Responde como um servidor de horário comum (SNTP v4, 48 bytes) para qualquer cliente e, quando o pacote
traz um campo de extensão NTP assinado (HMAC-SHA256 com a AGENT_KEY), também recebe a telemetria do agente
e devolve o "recibo" no mesmo formato. Assim os agentes falam com o servidor pela porta UDP 123, que costuma
estar liberada em qualquer rede.

Formato do campo de extensão (RFC 7822): tipo(2) | tamanho total(2) | valor | preenchimento até múltiplo de 4
Valor: tamanho_json(2) | assinatura HMAC-SHA256(32) | json(UTF-8)
"""
import json
import logging
import socket
import struct
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import agent_ingest
from .config import settings
from .ratelimit import limiter

log = logging.getLogger("parque.sntp")

NTP_DELTA = 2208988800          # segundos entre 1900 e 1970
EXT_TYPE = 0xF0A1               # campo de extensão privado do Parque Tecnológico
HEADER_FMT = "!BBbbII4sQQQQ"                # 48 bytes


def to_ntp(ts: float) -> int:
    return (int(ts + NTP_DELTA) << 32) | int((ts % 1) * (2 ** 32))


def from_ntp(value: int) -> float:
    return (value >> 32) - NTP_DELTA + (value & 0xFFFFFFFF) / 2 ** 32


def build_extension(payload: bytes, signature: bytes) -> bytes:
    value = struct.pack("!H", len(payload)) + signature + payload
    total = 4 + len(value)
    pad = (-total) % 4
    total += pad
    if total < 16:
        pad += 16 - total
        total = 16
    return struct.pack("!HH", EXT_TYPE, total) + value + b"\x00" * pad


def parse_extension(data: bytes) -> tuple[bytes, bytes] | None:
    """Devolve (json, assinatura) se houver o campo de extensão do Parque; None caso contrário."""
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


def handle_datagram(data: bytes, addr: tuple) -> bytes | None:
    if len(data) < 48:
        return None
    t2 = time.time()
    li_vn_mode = data[0]
    version, mode = (li_vn_mode >> 3) & 0x7, li_vn_mode & 0x7
    if mode != 3 or version < 3:
        return None
    ok, _ = limiter.hit(f"ntp:{addr[0]}", settings.NTP_RATE_PER_MIN, 60)
    if not ok:
        return None
    orig_tx = data[40:48]
    t3 = time.time()
    header = struct.pack(HEADER_FMT, (min(version, 4) << 3) | 4, 2, min(data[2], 17), -20, 0, 0x00000100, b"PARQ",
                         to_ntp(t3), struct.unpack("!Q", orig_tx)[0], to_ntp(t2), to_ntp(t3))
    ext = parse_extension(data)
    if not ext:
        return header                       # servidor de horário comum: resposta de 48 bytes, sem amplificação
    body, signature = ext
    try:
        payload = agent_ingest.verify_and_parse(body, signature)
        ack = agent_ingest.ingest(payload, addr[0])
    except agent_ingest.AgentAuthError as exc:
        log.warning("Pacote de agente recusado de %s: %s", addr[0], exc)
        return header
    except Exception:
        log.exception("Erro ao processar telemetria de %s", addr[0])
        return header
    ack["server_time"] = t3
    ack_bytes = json.dumps(ack, separators=(",", ":")).encode()
    return header + build_extension(ack_bytes, agent_ingest.sign(ack_bytes))


class Gateway:
    def __init__(self):
        self.sock: socket.socket | None = None
        self.pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="sntp")
        self.stop_event = threading.Event()

    def _serve(self, data, addr):
        try:
            reply = handle_datagram(data, addr)
            if reply:
                self.sock.sendto(reply, addr)
        except Exception:
            log.exception("Falha ao responder %s", addr)

    def run(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((settings.NTP_BIND, settings.NTP_PORT))
        self.sock.settimeout(1.0)
        log.info("Gateway SNTP ouvindo em %s:%s/udp", settings.NTP_BIND, settings.NTP_PORT)
        while not self.stop_event.is_set():
            try:
                data, addr = self.sock.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                break
            self.pool.submit(self._serve, data, addr)

    def start(self):
        threading.Thread(target=self.run, daemon=True, name="sntp-gateway").start()

    def stop(self):
        self.stop_event.set()
        if self.sock:
            self.sock.close()


gateway = Gateway()
