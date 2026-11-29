#!/usr/bin/env bash
# =============================================================================
# Compila o Conector (UltraVNC e AnyDesk) para Windows:
#   1) ParqueConector.cs -> build/ParqueConector.exe   (Mono, imagem Docker "mono"; roda no .NET Framework 4)
#   2) ParqueConector.iss -> agent/dist/ParqueConector-Setup-<versão>.exe   (Inno Setup, amake/innosetup)
#   3) copia para <pasta acima do projeto>/instaladores/clientes e para web/public/downloads
#      (nome sem versão, link fixo usado em Minhas preferências; reconstrua o container web depois:
#       docker compose up -d --build web)
# Uso: ./agent/windows-connector/build.sh
# =============================================================================
set -euo pipefail

MONO_IMAGE="mono:6.12"
INNO_IMAGE="amake/innosetup:latest"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENT_DIR="$(dirname "$HERE")"
PROJECT_DIR="$(dirname "$AGENT_DIR")"
INSTALLERS_DIR="${INSTALLERS_DIR:-$(dirname "$PROJECT_DIR")/instaladores/clientes}"
DOWNLOADS_DIR="$PROJECT_DIR/web/public/downloads"
VERSION="$(sed -n 's/^#define AppVersion "\(.*\)"/\1/p' "$HERE/ParqueConector.iss")"
mkdir -p "$HERE/build" "$AGENT_DIR/dist" "$INSTALLERS_DIR" "$DOWNLOADS_DIR"

echo "==> Compilando ParqueConector.exe (Mono)"
docker run --rm -u "$(id -u):$(id -g)" -v "$HERE":/src -w /src "$MONO_IMAGE" \
    mcs -nologo -optimize+ -target:winexe -platform:anycpu -sdk:4.5 \
        -r:System.Windows.Forms.dll -out:build/ParqueConector.exe ParqueConector.cs

echo "==> Compilando o instalador (Inno Setup)"
docker run --rm -u "$(id -u):$(id -g)" -v "$AGENT_DIR":/work -w /work/windows-connector "$INNO_IMAGE" ParqueConector.iss

EXE="$AGENT_DIR/dist/ParqueConector-Setup-${VERSION}.exe"
[ -f "$EXE" ] || { echo "Compilação não gerou $EXE"; exit 1; }
cp -f "$EXE" "$INSTALLERS_DIR/"
cp -f "$EXE" "$DOWNLOADS_DIR/ParqueConector-Setup.exe"
( cd "$INSTALLERS_DIR" && sha256sum "ParqueConector-Setup-${VERSION}.exe" > "ParqueConector-Setup-${VERSION}.exe.sha256" )
echo "==> Pronto: $INSTALLERS_DIR/ParqueConector-Setup-${VERSION}.exe"
echo "    Download no sistema: /downloads/ParqueConector-Setup.exe (reconstrua o container web)"
