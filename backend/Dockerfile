# Parque Tecnológico - imagem do backend (API + gateway SNTP + monitor)
FROM python:3.12-slim

# iputils-ping: usado para checar equipamentos e roteadores das lojas (ICMP)
RUN apt-get update && apt-get install -y --no-install-recommends iputils-ping \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY migrations ./migrations
COPY VERSION ./VERSION

RUN useradd --create-home --uid 1000 parque && \
    mkdir -p /app/logs && chown -R parque:parque /app
USER parque

EXPOSE 8000
# A porta SNTP (58123/udp por padrão) é publicada pelo docker-compose; o container escuta em NTP_PORT (mesma porta)
# A API escuta em 8000 dentro do container; no host ela aparece em 127.0.0.1:58800 (BACKEND_DEBUG_PORT)
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=3)" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
