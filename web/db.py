"""Camada de persistência SQLite: usuários e log de auditoria.

Um único arquivo (`app.db`) dentro de DATA_DIR (mesmo volume Docker já usado
para os PDFs — sobrevive a restart/redeploy). Cada chamada abre e fecha sua
própria conexão: `sqlite3.connect` num arquivo local é barato, e isso evita
compartilhar uma conexão entre a thread principal do servidor e as N threads
de processo. WAL habilitado para permitir leituras concorrentes durante uma escrita.

Senhas: PBKDF2-HMAC-SHA256 (só stdlib, sem dependência nova) com salt
aleatório por usuário. Não é bcrypt/argon2, mas com 200k iterações é adequado
para o tamanho e perfil de ameaça deste painel interno.
"""

import hashlib
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

from web import config

DB_PATH: Path = config.DATA_DIR / "app.db"

_PBKDF2_ITERATIONS = 200_000


@contextmanager
def _connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    """Cria as tabelas se não existirem. Idempotente — chamar a cada startup."""
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                password_salt TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'consultor',
                active INTEGER NOT NULL DEFAULT 1,
                created_at REAL NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL NOT NULL,
                username TEXT NOT NULL,
                event TEXT NOT NULL,
                processo_id TEXT,
                consultor TEXT,
                detail TEXT
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_log(ts DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_username ON audit_log(username)")
        # Migração automática de job_id para processo_id se o banco de dados já existia com o esquema anterior
        try:
            conn.execute("ALTER TABLE audit_log RENAME COLUMN job_id TO processo_id")
        except sqlite3.OperationalError:
            pass  # coluna já renomeada ou tabela recém-criada
        conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_processo_id ON audit_log(processo_id)")


# --------------------------------------------------------------------------
# Senhas
# --------------------------------------------------------------------------

def _hash_password(password: str, salt: Optional[bytes] = None) -> tuple[str, str]:
    salt = salt if salt is not None else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    return digest.hex(), salt.hex()


def verify_password(password: str, password_hash: str, password_salt: str) -> bool:
    computed, _ = _hash_password(password, bytes.fromhex(password_salt))
    return secrets.compare_digest(computed, password_hash)


# --------------------------------------------------------------------------
# Usuários
# --------------------------------------------------------------------------

def create_user(username: str, password: str, role: str = "consultor", active: bool = True) -> dict:
    username = (username or "").strip()
    if not username:
        raise ValueError("Nome de usuário não pode ser vazio.")
    if not password or len(password) < 6:
        raise ValueError("Senha deve ter pelo menos 6 caracteres.")
    if role not in ("admin", "consultor"):
        raise ValueError("Papel inválido (use 'admin' ou 'consultor').")
    password_hash, password_salt = _hash_password(password)
    with _connect() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO users (username, password_hash, password_salt, role, active, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (username, password_hash, password_salt, role, int(active), time.time()),
            )
        except sqlite3.IntegrityError:
            raise ValueError(f"Usuário '{username}' já existe.")
        new_id = cur.lastrowid
        row = conn.execute("SELECT * FROM users WHERE id = ?", (new_id,)).fetchone()
        return dict(row)


def get_user_by_username(username: str) -> Optional[dict]:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", ((username or "").strip(),)).fetchone()
        return dict(row) if row else None


def get_user_by_id(user_id: int) -> Optional[dict]:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def list_users() -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, username, role, active, created_at FROM users ORDER BY username COLLATE NOCASE"
        ).fetchall()
        return [dict(r) for r in rows]


def set_user_active(user_id: int, active: bool) -> bool:
    with _connect() as conn:
        cur = conn.execute("UPDATE users SET active = ? WHERE id = ?", (int(active), user_id))
        return cur.rowcount > 0


def set_user_password(user_id: int, new_password: str) -> bool:
    if not new_password or len(new_password) < 6:
        raise ValueError("Senha deve ter pelo menos 6 caracteres.")
    password_hash, password_salt = _hash_password(new_password)
    with _connect() as conn:
        cur = conn.execute(
            "UPDATE users SET password_hash = ?, password_salt = ? WHERE id = ?",
            (password_hash, password_salt, user_id),
        )
        return cur.rowcount > 0


def count_users() -> int:
    with _connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]


# --------------------------------------------------------------------------
# Auditoria
# --------------------------------------------------------------------------

def log_audit(
    username: str,
    event: str,
    processo_id: Optional[str] = None,
    consultor: Optional[str] = None,
    detail: Optional[str] = None,
) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT INTO audit_log (ts, username, event, processo_id, consultor, detail) VALUES (?, ?, ?, ?, ?, ?)",
            (time.time(), username or "?", event, processo_id, consultor, detail),
        )


def list_audit(
    username: Optional[str] = None,
    processo_id: Optional[str] = None,
    event: Optional[str] = None,
    consultor: Optional[str] = None,
    limit: int = 200,
) -> list[dict]:
    query = "SELECT * FROM audit_log WHERE 1=1"
    params: list = []
    if username:
        query += " AND username = ?"
        params.append(username)
    if processo_id:
        query += " AND processo_id = ?"
        params.append(processo_id)
    if event:
        query += " AND event = ?"
        params.append(event)
    if consultor:
        query += " AND consultor = ?"
        params.append(consultor)
    query += " ORDER BY ts DESC LIMIT ?"
    params.append(max(1, min(limit, 2000)))
    with _connect() as conn:
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]
