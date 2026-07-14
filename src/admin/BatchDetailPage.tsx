import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from '../router'
import { categories } from '../data/tickets'
import { getBatch, listDepartments, patchRows, publishBatch, AdminError } from '../api/admin'
import type {
  Category,
  DepartmentOut,
  DepartmentSource,
  ImportBatchOut,
  ImportRowOut,
} from '../api/adminTypes'
import { useAuth } from './AdminApp'

interface RowEdits {
  ticket_date: string
  department_id: number | null
  department_touched: boolean
  dept: string
  area: string
  desc: string
  final_category: string
}

function rowToEdit(r: ImportRowOut): RowEdits {
  return {
    ticket_date: r.ticket_date ?? '',
    department_id: r.department_id,
    department_touched: false,
    dept: r.dept,
    area: r.area,
    desc: r.desc,
    final_category: r.final_category ?? '',
  }
}

const DEPARTMENT_SOURCE_LABELS: Record<DepartmentSource, string> = {
  alias: '别名匹配',
  llm: 'AI 识别',
  manual: '人工确认',
  fallback: '兜底',
}

const IMPORT_STATUS_LABELS: Record<ImportBatchOut['status'], string> = {
  draft: '待审核',
  published: '已发布',
  failed: '导入失败',
}

const ROW_STATUS_LABELS: Record<ImportRowOut['validation_status'], string> = {
  valid: '已确认',
  needs_review: '待确认',
  invalid: '无效',
}

function formatDate(s: string | null): string {
  if (!s) return '—'
  return s.replace('T', ' ').slice(0, 16)
}

