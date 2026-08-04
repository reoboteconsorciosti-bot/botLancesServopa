"""Rotina de retenção: apaga automaticamente os PDFs de comprovante
(Lances/{consultor}/*.pdf) mais antigos que `RETENTION_DAYS`.

Escopo deliberadamente restrito: só mexe em arquivos .pdf direto dentro de
Lances/{consultor}/ (o nível onde os comprovantes ficam). NÃO toca em
Lances/{consultor}/Conflitos/ (aguardando revisão humana) nem em
Lances/{consultor}/Erros/ (screenshots/HTML de depuração) nem nos logs por
processo — esses exigem decisão separada se algum dia precisarem de limpeza própria.

Roda como uma task de background no processo do FastAPI (ver `cleanup_loop`,
iniciada em web/main.py no startup), sem depender de cron externo nem de
dependências novas (APScheduler etc.) — só um loop assíncrono com `sleep`.
"""

import asyncio
import logging
import time

from web import config, db

logger = logging.getLogger("web.cleanup")

# Ator usado na tabela audit_log para ações automáticas (sem usuário humano
# por trás) — distinguível de qualquer username real na listagem/filtro.
SYSTEM_ACTOR = "sistema (limpeza automática)"


def _setup_logger():
    """Handler próprio (não o roteador por-processo de web/logging_router.py), já
    que a limpeza roda numa task de background sem thread de processo associada."""
    if logger.handlers:
        return
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(config.DATA_DIR / "cleanup.log", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False  # não repassa pro logger raiz (evita ir parar em canal de job por engano)


def run_cleanup_once() -> dict:
    """Varre Lances/{consultor}/*.pdf e apaga o que passou do prazo de retenção.

    Síncrono/bloqueante de propósito (I/O de disco simples) — quem chama de
    dentro do event loop deve rodar via run_in_executor (ver cleanup_loop).
    Retorna um resumo {enabled, scanned, deleted, errors}.
    """
    _setup_logger()
    if config.RETENTION_DAYS <= 0:
        logger.info("Limpeza automática desabilitada (RETENTION_DAYS<=0).")
        return {"enabled": False, "scanned": 0, "deleted": 0, "errors": 0}

    if not config.LANCES_DIR.exists():
        return {"enabled": True, "scanned": 0, "deleted": 0, "errors": 0}

    cutoff = time.time() - (config.RETENTION_DAYS * 86400)
    scanned = 0
    deleted = 0
    errors = 0

    # Um nível de profundidade: Lances/{consultor}/*.pdf (não entra em
    # Conflitos/, Erros/ nem _job_logs/ — ver docstring do módulo).
    for pdf_path in config.LANCES_DIR.glob("*/*.pdf"):
        scanned += 1
        try:
            mtime = pdf_path.stat().st_mtime
            if mtime < cutoff:
                age_days = (time.time() - mtime) / 86400
                consultor = pdf_path.parent.name
                pdf_path.unlink()
                deleted += 1
                logger.info(f"Apagado (idade {age_days:.1f}d, limite {config.RETENTION_DAYS}d): {pdf_path}")
                db.log_audit(
                    SYSTEM_ACTOR, "pdf_auto_deleted", consultor=consultor,
                    detail=f"arquivo={pdf_path.name} idade_dias={age_days:.1f} limite_dias={config.RETENTION_DAYS}",
                )
        except FileNotFoundError:
            pass  # já foi removido por outra execução/usuário nesse meio-tempo
        except Exception:
            errors += 1
            logger.exception(f"Falha ao processar/apagar {pdf_path}")

    logger.info(f"Limpeza concluída: {scanned} escaneados, {deleted} apagados, {errors} erros.")
    return {"enabled": True, "scanned": scanned, "deleted": deleted, "errors": errors}


async def cleanup_loop():
    """Task de background: roda `run_cleanup_once()` uma vez ao iniciar e depois
    a cada `CLEANUP_INTERVAL_HOURS`. Nunca deixa uma exceção matar a task."""
    _setup_logger()
    logger.info(
        f"Rotina de limpeza iniciada (retenção={config.RETENTION_DAYS}d, "
        f"intervalo={config.CLEANUP_INTERVAL_HOURS}h)."
    )
    loop = asyncio.get_running_loop()
    while True:
        try:
            await loop.run_in_executor(None, run_cleanup_once)
        except Exception:
            logger.exception("Erro inesperado na rotina de limpeza.")
        await asyncio.sleep(config.CLEANUP_INTERVAL_HOURS * 3600)
