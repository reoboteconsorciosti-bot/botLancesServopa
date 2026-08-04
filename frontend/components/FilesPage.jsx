'use client'

import { useEffect, useMemo, useState } from 'react'
import { api } from '@/lib/api'

const MONTH_NAMES = [
  'Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho',
  'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro',
]

function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function formatDate(ts) {
  return new Date(ts * 1000).toLocaleString('pt-BR')
}

function fileMonth(ts) {
  const d = new Date(ts * 1000)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
}

function formatMonthLabel(ym) {
  const [y, m] = ym.split('-')
  return `${MONTH_NAMES[parseInt(m, 10) - 1]} de ${y}`
}

export default function FilesPage() {
  const [consultores, setConsultores] = useState([])
  const [consultor, setConsultor] = useState('')
  const [files, setFiles] = useState([])
  const [months, setMonths] = useState([])
  const [selectedMonth, setSelectedMonth] = useState('') // '' = todos os meses
  const [loading, setLoading] = useState(false)
  const [retentionDays, setRetentionDays] = useState(null)

  useEffect(() => {
    api.getConsultores().then((list) => {
      setConsultores(list)
      if (list.length > 0) setConsultor(list[0])
    })
    api.getPublicConfig().then((c) => setRetentionDays(c.retention_days)).catch(() => {})
  }, [])

  async function loadFiles() {
    if (!consultor) return
    setLoading(true)
    try {
      const [fileList, monthList] = await Promise.all([
        api.listFiles(consultor),
        api.listMonths(consultor),
      ])
      setFiles(fileList)
      setMonths(monthList)
      setSelectedMonth('')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadFiles()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [consultor])

  const visibleFiles = useMemo(() => {
    if (!selectedMonth) return files
    return files.filter((f) => fileMonth(f.modified_at) === selectedMonth)
  }, [files, selectedMonth])

  return (
    <div>
      {retentionDays > 0 && (
        <div className="retention-notice">
          Comprovantes são apagados automaticamente do servidor {retentionDays} dias após serem gerados — baixe-os antes disso.
        </div>
      )}

      <div className="files-toolbar">
        <div className="field">
          <label>Consultor</label>
          <select value={consultor} onChange={(e) => setConsultor(e.target.value)}>
            {consultores.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
        </div>

        <div className="field">
          <label>Mês</label>
          <select value={selectedMonth} onChange={(e) => setSelectedMonth(e.target.value)}>
            <option value="">Todos os meses</option>
            {months.map((m) => (
              <option key={m} value={m}>{formatMonthLabel(m)}</option>
            ))}
          </select>
        </div>

        <button onClick={loadFiles} disabled={loading}>
          <svg className={loading ? 'animate-spin' : ''} width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ marginRight: '6px' }}>
            <path d="M21.5 2v6h-6M21.34 15.57a10 10 0 1 1-.57-8.38l5.67-5.67" />
          </svg>
          {loading ? 'Atualizando...' : 'Atualizar'}
        </button>

        {visibleFiles.length > 0 && (
          <a
            className="zip-download-btn"
            href={api.downloadZipUrl(consultor, selectedMonth || undefined)}
            target="_blank"
            rel="noreferrer"
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
              <polyline points="7 10 12 15 17 10" />
              <line x1="12" y1="15" x2="12" y2="3" />
            </svg>
            Baixar tudo (.zip){selectedMonth ? ` — ${formatMonthLabel(selectedMonth)}` : ''}
          </a>
        )}
      </div>

      {visibleFiles.length === 0 ? (
        <div className="empty-state">Nenhum PDF encontrado para este filtro.</div>
      ) : (
        <table className="files-table">
          <thead>
            <tr>
              <th>Arquivo</th>
              <th>Tamanho</th>
              <th>Modificado em</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {visibleFiles.map((f) => (
              <tr key={f.name}>
                <td>{f.name}</td>
                <td>{formatSize(f.size)}</td>
                <td>{formatDate(f.modified_at)}</td>
                <td>
                  <a href={api.downloadFileUrl(consultor, f.name)} target="_blank" rel="noreferrer">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                      <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                      <polyline points="7 10 12 15 17 10" />
                      <line x1="12" y1="15" x2="12" y2="3" />
                    </svg>
                    Baixar
                  </a>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}
