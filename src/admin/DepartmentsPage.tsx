import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  AdminError,
  createDepartment,
  listDepartments,
  patchDepartment,
} from '../api/admin'
import type { DepartmentAliasInput, DepartmentOut } from '../api/adminTypes'
import { useAuth } from './AdminApp'
import PageHeader from './PageHeader'

interface AliasDraft {
  alias: string
  area_hint: string
}

interface DepartmentDraft {
  canonical_name: string
  is_active: boolean
  aliases: AliasDraft[]
}

function toDraft(department: DepartmentOut): DepartmentDraft {
  return {
    canonical_name: department.canonical_name,
    is_active: department.is_active,
    aliases: department.aliases.map((alias) => ({
      alias: alias.alias,
      area_hint: alias.area_hint ?? '',
    })),
  }
}

function emptyDraft(): DepartmentDraft {
  return { canonical_name: '', is_active: true, aliases: [] }
}

function cleanAliases(aliases: AliasDraft[]): DepartmentAliasInput[] {
  return aliases
    .map((item) => ({ alias: item.alias.trim(), area_hint: item.area_hint.trim() || null }))
    .filter((item) => item.alias.length > 0)
}

export default function DepartmentsPage() {
  const { user, onAuthExpired } = useAuth()
  const canEdit = user?.role === 'admin'
  const [departments, setDepartments] = useState<DepartmentOut[]>([])
  const [phase, setPhase] = useState<'loading' | 'error' | 'ready'>('loading')
  const [errorMsg, setErrorMsg] = useState('')
  const [message, setMessage] = useState<{ type: 'error' | 'success'; text: string } | null>(null)
  const [editing, setEditing] = useState<Record<number, DepartmentDraft>>({})
  const [savingId, setSavingId] = useState<number | null>(null)
  const [showCreate, setShowCreate] = useState(false)
  const [newDepartment, setNewDepartment] = useState<DepartmentDraft>(emptyDraft)
  const [creating, setCreating] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'inactive' | 'fallback'>('all')

  const filteredDepartments = useMemo(() => {
    const query = searchQuery.trim().toLocaleLowerCase()
    return departments.filter((department) => {
      const matchesQuery =
        !query ||
        department.canonical_name.toLocaleLowerCase().includes(query) ||
        department.aliases.some((alias) => alias.alias.toLocaleLowerCase().includes(query))
      const matchesStatus =
        statusFilter === 'all' ||
        (statusFilter === 'active' && department.is_active && !department.is_fallback) ||
        (statusFilter === 'inactive' && !department.is_active) ||
        (statusFilter === 'fallback' && department.is_fallback)
      return matchesQuery && matchesStatus
    })
  }, [departments, searchQuery, statusFilter])

  const load = useCallback(async () => {
    setPhase('loading')
    setErrorMsg('')
    try {
      setDepartments(await listDepartments())
      setEditing({})
      setPhase('ready')
    } catch (error: unknown) {
      if (error instanceof AdminError && error.kind === 'auth') {
        onAuthExpired()
        return
      }
      setErrorMsg(error instanceof AdminError ? error.detail ?? error.message : '加载科室索引失败')
      setPhase('error')
    }
  }, [onAuthExpired])

  useEffect(() => {
    void load()
  }, [load])

  const updateDraft = (department: DepartmentOut, patch: Partial<DepartmentDraft>) => {
    setEditing((previous) => ({
      ...previous,
      [department.id]: { ...(previous[department.id] ?? toDraft(department)), ...patch },
    }))
  }

  const getDraft = (department: DepartmentOut) => editing[department.id] ?? toDraft(department)

  const saveDepartment = async (department: DepartmentOut) => {
    const draft = getDraft(department)
    if (savingId !== null) return
    if (!draft.canonical_name.trim()) {
      setMessage({ type: 'error', text: '规范科室名不能为空' })
      return
    }
    setSavingId(department.id)
    setMessage(null)
    try {
      await patchDepartment(department.id, {
        canonical_name: draft.canonical_name.trim(),
        is_active: draft.is_active,
        aliases: cleanAliases(draft.aliases),
      })
      setMessage({ type: 'success', text: `已更新 ${draft.canonical_name.trim()}` })
      await load()
    } catch (error: unknown) {
      if (error instanceof AdminError && error.kind === 'auth') {
        onAuthExpired()
        return
      }
      setMessage({
        type: 'error',
        text: error instanceof AdminError ? error.detail ?? error.message : '更新科室失败',
      })
    } finally {
      setSavingId(null)
    }
  }

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault()
    if (creating) return
    if (!newDepartment.canonical_name.trim()) {
      setMessage({ type: 'error', text: '规范科室名不能为空' })
      return
    }
    setCreating(true)
    setMessage(null)
    try {
      await createDepartment({
        canonical_name: newDepartment.canonical_name.trim(),
        is_active: newDepartment.is_active,
        is_fallback: false,
        aliases: cleanAliases(newDepartment.aliases),
      })
      setMessage({ type: 'success', text: `已创建 ${newDepartment.canonical_name.trim()}` })
      setNewDepartment(emptyDraft())
      setShowCreate(false)
      await load()
    } catch (error: unknown) {
      if (error instanceof AdminError && error.kind === 'auth') {
        onAuthExpired()
        return
      }
      setMessage({
        type: 'error',
        text: error instanceof AdminError ? error.detail ?? error.message : '创建科室失败',
      })
    } finally {
      setCreating(false)
    }
  }

  if (phase === 'loading') {
    return (
      <div className="state-card">
        <span className="spinner" />
        <p className="state-text">正在加载科室索引…</p>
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
        title="科室索引"
        caption="维护规范科室、自然别名和区域提示。停用科室仍保留历史数据，兜底科室不可删除。"
        actions={
          <>
            <button className="btn btn--sm" onClick={() => void load()}>
              刷新
            </button>
            {canEdit && (
              <button
                className="btn btn--sm btn--primary"
                onClick={() => {
                  setShowCreate((value) => !value)
                  setMessage(null)
                }}
              >
                {showCreate ? '取消新建' : '新建科室'}
              </button>
            )}
          </>
        }
      />

      <div className="control-panel">
        <div className="department-filters">
          <div className="field-inline">
            <label htmlFor="department-search">搜索科室或别名</label>
            <input
              id="department-search"
              className="input"
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              placeholder="输入规范名或别名"
            />
          </div>
          <div className="field-inline">
            <label htmlFor="department-status-filter">状态</label>
            <select
              id="department-status-filter"
              className="select"
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value as typeof statusFilter)}
            >
              <option value="all">全部状态</option>
              <option value="active">已启用</option>
              <option value="inactive">已停用</option>
              <option value="fallback">兜底科室</option>
            </select>
          </div>
        </div>
        <span className="page-caption">
          显示 {filteredDepartments.length} / {departments.length} 个科室
        </span>
      </div>

      {message && (
        <div
          className={`inline-msg inline-msg--${message.type}`}
          role={message.type === 'error' ? 'alert' : 'status'}
        >
          {message.text}
        </div>
      )}

      {showCreate && canEdit && (
        <form className="department-editor" onSubmit={handleCreate}>
          <div className="department-editor-header">
            <div className="form-card__header">
              <h3>新建科室</h3>
              <p>规范名会自动成为别名；区域提示只填写地点信息。</p>
            </div>
          </div>
          <div className="form-grid">
            <div className="form-row">
              <label htmlFor="new-department-name">规范科室名</label>
              <input
                id="new-department-name"
                className="input"
                value={newDepartment.canonical_name}
                onChange={(event) =>
                  setNewDepartment((draft) => ({ ...draft, canonical_name: event.target.value }))
                }
                placeholder="例如：心内科"
                required
              />
            </div>
            <label className="department-check">
              <input
                type="checkbox"
                aria-label="新科室是否启用"
                checked={newDepartment.is_active}
                onChange={(event) =>
                  setNewDepartment((draft) => ({ ...draft, is_active: event.target.checked }))
                }
              />
              启用
            </label>
          </div>
          <AliasEditor
            aliases={newDepartment.aliases}
            onChange={(aliases) => setNewDepartment((draft) => ({ ...draft, aliases }))}
          />
          <div className="toolbar department-editor-actions">
            <button className="btn btn--sm btn--primary" type="submit" disabled={creating}>
              {creating ? '创建中…' : '创建科室'}
            </button>
            <button
              className="btn btn--sm btn--ghost"
              type="button"
              onClick={() => setShowCreate(false)}
              disabled={creating}
            >
              取消
            </button>
          </div>
        </form>
      )}

      <div
        className="table-scroll table-scroll-shadow department-table-scroll"
        data-scroll-hint="横向滑动查看别名和编辑操作"
      >
        <table className="admin-table department-table">
          <thead>
            <tr>
              <th>规范科室名</th>
              <th>状态</th>
              <th>类型</th>
              <th>别名与区域提示</th>
              {canEdit && <th>操作</th>}
            </tr>
          </thead>
          <tbody>
            {filteredDepartments.map((department) => {
              const draft = getDraft(department)
              const isEditing = editing[department.id] !== undefined
              return (
                <tr
                  key={department.id}
                  className={department.is_fallback ? 'department-row--fallback' : undefined}
                >
                  <td className="department-name-cell">
                    {isEditing ? (
                      <input
                        className="input"
                        value={draft.canonical_name}
                        disabled={department.is_fallback}
                        onChange={(event) =>
                          updateDraft(department, { canonical_name: event.target.value })
                        }
                        aria-label={`${department.canonical_name}规范名称`}
                      />
                    ) : (
                      <strong>{department.canonical_name}</strong>
                    )}
                  </td>
                  <td>
                    {isEditing ? (
                      <label className="department-check">
                        <input
                          type="checkbox"
                          checked={draft.is_active}
                          disabled={department.is_fallback}
                          onChange={(event) =>
                            updateDraft(department, { is_active: event.target.checked })
                          }
                          aria-label={`${department.canonical_name}是否启用`}
                        />
                        {draft.is_active ? '启用' : '停用'}
                      </label>
                    ) : (
                      <span className={`badge badge--${department.is_active ? 'active' : 'archived'}`}>
                        {department.is_active ? '启用' : '停用'}
                      </span>
                    )}
                  </td>
                  <td>
                    {department.is_fallback ? (
                      <span className="badge badge--needs_review">兜底</span>
                    ) : (
                      <span className="cell-mono">常规</span>
                    )}
                  </td>
                  <td className="department-alias-cell">
                    {isEditing ? (
                      <AliasEditor
                        aliases={draft.aliases}
                        labelPrefix={department.canonical_name}
                        onChange={(aliases) => updateDraft(department, { aliases })}
                      />
                    ) : department.aliases.length > 0 ? (
                      <div className="department-alias-list">
                        {department.aliases.map((alias) => (
                          <span key={alias.id} className="department-alias-item">
                            <span>{alias.alias}</span>
                            {alias.area_hint && <small>区域：{alias.area_hint}</small>}
                          </span>
                        ))}
                      </div>
                    ) : (
                      <span className="cell-mono">—</span>
                    )}
                  </td>
                  {canEdit && (
                    <td>
                      {isEditing ? (
                        <div className="department-actions">
                          <button
                            className="btn btn--sm btn--primary"
                            onClick={() => void saveDepartment(department)}
                            disabled={savingId !== null}
                          >
                            {savingId === department.id ? '保存中…' : '保存'}
                          </button>
                          <button
                            className="btn btn--sm btn--ghost"
                            onClick={() =>
                              setEditing((previous) => {
                                const next = { ...previous }
                                delete next[department.id]
                                return next
                              })
                            }
                            disabled={savingId !== null}
                          >
                            取消
                          </button>
                        </div>
                      ) : (
                        <button
                          className="btn btn--sm"
                          onClick={() =>
                            setEditing((previous) => ({
                              ...previous,
                              [department.id]: toDraft(department),
                            }))
                          }
                        >
                          编辑
                        </button>
                      )}
                    </td>
                  )}
                </tr>
              )
            })}
            {filteredDepartments.length === 0 && (
              <tr>
                <td colSpan={canEdit ? 5 : 4} className="department-empty-filter">
                  没有符合当前搜索条件的科室
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </>
  )
}

