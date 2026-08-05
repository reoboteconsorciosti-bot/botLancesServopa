'use client'

import { useEffect, useState } from 'react'
import LoginPage from '@/components/LoginPage'
import Dashboard from '@/components/Dashboard'
import LogViewerPage from '@/components/LogViewerPage'
import FilesPage from '@/components/FilesPage'
import UsersPage from '@/components/UsersPage'

const PAGES = [
  { key: 'dashboard', label: 'Automação' },
  { key: 'files', label: 'Arquivos' },
  { key: 'logs', label: 'Visualizador de Logs' },
  { key: 'users', label: 'Usuários', adminOnly: true },
]

export default function Home() {
  const [authState, setAuthState] = useState('checking') // checking | out | in
  const [userInfo, setUserInfo] = useState(null)         // { id, name, email, role }
  const [page, setPage] = useState('dashboard')

  // Verifica sessão JWT ao carregar a página.
  // credentials: 'include' garante que o cookie JWT é enviado E que o browser
  // armazena os cookies Set-Cookie do response (incluindo o bridge FastAPI).
  useEffect(() => {
    fetch('/api/db/me', { credentials: 'include' })
      .then((r) => r.json())
      .then((data) => {
        if (data.authenticated) {
          setUserInfo(data.user)
          setAuthState('in')
        } else {
          setAuthState('out')
        }
      })
      .catch(() => setAuthState('out'))
  }, [])

  const isAdmin = userInfo?.role === 'admin'

  useEffect(() => {
    if (page === 'users' && !isAdmin) {
      setPage('dashboard')
    }
  }, [page, isAdmin])

  const visiblePages = PAGES.filter((p) => !p.adminOnly || isAdmin)

  // ---- Estados de carregamento e autenticação ----

  if (authState === 'checking') {
    return (
      <div className="login-screen">
        <div style={{ color: 'var(--text-dim)', fontSize: '0.9rem' }}>Carregando...</div>
      </div>
    )
  }

  if (authState === 'out') {
    return (
      <LoginPage
        onLogin={(user) => {
          // Recebe o user direto do /api/db/login (sem segundo fetch)
          setUserInfo(user)
          setAuthState('in')
        }}
      />
    )
  }

  // ---- App shell (autenticado) ----

  async function handleLogout() {
    // Limpa AMBAS as sessões: JWT Prisma + Starlette FastAPI
    await Promise.allSettled([
      fetch('/api/db/logout', { method: 'POST', credentials: 'include' }),
      fetch('/api/logout', { method: 'POST', credentials: 'include' }),
    ])
    setUserInfo(null)
    setAuthState('out')
  }

  return (
    <div className="app-shell">
      <div className="topbar">
        <h1>Painel de Automação Servopa</h1>
        <nav>
          {visiblePages.map((p) => (
            <button
              key={p.key}
              className={page === p.key ? 'active' : ''}
              onClick={() => setPage(p.key)}
            >
              {p.label}
            </button>
          ))}
        </nav>
        <div className="spacer" />

        {/* Informações do usuário logado */}
        {userInfo && (
          <span className="user-info">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
              <circle cx="12" cy="7" r="4" />
            </svg>
            {userInfo.name}
            {isAdmin && <span className="user-info-badge">Admin</span>}
          </span>
        )}

        <button className="danger" onClick={handleLogout}>
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
            <polyline points="16 17 21 12 16 7" />
            <line x1="21" y1="12" x2="9" y2="12" />
          </svg>
          Sair
        </button>
      </div>

      <div className="page">
        {page === 'dashboard' && <Dashboard />}
        {page === 'files' && <FilesPage />}
        {page === 'logs' && <LogViewerPage />}
        {page === 'users' && isAdmin && <UsersPage />}
      </div>
    </div>
  )
}
