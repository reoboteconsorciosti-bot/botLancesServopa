"""Gerenciador de processos concorrentes.

Cada "processo" é uma execução independente (uma automação de lances para um
consultor, ou uma verificação de nomes de PDFs) rodando na sua própria thread,
com seu próprio `stop_flag`, sua própria pasta de downloads e seu próprio
canal de logs (via `web.logging_router`). Isso é o que permite N instâncias
em paralelo, ao contrário da GUI Tkinter original que só deixava uma
`active_thread` rodar por vez.

Um `threading.Semaphore` limita quantos processos processam simultaneamente
(`MAX_CONCURRENT_PROCESSOS`); processos excedentes ficam com status "na_fila" até uma
vaga abrir — sem precisar de uma fila/dispatcher separado.
"""

import json
import logging
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional

from web import config, db
from web.logging_router import router as log_router

import automacao_servopa_corrigido as automacao


@dataclass
class Processo:
    id: str
    kind: str  # "lances" | "verificacao"
    consultor: str
    owner: str = ""  # username de quem criou o processo (auditoria)
    cotas_text: str = ""
    status: str = "na_fila"  # na_fila -> rodando -> pausado -> rodando -> concluido | erro | parado
    summary: Optional[dict] = None
    error: Optional[str] = None
    stop_flag: threading.Event = field(default_factory=threading.Event)
    # Setado enquanto o usuário pede pausa; checado pelo motor SÓ entre cotas
    # (nunca no meio de uma em andamento — ver automacao_servopa_corrigido.
    # _aguardar_enquanto_pausado). Limpo para retomar.
    pause_flag: threading.Event = field(default_factory=threading.Event)
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    # Publicado por automacao.main() em driver_ref['driver'] assim que o login
    # é bem-sucedido (e limpo quando o navegador encerra). Usado para tirar
    # screenshots ao vivo (ver capture_screenshot abaixo) de fora da thread do processo.
    driver_ref: dict = field(default_factory=dict)
    # WebDriver não é garantidamente thread-safe para chamadas concorrentes;
    # serializa os pedidos de screenshot (podem vir de múltiplos viewers/WS).
    screenshot_lock: threading.Lock = field(default_factory=threading.Lock)

    def to_dict(self):
        return {
            "id": self.id,
            "kind": self.kind,
            "consultor": self.consultor,
            "owner": self.owner,
            "status": self.status,
            "summary": self.summary,
            "error": self.error,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }


