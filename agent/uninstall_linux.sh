#!/usr/bin/env bash
# =============================================================================
# Parque Tecnológico - remove o agente do Linux (serviço systemd + /opt/parque-agent)
# Uso: sudo ./uninstall_linux.sh
# O equipamento continua cadastrado no servidor: quem apaga é a tela de Equipamentos.
# =============================================================================
set -euo pipefail

INSTALL_DIR="/opt/parque-agent"
SERVICE="parque-agent"

[ "$(id -u)" -eq 0 ] || { echo "Rode como root (sudo $0)."; exit 1; }

systemctl disable --now "$SERVICE" 2>/dev/null || true
rm -f "/etc/systemd/system/$SERVICE.service"
systemctl daemon-reload
pkill -f "$INSTALL_DIR/parque_agent.py" 2>/dev/null || true
rm -rf "$INSTALL_DIR"

echo "Agente removido."
echo "Observação: o equipamento continua cadastrado no servidor; para apagá-lo use a tela Equipamentos."
