# ─────────────────────────────────────────────────────────────────────────────
# Dockerfile — BACKEND (FastAPI + Selenium/Firefox headless)
# Contexto de build: raiz do projeto (docker build -t botlances-backend .)
# ─────────────────────────────────────────────────────────────────────────────
#
# O frontend (Next.js) usa o Dockerfile em frontend/Dockerfile — são apps
# separados no EasyPanel.
#
# Deploy no EasyPanel:
#   1. Crie um App "Dockerfile" apontando para a raiz do repositório
#   2. Configure as variáveis de ambiente (SESSION_SECRET, WEB_USERNAME,
#      WEB_PASSWORD, FRONTEND_ORIGIN, DATA_DIR=/data, etc.)
#   3. Exponha a porta 8000
#   4. Adicione um "Mount" de volume para /data (PDFs, app.db, logs)
#
# Build local de teste:
#   docker build -t botlances-backend .
#
# Run local de teste:
#   docker run --rm -p 8000:8000 \
#     --env-file .env \
#     -v $(pwd)/_data:/data \
#     botlances-backend

FROM python:3.12-slim

# ── Dependências do sistema ────────────────────────────────────────────────────
# firefox-esr: pacote padrão do Debian (sem repositório extra).
# curl: usado no HEALTHCHECK.
# wget: usado para baixar o geckodriver.
RUN apt-get update && apt-get install -y --no-install-recommends \
        firefox-esr \
        wget \
        curl \
        ca-certificates \
        libgtk-3-0 \
        libdbus-glib-1-2 \
        libxt6 \
        libx11-xcb1 \
    && rm -rf /var/lib/apt/lists/*

# ── geckodriver ────────────────────────────────────────────────────────────────
# Detecta a arquitetura em build-time e baixa o binário correto
# (amd64 → linux64, arm64 → linux-aarch64).
ARG GECKODRIVER_VERSION=0.37.1
RUN set -eux; \
    ARCH="$(dpkg --print-architecture)"; \
    case "$ARCH" in \
        amd64) GECKO_ARCH="linux64" ;; \
        arm64) GECKO_ARCH="linux-aarch64" ;; \
        *) echo "Arquitetura não suportada: $ARCH" >&2; exit 1 ;; \
    esac; \
    wget -q \
        "https://github.com/mozilla/geckodriver/releases/download/v${GECKODRIVER_VERSION}/geckodriver-v${GECKODRIVER_VERSION}-${GECKO_ARCH}.tar.gz" \
        -O /tmp/geckodriver.tar.gz; \
    tar -xzf /tmp/geckodriver.tar.gz -C /usr/local/bin; \
    rm /tmp/geckodriver.tar.gz; \
    chmod +x /usr/local/bin/geckodriver

WORKDIR /app

# ── Dependências Python ────────────────────────────────────────────────────────
# Copia primeiro só o requirements.txt para aproveitar o cache do Docker
# (a camada de pip install só é refeita se requirements.txt mudar).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ── Código-fonte do backend ────────────────────────────────────────────────────
# Apenas os módulos necessários para o backend (ver .dockerignore).
COPY automacao_servopa_corrigido.py locators.py pdf_parser.py ./
COPY web ./web

# ── Variáveis de ambiente padrão ───────────────────────────────────────────────
# Caminhos fixos do Firefox/geckodriver instalados acima.
# GECKODRIVER_PATH e FIREFOX_BINARY_PATH no .env do EasyPanel sobrescrevem
# estes se necessário, mas normalmente não precisam ser alterados.
ENV GECKODRIVER_PATH=/usr/local/bin/geckodriver \
    FIREFOX_BINARY_PATH=/usr/bin/firefox-esr \
    DATA_DIR=/data \
    PYTHONUNBUFFERED=1

# ── Volume persistente ─────────────────────────────────────────────────────────
# Monte aqui (EasyPanel → "Mounts" → /data) para persistir:
#   - app.db      (banco de usuários e auditoria)
#   - Lances/     (PDFs gerados)
#   - logs        (logs de automação)
# Sem volume, tudo é perdido a cada redeploy.
VOLUME ["/data"]

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://localhost:8000/api/me || exit 1

CMD ["uvicorn", "web.main:app", "--host", "0.0.0.0", "--port", "8000"]
