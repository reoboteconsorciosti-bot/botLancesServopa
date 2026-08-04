'use client'

import { useEffect, useRef, useState } from 'react'
import { api, processoLogsWsUrl } from '@/lib/api'

const STATUS_LABEL = {
  na_fila: 'Na fila',
  rodando: 'Rodando',
  concluido: 'Concluído',
  erro: 'Erro',
  parado: 'Parado',
}

function LanceCounters({ summary }) {
  if (!summary) return null
  return (
    <div className="processo-counters">
      <span>Recebidas: <strong>{summary.total_cotas ?? 0}</strong></span>
      <span>Puladas: <strong>{summary.cotas_puladas ?? 0}</strong></span>
      <span>Sucesso: <strong>{summary.sucesso ?? 0}</strong></span>
      <span>Benignos: <strong>{summary.benigno ?? 0}</strong></span>
      <span>Críticos: <strong>{summary.critico ?? 0}</strong></span>
    </div>
  )
}

function VerificacaoCounters({ summary }) {
  if (!summary) return null
  return (
    <div className="processo-counters">
      <span>Escaneados: <strong>{summary.total_scanned ?? 0}</strong></span>
      <span>Corretos: <strong>{summary.correct ?? 0}</strong></span>
      <span>Renomeados: <strong>{summary.renamed ?? 0}</strong></span>
      <span>Conflitos: <strong>{summary.conflicts ?? 0}</strong></span>
      <span>Erros: <strong>{summary.errors ?? 0}</strong></span>
    </div>
  )
}

export default function ProcessoCard({ processo, onChanged, onOpenScreen }) {
  const [logOpen, setLogOpen] = useState(false)
  const [lines, setLines] = useState([])
  const [stopping, setStopping] = useState(false)
  const logRef = useRef(null)
  const wsRef = useRef(null)

  useEffect(() => {
    if (!logOpen) {
      wsRef.current?.close()
      wsRef.current = null
      return
    }
    setLines([])
    const ws = new WebSocket(processoLogsWsUrl(processo.id))
    wsRef.current = ws
    ws.onmessage = (evt) => {
      const data = JSON.parse(evt.data)
      if (data.type !== 'log') return
      setLines((prev) => [...prev.slice(-999), data])
    }
    return () => ws.close()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [logOpen, processo.id])

  useEffect(() => {
    if (logOpen && logRef.current) {
      logRef.current.scrollTop = logRef.current.scrollHeight
    }
  }, [lines, logOpen])

  async function handleStop() {
    setStopping(true)
    try {
      await api.stopProcesso(processo.id)
      onChanged?.()
    } finally {
      setStopping(false)
    }
  }

  const canStop = processo.status === 'na_fila' || processo.status === 'rodando'

  return (
    <div className="panel processo-card">
      <div className="processo-card-header">
        <span className="consultor-name">{processo.consultor}</span>
        <span className={`status-badge status-${processo.status}`}>
          {STATUS_LABEL[processo.status] || processo.status}
        </span>
      </div>

      <div className="processo-counters">
        <span>{processo.kind === 'lances' ? 'Automação de Lances' : 'Verificação de Nomes'}</span>
      </div>

      {processo.kind === 'lances' ? (
        <LanceCounters summary={processo.summary} />
      ) : (
        <VerificacaoCounters summary={processo.summary} />
      )}

      {processo.error && <div className="error-text">{processo.error}</div>}

      <div className="processo-card-actions">
        {processo.kind === 'lances' && (
          <button
            className="icon-btn"
            onClick={onOpenScreen}
            title="Ver tela ao vivo"
            aria-label="Ver tela ao vivo"
          >
            <EyeIcon />
          </button>
        )}
        <button className="log-toggle-btn" onClick={() => setLogOpen((v) => !v)}>
          {logOpen ? 'Ocultar log' : 'Ver log ao vivo'}
        </button>
        {canStop && (
          <button className="danger" onClick={handleStop} disabled={stopping}>
            {stopping ? 'Parando...' : 'Parar'}
          </button>
        )}
      </div>

      {logOpen && (
        <div className="log-panel" ref={logRef}>
          {lines.length === 0 && <div className="empty-state">Aguardando logs...</div>}
          {lines.map((entry, i) => (
            <div key={i} className={`log-line log-${entry.tag || entry.level}`}>
              {entry.line}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function EyeIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7-11-7-11-7Z" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="12" cy="12" r="3" />
    </svg>
  )
}