function AliasEditor({
  aliases,
  labelPrefix = '新科室',
  onChange,
}: {
  aliases: AliasDraft[]
  labelPrefix?: string
  onChange: (aliases: AliasDraft[]) => void
}) {
  return (
    <div className="department-alias-editor">
      {aliases.map((alias, index) => (
        <div className="department-alias-row" key={index}>
          <input
            className="input"
            value={alias.alias}
            onChange={(event) =>
              onChange(
                aliases.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, alias: event.target.value } : item,
                ),
              )
            }
            placeholder="别名"
            aria-label={`${labelPrefix}的第 ${index + 1} 个别名`}
          />
          <input
            className="input"
            value={alias.area_hint}
            onChange={(event) =>
              onChange(
                aliases.map((item, itemIndex) =>
                  itemIndex === index ? { ...item, area_hint: event.target.value } : item,
                ),
              )
            }
            placeholder="区域提示（可选）"
            aria-label={`${labelPrefix}第 ${index + 1} 个别名的区域提示`}
          />
          <button
            className="btn btn--sm btn--ghost"
            type="button"
            onClick={() => onChange(aliases.filter((_, itemIndex) => itemIndex !== index))}
            aria-label={`移除别名 ${alias.alias || index + 1}`}
          >
            移除
          </button>
        </div>
      ))}
      <button
        className="btn btn--sm btn--ghost department-add-alias"
        type="button"
        onClick={() => onChange([...aliases, { alias: '', area_hint: '' }])}
      >
        + 添加别名
      </button>
    </div>
  )
}
