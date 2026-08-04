"""App FastAPI: API REST + WebSocket de logs ao vivo para o painel web de
automação Servopa. Substitui a GUI Tkinter (`run_automacao.py`) permitindo N
processos (automações) rodando em paralelo.

Rodar localmente (fase 1, sem VNC/Docker ainda):
    uvicorn web.main:app --reload --port 8000
"""

import asyncio
import logging
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.middleware.sessions import SessionMiddleware
from starlette.requests import Request

from web import config, db, fs_utils
from web.auth import (
    ensure_bootstrap_admin,
    get_current_user,
    is_authenticated,
    log_in,
    log_out,
    require_admin,
    require_login,
    require_login_ws,
    verify_credentials,
)
from web.cleanup import cleanup_loop
from web.processo_manager import manager as processo_manager
from web.logging_router import router as log_router, install as install_log_router

import automacao_servopa_corrigido as automacao

app = FastAPI(title="Painel de Automação Servopa - Web")

app.add_middleware(
    SessionMiddleware,
    secret_key=config.SESSION_SECRET,
    same_site=config.SESSION_COOKIE_SAMESITE,
    https_only=config.SESSION_COOKIE_HTTPS_ONLY,
)

# CORS só importa quando front e back estão em origens diferentes (dev local,
# ou produção com domínios separados). Quando atrás do mesmo domínio via
# reverse proxy (deploy recomendado), as chamadas são same-origin e isso é
# ignorado pelo navegador.
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def on_startup():
    db.init_db()
    ensure_bootstrap_admin()
    install_log_router()
    log_router.bind_loop(asyncio.get_running_loop())
    asyncio.create_task(cleanup_loop())
    logging.getLogger(__name__).info("Servidor web iniciado. MAX_CONCURRENT_PROCESSOS=%s", config.MAX_CONCURRENT_PROCESSOS)


# --------------------------------------------------------------------------
# Autenticação
# --------------------------------------------------------------------------

class LoginRequest(BaseModel):
    username: str
    password: str


@app.post("/api/login")
def login(payload: LoginRequest, request: Request):
    user = verify_credentials(payload.username, payload.password)
    if not user:
        db.log_audit(payload.username or "?", "login_failed")
        raise HTTPException(status_code=401, detail="Usuário ou senha inválidos.")
    log_in(request, user)
    db.log_audit(user["username"], "login_success")
    return {"ok": True, "username": user["username"], "role": user["role"]}


@app.post("/api/logout")
def logout(request: Request):
    username = request.session.get("username")
    log_out(request)
    if username:
        db.log_audit(username, "logout")
    return {"ok": True}


@app.get("/api/me")
def me(request: Request):
    if not is_authenticated(request):
        return {"authenticated": False}
    return {
        "authenticated": True,
        "username": request.session.get("username"),
        "role": request.session.get("role"),
    }


# --------------------------------------------------------------------------
# Usuários (só admin) — sem autocadastro: contas são criadas aqui pelo admin.
# --------------------------------------------------------------------------

class NewUserRequest(BaseModel):
    username: str
    password: str
    role: str = "consultor"


@app.get("/api/users", dependencies=[Depends(require_admin)])
def list_users():
    return db.list_users()


@app.post("/api/users", dependencies=[Depends(require_admin)])
def create_user(payload: NewUserRequest, admin: dict = Depends(require_admin)):
    try:
        user = db.create_user(payload.username, payload.password, role=payload.role)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    db.log_audit(admin["username"], "user_created", detail=f"novo_usuario={user['username']} role={user['role']}")
    return {"id": user["id"], "username": user["username"], "role": user["role"], "active": bool(user["active"])}


class SetActiveRequest(BaseModel):
    active: bool


@app.patch("/api/users/{user_id}/active", dependencies=[Depends(require_admin)])
def set_user_active(user_id: int, payload: SetActiveRequest, admin: dict = Depends(require_admin)):
    if not db.set_user_active(user_id, payload.active):
        raise HTTPException(status_code=404, detail="Usuário não encontrado.")
    db.log_audit(admin["username"], "user_activated" if payload.active else "user_deactivated",
                 detail=f"user_id={user_id}")
    return {"ok": True}


class SetPasswordRequest(BaseModel):
    password: str


