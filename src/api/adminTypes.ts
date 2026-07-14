export type { Category } from '../data/tickets'
import type { Category } from '../data/tickets'
import type { DashboardPayload } from './types'

export type Role = 'admin' | 'editor' | 'viewer'

export type ImportStatus = 'draft' | 'published' | 'failed'

export type RowStatus = 'valid' | 'needs_review' | 'invalid'

export type WeekVersionStatus = 'active' | 'archived'

export type DepartmentSource = 'alias' | 'llm' | 'manual' | 'fallback'

export type ImportProgressStage =
  | 'preparing'
  | 'uploading'
  | 'validating'
  | 'parsing'
  | 'classifying'
  | 'saving'
  | 'complete'
  | 'error'

export interface ImportProgressUpdate {
  stage: ImportProgressStage
  progress: number
  message: string
  processedRows?: number
  totalRows?: number
}

export interface DepartmentAliasInput {
  alias: string
  area_hint?: string | null
}

export interface DepartmentAliasOut {
  id: number
  alias: string
  area_hint: string | null
}

export interface DepartmentOut {
  id: number
  canonical_name: string
  is_active: boolean
  is_fallback: boolean
  aliases: DepartmentAliasOut[]
}

export interface DepartmentCreate {
  canonical_name: string
  is_active?: boolean
  is_fallback?: boolean
  aliases?: DepartmentAliasInput[]
}

export interface DepartmentPatch {
  canonical_name?: string
  is_active?: boolean
  is_fallback?: boolean
  aliases?: DepartmentAliasInput[]
}

export interface UserOut {
  id: number
  username: string
  role: Role
  is_active: boolean
}

export interface LoginRequest {
  username: string
  password: string
}

export interface UserCreate {
  username: string
  password: string
  role?: Role
  is_active?: boolean
}

export interface UserPatch {
  password?: string
  role?: Role
  is_active?: boolean
}

export interface ImportRowOut {
  id: number
  source_row_no: number
  ticket_date: string | null
  week_key: string | null
  department_id: number | null
  dept: string
  area: string
  desc: string
  department_source: DepartmentSource | null
  department_confidence: number | null
  department_reason: string | null
  model_category: Category | null
  model_confidence: number | null
  model_reason: string | null
  final_category: Category | null
  validation_status: RowStatus
  validation_errors: string[]
}

export interface ImportBatchOut {
  id: number
  filename: string
  file_sha256: string
  status: ImportStatus
  week_key: string | null
  total_rows: number
  error_count: number
  created_at: string
  published_at: string | null
  rows: ImportRowOut[]
}

export interface ImportRowPatch {
  id: number
  ticket_date?: string | null
  department_id?: number | null
  dept?: string | null
  area?: string | null
  desc?: string | null
  final_category?: Category | null
}

export interface ImportRowsPatchRequest {
  rows: ImportRowPatch[]
}

export interface WeekVersionOut {
  id: number
  week_key: string
  version_no: number
  status: WeekVersionStatus
  batch_id: number | null
  ticket_count: number
  published_at: string
  archived_at: string | null
}

export interface PublishResult {
  version: WeekVersionOut
  dashboard: DashboardPayload
}

export interface AuditLogOut {
  id: number
  actor_id: number | null
  action: string
  entity_type: string
  entity_id: string | null
  metadata_json: Record<string, unknown>
  ip_address: string | null
  user_agent: string | null
  created_at: string
}
