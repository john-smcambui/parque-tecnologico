#!/usr/bin/env bash
# =============================================================================
# Compila o instalador do agente para Windows: agent/dist/ParqueAgente-Setup-<versão>.exe
# e copia o resultado para a pasta de instaladores (padrão: <pasta acima do projeto>/instaladores/clientes,
# ex.: /srv/parq/instaladores/clientes; mude com INSTALLERS_DIR=/outro/caminho ./build.sh).
#
# Requisitos: Docker (usa a imagem amake/innosetup = Inno Setup 6 rodando no Wine) e curl.
# Uso:        ./agent/windows-installer/build.sh
#
# O Python embutido (embeddable 3.12.10, 64 bits) é baixado do python.org e conferido
# pelo SHA-256 abaixo (arquivo com assinatura GPG válida de Steve Dower, impressão digital
# 7ED10B6531D7C8E1BC296021FC624643487034E5, conferida em 16/10/2026).
# =============================================================================
set -euo pipefail

PY_VERSION="3.12.10"
PY_ZIP="python-${PY_VERSION}-embed-amd64.zip"
PY_SHA256="4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"
INNO_IMAGE="amake/innosetup:latest"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENT_DIR="$(dirname "$HERE")"
BUILD="$HERE/build"
INSTALLERS_DIR="${INSTALLERS_DIR:-$(dirname "$(dirname "$AGENT_DIR")")/instaladores/clientes}"
VERSION="$(sed -n 's/^#define AppVersion "\(.*\)"/\1/p' "$HERE/ParqueAgente.iss")"
mkdir -p "$BUILD" "$AGENT_DIR/dist" "$INSTALLERS_DIR"

if [ ! -f "$BUILD/$PY_ZIP" ]; then
    echo "==> Baixando $PY_ZIP"
    curl -fsSL -o "$BUILD/$PY_ZIP" "https://www.python.org/ftp/python/${PY_VERSION}/${PY_ZIP}"
fi
echo "$PY_SHA256  $BUILD/$PY_ZIP" | sha256sum -c - >/dev/null || { echo "SHA-256 do Python NÃO confere. Abortando."; exit 1; }

echo "==> Extraindo o Python embutido"
rm -rf "$BUILD/python"
python3 -c "import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" "$BUILD/$PY_ZIP" "$BUILD/python"
[ -f "$BUILD/python/pythonw.exe" ] || { echo "pythonw.exe ausente no pacote"; exit 1; }

echo "==> Compilando com Inno Setup"
docker run --rm -u "$(id -u):$(id -g)" -v "$AGENT_DIR":/work -w /work/windows-installer "$INNO_IMAGE" ParqueAgente.iss

EXE="$AGENT_DIR/dist/ParqueAgente-Setup-${VERSION}.exe"
[ -f "$EXE" ] || { echo "Compilação não gerou $EXE"; exit 1; }
cp -f "$EXE" "$INSTALLERS_DIR/"
( cd "$INSTALLERS_DIR" && sha256sum "ParqueAgente-Setup-${VERSION}.exe" > "ParqueAgente-Setup-${VERSION}.exe.sha256" )
echo "==> Instalador pronto: $INSTALLERS_DIR/ParqueAgente-Setup-${VERSION}.exe"
ls -la "$INSTALLERS_DIR"
