import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from '../router'
import {
  downloadTemplate,
  listImports,
  uploadImport,
  AdminError,
} from '../api/admin'
import type { ImportBatchOut, ImportStatus } from '../api/adminTypes'
import { useAuth } from './AdminApp'

function formatDate(s: string | null): string {
  if (!s) return '—'
  return s.replace('T', ' ').slice(0, 16)
}

export default function ImportsListPage() {
  const { onAuthExpired } = useAuth()
  const [batches, setBatches] = useState<ImportBatchOut[]>([])
  const [phase, setPhase] = useState<'loading' | 'error' | 'ready'>('loading')
  const [errorMsg, setErrorMsg] = useState('')
  const [filterWeek, setFilterWeek] = useState('')
  const [filterStatus, setFilterStatus] = useState<ImportStatus | ''>('')
  const [uploadMsg, setUploadMsg] = useState<{ type: 'error' | 'success'; text: string } | null>(null)
  const [uploading, setUploading] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)

  const load = useCallback(async () => {
    setPhase('loading')
    setErrorMsg('')
    try {
      const data = await listImports({
        weekKey: filterWeek || undefined,
        status: filterStatus || undefined,
      })
      setBatches(data)
      setPhase('ready')
    } catch (e: unknown) {
      if (e instanceof AdminError && e.kind === 'auth') {
        onAuthExpired()
        return
      }
      setErrorMsg(e instanceof AdminError ? e.message : '加载批次列表失败')
      setPhase('error')
    }
  }, [filterWeek, filterStatus, onAuthExpired])

  useEffect(() => {
    void load()
  }, [load])

  const handleDownload = async () => {
    if (downloading) return
    setDownloading(true)
    try {
      const blob = await downloadTemplate('xlsx')
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'weeklyreport-template.xlsx'
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      URL.revokeObjectURL(url)
    } catch (e: unknown) {
      setUploadMsg({
        type: 'error',
        text: e instanceof AdminError ? e.message : '下载模板失败',
      })
    } finally {
      setDownloading(false)
    }
  }

  const handleFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setUploading(true)
    setUploadMsg(null)
    try {
      const batch = await uploadImport(file)
      setUploadMsg({
        type: 'success',
        text: `上传成功：${batch.filename}（${batch.total_rows} 行）`,
      })
      void load()
    } catch (err: unknown) {
      if (err instanceof AdminError && err.kind === 'auth') {
        onAuthExpired()
        return
      }
      setUploadMsg({
        type: 'error',
        text: err instanceof AdminError ? (err.detail ?? err.message) : '上传失败',
      })
    } finally {
      setUploading(false)
      if (fileRef.current) fileRef.current.value = ''
    }
  }

  return (
    <>
      <div className="toolbar">
        <div className="toolbar-section">
          <button className="btn btn--sm" onClick={handleDownload} disabled={downloading}>
            {downloading ? '下载中…' : '下载模板'}
          </button>
          <input
            ref={fileRef}
            type="file"
            accept=".xlsx,.xlsm,.csv,.txt,.md"
            style={{ display: 'none' }}
            onChange={handleFile}
          />
          <button
            className="btn btn--sm btn--primary"
            onClick={() => fileRef.current?.click()}
            disabled={uploading}
          >
            {uploading ? '上传中…' : '选择文件上传'}
          </button>
        </div>
        <div className="toolbar-section">
          <input
            className="input"
            placeholder="周次如 2026-W27"
            value={filterWeek}
            onChange={(e) => setFilterWeek(e.target.value)}
          />
          <select
            className="select"
            value={filterStatus}
            onChange={(e) => setFilterStatus(e.target.value as ImportStatus | '')}
          >
            <option value="">全部状态</option>
            <option value="draft">draft</option>
            <option value="published">published</option>
            <option value="failed">failed</option>
          </select>
          <button className="btn btn--sm" onClick={() => void load()}>
            刷新
          </button>
        </div>
      </div>

      {uploadMsg && (
        <div className={`inline-msg inline-msg--${uploadMsg.type}`}>{uploadMsg.text}</div>
      )}

      {phase === 'loading' && (
        <div className="state-card">
          <span className="spinner" />
          <p className="state-text">正在加载批次列表…</p>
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

      {phase === 'ready' && batches.length === 0 && (
        <div className="state-card">
          <p className="state-text">暂无导入批次</p>
        </div>
      )}

      {phase === 'ready' && batches.length > 0 && (
        <div className="table-scroll">
          <table className="admin-table">
            <thead>
              <tr>
                <th>文件名</th>
                <th>周次</th>
                <th>状态</th>
                <th>总行数</th>
                <th>错误数</th>
                <th>创建时间</th>
                <th>发布时间</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {batches.map((b) => (
                <tr key={b.id}>
                  <td>{b.filename}</td>
                  <td className="cell-mono">{b.week_key ?? '—'}</td>
                  <td>
                    <span className={`badge badge--${b.status}`}>{b.status}</span>
                  </td>
                  <td>{b.total_rows}</td>
                  <td>{b.error_count}</td>
                  <td className="cell-mono">{formatDate(b.created_at)}</td>
                  <td className="cell-mono">{formatDate(b.published_at)}</td>
                  <td>
                    <Link to={`/admin/imports/${b.id}`} className="btn btn--ghost btn--sm">
                      详情
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