export default function BatchDetailPage({ batchId }: { batchId: number }) {
  const { user, onAuthExpired } = useAuth()
  const [batch, setBatch] = useState<ImportBatchOut | null>(null)
  const [departments, setDepartments] = useState<DepartmentOut[]>([])
  const [phase, setPhase] = useState<'loading' | 'error' | 'ready'>('loading')
  const [errorMsg, setErrorMsg] = useState('')
  const [edits, setEdits] = useState<Record<number, RowEdits>>({})
  const [saving, setSaving] = useState(false)
  const [publishing, setPublishing] = useState(false)
  const [msg, setMsg] = useState<{ type: 'error' | 'success'; text: string } | null>(null)
  const [publishResult, setPublishResult] = useState<{ versionNo: number; weekKey: string } | null>(
    null,
  )

  const load = useCallback(async () => {
    setPhase('loading')
    setErrorMsg('')
    try {
      const [data, departmentIndex] = await Promise.all([getBatch(batchId), listDepartments()])
      setBatch(data)
      setDepartments(departmentIndex)
      setEdits({})
      setPhase('ready')
    } catch (e: unknown) {
      if (e instanceof AdminError && e.kind === 'auth') {
        onAuthExpired()
        return
      }
      setErrorMsg(e instanceof AdminError ? (e.detail ?? e.message) : '加载批次详情失败')
      setPhase('error')
    }
  }, [batchId, onAuthExpired])

  useEffect(() => {
    void load()
  }, [load])

  const initEdit = (r: ImportRowOut): RowEdits => rowToEdit(r)

  const getEdit = (r: ImportRowOut): RowEdits => edits[r.id] ?? initEdit(r)

  const dirtyRows = useMemo(() => {
    if (!batch) return []
    return batch.rows.filter((r) => {
      const ed = getEdit(r)
      const orig = rowToEdit(r)
      return (
        ed.ticket_date !== orig.ticket_date ||
        ed.department_id !== orig.department_id ||
        ed.department_touched ||
        ed.dept !== orig.dept ||
        ed.area !== orig.area ||
        ed.desc !== orig.desc ||
        ed.final_category !== orig.final_category
      )
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [batch, edits])

  const activeDepartments = useMemo(
    () => departments.filter((department) => department.is_active),
    [departments],
  )

  const canEditBatch = batch?.status === 'draft' && user?.role !== 'viewer'

  const canPublish = useMemo(() => {
    if (!batch || batch.status !== 'draft') return { ok: false, reason: '只有草稿批次可以发布' }
    if (dirtyRows.length > 0) return { ok: false, reason: '有未保存的修改，请先保存' }
    const blockers = batch.rows.filter(
      (r) => r.validation_status !== 'valid' || !r.final_category,
    )
    if (blockers.length > 0) {
      return {
        ok: false,
        reason: `还有 ${blockers.length} 行未完成确认；所有行均需有效并选择最终分类后才能发布`,
      }
    }
    return { ok: true, reason: '' }
  }, [batch, dirtyRows.length])

  const updateEdit = (row: ImportRowOut, patch: Partial<RowEdits>) => {
    setEdits((prev) => ({
      ...prev,
      [row.id]: { ...(prev[row.id] ?? rowToEdit(row)), ...patch },
    }))
  }

  const handleSave = async () => {
    if (!batch || saving) return
    setSaving(true)
    setMsg(null)
    try {
      const rows = dirtyRows.map((r) => {
        const ed = edits[r.id]
        const departmentChanged =
          ed.department_touched || ed.department_id !== r.department_id
        return {
          id: r.id,
          ticket_date: ed.ticket_date || null,
          ...(departmentChanged
            ? { department_id: ed.department_id, dept: ed.dept }
            : {}),
          area: ed.area,
          desc: ed.desc,
          final_category: (ed.final_category || null) as Category | null,
        }
      })
      const updated = await patchRows(batch.id, { rows })
      setBatch(updated)
      setEdits({})
      setMsg({ type: 'success', text: `已保存 ${rows.length} 行修正` })
    } catch (e: unknown) {
      if (e instanceof AdminError && e.kind === 'auth') {
        onAuthExpired()
        return
      }
      setMsg({
        type: 'error',
        text: e instanceof AdminError ? (e.detail ?? e.message) : '保存失败',
      })
    } finally {
      setSaving(false)
    }
  }

  const handlePublish = async () => {
    if (!batch || publishing || !canPublish.ok) return
    setPublishing(true)
    setMsg(null)
    try {
      const result = await publishBatch(batch.id)
      setPublishResult({
        versionNo: result.version.version_no,
        weekKey: result.version.week_key,
      })
      setMsg({ type: 'success', text: `发布成功：版本 v${result.version.version_no}` })
      void load()
    } catch (e: unknown) {
      if (e instanceof AdminError && e.kind === 'auth') {
        onAuthExpired()
        return
      }
      setMsg({
        type: 'error',
        text: e instanceof AdminError ? (e.detail ?? e.message) : '发布失败',
      })
    } finally {
      setPublishing(false)
    }
  }

  if (phase === 'loading') {
    return (
      <div className="state-card">
        <span className="spinner" />
        <p className="state-text">正在加载批次详情…</p>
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

  if (!batch) return null

  return (
    <>
      <div className="batch-heading">
        <Link to="/admin/imports" className="btn btn--ghost btn--sm">
          ← 返回列表
        </Link>
        <div className="batch-heading__copy">
          <h2>{batch.filename}</h2>
          <p>逐行确认科室、区域和最终故障分类，保存全部修改后再发布到公开看板。</p>
        </div>
      </div>

      <section className="batch-summary" aria-label="批次概览">
        <div className="batch-summary__item">
          <small>批次状态</small>
          <strong>
            <span className={`badge badge--${batch.status}`}>
              {IMPORT_STATUS_LABELS[batch.status]}
            </span>
          </strong>
        </div>
        <div className="batch-summary__item">
          <small>周次</small>
          <strong className="cell-mono">{batch.week_key ?? '—'}</strong>
        </div>
        <div className="batch-summary__item">
          <small>总行数</small>
          <strong>{batch.total_rows}</strong>
        </div>
        <div className="batch-summary__item">
          <small>待处理行</small>
          <strong className={batch.error_count > 0 ? 'cell-error-count' : undefined}>
            {batch.error_count}
          </strong>
        </div>
        <div className="batch-summary__item">
          <small>创建时间</small>
          <strong className="cell-mono">{formatDate(batch.created_at)}</strong>
        </div>
        {batch.published_at && (
          <div className="batch-summary__item">
            <small>发布时间</small>
            <strong className="cell-mono">{formatDate(batch.published_at)}</strong>
          </div>
        )}
      </section>

      {msg && (
        <div
          className={`inline-msg inline-msg--${msg.type}`}
          role={msg.type === 'error' ? 'alert' : 'status'}
        >
          {msg.text}
        </div>
      )}

      {publishResult && (
        <div className="inline-msg inline-msg--success" role="status">
          发布成功：{publishResult.weekKey} v{publishResult.versionNo} ·{' '}
          <Link to="/">查看公开看板</Link>
        </div>
      )}

      {canEditBatch && (
        <div className="batch-action-bar">
          <button
            className="btn btn--sm"
            onClick={handleSave}
            disabled={saving || dirtyRows.length === 0}
          >
            {saving ? '保存中…' : `保存修正${dirtyRows.length > 0 ? `（${dirtyRows.length} 行）` : ''}`}
          </button>
          <button
            className="btn btn--sm btn--primary"
            onClick={handlePublish}
            disabled={publishing || !canPublish.ok}
            title={canPublish.reason}
          >
            {publishing ? '发布中…' : '发布'}
          </button>
          {!canPublish.ok && canPublish.reason && (
            <span className="batch-action-reason">{canPublish.reason}</span>
          )}
        </div>
      )}

      {batch.rows.length > 0 ? (
        <div className="table-scroll table-scroll-shadow">
          <table className="admin-table review-table">
            <thead>
              <tr>
                <th>#</th>
                <th>日期</th>
                <th>科室</th>
                <th>科室识别</th>
                <th>区域</th>
                <th>描述</th>
                <th>模型判断</th>
                <th>最终分类</th>
                <th>校验结果</th>
              </tr>
            </thead>
            <tbody>
              {batch.rows.map((r) => {
                const ed = getEdit(r)
                const editable = canEditBatch
                const selectedDepartment = departments.find(
                  (department) => department.id === ed.department_id,
                )
                const sourceLabel = r.department_source
                  ? DEPARTMENT_SOURCE_LABELS[r.department_source]
                  : '未识别'
                const departmentNeedsReview =
                  !r.department_id ||
                  r.department_source === 'fallback' ||
                  (r.department_source === 'llm' && (r.department_confidence ?? 0) < 0.75)
                return (
                  <tr
                    key={r.id}
                    className={
                      r.validation_status === 'invalid'
                        ? 'row--invalid'
                        : r.validation_status === 'needs_review'
                          ? 'row--attention'
                          : undefined
                    }
                  >
                    <td className="cell-mono" data-label="源行号">{r.source_row_no}</td>
                    <td className="editable" data-label="日期">
                      {editable ? (
                        <input
                          className="input"
                          type="date"
                          aria-label={`第 ${r.source_row_no} 行日期`}
                          value={ed.ticket_date}
                          onChange={(e) => updateEdit(r, { ticket_date: e.target.value })}
                        />
                      ) : (
                        <span className="read-only-value">{ed.ticket_date || '—'}</span>
                      )}
                    </td>
                    <td className="editable" data-label="科室">
                      {editable ? (
                        <div className="department-select-cell">
                          <select
                            className="select"
                            aria-label={`第 ${r.source_row_no} 行科室`}
                            value={ed.department_id ?? ''}
                            onChange={(event) => {
                              const departmentId = Number(event.target.value)
                              const department = activeDepartments.find(
                                (item) => item.id === departmentId,
                              )
                              if (!department) return
                              updateEdit(r, {
                                department_id: department.id,
                                department_touched: true,
                                dept: department.canonical_name,
                              })
                            }}
                          >
                            <option value="" disabled>
                              {r.dept ? `请选择（当前：${r.dept}）` : '请选择科室'}
                            </option>
                            {selectedDepartment && !selectedDepartment.is_active && (
                              <option value={selectedDepartment.id} disabled>
                                {selectedDepartment.canonical_name}（已停用）
                              </option>
                            )}
                            {activeDepartments.map((department) => (
                              <option key={department.id} value={department.id}>
                                {department.canonical_name}
                              </option>
                            ))}
                          </select>
                          {departmentNeedsReview && !ed.department_touched && (
                            <button
                              className="btn btn--sm btn--ghost"
                              type="button"
                              aria-label={`确认第 ${r.source_row_no} 行科室 ${ed.dept}`}
                              disabled={!ed.department_id}
                              onClick={() => updateEdit(r, { department_touched: true })}
                            >
                              确认
                            </button>
                          )}
                        </div>
                      ) : (
                        <span className="read-only-value">{ed.dept || '—'}</span>
                      )}
                    </td>
                    <td className="department-resolution-cell" data-label="科室识别">
                      <div>
                        <span
                          className={`badge badge--department-${ed.department_touched ? 'manual' : r.department_source ?? 'none'}`}
                        >
                          {ed.department_touched ? '人工待保存' : sourceLabel}
                        </span>
                        <span className="cell-mono">
                          {ed.department_touched
                            ? '1.00'
                            : r.department_confidence != null
                              ? r.department_confidence.toFixed(2)
                              : '—'}
                        </span>
                      </div>
                      <small>
                        {ed.department_touched ? '人工确认' : r.department_reason ?? '无识别说明'}
                      </small>
                    </td>
                    <td className="editable" data-label="区域">
                      {editable ? (
                        <input
                          className="input"
                          aria-label={`第 ${r.source_row_no} 行区域`}
                          value={ed.area}
                          onChange={(e) => updateEdit(r, { area: e.target.value })}
                        />
                      ) : (
                        <span className="read-only-value">{ed.area || '—'}</span>
                      )}
                    </td>
                    <td className="editable" data-label="问题描述">
                      {editable ? (
                        <textarea
                          className="input input--textarea"
                          aria-label={`第 ${r.source_row_no} 行问题描述`}
                          value={ed.desc}
                          rows={2}
                          onChange={(e) => updateEdit(r, { desc: e.target.value })}
                        />
                      ) : (
                        <span className="read-only-value read-only-value--description">{ed.desc || '—'}</span>
                      )}
                    </td>
                    <td className="model-decision" data-label="模型判断">
                      <strong>{r.model_category ?? '未给出分类'}</strong>
                      <span className="cell-mono">
                        置信度：{r.model_confidence != null ? r.model_confidence.toFixed(2) : '—'}
                      </span>
                      <small>{r.model_reason ?? '无模型说明'}</small>
                    </td>
                    <td className="editable" data-label="最终分类">
                      {editable ? (
                        <select
                          className="select"
                          aria-label={`第 ${r.source_row_no} 行最终分类`}
                          value={ed.final_category}
                          onChange={(e) => updateEdit(r, { final_category: e.target.value })}
                        >
                          <option value="">未选择</option>
                          {categories.map((c) => (
                            <option key={c} value={c}>
                              {c}
                            </option>
                          ))}
                        </select>
                      ) : (
                        <span className="read-only-value">{ed.final_category || '—'}</span>
                      )}
                    </td>
                    <td className="validation-cell" data-label="校验结果">
                      <span className={`badge badge--${r.validation_status}`}>
                        {ROW_STATUS_LABELS[r.validation_status]}
                      </span>
                      {r.validation_errors.length > 0 && (
                        <ul>
                          {r.validation_errors.map((error) => <li key={error}>{error}</li>)}
                        </ul>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="state-card">
          <p className="state-text">该批次没有行数据</p>
        </div>
      )}
    </>
  )
}
