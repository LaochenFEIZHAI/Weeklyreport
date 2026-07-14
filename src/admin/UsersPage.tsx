import { useCallback, useEffect, useState } from 'react'
import { createUser, listUsers, patchUser, AdminError } from '../api/admin'
import type { Role, UserOut } from '../api/adminTypes'
import { useAuth } from './AdminApp'
import PageHeader from './PageHeader'

const ROLES: Role[] = ['admin', 'editor', 'viewer']
const ROLE_LABELS: Record<Role, string> = {
  admin: '管理员',
  editor: '编辑者',
  viewer: '只读用户',
}

export default function UsersPage() {
  const { onAuthExpired } = useAuth()
  const [users, setUsers] = useState<UserOut[]>([])
  const [phase, setPhase] = useState<'loading' | 'error' | 'ready' | 'forbidden'>('loading')
  const [errorMsg, setErrorMsg] = useState('')
  const [msg, setMsg] = useState<{ type: 'error' | 'success'; text: string } | null>(null)

  // New user form
  const [newUsername, setNewUsername] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [newRole, setNewRole] = useState<Role>('viewer')
  const [newActive, setNewActive] = useState(true)
  const [creating, setCreating] = useState(false)

  // Per-user editing state
  const [editing, setEditing] = useState<Record<number, { role: Role; is_active: boolean; resetPwd: string }>>({})
  const [savingId, setSavingId] = useState<number | null>(null)

  const load = useCallback(async () => {
    setPhase('loading')
    setErrorMsg('')
    try {
      const data = await listUsers()
      setUsers(data)
      setPhase('ready')
    } catch (e: unknown) {
      if (e instanceof AdminError && e.kind === 'auth') {
        onAuthExpired()
        return
      }
      if (e instanceof AdminError && e.kind === 'forbidden') {
        setPhase('forbidden')
        return
      }
      setErrorMsg(e instanceof AdminError ? e.message : '加载用户列表失败')
      setPhase('error')
    }
  }, [onAuthExpired])

  useEffect(() => {
    void load()
  }, [load])

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    if (creating) return
    if (newPassword.length < 8) {
      setMsg({ type: 'error', text: '密码至少 8 位' })
      return
    }
    setCreating(true)
    setMsg(null)
    try {
      await createUser({
        username: newUsername,
        password: newPassword,
        role: newRole,
        is_active: newActive,
      })
      setMsg({ type: 'success', text: `已创建用户 ${newUsername}` })
      setNewUsername('')
      setNewPassword('')
      setNewRole('viewer')
      setNewActive(true)
      void load()
    } catch (err: unknown) {
      if (err instanceof AdminError && err.kind === 'auth') {
        onAuthExpired()
        return
      }
      setMsg({
        type: 'error',
        text: err instanceof AdminError ? (err.detail ?? err.message) : '创建用户失败',
      })
    } finally {
      setCreating(false)
    }
  }

  const getEdit = (u: UserOut) =>
    editing[u.id] ?? { role: u.role, is_active: u.is_active, resetPwd: '' }

  const updateEdit = (
    user: UserOut,
    patch: Partial<{ role: Role; is_active: boolean; resetPwd: string }>,
  ) => {
    setEditing((prev) => ({ ...prev, [user.id]: { ...getEdit(user), ...patch } }))
  }

  const handleSaveRole = async (u: UserOut) => {
    const ed = getEdit(u)
    if (!ed || savingId !== null) return
    setSavingId(u.id)
    setMsg(null)
    try {
      await patchUser(u.id, { role: ed.role, is_active: ed.is_active })
      setMsg({ type: 'success', text: `已更新 ${u.username}` })
      void load()
    } catch (err: unknown) {
      if (err instanceof AdminError && err.kind === 'auth') {
        onAuthExpired()
        return
      }
      setMsg({
        type: 'error',
        text: err instanceof AdminError ? (err.detail ?? err.message) : '更新失败',
      })
    } finally {
      setSavingId(null)
    }
  }

  const handleResetPwd = async (u: UserOut) => {
    const ed = getEdit(u)
    if (!ed || savingId !== null) return
    if (ed.resetPwd.length < 8) {
      setMsg({ type: 'error', text: '密码至少 8 位' })
      return
    }
    setSavingId(u.id)
    setMsg(null)
    try {
      await patchUser(u.id, { password: ed.resetPwd })
      setMsg({ type: 'success', text: `已重置 ${u.username} 的密码` })
      updateEdit(u, { resetPwd: '' })
    } catch (err: unknown) {
      if (err instanceof AdminError && err.kind === 'auth') {
        onAuthExpired()
        return
      }
      setMsg({
        type: 'error',
        text: err instanceof AdminError ? (err.detail ?? err.message) : '重置密码失败',
      })
    } finally {
      setSavingId(null)
    }
  }

  if (phase === 'forbidden') {
    return (
      <div className="state-card state-error">
        <p className="state-text">权限不足：仅管理员可管理用户</p>
      </div>
    )
  }

  if (phase === 'loading') {
    return (
      <div className="state-card">
        <span className="spinner" />
        <p className="state-text">正在加载用户列表…</p>
      </div>
    )
  }

  if (phase === 'error') {
    return (
      <div className="state-card state-error">
        <p className="state-text">{errorMsg}</p>
        <button className="btn" onClick={() => void load()}>
          重试
        </button>
      </div>
    )
  }

  return (
    <>
      <PageHeader
        title="用户管理"
        caption="管理后台账号、角色和启用状态；重置密码不会影响其他用户的当前会话。"
      />

      {msg && (
        <div
          className={`inline-msg inline-msg--${msg.type}`}
          role={msg.type === 'error' ? 'alert' : 'status'}
        >
          {msg.text}
        </div>
      )}

      <div className="table-scroll table-scroll-shadow" data-scroll-hint="横向滑动查看密码重置与操作">
        <table className="admin-table user-table">
          <thead>
            <tr>
              <th>ID</th>
              <th>用户名</th>
              <th>角色</th>
              <th>启用</th>
              <th>重置密码</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => {
              const ed = getEdit(u)
              return (
                <tr key={u.id}>
                  <td className="cell-mono">{u.id}</td>
                  <td>{u.username}</td>
                  <td className="editable">
                    <select
                      className="select"
                      aria-label={`${u.username}的角色`}
                      value={ed?.role ?? u.role}
                      onChange={(e) => updateEdit(u, { role: e.target.value as Role })}
                    >
                      {ROLES.map((r) => (
                        <option key={r} value={r}>
                          {ROLE_LABELS[r]}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="editable">
                    <input
                      type="checkbox"
                      aria-label={`${u.username}是否启用`}
                      checked={ed?.is_active ?? u.is_active}
                      onChange={(e) => updateEdit(u, { is_active: e.target.checked })}
                    />
                  </td>
                  <td className="editable">
                    <input
                      className="input password-reset-input"
                      type="password"
                      placeholder="输入新密码"
                      aria-label={`重置${u.username}的密码`}
                      value={ed?.resetPwd ?? ''}
                      onChange={(e) => updateEdit(u, { resetPwd: e.target.value })}
                    />
                  </td>
                  <td>
                    <div className="cell-actions">
                      <button
                        className="btn btn--sm"
                        onClick={() => void handleSaveRole(u)}
                        disabled={savingId !== null}
                      >
                        {savingId === u.id ? '…' : '保存'}
                      </button>
                      <button
                        className="btn btn--sm btn--danger"
                        onClick={() => void handleResetPwd(u)}
                        disabled={savingId !== null || !ed?.resetPwd}
                      >
                        重置
                      </button>
                    </div>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      <form className="form-card" onSubmit={handleCreate}>
        <div className="form-card__header">
          <h3>新建用户</h3>
          <p>密码至少 8 位；建议按职责分配最小必要权限。</p>
        </div>
        <div className="form-grid user-create-grid">
          <div className="form-row">
            <label htmlFor="new-user-username">用户名</label>
            <input
              id="new-user-username"
              className="input"
              value={newUsername}
              onChange={(e) => setNewUsername(e.target.value)}
              required
              minLength={2}
            />
          </div>
          <div className="form-row">
            <label htmlFor="new-user-password">密码（至少 8 位）</label>
            <input
              id="new-user-password"
              className="input"
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              required
              minLength={8}
            />
          </div>
          <div className="form-row">
            <label htmlFor="new-user-role">角色</label>
            <select
              id="new-user-role"
              className="select"
              value={newRole}
              onChange={(e) => setNewRole(e.target.value as Role)}
            >
              {ROLES.map((r) => (
                <option key={r} value={r}>
                  {ROLE_LABELS[r]}
                </option>
              ))}
            </select>
          </div>
          <div className="form-row">
            <span className="field-label">状态</span>
            <label className="checkbox-control">
              <input
                type="checkbox"
                checked={newActive}
                onChange={(e) => setNewActive(e.target.checked)}
              />
              创建为启用账户
            </label>
          </div>
          <div className="form-actions">
            <button className="btn btn--primary" type="submit" disabled={creating}>
              {creating ? '创建中…' : '创建用户'}
            </button>
          </div>
        </div>
      </form>
    </>
  )
}
