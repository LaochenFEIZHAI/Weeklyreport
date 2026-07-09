import type { DashboardPayload, WeekOption } from './types'

export class DashboardError extends Error {
  kind: 'network' | 'server'
  status?: number
  constructor(message: string, kind: 'network' | 'server', status?: number) {
    super(message)
    this.name = 'DashboardError'
    this.kind = kind
    this.status = status
  }
}

const API_BASE = (
  import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'
).replace(/\/$/, '')

async function req<T>(path: string): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${API_BASE}${path}`)
  } catch {
    throw new DashboardError(
      '网络连接失败，请确认后端服务已启动',
      'network',
    )
  }
  if (!res.ok) {
    throw new DashboardError(
      `服务器错误 (HTTP ${res.status})`,
      'server',
      res.status,
    )
  }
  return res.json() as Promise<T>
}

export function fetchWeeks(): Promise<WeekOption[]> {
  return req<WeekOption[]>('/api/public/weeks')
}

export function fetchDashboard(weekKey: string): Promise<DashboardPayload> {
  const params = new URLSearchParams({ weekKey })
  return req<DashboardPayload>(`/api/public/dashboard?${params}`)
}
