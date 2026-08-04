'use client'

import { useEffect, useState } from 'react'
import { processoScreenWsUrl } from '@/lib/api'

export default function ScreenModal({ processo, onClose }) {
  const [frame, setFrame] = useState(null)
  const [status, setStatus] = useState('waiting') // waiting | frame | ended | error

  useEffect(() => {
    const ws = new WebSocket(processoScreenWsUrl(processo.id))
    ws.onmessage = (evt) => {
      const data = JSON.parse(evt.data)
      if (data.type === 'frame') {
        setFrame(data.image)
        setStatus('frame')
      } else if (data.type === 'waiting') {
        setStatus('waiting')
      } else if (data.type === 'ended' || data.type === 'error') {
        setStatus('ended')
      }
    }
    return () => ws.close()
  }, [processo.id])

  useEffect(() => {
    function onKeyDown(e) {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [onClose])

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-box" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <span>Tela ao vivo — {processo.consultor}</span>
          <button className="icon-btn" onClick={onClose} title="Fechar" aria-label="Fechar">
            <CloseIcon />
          </button>
        </div>
        <div className="modal-screen">
          {frame ? (
            <img
              className="screen-frame"
              src={`data:image/png;base64,${frame}`}
              alt={`Tela do navegador do processo de ${processo.consultor}`}
            />
          ) : (
            <div className="empty-state">
              {status === 'ended' ? 'Processo finalizado — sem tela ativa.' : 'Aguardando navegador iniciar...'}
            </div>
          )}
          {status === 'ended' && frame && <div className="screen-overlay">Processo finalizado</div>}
        </div>
      </div>
    </div>
  )
}

function CloseIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M6 6l12 12M18 6L6 18" strokeLinecap="round" />
    </svg>
  )
}