@app.patch("/api/users/{user_id}/password", dependencies=[Depends(require_admin)])
def set_user_password(user_id: int, payload: SetPasswordRequest, admin: dict = Depends(require_admin)):
    try:
        if not db.set_user_password(user_id, payload.password):
             raise HTTPException(status_code=404, detail="Usuário não encontrado.")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    db.log_audit(admin["username"], "user_password_reset", detail=f"user_id={user_id}")
    return {"ok": True}


# --------------------------------------------------------------------------
# Auditoria (só admin)
# --------------------------------------------------------------------------

@app.get("/api/audit", dependencies=[Depends(require_admin)])
def list_audit(username: Optional[str] = None, processo_id: Optional[str] = None,
               event: Optional[str] = None, consultor: Optional[str] = None, limit: int = 200):
    return db.list_audit(username=username, processo_id=processo_id, event=event, consultor=consultor, limit=limit)


# --------------------------------------------------------------------------
# Consultores / cotas
# --------------------------------------------------------------------------

@app.get("/api/consultores", dependencies=[Depends(require_login)])
def get_consultores():
    return fs_utils.list_consultores()


class ValidateCotasRequest(BaseModel):
    cotas_text: str


@app.post("/api/cotas/validate", dependencies=[Depends(require_login)])
def validate_cotas(payload: ValidateCotasRequest):
    cotas, linhas_invalidas, _ = automacao.parse_lances_from_string(payload.cotas_text)
    return {"valid_count": len(cotas), "invalid_lines": linhas_invalidas}


# --------------------------------------------------------------------------
# Processos
# --------------------------------------------------------------------------

class NewProcessoRequest(BaseModel):
    consultor: str
    cotas_text: str


@app.post("/api/processos")
def create_processo(payload: NewProcessoRequest, user: dict = Depends(get_current_user)):
    consultor = payload.consultor.strip()
    if not consultor:
        raise HTTPException(status_code=400, detail="Consultor é obrigatório.")
    if not payload.cotas_text.strip():
        raise HTTPException(status_code=400, detail="Lista de cotas vazia.")
    processo = processo_manager.create_lance_processo(consultor, payload.cotas_text, owner=user["username"])
    return processo.to_dict()


@app.get("/api/processos", dependencies=[Depends(require_login)])
def list_processos():
    return processo_manager.list_processos()


@app.get("/api/processos/{processo_id}", dependencies=[Depends(require_login)])
def get_processo(processo_id: str):
    processo = processo_manager.get_processo(processo_id)
    if not processo:
        raise HTTPException(status_code=404, detail="Processo não encontrado.")
    return processo.to_dict()


@app.post("/api/processos/{processo_id}/stop")
def stop_processo(processo_id: str, user: dict = Depends(get_current_user)):
    if not processo_manager.stop_processo(processo_id, username=user["username"]):
        raise HTTPException(status_code=400, detail="Processo não pode ser parado (já finalizado ou inexistente).")
    return {"ok": True}


@app.post("/api/processos/{processo_id}/pause")
def pause_processo(processo_id: str, user: dict = Depends(get_current_user)):
    if not processo_manager.pause_processo(processo_id, username=user["username"]):
        raise HTTPException(status_code=400, detail="Processo não pode ser pausado (não está rodando).")
    return {"ok": True}


@app.post("/api/processos/{processo_id}/resume")
def resume_processo(processo_id: str, user: dict = Depends(get_current_user)):
    if not processo_manager.resume_processo(processo_id, username=user["username"]):
        raise HTTPException(status_code=400, detail="Processo não pode ser retomado (não está pausado).")
    return {"ok": True}


@app.post("/api/consultores/{consultor}/verify")
def verify_consultor(consultor: str, user: dict = Depends(get_current_user)):
    processo = processo_manager.create_verify_processo(consultor, owner=user["username"])
    return processo.to_dict()


# --------------------------------------------------------------------------
# Arquivos (PDFs de Lances/{consultor})
# --------------------------------------------------------------------------

@app.get("/api/consultores/{consultor}/files", dependencies=[Depends(require_login)])
def list_files(consultor: str):
    return fs_utils.list_consultor_files(consultor)


@app.get("/api/consultores/{consultor}/months", dependencies=[Depends(require_login)])
def list_months(consultor: str):
    return fs_utils.list_consultor_months(consultor)


