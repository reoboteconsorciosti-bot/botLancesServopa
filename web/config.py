"""Configuração central da camada web. Deve ser o primeiro módulo do pacote
`web` a ser importado em qualquer arquivo daqui, pois é ele quem carrega o
`.env` (mesma ordem que `run_automacao.py` já fazia: dotenv ANTES de importar
`automacao_servopa_corrigido`, cujas variáveis de módulo são lidas do ambiente
no momento do import)."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(override=True)

BASE_DIR = Path(__file__).resolve().parent.parent

# Raiz de TODOS os dados que precisam sobreviver a um restart/redeploy
# (PDFs em Lances/, logs por processo, relatório de erros). Local (dev): por padrão
# fica dentro da própria pasta do projeto, igual ao comportamento antigo do
# Tkinter. Em produção via Docker, defina DATA_DIR="/data" (ou o caminho que
# escolher) apontando para um VOLUME montado — o disco do container é efêmero,
# então sem isso os PDFs e logs somem a cada redeploy.
DATA_DIR = Path(os.getenv("DATA_DIR") or BASE_DIR)

LANCES_DIR = DATA_DIR / "Lances"
# DOWNLOAD_DIR pode ser relativo (fica dentro de DATA_DIR) ou absoluto (usado
# como está, útil se quiser downloads temporários em outro disco/tmpfs).
DOWNLOAD_BASE_DIR = DATA_DIR / os.getenv("DOWNLOAD_DIR", "downloads_temporarios")
PROCESSO_LOGS_DIRNAME = "_processo_logs"  # subpasta dentro de Lances/{consultor}/ com o log de cada processo

# automacao_servopa_corrigido.py ainda usa "Lances" como caminho relativo fixo
# em vários pontos (ex.: ao mover o PDF baixado para a pasta do consultor).
# Para que ele escreva no MESMO lugar que este módulo lê/lista (respeitando
# DATA_DIR), propagamos o caminho absoluto de volta via variável de ambiente
# ANTES de `automacao_servopa_corrigido` ser importado pela primeira vez em
# qualquer lugar (garantido pela ordem de import em web/main.py e
# web/processo_manager.py: sempre `from web import config` primeiro).
os.environ["LANCES_DIR"] = str(LANCES_DIR)

# --- Autenticação ---
# Multiusuário (tabela `users` em SQLite — ver web/db.py e web/auth.py). Contas
# são criadas por um admin, não há autocadastro. WEB_USERNAME/WEB_PASSWORD só
# são lidos UMA VEZ, para criar o primeiro admin (ensure_bootstrap_admin) —
# depois disso não influenciam mais nada; use a tela de usuários.
WEB_USERNAME = os.getenv("WEB_USERNAME", "admin")
WEB_PASSWORD = os.getenv("WEB_PASSWORD", "")

_SESSION_SECRET_INSECURE_DEFAULT = "troque-este-segredo-no-.env"
SESSION_SECRET = os.getenv("SESSION_SECRET", "")
if not SESSION_SECRET or SESSION_SECRET == _SESSION_SECRET_INSECURE_DEFAULT:
    # Ao contrário de WEB_PASSWORD (que só bloqueia login se vazio), um
    # SESSION_SECRET vazio/previsível permitiria forjar cookies de sessão
    # assinados (ex.: {"user_id": 1, "role": "admin"}) sem precisar de senha
    # nenhuma. Falha no boot em vez de subir o servidor inseguro.
    raise RuntimeError(
        "SESSION_SECRET não definido (or usando o valor padrão inseguro) no .env. "
        'Gere um valor aleatório forte, ex.: python -c "import secrets; print(secrets.token_hex(32))" '
        "e defina SESSION_SECRET no .env antes de subir o servidor."
    )

# Atributos do cookie de sessão. Padrão ("lax"/não-https) cobre o deploy
# recomendado (front Next.js e back FastAPI atrás do MESMO domínio via
# reverse proxy). Se front e back ficarem em domínios/subdomínios DIFERENTES
# em produção, defina SESSION_COOKIE_SAMESITE=none e SESSION_COOKIE_HTTPS_ONLY=true
# no .env (SameSite=None exige Secure, ou seja, HTTPS).
SESSION_COOKIE_SAMESITE = os.getenv("SESSION_COOKIE_SAMESITE", "lax")
SESSION_COOKIE_HTTPS_ONLY = os.getenv("SESSION_COOKIE_HTTPS_ONLY", "false").lower() == "true"

# Origens do frontend autorizadas a chamar a API via CORS (com cookies). Usado
# apenas quando front e back estão em origens diferentes (ex.: dev local, ou
# produção com domínios separados). Separe múltiplas origens por vírgula.
FRONTEND_ORIGINS = [
    o.strip() for o in os.getenv("FRONTEND_ORIGIN", "http://localhost:3000").split(",") if o.strip()
]

# --- Concorrência ---
MAX_CONCURRENT_PROCESSOS = int(os.getenv("MAX_CONCURRENT_PROCESSOS") or os.getenv("MAX_CONCURRENT_JOBS") or "4")

# --- Retenção de PDFs (Lances/{consultor}/*.pdf) ---
# Depois de quantos dias um comprovante é apagado automaticamente do servidor.
# 0 (ou negativo) desabilita a limpeza automática por completo.
RETENTION_DAYS = int(os.getenv("RETENTION_DAYS", "30"))
# De quantas em quantas horas a rotina de limpeza verifica arquivos vencidos.
CLEANUP_INTERVAL_HOURS = int(os.getenv("CLEANUP_INTERVAL_HOURS", "24"))

# --- Visualizador de logs ---
# Mesmo raciocínio do LANCES_DIR acima: o relatório de erros é escrito pelo
# motor de automação usando o nome em ERROS_FILE (relativo, por padrão
# "erros_lances.txt"); resolvemos e propagamos o caminho absoluto (sob
# DATA_DIR) de volta via env, para escrita e leitura sempre baterem.
_ERROS_FILENAME = os.getenv("ERROS_FILE", "erros_lances.txt")
_ERROS_FILE_PATH = DATA_DIR / _ERROS_FILENAME
os.environ["ERROS_FILE"] = str(_ERROS_FILE_PATH)

# {nome exibido no seletor: caminho absoluto real} — usado pelo visualizador
# de logs (fs_utils.py). "automacao.log" só existe se o app Tkinter local
# (setup_logging) também rodar apontando para o mesmo DATA_DIR; no fluxo
# 100% web, cada processo já tem seu próprio log (Lances/{consultor}/_processo_logs/).
LOG_FILES = {
    "automacao.log": DATA_DIR / "automacao.log",
    _ERROS_FILENAME: _ERROS_FILE_PATH,
}