class ProcessoManager:
    def __init__(self, max_concurrent: int = None):
        self._processos: dict[str, Processo] = {}
        self._lock = threading.Lock()
        self._semaphore = threading.Semaphore(max_concurrent or config.MAX_CONCURRENT_PROCESSOS)

    # --- Consulta ---

    def get_processo(self, processo_id: str) -> Optional[Processo]:
        with self._lock:
            return self._processos.get(processo_id)

    def list_processos(self) -> list[dict]:
        with self._lock:
            processos = list(self._processos.values())
        processos.sort(key=lambda p: p.created_at, reverse=True)
        return [p.to_dict() for p in processos]

    # --- Criação ---

    def create_lance_processo(self, consultor: str, cotas_text: str, owner: str) -> Processo:
        processo = Processo(id=uuid.uuid4().hex[:12], kind="lances", consultor=consultor, owner=owner, cotas_text=cotas_text)
        with self._lock:
            self._processos[processo.id] = processo
        cotas_count = len(cotas_text.strip().splitlines()) if cotas_text else 0
        db.log_audit(owner, "processo_created", processo_id=processo.id, consultor=consultor,
                     detail=f"kind=lances linhas_informadas={cotas_count}")
        thread = threading.Thread(target=self._run_lance_processo, args=(processo,), daemon=True, name=f"processo-{processo.id}")
        thread.start()
        return processo

    def create_verify_processo(self, consultor: str, owner: str) -> Processo:
        processo = Processo(id=uuid.uuid4().hex[:12], kind="verificacao", consultor=consultor, owner=owner)
        with self._lock:
            self._processos[processo.id] = processo
        db.log_audit(owner, "processo_created", processo_id=processo.id, consultor=consultor, detail="kind=verificacao")
        thread = threading.Thread(target=self._run_verify_processo, args=(processo,), daemon=True, name=f"processo-{processo.id}")
        thread.start()
        return processo

    # --- Controle ---

    def stop_processo(self, processo_id: str, username: str) -> bool:
        processo = self.get_processo(processo_id)
        if not processo or processo.status not in ("na_fila", "rodando", "pausado"):
            return False
        processo.stop_flag.set()
        processo.pause_flag.clear()  # garante que não fique preso esperando retomada
        db.log_audit(username, "processo_stopped", processo_id=processo.id, consultor=processo.consultor)
        return True

    def pause_processo(self, processo_id: str, username: str) -> bool:
        processo = self.get_processo(processo_id)
        if not processo or processo.status != "rodando":
            return False
        processo.pause_flag.set()
        processo.status = "pausado"
        db.log_audit(username, "processo_paused", processo_id=processo.id, consultor=processo.consultor)
        return True

    def resume_processo(self, processo_id: str, username: str) -> bool:
        processo = self.get_processo(processo_id)
        if not processo or processo.status != "pausado":
            return False
        processo.pause_flag.clear()
        processo.status = "rodando"
        db.log_audit(username, "processo_resumed", processo_id=processo.id, consultor=processo.consultor)
        return True

    def capture_screenshot(self, processo: Processo) -> Optional[str]:
        """Tira um screenshot (PNG em base64) do navegador ativo do processo, se
        houver um. Chamado a partir da thread/loop que atende o WebSocket de
        tela ao vivo — nunca da thread do próprio processo. Retorna None se não há
        navegador ativo no momento (processo na fila, ainda logando, ou já encerrado)
        ou se a captura falhar (ex.: navegador ocupado navegando)."""
        driver = processo.driver_ref.get('driver')
        if driver is None:
            return None
        with processo.screenshot_lock:
            try:
                return driver.get_screenshot_as_base64()
            except Exception:
                return None

    # --- Execução interna ---

    def _processo_log_file(self, processo: Processo) -> str:
        consultor_dir = config.LANCES_DIR / processo.consultor / config.PROCESSO_LOGS_DIRNAME
        return str(consultor_dir / f"{processo.kind}-{processo.id}.log")

    def _run_lance_processo(self, processo: Processo):
        log_router.register_processo(processo.id, log_file_path=self._processo_log_file(processo))
        self._semaphore.acquire()
        try:
            log_router.bind_current_thread(processo.id)
            processo.status = "rodando"
            processo.started_at = time.time()
            download_dir = str(config.DOWNLOAD_BASE_DIR / processo.id)
            summary = automacao.main(
                consultor=processo.consultor,
                cotas_input=processo.cotas_text,
                stop_flag=processo.stop_flag,
                pause_flag=processo.pause_flag,
                download_dir=download_dir,
                driver_ref=processo.driver_ref,
            )
            processo.summary = summary
            processo.status = "parado" if processo.stop_flag.is_set() else "concluido"
        except Exception as e:  # noqa: BLE001 - processo não pode derrubar o servidor
            logging.getLogger(__name__).exception("Processo %s falhou", processo.id)
            processo.error = f"{type(e).__name__}: {e}"
            processo.status = "erro"
        finally:
            processo.finished_at = time.time()
            log_router.unbind_current_thread()
            log_router.finalize_processo(processo.id)
            self._semaphore.release()
            # "se baixou os arquivos ou não": summary['sucesso'] é o nº de cotas
            # cujo PDF foi de fato baixado e salvo (ver run_automation_for_cota,
            # status 'SUCESSO' só é retornado após o shutil.move do PDF).
            baixados = (processo.summary or {}).get("sucesso", 0) if processo.summary else 0
            db.log_audit(
                processo.owner, "processo_finished", processo_id=processo.id, consultor=processo.consultor,
                detail=json.dumps({
                    "status": processo.status, "error": processo.error,
                    "pdfs_baixados": baixados, "summary": processo.summary,
                }, ensure_ascii=False),
            )

    def _run_verify_processo(self, processo: Processo):
        log_router.register_processo(processo.id, log_file_path=self._processo_log_file(processo))
        self._semaphore.acquire()
        try:
            log_router.bind_current_thread(processo.id)
            processo.status = "rodando"
            processo.started_at = time.time()
            report = automacao.executar_verificacao_nomes(processo.consultor)
            processo.summary = report
            processo.status = "concluido"
        except Exception as e:  # noqa: BLE001
            logging.getLogger(__name__).exception("Processo %s falhou", processo.id)
            processo.error = f"{type(e).__name__}: {e}"
            processo.status = "erro"
        finally:
            processo.finished_at = time.time()
            log_router.unbind_current_thread()
            log_router.finalize_processo(processo.id)
            self._semaphore.release()
            db.log_audit(
                processo.owner, "processo_finished", processo_id=processo.id, consultor=processo.consultor,
                detail=json.dumps({"status": processo.status, "error": processo.error, "summary": processo.summary}, ensure_ascii=False),
            )


manager = ProcessoManager()
