"""Autenticação multiusuário com auditoria.

Cada usuário tem login próprio (tabela `users` em SQLite — ver `web/db.py`),
com papel 'admin' ou 'consultor'. Não há autocadastro: contas só são criadas
por um admin (rotas em `web/main.py`, protegidas por `require_admin`).

A sessão (cookie assinado via `starlette.middleware.sessions`) guarda o id,
username e papel do usuário autenticado — não é mais um flag booleano
compartilhado como na versão anterior (login único).
"""

import logging
import secrets as _secrets
from typing import Optional

from fastapi import Depends, HTTPException, Request, WebSocket, status

from web import config, db

SESSION_KEY = "user_id"

logger = logging.getLogger(__name__)


def verify_credentials(username: str, password: str) -> Optional[dict]:
    """Retorna o dict do usuário se as credenciais forem válidas e a conta
    estiver ativa; None caso contrário (usuário inexistente, inativo ou senha
    errada — propositalmente sem distinguir o motivo na resposta)."""
    user = db.get_user_by_username(username or "")
    if not user or not user["active"]:
        return None
    if not db.verify_password(password or "", user["password_hash"], user["password_salt"]):
        return None
    return user


def log_in(request: Request, user: dict) -> None:
    request.session[SESSION_KEY] = user["id"]
    request.session["username"] = user["username"]
    request.session["role"] = user["role"]


def log_out(request: Request) -> None:
    request.session.clear()


def is_authenticated(request: Request) -> bool:
    return request.session.get(SESSION_KEY) is not None


async def get_current_user(request: Request) -> dict:
    """Dependency que retorna {id, username, role} do usuário autenticado, ou
    levanta 401. Usar em rotas que precisam saber QUEM está agindo (processos,
    downloads, etc. — tudo que entra na auditoria)."""
    if not is_authenticated(request):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Não autenticado")
    return {
        "id": request.session.get(SESSION_KEY),
        "username": request.session.get("username"),
        "role": request.session.get("role", "consultor"),
    }


async def require_login(request: Request):
    """Dependency simples (sem retorno) para rotas que só precisam bloquear
    acesso anônimo, sem precisar dos dados do usuário."""
    if not is_authenticated(request):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Não autenticado")


async def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso restrito a administradores.")
    return user


async def require_login_ws(websocket: WebSocket) -> bool:
    """Equivalente a require_login, mas para conexões WebSocket (fecha a
    conexão com código de política violada em vez de levantar HTTPException)."""
    if websocket.session.get(SESSION_KEY) is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return False
    return True


def ensure_bootstrap_admin() -> None:
    """Cria o primeiro admin se a tabela `users` ainda estiver vazia (só
    acontece uma vez, na primeira execução após esta migração para
    multiusuário). Usa WEB_USERNAME/WEB_PASSWORD do .env se definidos
    (compatibilidade com quem já tinha essas variáveis do login único
    anterior); caso contrário gera uma senha aleatória e a imprime UMA VEZ no
    log do servidor. Depois disso, WEB_USERNAME/WEB_PASSWORD não são mais
    usados — a autenticação passa a ser 100% via tabela `users`."""
    if db.count_users() > 0:
        return
    username = config.WEB_USERNAME or "admin"
    password = config.WEB_PASSWORD
    generated = False
    if not password:
        password = _secrets.token_urlsafe(12)
        generated = True
    db.create_user(username, password, role="admin", active=True)
    if generated:
        logger.warning(
            "Nenhum usuário existia ainda — admin inicial criado automaticamente: "
            "usuário=%r senha=%r — ANOTE AGORA e troque assim que entrar. "
            "Esta senha só aparece uma vez neste log.",
            username, password,
        )
    else:
        logger.info("Admin inicial criado a partir de WEB_USERNAME/.env: usuário=%r", username)
