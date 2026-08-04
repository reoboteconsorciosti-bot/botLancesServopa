# Imagem do BACKEND (FastAPI + Selenium/Firefox headless). O frontend (Next.js)
# não usa este Dockerfile — no EasyPanel, crie um app separado do tipo
# Node/Nixpacks apontando para a pasta frontend/ (ver DEPLOY.md).
#
# Build (a partir da raiz do repo, onde este arquivo está):
#   docker build -t botlances-backend .
# Run local de teste:
#   docker run --rm -p 8000:8000 --env-file .env -v $(pwd)/_data:/data botlances-backend

FROM python:3.12-slim

# firefox-esr = pacote Firefox do repositório padrão do Debian (não precisa
# adicionar repositório extra da Mozilla). curl só para o HEALTHCHECK.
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

# geckodriver: detecta a arquitetura do container em build-time e baixa o
# tarball certo (amd64 -> linux64, arm64 -> linux-aarch64). Isso existe
# especificamente para não repetir o problema que já tivemos localmente
# (geckodriver ARM64 rodando em Windows x64 -> WinError 216): aqui a escolha
# é automática e sempre bate com a arquitetura real da imagem.
ARG GECKODRIVER_VERSION=0.37.1
RUN set -eux; \
    ARCH="$(dpkg --print-architecture)"; \
    case "$ARCH" in \
        amd64) GECKO_ARCH="linux64" ;; \
        arm64) GECKO_ARCH="linux-aarch64" ;; \
        *) echo "Arquitetura não suportada para geckodriver: $ARCH" >&2; exit 1 ;; \
    esac; \
    wget -q "https://github.com/mozilla/geckodriver/releases/download/v${GECKODRIVER_VERSION}/geckodriver-v${GECKODRIVER_VERSION}-${GECKO_ARCH}.tar.gz" -O /tmp/geckodriver.tar.gz; \
    tar -xzf /tmp/geckodriver.tar.gz -C /usr/local/bin; \
    rm /tmp/geckodriver.tar.gz; \
    chmod +x /usr/local/bin/geckodriver

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Só o necessário para o backend (o frontend/ e a antiga GUI Tkinter não
# entram na imagem — ver .dockerignore).
COPY automacao_servopa_corrigido.py locators.py pdf_parser.py ./
COPY web ./web

# Caminhos fixos do Firefox/geckodriver instalados acima. GECKODRIVER_PATH e
# FIREFOX_BINARY_PATH no .env/variáveis de ambiente do EasyPanel NÃO precisam
# ser definidos por causa disso (mas se forem, sobrescrevem estes).
ENV GECKODRIVER_PATH=/usr/local/bin/geckodriver \
    FIREFOX_BINARY_PATH=/usr/bin/firefox-esr \
    DATA_DIR=/data \
    PYTHONUNBUFFERED=1

# Monte um volume persistente aqui (EasyPanel: "Mounts") — sem isso, PDFs,
# o banco de usuários/auditoria (app.db) e os logs somem a cada redeploy.
VOLUME ["/data"]

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://localhost:8000/api/me || exit 1

CMD ["uvicorn", "web.main:app", "--host", "0.0.0.0", "--port", "8000"]
