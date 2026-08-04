'use client'

import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '@/lib/api'

export default function LogViewerPage() {
  const [files, setFiles] = useState([])
  const [selected, setSelected] = useState('')
  const [content, setContent] = useState('')
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState('')
  const [search, setSearch] = useState('')
  const [matchIndex, setMatchIndex] = useState(0)
  const [saving, setSaving] = useState(false)
  const contentRef = useRef(null)

  useEffect(() => {
    api.listLogFiles().then((list) => {
      setFiles(list)
      if (list.length > 0) setSelected(list[0])
    })
  }, [])

  useEffect(() => {
    if (!selected) return
    setEditing(false)
    api.getLog(selected).then((r) => setContent(r.content))
  }, [selected])

  const matches = useMemo(() => {
    if (!search.trim()) return []
    const idxs = []
    const lower = content.toLowerCase()
    const term = search.toLowerCase()
    let from = 0
    while (true) {
      const i = lower.indexOf(term, from)
      if (i === -1) break
      idxs.push(i)
      from = i + term.length
    }
    return idxs
  }, [content, search])

  useEffect(() => {
    setMatchIndex(0)
  }, [search])

  useEffect(() => {
    if (matches.length === 0) return
    const el = document.getElementById(`log-match-${matchIndex}`)
    el?.scrollIntoView({ block: 'center' })
  }, [matchIndex, matches])

  function nextMatch() {
    if (matches.length === 0) return
    setMatchIndex((i) => (i + 1) % matches.length)
  }

  function highlightedContent() {
    if (!search.trim() || matches.length === 0) return content
    const parts = []
    let last = 0
    matches.forEach((idx, i) => {
      parts.push(content.slice(last, idx))
      parts.push(
        <mark id={`log-match-${i}`} className={i === matchIndex ? 'current' : ''} key={idx}>
          {content.slice(idx, idx + search.length)}
        </mark>
      )
      last = idx + search.length
    })
    parts.push(content.slice(last))
    return parts
  }

  async function handleSave() {
    setSaving(true)
    try {
      await api.putLog(selected, draft)
      setContent(draft)
      setEditing(false)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div>
      <div className="log-viewer-toolbar">
        <div className="field">
          <label>Arquivo de Log</label>
          <select value={selected} onChange={(e) => setSelected(e.target.value)}>
            {files.map((f) => (
              <option key={f} value={f}>{f}</option>
            ))}
          </select>
        </div>
        <div className="field">
          <label>Destacar termo</label>
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && nextMatch()}
          />
        </div>
        <button onClick={nextMatch} disabled={matches.length === 0}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ marginRight: '4px' }}>
            <polyline points="9 18 15 12 9 6" />
          </svg>
          Próxima ocorrência ({matches.length})
        </button>
        <button
          onClick={() => {
            if (!editing) setDraft(content)
            setEditing((v) => !v)
          }}
        >
          {editing ? (
            <>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ marginRight: '4px' }}>
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </svg>
              Cancelar Edição
            </>
          ) : (
            <>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ marginRight: '4px' }}>
                <path d="M12 20h9" />
                <path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z" />
              </svg>
              Habilitar Edição
            </>
          )}
        </button>
        {editing && (
          <button className="primary" onClick={handleSave} disabled={saving}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ marginRight: '4px' }}>
              <path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z" />
              <polyline points="17 21 17 13 7 13 7 21" />
              <polyline points="7 3 7 8 15 8" />
            </svg>
            {saving ? 'Salvando...' : 'Salvar Alterações'}
          </button>
        )}
        <button
          onClick={() => {
            contentRef.current?.scrollTo({ top: contentRef.current.scrollHeight })
          }}
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ marginRight: '4px' }}>
            <polyline points="6 9 12 15 18 9" />
          </svg>
          Ir para o Final
        </button>
      </div>

      <div className="log-viewer-content" ref={contentRef}>
        {editing ? (
          <textarea value={draft} onChange={(e) => setDraft(e.target.value)} />
        ) : (
          highlightedContent()
        )}
      </div>
    </div>
  )
}
