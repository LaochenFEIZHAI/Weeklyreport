import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import AdminApp from './admin/AdminApp.tsx'
import { usePathname } from './router.tsx'

function Router() {
  const pathname = usePathname()
  if (pathname === '/' || pathname === '') {
    return <App />
  }
  if (pathname.startsWith('/admin')) {
    return <AdminApp />
  }
  return (
    <div className="not-found" style={{ textAlign: 'center', padding: '80px 24px' }}>
      <h2 style={{ fontSize: 24, margin: '0 0 12px' }}>404</h2>
      <p style={{ color: 'var(--text)', marginBottom: 20 }}>页面不存在</p>
      <a href="/" className="btn" style={{ textDecoration: 'none' }}>
        回首页
      </a>
    </div>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Router />
  </StrictMode>,
)