@app.get("/api/consultores/{consultor}/files/{filename}/download")
def download_file(consultor: str, filename: str, user: dict = Depends(get_current_user)):
    path = fs_utils.safe_pdf_path(consultor, filename)
    db.log_audit(user["username"], "file_downloaded", consultor=consultor, detail=filename)
    return FileResponse(path, filename=filename, media_type="application/pdf")


@app.get("/api/consultores/{consultor}/files/zip")
def download_zip(consultor: str, month: Optional[str] = None, user: dict = Depends(get_current_user)):
    data = fs_utils.build_consultor_zip(consultor, month)
    zip_filename = f"{consultor}-{month or 'todos'}.zip"
    db.log_audit(user["username"], "files_downloaded_zip", consultor=consultor, detail=f"month={month or 'todos'}")
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{zip_filename}"'},
    )


@app.get("/api/config", dependencies=[Depends(require_login)])
def get_public_config():
    """Config exposta ao frontend (não-sensível) — usada pra avisar o usuário
    sobre a retenção automática de arquivos, etc."""
    return {
        "retention_days": config.RETENTION_DAYS,
        "max_concurrent_processos": config.MAX_CONCURRENT_PROCESSOS,
        "max_concurrent_jobs": config.MAX_CONCURRENT_PROCESSOS,  # fallback compatibilidade
    }


# --------------------------------------------------------------------------
# Visualizador/editor de logs (porta da aba "Visualizador de Logs" da GUI antiga)
# --------------------------------------------------------------------------

@app.get("/api/logs/{filename}", dependencies=[Depends(require_login)])
def get_log(filename: str):
    return {"content": fs_utils.read_log_file(filename)}


class LogContentRequest(BaseModel):
    content: str


@app.put("/api/logs/{filename}")
def put_log(filename: str, payload: LogContentRequest, user: dict = Depends(get_current_user)):
    fs_utils.write_log_file(filename, payload.content)
    db.log_audit(user["username"], "log_file_edited", detail=filename)
    return {"ok": True}


@app.get("/api/logs", dependencies=[Depends(require_login)])
def list_log_files():
    return list(config.LOG_FILES.keys())


# --------------------------------------------------------------------------
# WebSocket: log ao vivo de um processo
# --------------------------------------------------------------------------

@app.websocket("/ws/processos/{processo_id}/logs")
async def ws_processo_logs(websocket: WebSocket, processo_id: str):
    await websocket.accept()
    if not await require_login_ws(websocket):
        return

    processo = processo_manager.get_processo(processo_id)
    db.log_audit(
        websocket.session.get("username", "?"), "processo_logs_watched",
        processo_id=processo_id, consultor=processo.consultor if processo else None,
    )

    queue, history = log_router.subscribe(processo_id)
    if queue is None:
        await websocket.send_json({"type": "error", "message": "Processo não encontrado."})
        await websocket.close()
        return

    try:
        for entry in history:
            await websocket.send_json({"type": "log", **entry})

        while True:
            entry = await queue.get()
            await websocket.send_json({"type": "log", **entry})
    except WebSocketDisconnect:
        pass
    finally:
        log_router.unsubscribe(processo_id, queue)


# --------------------------------------------------------------------------
# WebSocket: tela ao vivo de um processo (screenshots periódicos, não interativo)
# --------------------------------------------------------------------------

SCREEN_INTERVAL_SECONDS = 1.0


@app.websocket("/ws/processos/{processo_id}/screen")
async def ws_processo_screen(websocket: WebSocket, processo_id: str):
    await websocket.accept()
    if not await require_login_ws(websocket):
        return

    processo = processo_manager.get_processo(processo_id)
    if not processo:
        await websocket.send_json({"type": "error", "message": "Processo não encontrado."})
        await websocket.close()
        return

    db.log_audit(
        websocket.session.get("username", "?"), "processo_screen_watched",
        processo_id=processo_id, consultor=processo.consultor,
    )

    loop = asyncio.get_running_loop()
    try:
        while True:
            if processo.status not in ("na_fila", "rodando", "pausado"):
                await websocket.send_json({"type": "ended", "status": processo.status})
                break

            image_b64 = await loop.run_in_executor(None, processo_manager.capture_screenshot, processo)
            if image_b64:
                await websocket.send_json({"type": "frame", "image": image_b64})
            else:
                await websocket.send_json({"type": "waiting"})

            await asyncio.sleep(SCREEN_INTERVAL_SECONDS)
    except WebSocketDisconnect:
        pass
