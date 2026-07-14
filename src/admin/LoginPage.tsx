import { useState } from 'react'
import { navigate } from '../router'
import { login, AdminError } from '../api/admin'
import { useAuth } from './AdminApp'

export default function LoginPage() {
  const { setUser } = useAuth()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (loading) return
    setLoading(true)
    setError('')
    try {
      const u = await login({ username, password })
      setUser(u)
      navigate('/admin/imports')
    } catch (err: unknown) {
      if (err instanceof AdminError && err.kind === 'auth') {
        setError(err.detail ?? '用户名或密码错误')
      } else if (err instanceof AdminError && err.kind === 'network') {
        setError(err.message)
      } else if (err instanceof AdminError) {
        setError(err.detail ?? err.message)
      } else {
        setError('登录失败，请重试')
      }
    } finally {
      setLoading(false)
    }
  }

  return (
    <form className="login-card" onSubmit={handleSubmit}>
      <h2>后台登录</h2>
      {error && (
        <div className="inline-msg inline-msg--error" role="alert">
          {error}
        </div>
      )}
      <div className="form-row">
        <label htmlFor="login-username">用户名</label>
        <input
          id="login-username"
          className="input"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          autoComplete="username"
          autoFocus
          required
        />
      </div>
      <div className="form-row">
        <label htmlFor="login-password">密码</label>
        <input
          id="login-password"
          className="input"
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="current-password"
          required
        />
      </div>
      <button className="btn btn--primary" type="submit" disabled={loading}>
        {loading ? '登录中…' : '登录'}
      </button>
    </form>
  )
}
