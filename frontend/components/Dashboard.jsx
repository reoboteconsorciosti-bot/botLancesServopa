'use client'

import { useEffect, useRef, useState } from 'react'
import { api } from '@/lib/api'
import ProcessoCard from './ProcessoCard'
import ScreenModal from './ScreenModal'

export default function Dashboard() {
  const [consultores, setConsultores] = useState([])
  const [consultor, setConsultor] = useState('')
  const [cotasText, setCotasText] = useState('')
  const [validCount, setValidCount] = useState(0)
  const [processos, setProcessos] = useState([])
  const [submitting, setSubmitting] = useState(false)
  const [formError, setFormError] = useState('')
  const [activeScreenProcesso, setActiveScreenProcesso] = useState(null)
  const validateTimer = useRef(null)

  async function refreshProcessos() {
    try {
      setProcessos(await api.listProcessos())
    } catch {
      // silencioso: próxima atualização periódica tenta de novo
    }
  }

  useEffect(() => {
    api.getConsultores().then(setConsultores).catch(() => {})
    refreshProcessos()
    const interval = setInterval(refreshProcessos, 2000)
    return () => clearInterval(interval)
  }, [])

  useEffect(() => {
    clearTimeout(validateTimer.current)
    if (!cotasText.trim()) {
      setValidCount(0)
      return
    }
    validateTimer.current = setTimeout(() => {
      api.validateCotas(cotasText).then((r) => setValidCount(r.valid_count)).catch(() => {})
    }, 300)
    return () => clearTimeout(validateTimer.current)
  }, [cotasText])

  async function handleSubmit(e) {
    e.preventDefault()
    setFormError('')
    if (!consultor.trim()) {
      setFormError('Informe o consultor.')
      return
    }
    if (!cotasText.trim()) {
      setFormError('Cole a lista de cotas.')
      return
    }
    setSubmitting(true)
    try {
      await api.createProcesso(consultor.trim(), cotasText)
      setCotasText('')
      await refreshProcessos()
    } catch (err) {
      setFormError(err.message)
    } finally {
      setSubmitting(false)
    }
  }

  async function handleVerify() {
    if (!consultor.trim()) {
      setFormError('Selecione um consultor para verificar.')
      return
    }
    setFormError('')
    await api.verifyConsultor(consultor.trim())
    await refreshProcessos()
  }

  return (
    <div className="dashboard">
      <div className="panel">
        <h2>Nova Automação</h2>
        <form className="new-processo-form" onSubmit={handleSubmit}>
          <div className="field">
            <label>Consultor</label>
            <div className="consultor-row">
              <input
                type="text"
                list="consultores-list"
                placeholder="Selecione ou digite um consultor..."
                value={consultor}
                onChange={(e) => setConsultor(e.target.value)}
              />
              <datalist id="consultores-list">
                {consultores.map((c) => (
                  <option key={c} value={c} />
                ))}
              </datalist>
            </div>
          </div>

          <div className="field">
            <label>Lista de Cotas (grupo,cota,dígito — uma por linha)</label>
            <textarea
              value={cotasText}
              onChange={(e) => setCotasText(e.target.value)}
              placeholder={'1561,1197,7\n1561,1265,5'}
            />
            <div className={`cota-count ${validCount > 0 ? 'has-value' : ''}`}>
              Total de Cotas Válidas: {validCount}
            </div>
          </div>

          {formError && <div className="error-text">{formError}</div>}

          <button type="submit" className="primary" disabled={submitting}>
            {submitting ? (
              <>
                <svg className="animate-spin" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" style={{ marginRight: '6px' }}>
                  <path d="M21.5 2v6h-6M21.34 15.57a10 10 0 1 1-.57-8.38l5.67-5.67" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
                Iniciando...
              </>
            ) : (
              <>
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" style={{ marginRight: '6px' }}>
                  <polygon points="5 3 19 12 5 21 5 3" fill="currentColor" />
                </svg>
                Iniciar Automação de Lances
              </>
            )}
          </button>
          <button type="button" onClick={handleVerify}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" style={{ marginRight: '6px' }}>
              <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
              <path d="m9 11 2 2 4-4" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            Verificar Nomes na Pasta
          </button>
        </form>
      </div>

      <div>
        <h2>Processos ({processos.length})</h2>
        {processos.length === 0 ? (
          <div className="empty-state">Nenhum processo ainda. Inicie uma automação ao lado.</div>
        ) : (
          <div className="processos-grid">
            {processos.map((processo) => (
              <ProcessoCard
                key={processo.id}
                processo={processo}
                onChanged={refreshProcessos}
                onOpenScreen={() => setActiveScreenProcesso(processo)}
              />
            ))}
          </div>
        )}
      </div>

      {activeScreenProcesso && (
        <ScreenModal
          processo={activeScreenProcesso}
          onClose={() => setActiveScreenProcesso(null)}
        />
      )}
    </div>
  )
}
