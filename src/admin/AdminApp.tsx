import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { Link, navigate, usePathname } from '../router'
import { fetchMe, logout, AdminError } from '../api/admin'
import type { UserOut } from '../api/adminTypes'
import { useTheme } from './theme'
import LoginPage from './LoginPage'
import ImportsListPage from './ImportsListPage'
import BatchDetailPage from './BatchDetailPage'
import VersionsPage from './VersionsPage'
import AuditPage from './AuditPage'
import UsersPage from './UsersPage'
import DepartmentsPage from './DepartmentsPage'
import './Admin.css'

interface AuthCtx {
  user: UserOut | null
  setUser: (u: UserOut | null) => void
  onAuthExpired: () => void
}

const AuthContext = createContext<AuthCtx>({
  user: null,
  setUser: () => {},
  onAuthExpired: () => {},
})

export function useAuth(): AuthCtx {
  return useContext(AuthContext)
}

const NAV_ITEMS = [
  { path: '/admin/imports', label: '导入' },
  { path: '/admin/departments', label: '科室索引' },
  { path: '/admin/versions', label: '版本' },
  { path: '/admin/audit', label: '审计' },
]

const ROLE_LABELS: Record<UserOut['role'], string> = {
  admin: '管理员',
  editor: '编辑者',
  viewer: '只读',
}

function ThemeToggle() {
  const { theme, toggle } = useTheme()
  return (
    <button className="theme-toggle" onClick={toggle} aria-label="切换主题">
      {theme === 'light' ? '夜间' : '日间'}
    </button>
  )
}

function AdminShell({ children }: { children: ReactNode }) {
  const { user, onAuthExpired } = useAuth()
  const pathname = usePathname()

  const handleLogout = async () => {
    try {
      await logout()
    } catch {
      // ignore logout errors
    }
    onAuthExpired()
  }

  const navItems = [...NAV_ITEMS]
  if (user?.role === 'admin') {
    navItems.push({ path: '/admin/users', label: '用户' })
  }

  return (
    <div className="admin-shell">
      <header className="admin-header">
        <div className="admin-header-top">
          <div className="admin-brand">
            <h1>运维工单后台</h1>
            <span>周报导入、审核与发布</span>
          </div>
          <div className="admin-header-right">
            {user && (
              <span className="admin-user-chip">
                {user.username}
                <span className={`badge badge--${user.role}`} title={user.role}>
                  {ROLE_LABELS[user.role]}
                </span>
              </span>
            )}
            <Link to="/" className="btn btn--ghost btn--sm">
              返回看板
            </Link>
            <ThemeToggle />
            <button className="btn btn--ghost btn--sm" onClick={handleLogout}>
              退出
            </button>
          </div>
        </div>
        <nav className="admin-nav" aria-label="后台导航">
          {navItems.map((item) => {
            const active =
              pathname === item.path ||
              (item.path === '/admin/imports' && pathname.startsWith('/admin/imports/'))
            return (
              <Link key={item.path} to={item.path} className={active ? 'active' : ''}>
                {item.label}
              </Link>
            )
          })}
        </nav>
      </header>
      <main className="admin-main">{children}</main>
    </div>
  )
}

function NotFoundPage() {
  return (
    <div className="not-found">
      <h2>404</h2>
      <p>页面不存在</p>
      <Link to="/" className="btn">
        回首页
      </Link>
    </div>
  )
}

export default function AdminApp() {
  const [user, setUser] = useState<UserOut | null>(null)
  const [authPhase, setAuthPhase] = useState<'checking' | 'done'>('checking')
  const pathname = usePathname()

  const onAuthExpired = useCallback(() => {
    setUser(null)
    if (!pathname.startsWith('/admin/login')) {
      navigate('/admin/login')
    }
  }, [pathname])

  useEffect(() => {
    let cancelled = false
    setAuthPhase('checking')
    fetchMe()
      .then((u) => {
        if (cancelled) return
        setUser(u)
        setAuthPhase('done')
        if (pathname === '/admin' || pathname === '/admin/') {
          navigate('/admin/imports')
        } else if (pathname === '/admin/login') {
          navigate('/admin/imports')
        }
      })
      .catch((e: unknown) => {
        if (cancelled) return
        setUser(null)
        setAuthPhase('done')
        if (e instanceof AdminError && e.kind === 'auth') {
          if (pathname !== '/admin/login') {
            navigate('/admin/login')
          }
        }
      })
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  if (authPhase === 'checking') {
    return (
      <div className="admin-shell">
        <div className="state-card">
          <span className="spinner" />
          <p className="state-text">正在验证登录状态…</p>
        </div>
      </div>
    )
  }

  // Login page: render without shell (and without redirecting if not logged in)
  if (pathname === '/admin/login') {
    if (user) {
      navigate('/admin/imports')
      return null
    }
    return (
      <AuthContext.Provider value={{ user, setUser, onAuthExpired }}>
        <div className="login-page">
          <div className="login-panel">
            <LoginPage />
            <ThemeToggleInline />
          </div>
        </div>
      </AuthContext.Provider>
    )
  }

  // Not logged in → redirect handled by effect; show minimal waiting state
  if (!user) {
    return (
      <div className="admin-shell">
        <div className="state-card">
          <span className="spinner" />
          <p className="state-text">正在跳转登录页…</p>
        </div>
      </div>
    )
  }

  let content: ReactNode
  if (pathname === '/admin' || pathname === '/admin/') {
    navigate('/admin/imports')
    return null
  } else if (pathname === '/admin/imports') {
    content = <ImportsListPage />
  } else if (/^\/admin\/imports\/\d+$/.test(pathname)) {
    const id = parseInt(pathname.split('/').pop() ?? '0', 10)
    content = <BatchDetailPage batchId={id} />
  } else if (pathname === '/admin/departments') {
    content = <DepartmentsPage />
  } else if (pathname === '/admin/versions') {
    content = <VersionsPage />
  } else if (pathname === '/admin/audit') {
    content = <AuditPage />
  } else if (pathname === '/admin/users') {
    content = <UsersPage />
  } else {
    content = <NotFoundPage />
  }

  return (
    <AuthContext.Provider value={{ user, setUser, onAuthExpired }}>
      <AdminShell>{content}</AdminShell>
    </AuthContext.Provider>
  )
}

function ThemeToggleInline() {
  const { theme, toggle } = useTheme()
  return (
    <div className="login-theme-toggle">
      <button className="theme-toggle" onClick={toggle} aria-label="切换主题">
        {theme === 'light' ? '夜间模式' : '日间模式'}
      </button>
    </div>
  )
}
