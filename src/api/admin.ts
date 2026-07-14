import type {
  AuditLogOut,
  Category,
  DepartmentCreate,
  DepartmentOut,
  DepartmentPatch,
  ImportBatchOut,
  ImportRowsPatchRequest,
  ImportStatus,
  LoginRequest,
  PublishResult,
  UserCreate,
  UserOut,
  UserPatch,
  WeekVersionOut,
} from './adminTypes'

export class AdminError extends Error {
  kind: 'network' | 'auth' | 'forbidden' | 'server'
  status?: number
  detail?: string
  constructor(
    message: string,
    kind: 'network' | 'auth' | 'forbidden' | 'server',
    status?: number,
    detail?: string,
  ) {
    super(message)
    this.name = 'AdminError'
    this.kind = kind
    this.status = status
    this.detail = detail
  }
}

const API_BASE = (
  import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'
).replace(/\/$/, '')

function formatErrorDetail(detail: unknown): string | undefined {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    const lines = detail
      .map((item) => {
        if (!item || typeof item !== 'object') return null
        const err = item as { loc?: unknown; msg?: unknown }
        const loc = Array.isArray(err.loc) ? err.loc.join('.') : undefined
        const msg = typeof err.msg === 'string' ? err.msg : undefined
        if (loc && msg) return `${loc}: ${msg}`
        return msg ?? null
      })
      .filter(Boolean)
    return lines.length > 0 ? lines.join('; ') : undefined
  }
  return undefined
}

async function adminFetch<T>(path: string, opts?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...opts,
      credentials: 'include',
      headers: {
        ...(opts?.body && !(opts.body instanceof FormData)
          ? { 'Content-Type': 'application/json' }
          : {}),
        ...opts?.headers,
      },
    })
  } catch {
    throw new AdminError('网络连接失败，请确认后端服务已启动', 'network')
  }
  if (res.ok) {
    const ct = res.headers.get('content-type') ?? ''
    if (ct.includes('application/json')) return res.json() as Promise<T>
    return res.text() as unknown as Promise<T>
  }
  let detail: string | undefined
  try {
    const body = await res.json()
    detail = formatErrorDetail(body?.detail)
  } catch {
    detail = undefined
  }
  if (res.status === 401) {
    throw new AdminError(detail ?? '未登录', 'auth', 401, detail)
  }
  if (res.status === 403) {
    throw new AdminError(detail ?? '权限不足', 'forbidden', 403, detail)
  }
  throw new AdminError(detail ?? `服务器错误 (HTTP ${res.status})`, 'server', res.status, detail)
}

async function adminFetchBlob(path: string): Promise<Blob> {
  let res: Response
  try {
    res = await fetch(`${API_BASE}${path}`, { credentials: 'include' })
  } catch {
    throw new AdminError('网络连接失败，请确认后端服务已启动', 'network')
  }
  if (res.ok) return res.blob()
  let detail: string | undefined
  try {
    const body = await res.json()
    detail = formatErrorDetail(body?.detail)
  } catch {
    detail = undefined
  }
  throw new AdminError(detail ?? `服务器错误 (HTTP ${res.status})`, 'server', res.status, detail)
}

export function login(body: LoginRequest): Promise<UserOut> {
  return adminFetch<UserOut>('/api/admin/auth/login', {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function logout(): Promise<{ ok: boolean }> {
  return adminFetch<{ ok: boolean }>('/api/admin/auth/logout', { method: 'POST' })
}

export function fetchMe(): Promise<UserOut> {
  return adminFetch<UserOut>('/api/admin/me')
}

export function listDepartments(): Promise<DepartmentOut[]> {
  return adminFetch<DepartmentOut[]>('/api/admin/departments')
}

export function createDepartment(body: DepartmentCreate): Promise<DepartmentOut> {
  return adminFetch<DepartmentOut>('/api/admin/departments', {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function patchDepartment(id: number, body: DepartmentPatch): Promise<DepartmentOut> {
  return adminFetch<DepartmentOut>(`/api/admin/departments/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(body),
  })
}

export function downloadTemplate(format: 'xlsx' | 'csv' = 'xlsx'): Promise<Blob> {
  return adminFetchBlob(`/api/admin/import-template?format=${format}`)
}

export function listImports(params?: {
  weekKey?: string
  status?: ImportStatus
  limit?: number
}): Promise<ImportBatchOut[]> {
  const q = new URLSearchParams()
  if (params?.weekKey) q.set('weekKey', params.weekKey)
  if (params?.status) q.set('status', params.status)
  if (params?.limit) q.set('limit', String(params.limit))
  const qs = q.toString()
  return adminFetch<ImportBatchOut[]>(`/api/admin/imports${qs ? `?${qs}` : ''}`)
}

export function uploadImport(file: File): Promise<ImportBatchOut> {
  const fd = new FormData()
  fd.append('file', file)
  return adminFetch<ImportBatchOut>('/api/admin/imports', {
    method: 'POST',
    body: fd,
  })
}

export function getBatch(id: number): Promise<ImportBatchOut> {
  return adminFetch<ImportBatchOut>(`/api/admin/imports/${id}`)
}

export function patchRows(id: number, body: ImportRowsPatchRequest): Promise<ImportBatchOut> {
  return adminFetch<ImportBatchOut>(`/api/admin/imports/${id}/rows`, {
    method: 'PATCH',
    body: JSON.stringify(body),
  })
}

export function publishBatch(id: number): Promise<PublishResult> {
  return adminFetch<PublishResult>(`/api/admin/imports/${id}/publish`, {
    method: 'POST',
  })
}

export function listVersions(weekKey: string): Promise<WeekVersionOut[]> {
  const q = new URLSearchParams({ weekKey })
  return adminFetch<WeekVersionOut[]>(`/api/admin/week-versions?${q}`)
}

export function rollbackVersion(id: number): Promise<PublishResult> {
  return adminFetch<PublishResult>(`/api/admin/week-versions/${id}/rollback`, {
    method: 'POST',
  })
}

export function listAuditLogs(limit = 100): Promise<AuditLogOut[]> {
  const q = new URLSearchParams({ limit: String(limit) })
  return adminFetch<AuditLogOut[]>(`/api/admin/audit-logs?${q}`)
}

export function listUsers(): Promise<UserOut[]> {
  return adminFetch<UserOut[]>('/api/admin/users')
}

export function createUser(body: UserCreate): Promise<UserOut> {
  return adminFetch<UserOut>('/api/admin/users', {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function patchUser(id: number, body: UserPatch): Promise<UserOut> {
  return adminFetch<UserOut>(`/api/admin/users/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(body),
  })
}

export type { Category }
