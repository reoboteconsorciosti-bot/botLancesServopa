'use client'

import { useEffect, useState } from 'react'
import { api } from '@/lib/api'

function formatDate(ts) {
  if (!ts) return '—'
  // Prisma retorna DateTime como string ISO-8601; timestamps Unix são numéricos
  const d = typeof ts === 'number' ? new Date(ts * 1000) : new Date(ts)
  return d.toLocaleString('pt-BR')
}

function RoleBadge({ role }) {
  const isAdmin = role === 'admin'
  return (
    <span className={`role-badge ${isAdmin ? 'role-admin' : 'role-consultor'}`}>
      {isAdmin ? 'Admin' : 'Consultor'}
    </span>
  )
}

function ActiveBadge({ active }) {
  return (
    <span className={`active-badge ${active ? 'is-active' : 'is-inactive'}`}>
      {active ? 'Ativo' : 'Bloqueado'}
    </span>
  )
}

function ResetPasswordModal({ user, onClose, onDone }) {
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function handleSubmit(e) {
    e.preventDefault()
    setError('')
    if (!password || password.length < 6) {
      setError('Senha deve ter pelo menos 6 caracteres.')
      return
    }
    setBusy(true)
    try {
      const res = await fetch(`/api/db/users/${user.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ password }),
      })

      const data = await res.json()

      if (!res.ok) {
        setError(data.error || 'Falha ao resetar senha.')
        return
      }

      onDone()
      onClose()
    } catch {
      setError('Erro de conexão. Tente novamente.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-box users-modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <span>Resetar senha — {user.name}</span>
          <button className="icon-btn" onClick={onClose} title="Fechar" aria-label="Fechar">
            <CloseIcon />
          </button>
        </div>
        <form className="modal-form" onSubmit={handleSubmit}>
          <div className="field">
            <label htmlFor="new-password">Nova Senha</label>
            <input
              id="new-password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoFocus
              required
              minLength={6}
              placeholder="Mínimo 6 caracteres"
            />
          </div>
          {error && <div className="error-text">{error}</div>}
          <div className="modal-actions">
            <button type="button" onClick={onClose} disabled={busy}>
              Cancelar
            </button>
            <button type="submit" className="primary" disabled={busy}>
              {busy ? 'Salvando...' : 'Salvar Nova Senha'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export default function UsersPage() {
  const [users, setUsers] = useState([])
  const [loading, setLoading] = useState(true)
  const [showCreate, setShowCreate] = useState(false)
  const [resetForUser, setResetForUser] = useState(null)
  const [success, setSuccess] = useState('')

  // Campos do formulário de criação
  const [newName, setNewName] = useState('')
  const [newEmail, setNewEmail] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [newRole, setNewRole] = useState('consultor')
  const [createError, setCreateError] = useState('')
  const [creating, setCreating] = useState(false)

  const [busyUserIds, setBusyUserIds] = useState(() => new Set())

  async function refresh() {
    setLoading(true)
    try {
      const res = await fetch('/api/db/users')
      if (res.ok) {
        setUsers(await res.json())
      }
    } catch {
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    refresh()
  }, [])

  function flashSuccess(msg) {
    setSuccess(msg)
    setTimeout(() => setSuccess(''), 3000)
  }

  function setBusyUserId(id, busy) {
    setBusyUserIds((prev) => {
      const next = new Set(prev)
      if (busy) next.add(id)
      else next.delete(id)
      return next
    })
  }

  async function handleCreate(e) {
    e.preventDefault()
    setCreateError('')

    // Validação no cliente (segunda camada — a primeira é no servidor)
    if (!newName.trim() || newName.trim().length < 2) {
      setCreateError('Nome deve ter pelo menos 2 caracteres.')
      return
    }
    if (!newEmail.trim() || !newEmail.includes('@')) {
      setCreateError('Informe um e-mail válido.')
      return
    }
    if (!newPassword || newPassword.length < 6) {
      setCreateError('Senha deve ter pelo menos 6 caracteres.')
      return
    }

    setCreating(true)
    try {
      // ─── Fetch seguro para a Route Handler Next.js (Prisma + bcrypt no servidor) ───
      const res = await fetch('/api/db/users', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: newName.trim(),
          email: newEmail.trim(),
          password: newPassword,
          role: newRole,
        }),
      })

      const data = await res.json()

      if (!res.ok) {
        setCreateError(data.error || 'Falha ao criar usuário.')
        return
      }

      // Limpa o formulário e dá feedback
      setShowCreate(false)
      setNewName('')
      setNewEmail('')
      setNewPassword('')
      setNewRole('consultor')
      flashSuccess(`Usuário "${data.user.name}" criado com sucesso no banco de dados.`)
      await refresh()

    } catch {
      setCreateError('Erro de conexão. Verifique sua rede e tente novamente.')
    } finally {
      setCreating(false)
    }
  }

  async function handleDelete(user) {
    if (!confirm(`Tem certeza que deseja deletar o usuário "${user.name}"?`)) {
      return
    }
    setBusyUserId(user.id, true)
    try {
      const res = await fetch(`/api/db/users/${user.id}`, {
        method: 'DELETE',
      })
      if (res.ok) {
        flashSuccess(`Usuário "${user.name}" deletado com sucesso.`)
        await refresh()
      } else {
        const data = await res.json()
        alert(data.error || 'Falha ao deletar usuário.')
      }
    } catch {
      alert('Erro de conexão ao tentar deletar.')
    } finally {
      setBusyUserId(user.id, false)
    }
  }

  return (
    <div>
      {success && (
        <div className="success-text">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ marginRight: '6px' }}>
            <polyline points="20 6 9 17 4 12" />
          </svg>
          {success}
        </div>
      )}

      <div className="users-toolbar">
        <div className="field grow">
          <label>Usuários cadastrados</label>
          <div className="users-stat">
            Total: <strong>{users.length}</strong> &nbsp;·&nbsp;
            Admins: <strong>{users.filter((u) => u.role === 'admin').length}</strong> &nbsp;·&nbsp;
            Consultores: <strong>{users.filter((u) => u.role === 'consultor').length}</strong>
          </div>
        </div>
        <button className="primary" onClick={() => setShowCreate(true)}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" style={{ marginRight: '6px' }}>
            <line x1="12" y1="5" x2="12" y2="19" />
            <line x1="5" y1="12" x2="19" y2="12" />
          </svg>
          Novo Usuário
        </button>
      </div>

      {showCreate && (
        <div className="panel create-user-panel">
          <h2>Criar Novo Usuário</h2>
          <form className="create-user-form" onSubmit={handleCreate}>
            <div className="field">
              <label htmlFor="new-name">Nome Completo</label>
              <input
                id="new-name"
                type="text"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="Ex.: João Silva"
                autoFocus
                required
              />
            </div>
            <div className="field">
              <label htmlFor="new-email">E-mail</label>
              <input
                id="new-email"
                type="email"
                value={newEmail}
                onChange={(e) => setNewEmail(e.target.value)}
                placeholder="Ex.: joao@empresa.com"
                required
              />
            </div>
            <div className="field">
              <label htmlFor="new-password-create">Senha Inicial</label>
              <input
                id="new-password-create"
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Mínimo 6 caracteres"
                required
                minLength={6}
              />
            </div>
            <div className="field">
              <label htmlFor="new-role">Papel</label>
              <select id="new-role" value={newRole} onChange={(e) => setNewRole(e.target.value)}>
                <option value="consultor">Consultor</option>
                <option value="admin">Admin</option>
              </select>
            </div>
            {createError && <div className="error-text">{createError}</div>}
            <div className="create-user-actions">
              <button type="button" onClick={() => setShowCreate(false)} disabled={creating}>
                Cancelar
              </button>
              <button type="submit" className="primary" disabled={creating}>
                {creating ? (
                  <>
                    <svg className="animate-spin" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" style={{ marginRight: '6px' }}>
                      <path d="M21.5 2v6h-6M21.34 15.57a10 10 0 1 1-.57-8.38l5.67-5.67" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                    Criando...
                  </>
                ) : (
                  <>
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" style={{ marginRight: '6px' }}>
                      <line x1="12" y1="5" x2="12" y2="19" />
                      <line x1="5" y1="12" x2="19" y2="12" />
                    </svg>
                    Criar Usuário
                  </>
                )}
              </button>
            </div>
          </form>
        </div>
      )}

      <div className="panel users-panel">
        <h2>Lista de Usuários</h2>
        {loading ? (
          <div className="empty-state">Carregando usuários...</div>
        ) : users.length === 0 ? (
          <div className="empty-state">Nenhum usuário cadastrado.</div>
        ) : (
          <table className="users-table">
            <thead>
              <tr>
                <th>Nome</th>
                <th>E-mail</th>
                <th>Papel</th>
                <th>Criado em</th>
                <th className="users-actions-col">Ações</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => {
                const isBusy = busyUserIds.has(u.id)
                return (
                  <tr key={u.id}>
                    <td>
                      <span className="username-cell">{u.name}</span>
                    </td>
                    <td className="users-date" style={{ color: 'var(--text-secondary, #aaa)', fontSize: '0.85em' }}>{u.email}</td>
                    <td><RoleBadge role={u.role} /></td>
                    <td className="users-date">{formatDate(u.createdAt)}</td>
                    <td className="users-actions-col">
                      <button
                        onClick={() => setResetForUser(u)}
                        disabled={isBusy}
                        title="Resetar senha"
                      >
                        <KeyIcon />
                        <span className="users-action-label">Resetar Senha</span>
                      </button>
                      <button
                        className="danger"
                        onClick={() => handleDelete(u)}
                        disabled={isBusy}
                        title="Deletar usuário permanentemente"
                      >
                        <TrashIcon />
                        <span className="users-action-label">
                          {isBusy ? 'Deletando...' : 'Deletar'}
                        </span>
                      </button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}
      </div>

      {resetForUser && (
        <ResetPasswordModal
          user={resetForUser}
          onClose={() => setResetForUser(null)}
          onDone={() => {
            flashSuccess(`Senha de "${resetForUser.name}" alterada com sucesso.`)
            refresh()
          }}
        />
      )}
    </div>
  )
}

function KeyIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M21 2l-2 2m-7.61 7.61a5.5 5.5 0 1 1-7.778 7.778 5.5 5.5 0 0 1 7.777-7.777zm0 0L15.5 7.5m0 0l3 3L22 7l-3-3m-3.5 3.5L19 4" />
    </svg>
  )
}

function BlockIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="10" />
      <line x1="4.93" y1="4.93" x2="19.07" y2="19.07" />
    </svg>
  )
}

function CheckIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="20 6 9 17 4 12" />
    </svg>
  )
}

function CloseIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M6 6l12 12M18 6L6 18" strokeLinecap="round" />
    </svg>
  )
}

function TrashIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="3 6 5 6 21 6" />
      <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
      <path d="M10 11v6M14 11v6" />
      <path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2" />
    </svg>
  )
}
