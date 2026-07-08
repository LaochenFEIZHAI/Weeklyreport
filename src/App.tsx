import { useEffect, useMemo, useState } from 'react'
import CategoryPie from './components/CategoryPie'
import DateBar from './components/DateBar'
import DeptBar from './components/DeptBar'
import { categories, categoryColors, tickets } from './data/tickets'
import type { Theme } from './chartTheme'
import { buildWeekList } from './weekUtils'
import './App.css'

function getInitialTheme(): Theme {
  const saved = localStorage.getItem('theme')
  if (saved === 'light' || saved === 'dark') return saved
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

function App() {
  const [theme, setTheme] = useState<Theme>(getInitialTheme)

  // 周次列表：从数据中提取所有 week key，前后各扩展若干周
  const weeks = useMemo(() => {
    const dataKeys = Array.from(new Set(tickets.map((t) => t.week)))
    return buildWeekList(dataKeys, 3, 6)
  }, [])

  // 当前选中的周次 key，默认为有数据的最新一周
  const [weekKey, setWeekKey] = useState(() => {
    const saved = localStorage.getItem('weekKey')
    if (saved && weeks.some((w) => w.key === saved)) return saved
    const lastWithData = [...weeks].reverse().find((w) => w.hasData)
    return lastWithData ? lastWithData.key : weeks[weeks.length - 1].key
  })

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
    localStorage.setItem('theme', theme)
  }, [theme])

  useEffect(() => {
    localStorage.setItem('weekKey', weekKey)
  }, [weekKey])

  const toggle = () => setTheme((p) => (p === 'light' ? 'dark' : 'light'))

  const currentWeekIdx = weeks.findIndex((w) => w.key === weekKey)
  const currentWeek = weeks[currentWeekIdx]
  const goPrev = () => {
    if (currentWeekIdx > 0) setWeekKey(weeks[currentWeekIdx - 1].key)
  }
  const goNext = () => {
    if (currentWeekIdx < weeks.length - 1) setWeekKey(weeks[currentWeekIdx + 1].key)
  }

  // 当前周的工单
  const weekTickets = useMemo(
    () => tickets.filter((t) => t.week === weekKey),
    [weekKey],
  )
  const weekDates = currentWeek ? currentWeek.dates : []
  const hasData = weekTickets.length > 0

  const total = weekTickets.length
  const stats = categories.map((c) => ({
    name: c,
    count: weekTickets.filter((t) => t.category === c).length,
    color: categoryColors[c],
  }))

  return (
    <div className="dashboard">
      <header className="dashboard-header">
        <div className="title-area">
          <h1>桌面运维工单看板</h1>
          <p className="subtitle">
            {currentWeek ? `${currentWeek.key} · ${currentWeek.range}` : ''}
            {hasData ? ` · 共 ${total} 单工单` : ' · 暂无工单数据'}
          </p>
        </div>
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
      </header>

      <section className="week-switcher">
        <button
          className="nav-btn"
          onClick={goPrev}
          disabled={currentWeekIdx <= 0}
          aria-label="上一周"
        >
          <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
            <path fill="currentColor" d="M15.41 7.41 14 6l-6 6 6 6 1.41-1.41L10.83 12z" />
          </svg>
        </button>
        <select
          className="week-select"
          value={weekKey}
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
            <path fill="currentColor" d="M8.59 16.59 10 18l6-6-6-6-1.41 1.41L13.17 12z" />
          </svg>
        </button>
      </section>

      {hasData ? (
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
              <h2>四大分类占比</h2>
              <div className="chart-body">
                <CategoryPie theme={theme} weekTickets={weekTickets} />
              </div>
            </div>
            <div className="chart-card">
              <h2>按日期分布</h2>
              <div className="chart-body">
                <DateBar theme={theme} weekTickets={weekTickets} weekDates={weekDates} />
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
      ) : (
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
    </div>
  )
}

export default App
