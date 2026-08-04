"""Roteamento de logs por processo para a camada web.

O motor de automação (automacao_servopa_corrigido.py) usa `logging.info(...)` /
`logging.warning(...)` / `logging.error(...)` do jeito tradicional (logger raiz),
espalhados por dezenas de pontos do código. Reescrever tudo isso para aceitar um
logger por processo seria arriscado e desnecessário.

Em vez disso, registramos UM único handler no logger raiz (`install()`, chamado
uma vez no startup do servidor) que descobre a qual processo aquele log pertence
observando a thread que o emitiu: cada processo roda em sua própria thread dedicada
durante toda a sua execução, então o mapeamento thread -> processo_id é 1:1 enquanto
o processo está ativo (`bind_current_thread` / `unbind_current_thread`).

Cada linha roteada é: (1) guardada num histórico em memória (replay para quem
conectar no WebSocket depois do processo já ter começado), (2) publicada para os
assinantes ao vivo (WebSocket) e (3) opcionalmente gravada num arquivo de log
próprio do processo.
"""

import asyncio
import logging
import os
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Optional


def _classify_tag(message: str) -> Optional[str]:
    """Replica a classificação visual que o TkLogHandler fazia na GUI antiga."""
    msg = (message or "").strip()
    if msg.startswith("===") or msg.startswith("---"):
        return "SEP"
    if "INÍCIO DA AUTOMAÇÃO" in msg or "LOGIN BEM-SUCEDIDO" in msg or "RESUMO FINAL" in msg:
        return "BANNER"
    return None


@dataclass
class _ProcessoLogState:
    history: deque = field(default_factory=lambda: deque(maxlen=5000))
    subscribers: set = field(default_factory=set)
    file_handle: object = None


class ProcessoLogRouter:
    def __init__(self):
        self._lock = threading.Lock()
        self._thread_processo: dict[int, str] = {}
        self._processos: dict[str, _ProcessoLogState] = {}
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop):
        """Guarda o event loop principal, necessário para publicar de forma
        thread-safe nas filas asyncio a partir das threads de processo."""
        self._loop = loop

    def register_processo(self, processo_id: str, log_file_path: Optional[str] = None):
        with self._lock:
            state = _ProcessoLogState()
            if log_file_path:
                os.makedirs(os.path.dirname(log_file_path), exist_ok=True)
                state.file_handle = open(log_file_path, "a", encoding="utf-8")
            self._processos[processo_id] = state

    def finalize_processo(self, processo_id: str):
        """Fecha o arquivo de log do processo ao terminar, mas mantém o histórico em
        memória disponível para replay (quem reconectar no WS após o fim do processo
        ainda vê o log completo)."""
        with self._lock:
            state = self._processos.get(processo_id)
            file_handle = state.file_handle if state else None
            if state:
                state.file_handle = None
        if file_handle:
            try:
                file_handle.close()
            except Exception:
                pass

    def remove_processo(self, processo_id: str):
        """Remove o processo por completo (histórico + arquivo), liberando memória.
        Usar apenas depois que não há mais interesse nos logs desse processo."""
        with self._lock:
            state = self._processos.pop(processo_id, None)
        if state and state.file_handle:
            try:
                state.file_handle.close()
            except Exception:
                pass

    def bind_current_thread(self, processo_id: str):
        with self._lock:
            self._thread_processo[threading.get_ident()] = processo_id

    def unbind_current_thread(self):
        with self._lock:
            self._thread_processo.pop(threading.get_ident(), None)

    def current_processo_id(self) -> Optional[str]:
        return self._thread_processo.get(threading.get_ident())

    def subscribe(self, processo_id: str):
        """Retorna (fila, historico) para um novo assinante de WebSocket, ou
        (None, []) se o processo não existir (já finalizado/expirado)."""
        with self._lock:
            state = self._processos.get(processo_id)
            if not state:
                return None, []
            queue: "asyncio.Queue" = asyncio.Queue()
            state.subscribers.add(queue)
            history = list(state.history)
        return queue, history

    def unsubscribe(self, processo_id: str, queue):
        with self._lock:
            state = self._processos.get(processo_id)
            if state:
                state.subscribers.discard(queue)

    def emit(self, processo_id: str, entry: dict):
        with self._lock:
            state = self._processos.get(processo_id)
            if not state:
                return
            state.history.append(entry)
            subscribers = list(state.subscribers)
            file_handle = state.file_handle
        if file_handle:
            try:
                file_handle.write(entry["line"] + "\n")
                file_handle.flush()
            except Exception:
                pass
        if self._loop and subscribers:
            for q in subscribers:
                self._loop.call_soon_threadsafe(q.put_nowait, entry)


router = ProcessoLogRouter()


class ProcessoRoutingHandler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s", datefmt="%H:%M:%S"))

    def emit(self, record: logging.LogRecord):
        processo_id = router.current_processo_id()
        if not processo_id:
            return
        try:
            line = self.format(record)
            message = record.getMessage()
        except Exception:
            return
        entry = {
            "ts": time.time(),
            "level": record.levelname,
            "tag": _classify_tag(message),
            "line": line,
        }
        router.emit(processo_id, entry)


def install():
    """Registra o handler roteador no logger raiz. Chamar uma única vez no
    startup do servidor (web/main.py). Não usar junto com
    `automacao_servopa_corrigido.setup_logging()` (que é exclusivo do fluxo
    Tkinter local e escreve direto em arquivos fixos)."""
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(ProcessoRoutingHandler())
