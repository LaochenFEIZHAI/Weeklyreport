import { useCallback, useEffect, useState } from 'react'
import { listAuditLogs, AdminError } from '../api/admin'
import type { AuditLogOut } from '../api/adminTypes'
import { useAuth } from './AdminApp'

function formatDate(s: string): string {
  return s.replace('T', ' ').slice(0, 19)
}

export default function AuditPage() {
  const { onAuthExpired } = useAuth()
  const [logs, setLogs] = useState<AuditLogOut[]>([])
  const [phase, setPhase] = useState<'loading' | 'error' | 'ready'>('loading')
  const [errorMsg, setErrorMsg] = useState('')
  const [limit, setLimit] = useState(100)
  const [expanded, setExpanded] = useState<Set<number>>(new Set())

  const load = useCallback(async () => {
    setPhase('loading')
    setErrorMsg('')
    try {
      const data = await listAuditLogs(limit)
      setLogs(data)
      setPhase('ready')
    } catch (e: unknown) {
      if (e instanceof AdminError && e.kind === 'auth') {
        onAuthExpired()
        return
      }
      setErrorMsg(e instanceof AdminError ? e.message : '加载审计日志失败')
      setPhase('error')
    }
  }, [limit, onAuthExpired])

  useEffect(() => {
    void load()
  }, [load])

  const toggleExpand = (id: number) => {
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  return (
    <>
      <div className="toolbar">
        <div className="toolbar-section">
          <label style={{ fontSize: 13, color: 'var(--text)' }}>条数</label>
          <input
            className="input"
            type="number"
            min={1}
            max={500}
            value={limit}
            onChange={(e) => setLimit(Math.max(1, Math.min(500, Number(e.target.value) || 100)))}
            style={{ width: 80 }}
          />
          <button className="btn btn--sm" onClick={() => void load()}>
            刷新
          </button>
        </div>
      </div>

      {phase === 'loading' && (
        <div className="state-card">
          <span className="spinner" />
          <p className="state-text">正在加载审计日志…</p>
        </div>
      )}

      {phase === 'error' && (
        <div className="state-card state-error">
          <p className="state-text">{errorMsg}</p>
          <button className="btn" onClick={() => void load()}>
            重试
          </button>
        </div>
      )}

      {phase === 'ready' && logs.length === 0 && (
        <div className="state-card">
          <p className="state-text">暂无审计日志</p>
        </div>
      )}

      {phase === 'ready' && logs.length > 0 && (
        <div className="table-scroll">
          <table className="admin-table">
            <thead>
              <tr>
                <th>时间</th>
                <th>操作人</th>
                <th>动作</th>
                <th>实体类型</th>
                <th>实体ID</th>
                <th>元数据</th>
                <th>IP / UA</th>
              </tr>
            </thead>
            <tbody>
              {logs.map((log) => {
                const isExpanded = expanded.has(log.id)
                return (
                  <tr key={log.id}>
                    <td className="cell-mono">{formatDate(log.created_at)}</td>
                    <td>{log.actor_id ?? '—'}</td>
                    <td>{log.action}</td>
                    <td>{log.entity_type}</td>
                    <td className="cell-mono">{log.entity_id ?? '—'}</td>
                    <td>
                      <span
                        className="json-collapse"
                        onClick={() => toggleExpand(log.id)}
                      >
                        {isExpanded ? '▼ 隐藏' : '▶ 查看'}
                      </span>
                      {isExpanded && (
                        <div className="json-block">
                          {JSON.stringify(log.metadata_json, null, 2)}
                        </div>
                      )}
                    </td>
                    <td className="cell-mono" style={{ fontSize: 11, maxWidth: 200 }}>
                      {log.ip_address ?? '—'}
                      {log.user_agent && (
                        <div
                          style={{
                            opacity: 0.6,
                            overflow: 'hidden',
                            textOverflow: 'ellipsis',
                            whiteSpace: 'nowrap',
                          }}
                          title={log.user_agent}
                        >
                          {log.user_agent}
                        </div>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
