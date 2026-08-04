"""Utilidades de sistema de arquivos usadas pelas rotas REST: listagem de
consultores, listagem/download de PDFs em `Lances/{consultor}` e leitura/edição
dos arquivos de log — tudo com validação contra path traversal, já que nomes
de consultor e de arquivo chegam via requisição HTTP."""

import io
import re
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import HTTPException

from web import config

_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")


def list_consultores() -> list[str]:
    config.LANCES_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(
        d.name for d in config.LANCES_DIR.iterdir()
        if d.is_dir() and not d.name.startswith("_")
    )


def _safe_consultor_dir(consultor: str) -> Path:
    """Resolve o diretório do consultor garantindo que ele não escape de Lances/."""
    base = config.LANCES_DIR.resolve()
    candidate = (base / consultor).resolve()
    if base not in candidate.parents and candidate != base:
        raise HTTPException(status_code=400, detail="Nome de consultor inválido.")
    return candidate


def list_consultor_files(consultor: str) -> list[dict]:
    consultor_dir = _safe_consultor_dir(consultor)
    if not consultor_dir.exists():
        return []
    files = []
    for f in consultor_dir.iterdir():
        if f.is_file() and f.suffix.lower() == ".pdf":
            stat = f.stat()
            files.append({
                "name": f.name,
                "size": stat.st_size,
                "modified_at": stat.st_mtime,
            })
    files.sort(key=lambda x: x["modified_at"], reverse=True)
    return files


def list_consultor_months(consultor: str) -> list[str]:
    """Meses (YYYY-MM, mais recente primeiro) em que há PDFs para o consultor,
    derivados da data de modificação de cada arquivo (não exige reorganizar
    nada em disco — os PDFs continuam soltos em Lances/{consultor}/)."""
    months = {
        datetime.fromtimestamp(f["modified_at"]).strftime("%Y-%m")
        for f in list_consultor_files(consultor)
    }
    return sorted(months, reverse=True)


def build_consultor_zip(consultor: str, month: Optional[str] = None) -> bytes:
    """Monta um .zip (em memória) com os PDFs do consultor, opcionalmente
    filtrados por mês (YYYY-MM, baseado na data de modificação do arquivo)."""
    if month is not None and not _MONTH_RE.match(month):
        raise HTTPException(status_code=400, detail="Formato de mês inválido (esperado YYYY-MM).")

    consultor_dir = _safe_consultor_dir(consultor)
    if not consultor_dir.exists():
        raise HTTPException(status_code=404, detail="Consultor não encontrado.")

    buf = io.BytesIO()
    count = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in consultor_dir.iterdir():
            if not (f.is_file() and f.suffix.lower() == ".pdf"):
                continue
            if month is not None:
                f_month = datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m")
                if f_month != month:
                    continue
            zf.write(f, arcname=f.name)
            count += 1

    if count == 0:
        raise HTTPException(status_code=404, detail="Nenhum arquivo encontrado para o filtro informado.")
    return buf.getvalue()


def safe_pdf_path(consultor: str, filename: str) -> Path:
    consultor_dir = _safe_consultor_dir(consultor)
    candidate = (consultor_dir / filename).resolve()
    if consultor_dir not in candidate.parents or candidate.suffix.lower() != ".pdf":
        raise HTTPException(status_code=400, detail="Arquivo inválido.")
    if not candidate.exists():
        raise HTTPException(status_code=404, detail="Arquivo não encontrado.")
    return candidate


def _safe_log_path(filename: str) -> Path:
    path = config.LOG_FILES.get(filename)
    if path is None:
        raise HTTPException(status_code=400, detail="Arquivo de log não permitido.")
    return path


def read_log_file(filename: str) -> str:
    path = _safe_log_path(filename)
    if not path.exists():
        return f"Arquivo '{filename}' ainda não foi criado."
    return path.read_text(encoding="utf-8", errors="replace")


def write_log_file(filename: str, content: str) -> None:
    path = _safe_log_path(filename)
    path.write_text(content, encoding="utf-8")
