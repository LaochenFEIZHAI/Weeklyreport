import { useCallback, useEffect, useState, type ReactNode } from 'react'

const NAV_EVENT = 'wr:navigate'

export function navigate(path: string): void {
  window.history.pushState({}, '', path)
  window.dispatchEvent(new Event(NAV_EVENT))
}

export function usePathname(): string {
  const [pathname, setPathname] = useState(() => window.location.pathname)
  useEffect(() => {
    const onChange = () => setPathname(window.location.pathname)
    window.addEventListener(NAV_EVENT, onChange)
    window.addEventListener('popstate', onChange)
    return () => {
      window.removeEventListener(NAV_EVENT, onChange)
      window.removeEventListener('popstate', onChange)
    }
  }, [])
  return pathname
}

export function useNavigate() {
  return navigate
}

export function Link({
  to,
  children,
  className,
  style,
}: {
  to: string
  children: ReactNode
  className?: string
  style?: React.CSSProperties
}) {
  const handleClick = useCallback(
    (e: React.MouseEvent<HTMLAnchorElement>) => {
      e.preventDefault()
      navigate(to)
    },
    [to],
  )
  return (
    <a href={to} onClick={handleClick} className={className} style={style}>
      {children}
    </a>
  )
}
