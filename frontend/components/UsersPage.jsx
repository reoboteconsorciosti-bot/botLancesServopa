'use client'

import { useEffect, useState } from 'react'
import { api } from '@/lib/api'

function formatDate(ts) {
  if (!ts) return '—'
  return new Date(ts * 1000).toLocaleString('pt-BR')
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
      await api.setUserPassword(user.id, password)
      onDone()
      onClose()
    } catch (err) {
      setError(err.message || 'Falha ao resetar senha.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-box users-modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <span>Resetar senha — {user.username}</span>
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

  const [newUsername, setNewUsername] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [newRole, setNewRole] = useState('consultor')
  const [createError, setCreateError] = useState('')
  const [creating, setCreating] = useState(false)

  const [busyUserIds, setBusyUserIds] = useState(() => new Set())

  async function refresh() {
    setLoading(true)
    try {
      setUsers(await api.listUsers())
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
    if (!newUsername.trim()) {
      setCreateError('Nome de usuário é obrigatório.')
      return
    }
    if (!newPassword || newPassword.length < 6) {
      setCreateError('Senha deve ter pelo menos 6 caracteres.')
      return
    }
    setCreating(true)
    try {
      await api.createUser(newUsername.trim(), newPassword, newRole)
      setShowCreate(false)
      setNewUsername('')
      setNewPassword('')
      setNewRole('consultor')
      flashSuccess(`Usuário "${newUsername.trim()}" criado com sucesso.`)
      await refresh()
    } catch (err) {
      setCreateError(err.message || 'Falha ao criar usuário.')
    } finally {
      setCreating(false)
    }
  }

  async function handleToggleActive(user) {
    setBusyUserId(user.id, true)
    try {
      await api.setUserActive(user.id, !user.active)
      flashSuccess(`Usuário "${user.username}" ${!user.active ? 'ativado' : 'bloqueado'}.`)
      await refresh()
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
            Ativos: <strong>{users.filter((u) => u.active).length}</strong>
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
              <label>Nome de Usuário</label>
              <input
                type="text"
                value={newUsername}
                onChange={(e) => setNewUsername(e.target.value)}
                placeholder="Ex.: joao.silva"
                autoFocus
              />
            </div>
            <div className="field">
              <label>Senha Inicial</label>
              <input
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Mínimo 6 caracteres"
              />
            </div>
            <div className="field">
              <label>Papel</label>
              <select value={newRole} onChange={(e) => setNewRole(e.target.value)}>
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
                {creating ? 'Criando...' : 'Criar Usuário'}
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
                <th>Usuário</th>
                <th>Papel</th>
                <th>Status</th>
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
                      <span className="username-cell">{u.username}</span>
                    </td>
                    <td><RoleBadge role={u.role} /></td>
                    <td><ActiveBadge active={u.active} /></td>
                    <td className="users-date">{formatDate(u.created_at)}</td>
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
                        className={u.active ? 'danger' : ''}
                        onClick={() => handleToggleActive(u)}
                        disabled={isBusy}
                        title={u.active ? 'Bloquear usuário' : 'Ativar usuário'}
                      >
                        {u.active ? <BlockIcon /> : <CheckIcon />}
                        <span className="users-action-label">
                          {u.active ? 'Bloquear' : 'Ativar'}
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
            flashSuccess(`Senha de "${resetForUser.username}" alterada com sucesso.`)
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
