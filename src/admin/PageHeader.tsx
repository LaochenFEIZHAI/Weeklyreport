import type { ReactNode } from 'react'

interface PageHeaderProps {
  title: string
  caption: string
  actions?: ReactNode
}

export default function PageHeader({ title, caption, actions }: PageHeaderProps) {
  return (
    <header className="page-header">
      <div className="page-header__copy">
        <h2>{title}</h2>
        <p>{caption}</p>
      </div>
      {actions && <div className="page-header__actions">{actions}</div>}
    </header>
  )
}
