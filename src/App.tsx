import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import html2canvas from 'html2canvas'
import CategoryPie from './components/CategoryPie'
import DateBar from './components/DateBar'
import DeptBar from './components/DeptBar'
import { categories as categoryList, categoryColors, type Ticket } from './data/tickets'
import type { Theme } from './chartTheme'
import { fetchDashboard, fetchWeeks, DashboardError } from './api/dashboard'
import type { WeekOption, DashboardPayload } from './api/types'
import './App.css'

function getInitialTheme(): Theme {
  const saved = localStorage.getItem('theme')
  if (saved === 'light' || saved === 'dark') return saved
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

function pickDefaultWeek(weeks: WeekOption[]): string | null {
  const saved = localStorage.getItem('weekKey')
  if (saved && weeks.some((w) => w.key === saved)) return saved
  return (
    weeks.find((w) => w.isLatestWithData)?.key ??
    weeks.find((w) => w.hasData)?.key ??
    weeks[0]?.key ??
    null
  )
}

function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

function App() {
  const dashboardRef = useRef<HTMLDivElement>(null)
  const [theme, setTheme] = useState<Theme>(getInitialTheme)
  const [weeks, setWeeks] = useState<WeekOption[]>([])
  const [weeksPhase, setWeeksPhase] = useState<'loading' | 'error' | 'ready'>('loading')
  const [weekKey, setWeekKey] = useState<string | null>(null)
  const [dashboard, setDashboard] = useState<DashboardPayload | null>(null)
  const [dashPhase, setDashPhase] = useState<'idle' | 'loading' | 'error' | 'ready'>('idle')
  const [exporting, setExporting] = useState(false)
  const [exportErr, setExportErr] = useState('')
  const [weeksErr, setWeeksErr] = useState('')
  const [dashErr, setDashErr] = useState('')

  const loadWeeks = useCallback(async () => {
    setWeeksPhase('loading')
    setWeeksErr('')
    try {
      const data = await fetchWeeks()
      setWeeks(data)
      setWeeksPhase('ready')
      setWeekKey((prev) => {
        if (prev && data.some((w) => w.key === prev)) return prev
        return pickDefaultWeek(data)
      })
    } catch (e) {
      setWeeksErr(
        e instanceof DashboardError ? e.message : '加载周次列表失败',
      )
      setWeeksPhase('error')
    }
  }, [])

  const loadDashboard = useCallback(async (wk: string) => {
    setDashPhase('loading')
    setDashErr('')
    try {
      const data = await fetchDashboard(wk)
      setDashboard(data)
      setDashPhase('ready')
    } catch (e) {
      setDashboard(null)
      setDashErr(
        e instanceof DashboardError ? e.message : '加载看板数据失败',
      )
      setDashPhase('error')
    }
  }, [])

  useEffect(() => {
    void loadWeeks()
  }, [loadWeeks])

  useEffect(() => {
    if (weekKey) void loadDashboard(weekKey)
  }, [weekKey, loadDashboard])

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
    localStorage.setItem('theme', theme)
  }, [theme])

  useEffect(() => {
    if (weekKey) localStorage.setItem('weekKey', weekKey)
  }, [weekKey])

  const toggle = () => setTheme((p) => (p === 'light' ? 'dark' : 'light'))

  const currentWeekIdx = weekKey ? weeks.findIndex((w) => w.key === weekKey) : -1
  const currentWeek = weekKey ? weeks.find((w) => w.key === weekKey) ?? null : null
  const goPrev = () => {
    if (currentWeekIdx > 0) setWeekKey(weeks[currentWeekIdx - 1].key)
  }
  const goNext = () => {
    if (currentWeekIdx >= 0 && currentWeekIdx < weeks.length - 1)
      setWeekKey(weeks[currentWeekIdx + 1].key)
  }

  const weekDates = useMemo(
    () => currentWeek?.dates.map((d) => d.label) ?? [],
    [currentWeek],
  )
  const weekTickets: Ticket[] = useMemo(
    () =>
      dashboard?.tickets.map((t) => ({
        id: t.id,
        week: t.week,
        date: t.date,
        dept: t.dept,
        area: t.area,
        category: t.category,
        desc: t.desc,
      })) ?? [],
    [dashboard],
  )
  const hasData = Boolean(dashboard?.week.hasData && weekTickets.length > 0)
  const categoryCounts = weekTickets.reduce(
    (counts, ticket) => counts.set(ticket.category, (counts.get(ticket.category) ?? 0) + 1),
    new Map<Ticket['category'], number>(),
  )
  const stats = categoryList.map((name) => ({
    name,
    count: categoryCounts.get(name) ?? 0,
    color: categoryColors[name],
  })).filter((item) => item.count > 0)

  const subtitleWeek = dashboard?.week ?? currentWeek
  const subtitle = subtitleWeek
    ? `${subtitleWeek.key} · ${subtitleWeek.range}`
    : ''

  const handleExport = async () => {
    if (!dashboardRef.current || !hasData || exporting) return
    setExportErr('')
    setExporting(true)
    try {
      await document.fonts.ready
      const bg = getComputedStyle(document.documentElement)
        .getPropertyValue('--page-bg')
        .trim() || '#ffffff'
      const canvas = await html2canvas(dashboardRef.current, {
        backgroundColor: bg,
        scale: Math.min(window.devicePixelRatio || 1, 2),
        useCORS: true,
        onclone: (doc) => {
          doc.querySelectorAll('[data-export-ignore]').forEach((node) => {
            if ('style' in node) {
              const element = node as HTMLElement
              element.style.display = 'none'
            }
          })
        },
      })
      const blob = await new Promise<Blob>((resolve, reject) => {
        canvas.toBlob((value) => {
          if (value) resolve(value)
          else reject(new Error('Canvas export failed'))
        }, 'image/png')
      })
      downloadBlob(blob, `weeklyreport-dashboard-${dashboard?.week.key ?? weekKey ?? 'current'}.png`)
    } catch {
      setExportErr('导出图片失败，请稍后重试')
    } finally {
      setExporting(false)
    }
  }

  return (
    <div className="dashboard" ref={dashboardRef}>
      <header className="dashboard-header">
        <div className="title-area">
          <h1>桌面运维工单看板</h1>
          <p className="subtitle">
            {subtitle}
            {weeksPhase === 'ready' &&
              (hasData
                ? ` · 共 ${dashboard?.week.total ?? weekTickets.length} 单工单`
                : ' · 暂无工单数据')}
          </p>
        </div>
        <div className="header-actions" data-export-ignore>
          <button
            className="export-btn"
            onClick={() => void handleExport()}
            disabled={!hasData || exporting || dashPhase !== 'ready'}
            aria-label="导出图片"
          >
            <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
              <path
                fill="currentColor"
                d="M5 20h14a1 1 0 0 0 1-1v-4h-2v3H6v-3H4v4a1 1 0 0 0 1 1Zm8-16h-2v8.17L7.41 8.59 6 10l6 6 6-6-1.41-1.41L13 12.17V4Z"
              />
            </svg>
            <span>{exporting ? '导出中…' : '导出图片'}</span>
          </button>
          <button className="theme-toggle" onClick={toggle} aria-label="切换主题">
            {theme === 'light' ? (
              <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
                <path
                  fill="currentColor"
                  d="M21.64 13a1 1 0 0 0-1.05-.14 8.05 8.05 0 0 1-3.37.73 8.15 8.15 0 0 1-8.14-8.1 8.59 8.59 0 0 1 .25-2A1 1 0 0 0 8 2.36a10.14 10.14 0 1 0 14 11.69 1 1 0 0 0-.36-1.05Z"
                />
              </svg>
            ) : (
              <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
                <path
                  fill="currentColor"
                  d="M12 6a6 6 0 1 0 6 6 6 6 0 0 0-6-6Zm0-3a1 1 0 0 0-1 1v1a1 1 0 0 0 2 0V4a1 1 0 0 0-1-1Zm0 16a1 1 0 0 0-1 1v1a1 1 0 0 0 2 0v-1a1 1 0 0 0-1-1ZM4 12a1 1 0 0 0-1-1H2a1 1 0 0 0 0 2h1a1 1 0 0 0 1-1Zm17-1h-1a1 1 0 0 0 0 2h1a1 1 0 0 0 0-2ZM5.64 6.05a1 1 0 0 0-1.42 1.41l.71.71a1 1 0 0 0 1.41-1.41ZM18.36 17.95a1 1 0 0 0-1.41 1.41l.71.71a1 1 0 0 0 1.41-1.41ZM6.05 18.36a1 1 0 0 0-1.41-1.41l-.71.71a1 1 0 0 0 1.41 1.41ZM17.95 5.64a1 1 0 0 0 1.41-1.41l-.71-.71a1 1 0 0 0-1.41 1.41Z"
                />
              </svg>
            )}
            <span>{theme === 'light' ? '夜间模式' : '日间模式'}</span>
          </button>
        </div>
      </header>

      {weeksPhase === 'loading' && (
        <section className="state-card">
          <span className="spinner" />
          <p className="state-text">正在加载周次数据…</p>
        </section>
      )}

      {weeksPhase === 'error' && (
        <section className="state-card state-error">
          <svg viewBox="0 0 24 24" width="40" height="40" aria-hidden="true">
            <path
              fill="currentColor"
              opacity="0.5"
              d="M1 21h22L12 2 1 21zm12-3h-2v-2h2v2zm0-4h-2v-4h2v4z"
            />
          </svg>
          <p className="state-text">{weeksErr}</p>
          <button className="retry-btn" onClick={() => void loadWeeks()}>
            重试
          </button>
        </section>
      )}

      {weeksPhase === 'ready' && weeks.length === 0 && (
        <section className="state-card">
          <svg viewBox="0 0 24 24" width="40" height="40" aria-hidden="true">
            <path
              fill="currentColor"
              opacity="0.4"
              d="M19 3H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2Zm0 16H5V5h14v14Z"
            />
          </svg>
          <p className="state-text">暂无周次数据</p>
        </section>
      )}

      {weeksPhase === 'ready' && weeks.length > 0 && (
        <>
          <section className="week-switcher" data-export-ignore>
            <button
              className="nav-btn"
              onClick={goPrev}
              disabled={currentWeekIdx <= 0}
              aria-label="上一周"
            >
              <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
                <path
                  fill="currentColor"
                  d="M15.41 7.41 14 6l-6 6 6 6 1.41-1.41L10.83 12z"
                />
              </svg>
            </button>
            <select
              className="week-select"
              value={weekKey ?? ''}
              onChange={(e) => setWeekKey(e.target.value)}
              aria-label="选择周次"
            >
              {weeks.map((w) => (
                <option key={w.key} value={w.key}>
                  {w.key}（{w.range}）{w.hasData ? '' : ' · 无数据'}
                </option>
              ))}
            </select>
            <button
              className="nav-btn"
              onClick={goNext}
              disabled={currentWeekIdx >= weeks.length - 1}
              aria-label="下一周"
            >
              <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
                <path
                  fill="currentColor"
                  d="M8.59 16.59 10 18l6-6-6-6-1.41 1.41L13.17 12z"
                />
              </svg>
            </button>
          </section>
          {exportErr && (
            <p className="export-error" role="alert" data-export-ignore>
              {exportErr}
            </p>
          )}

          {dashPhase === 'loading' && (
            <section className="state-card">
              <span className="spinner" />
              <p className="state-text">正在加载看板数据…</p>
            </section>
          )}

          {dashPhase === 'error' && (
            <section className="state-card state-error">
              <svg viewBox="0 0 24 24" width="40" height="40" aria-hidden="true">
                <path
                  fill="currentColor"
                  opacity="0.5"
                  d="M1 21h22L12 2 1 21zm12-3h-2v-2h2v2zm0-4h-2v-4h2v4z"
                />
              </svg>
              <p className="state-text">{dashErr}</p>
              <button
                className="retry-btn"
                onClick={() => weekKey && void loadDashboard(weekKey)}
              >
                重试
              </button>
            </section>
          )}

          {dashPhase === 'ready' && hasData && (
            <>
              <section className="stats">
                {stats.map((s) => (
                  <div className="stat-card" key={s.name}>
                    <span className="stat-bar" style={{ background: s.color }} />
                    <span className="stat-count" style={{ color: s.color }}>
                      {s.count}
                    </span>
                    <span className="stat-name">{s.name}</span>
                  </div>
                ))}
              </section>

              <section className="charts-row">
                <div className="chart-card">
                  <h2>工单分类占比</h2>
                  <div className="chart-body">
                    <CategoryPie theme={theme} weekTickets={weekTickets} />
                  </div>
                </div>
                <div className="chart-card">
                  <h2>按日期分布</h2>
                  <div className="chart-body">
                    <DateBar
                      theme={theme}
                      weekTickets={weekTickets}
                      weekDates={weekDates}
                    />
                  </div>
                </div>
              </section>

              <section className="charts-row full">
                <div className="chart-card">
                  <h2>按科室分布</h2>
                  <div className="chart-body tall">
                    <DeptBar theme={theme} weekTickets={weekTickets} />
                  </div>
                </div>
              </section>
            </>
          )}

          {dashPhase === 'ready' && !hasData && (
            <section className="empty-state">
              <svg viewBox="0 0 24 24" width="48" height="48" aria-hidden="true">
                <path
                  fill="currentColor"
                  opacity="0.4"
                  d="M19 3H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2Zm0 16H5V5h14v14ZM7 12h2v5H7zm4-5h2v10h-2zm4 3h2v7h-2z"
                />
              </svg>
              <p>本周暂无工单数据</p>
            </section>
          )}
        </>
      )}
    </div>
  )
}

export default App
