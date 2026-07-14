import { useCallback, useEffect, useState } from 'react'
import { listAuditLogs, AdminError } from '../api/admin'
import type { AuditLogOut } from '../api/adminTypes'
import { useAuth } from './AdminApp'
import PageHeader from './PageHeader'

function formatDate(s: string): string {
  return s.replace('T', ' ').slice(0, 19)
}

const ACTION_LABELS: Record<string, string> = {
  login: '用户登录',
  'department_index.normalize': '科室索引规范化',
  department_created: '新建科室',
  department_updated: '更新科室',
  import_created: '导入周报',
  import_deleted: '删除草稿',
  import_rows_patched: '修正导入行',
  import_published: '发布周报',
  week_version_rollback: '回滚版本',
  user_created: '新建用户',
  user_updated: '更新用户',
}

const ENTITY_LABELS: Record<string, string> = {
  user: '用户',
  department: '科室',
  department_index: '科室索引',
  import_batch: '导入批次',
  week_version: '周版本',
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
      <PageHeader
        title="审计日志"
        caption="追踪登录、导入、审核、发布、回滚和后台配置变更，便于定位操作来源。"
      />

      <div className="control-panel">
        <div className="toolbar-section">
          <div className="field-inline">
            <label htmlFor="audit-log-limit">显示条数</label>
            <input
              id="audit-log-limit"
              className="input audit-limit-input"
              type="number"
              min={1}
              max={500}
              value={limit}
              onChange={(e) => setLimit(Math.max(1, Math.min(500, Number(e.target.value) || 100)))}
            />
          </div>
          <button className="btn btn--sm" onClick={() => void load()}>
            刷新
          </button>
        </div>
        <span className="page-caption">已加载 {logs.length} 条记录</span>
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
        <div
          className="table-scroll table-scroll-shadow"
          data-scroll-hint="横向滑动查看元数据和客户端信息"
        >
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
                    <td>
                      <span className="audit-action" title={log.action}>
                        {ACTION_LABELS[log.action] ?? log.action}
                      </span>
                    </td>
                    <td title={log.entity_type}>
                      {ENTITY_LABELS[log.entity_type] ?? log.entity_type}
                    </td>
                    <td className="cell-mono">{log.entity_id ?? '—'}</td>
                    <td>
                      <button
                        type="button"
                        className="json-collapse"
                        aria-expanded={isExpanded}
                        aria-controls={`audit-metadata-${log.id}`}
                        onClick={() => toggleExpand(log.id)}
                      >
                        {isExpanded ? '▼ 隐藏' : '▶ 查看'}
                      </button>
                      {isExpanded && (
                        <div className="json-block" id={`audit-metadata-${log.id}`}>
                          {JSON.stringify(log.metadata_json, null, 2)}
                        </div>
                      )}
                    </td>
                    <td className="cell-mono">
                      {log.ip_address ?? '—'}
                      {log.user_agent && (
                        <div className="user-agent-text" title={log.user_agent}>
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
