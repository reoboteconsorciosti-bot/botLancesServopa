'use client'

import { useEffect, useState } from 'react'
import { api } from '@/lib/api'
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
  const [userInfo, setUserInfo] = useState(null) // { authenticated, username, role }
  const [page, setPage] = useState('dashboard')

  useEffect(() => {
    api.me()
      .then((r) => {
        if (r.authenticated) {
          setUserInfo(r)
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

  if (authState === 'checking') {
    return <div className="login-screen">Carregando...</div>
  }

  if (authState === 'out') {
    return <LoginPage onLogin={() => {
      api.me().then((r) => {
        if (r.authenticated) setUserInfo(r)
      }).catch(() => {})
      setAuthState('in')
    }} />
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
        {userInfo?.username && (
          <span className="user-info">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
              <circle cx="12" cy="7" r="4" />
            </svg>
            {userInfo.username}
            {isAdmin && <span className="user-info-badge">Admin</span>}
          </span>
        )}
        <button
          className="danger"
          onClick={async () => {
            await api.logout()
            setUserInfo(null)
            setAuthState('out')
          }}
        >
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
