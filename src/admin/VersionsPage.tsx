import { useCallback, useEffect, useState } from 'react'
import { fetchWeeks, DashboardError } from '../api/dashboard'
import { listVersions, rollbackVersion, AdminError } from '../api/admin'
import type { WeekOption } from '../api/types'
import type { WeekVersionOut } from '../api/adminTypes'
import { useAuth } from './AdminApp'
import PageHeader from './PageHeader'

function formatDate(s: string | null): string {
  if (!s) return '—'
  return s.replace('T', ' ').slice(0, 16)
}

export default function VersionsPage() {
  const { user, onAuthExpired } = useAuth()
  const isAdmin = user?.role === 'admin'
  const [weeks, setWeeks] = useState<WeekOption[]>([])
  const [weekKey, setWeekKey] = useState('')
  const [versions, setVersions] = useState<WeekVersionOut[]>([])
  const [phase, setPhase] = useState<'idle' | 'loading' | 'error' | 'ready'>('idle')
  const [errorMsg, setErrorMsg] = useState('')
  const [rollbackId, setRollbackId] = useState<number | null>(null)
  const [msg, setMsg] = useState<{ type: 'error' | 'success'; text: string } | null>(null)

  useEffect(() => {
    let cancelled = false
    fetchWeeks()
      .then((data) => {
        if (cancelled) return
        setWeeks(data)
        const withData = data.find((w) => w.isLatestWithData) ?? data.find((w) => w.hasData)
        if (withData) setWeekKey(withData.key)
      })
      .catch((e: unknown) => {
        if (cancelled) return
        setErrorMsg(e instanceof DashboardError ? e.message : '加载周次列表失败')
      })
    return () => {
      cancelled = true
    }
  }, [])

  const load = useCallback(async () => {
    if (!weekKey) return
    setPhase('loading')
    setErrorMsg('')
    try {
      const data = await listVersions(weekKey)
      setVersions(data)
      setPhase('ready')
    } catch (e: unknown) {
      if (e instanceof AdminError && e.kind === 'auth') {
        onAuthExpired()
        return
      }
      setErrorMsg(e instanceof AdminError ? e.message : '加载版本列表失败')
      setPhase('error')
    }
  }, [weekKey, onAuthExpired])

  useEffect(() => {
    void load()
  }, [load])

  const handleRollback = async (version: WeekVersionOut) => {
    if (rollbackId !== null) return
    const ok = window.confirm(
      `确认回滚到 ${version.week_key} v${version.version_no}？当前 active 版本将被归档。`,
    )
    if (!ok) return
    setRollbackId(version.id)
    setMsg(null)
    try {
      await rollbackVersion(version.id)
      setMsg({
        type: 'success',
        text: `已回滚到 v${version.version_no}`,
      })
      void load()
    } catch (e: unknown) {
      if (e instanceof AdminError && e.kind === 'auth') {
        onAuthExpired()
        return
      }
      if (e instanceof AdminError && e.kind === 'forbidden') {
        setMsg({ type: 'error', text: '权限不足：仅管理员可回滚' })
      } else {
        setMsg({
          type: 'error',
          text: e instanceof AdminError ? (e.detail ?? e.message) : '回滚失败',
        })
      }
    } finally {
      setRollbackId(null)
    }
  }

  return (
    <>
      <PageHeader
        title="发布版本"
        caption="查看每个周次的发布历史；管理员可以将归档版本重新设为当前公开版本。"
      />

      <div className="control-panel">
        <div className="toolbar-section">
          <div className="field-inline">
            <label htmlFor="version-week-filter">周次</label>
            <select
              id="version-week-filter"
              className="select"
              value={weekKey}
              onChange={(e) => setWeekKey(e.target.value)}
            >
              {weeks.length === 0 && <option value="">选择周次</option>}
              {weeks.map((w) => (
                <option key={w.key} value={w.key}>
                  {w.key}（{w.range}）{w.hasData ? '' : ' · 无数据'}
                </option>
              ))}
            </select>
          </div>
          <button className="btn btn--sm" onClick={() => void load()} disabled={!weekKey}>
            刷新
          </button>
        </div>
        <span className="page-caption">当前周次共 {versions.length} 个版本</span>
      </div>

      {msg && (
        <div
          className={`inline-msg inline-msg--${msg.type}`}
          role={msg.type === 'error' ? 'alert' : 'status'}
        >
          {msg.text}
        </div>
      )}

      {phase === 'loading' && (
        <div className="state-card">
          <span className="spinner" />
          <p className="state-text">正在加载版本列表…</p>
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

      {phase === 'ready' && versions.length === 0 && (
        <div className="state-card">
          <p className="state-text">该周次暂无版本</p>
        </div>
      )}

      {phase === 'ready' && versions.length > 0 && (
        <div
          className="table-scroll table-scroll-shadow"
          data-scroll-hint="横向滑动查看发布时间与回滚操作"
        >
          <table className="admin-table">
            <thead>
              <tr>
                <th>版本号</th>
                <th>周次</th>
                <th>状态</th>
                <th>工单数</th>
                <th>批次ID</th>
                <th>发布时间</th>
                <th>归档时间</th>
                {isAdmin && <th>操作</th>}
              </tr>
            </thead>
            <tbody>
              {versions.map((v) => (
                <tr key={v.id}>
                  <td className="cell-mono">v{v.version_no}</td>
                  <td className="cell-mono">{v.week_key}</td>
                  <td>
                    <span className={`badge badge--${v.status}`}>
                      {v.status === 'active' ? '当前版本' : '已归档'}
                    </span>
                  </td>
                  <td>{v.ticket_count}</td>
                  <td className="cell-mono">{v.batch_id ?? '—'}</td>
                  <td className="cell-mono">{formatDate(v.published_at)}</td>
                  <td className="cell-mono">{formatDate(v.archived_at)}</td>
                  {isAdmin && (
                    <td>
                      <button
                        className="btn btn--ghost btn--sm"
                        onClick={() => void handleRollback(v)}
                        disabled={rollbackId !== null || v.status === 'active'}
                        title={v.status === 'active' ? '当前已经是公开版本，无需回滚' : ''}
                      >
                        {rollbackId === v.id ? '回滚中…' : '回滚'}
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
