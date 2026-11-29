#!/usr/bin/env bash
# =============================================================================
# Parque Tecnológico - instalador do agente no Linux (Ubuntu/Debian/CentOS/RHEL)
#
# Instala em /opt/parque-agent como serviço systemd "parque-agent.service"
# (Restart=always, sobe sozinho no boot) e faz um teste de comunicação no fim.
#
# Uso (como root):
#   sudo ./install_linux.sh --server 192.168.10.5 --key SUA_AGENT_KEY [--store-code 001]
#                           [--port 58123] [--interval 60] [--inventory-hours 24] [--kind desktop|notebook|server]
#   sudo ./install_linux.sh          # já instalado: só troca o agente pela versão deste pacote (mantém o config.json)
# =============================================================================
set -euo pipefail

INSTALL_DIR="/opt/parque-agent"
SERVICE="parque-agent"
SERVER=""; KEY=""; PORT=58123; INTERVAL=60; INVENTORY_HOURS=24; STORE_CODE=""; KIND=""

uso() { sed -n '9,12p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }

while [ $# -gt 0 ]; do
    case "$1" in
        --server)     SERVER="${2:-}"; shift 2 ;;
        --key)        KEY="${2:-}"; shift 2 ;;
        --port)       PORT="${2:-}"; shift 2 ;;
        --interval)   INTERVAL="${2:-}"; shift 2 ;;
        --inventory-hours) INVENTORY_HOURS="${2:-}"; shift 2 ;;
        --store-code) STORE_CODE="${2:-}"; shift 2 ;;
        --kind)       KIND="${2:-}"; shift 2 ;;
        -h|--help)    uso ;;
        *) echo "Opção desconhecida: $1"; uso ;;
    esac
done

[ "$(id -u)" -eq 0 ] || { echo "Rode como root (sudo $0 ...)."; exit 1; }

# sem --server/--key numa máquina que já tem o agente: só atualiza o arquivo (agentes até a 1.4.0 não se atualizam sozinhos)
if [ -z "$SERVER" ] && [ -z "$KEY" ] && [ -f "$INSTALL_DIR/config.json" ]; then
    SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    [ -f "$SRC_DIR/parque_agent.py" ] || { echo "parque_agent.py não encontrado ao lado deste script ($SRC_DIR)."; exit 1; }
    [ -f "$INSTALL_DIR/parque_agent.py" ] && cp -p "$INSTALL_DIR/parque_agent.py" "$INSTALL_DIR/parque_agent.py.bak"
    install -m 0755 "$SRC_DIR/parque_agent.py" "$INSTALL_DIR/parque_agent.py"
    systemctl restart "$SERVICE"
    echo "Agente atualizado para $(python3 "$INSTALL_DIR/parque_agent.py" --version) (configuração mantida). Logs: journalctl -u $SERVICE -f"
    exit 0
fi
[ -n "$SERVER" ] && [ -n "$KEY" ] || { echo "Informe --server e --key."; uso; }
[[ "$PORT" =~ ^[0-9]+$ ]] && [[ "$INTERVAL" =~ ^[0-9]+$ ]] || { echo "--port e --interval devem ser números."; exit 1; }
[[ "$INVENTORY_HOURS" =~ ^[0-9]+$ ]] && (( INVENTORY_HOURS >= 1 && INVENTORY_HOURS <= 168 )) || { echo "--inventory-hours deve ser de 1 a 168."; exit 1; }

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
[ -f "$SRC_DIR/parque_agent.py" ] || { echo "parque_agent.py não encontrado ao lado deste script ($SRC_DIR)."; exit 1; }

PY="$(command -v python3 || true)"
if [ -z "$PY" ]; then
    echo "Python 3 não encontrado. Instale com: apt install python3   (ou: dnf install python3)"
    exit 1
fi
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' || { echo "É preciso Python 3.8 ou mais novo."; exit 1; }

echo "==> Instalando em $INSTALL_DIR"
systemctl stop "$SERVICE" 2>/dev/null || true
mkdir -p "$INSTALL_DIR/logs"
install -m 0755 "$SRC_DIR/parque_agent.py" "$INSTALL_DIR/parque_agent.py"

# config.json só legível pelo root: contém a chave dos agentes
umask 077
"$PY" - "$INSTALL_DIR/config.json" "$SERVER" "$PORT" "$KEY" "$INTERVAL" "$STORE_CODE" "$KIND" "$INVENTORY_HOURS" <<'EOF'
import json, sys
path, server, port, key, interval, store, kind, inventory_hours = sys.argv[1:9]
cfg = {"server": server, "port": int(port), "key": key, "interval": int(interval), "inventory_hours": int(inventory_hours),
       "store_code": store, "kind": kind}
open(path, "w", encoding="utf-8").write(json.dumps(cfg, indent=2))
EOF
chmod 600 "$INSTALL_DIR/config.json"
umask 022

cat > "/etc/systemd/system/$SERVICE.service" <<EOF
[Unit]
Description=Parque Tecnologico - agente de telemetria
Wants=network-online.target
After=network-online.target

[Service]
Type=simple
ExecStart=$PY $INSTALL_DIR/parque_agent.py --config $INSTALL_DIR/config.json
WorkingDirectory=$INSTALL_DIR
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now "$SERVICE"

echo "==> Teste de comunicação com $SERVER:$PORT/udp"
set +e
"$PY" "$INSTALL_DIR/parque_agent.py" --config "$INSTALL_DIR/config.json" --once
CODE=$?
set -e
case "$CODE" in
    0) echo "Teste de comunicacao: OK (codigo 0) - o equipamento já aparece em Adoção de Equipamentos." ;;
    2) echo "Teste de comunicacao: CHAVE RECUSADA (codigo 2) - confira --key com a AGENT_KEY do .env do servidor." ;;
    *) echo "Teste de comunicacao: SEM RESPOSTA (codigo $CODE) - confira o IP do servidor e se a porta UDP $PORT está liberada." ;;
esac

echo
echo "Pasta:    $INSTALL_DIR"
echo "Serviço:  systemctl status $SERVICE"
echo "Logs:     journalctl -u $SERVICE -f    (ou $INSTALL_DIR/logs/agent.log)"
exit "$CODE"
