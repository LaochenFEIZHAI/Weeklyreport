import ReactECharts from 'echarts-for-react'
import { categories, categoryColors, type Ticket } from '../data/tickets'
import { chartThemes, type Theme } from '../chartTheme'

interface Props {
  theme: Theme
  weekTickets: Ticket[]
}

export default function DeptBar({ theme, weekTickets }: Props) {
  const t = chartThemes[theme]
  const depts = Array.from(new Set(weekTickets.map((tk) => tk.dept)))
    .map((d) => ({
      name: d,
      total: weekTickets.filter((tk) => tk.dept === d).length,
    }))
    .sort((a, b) => a.total - b.total)
    .map((d) => d.name)

  const activeCategories = categories.filter((c) =>
    weekTickets.some((tk) => tk.category === c),
  )
  const series = activeCategories.map((c) => ({
    name: c,
    type: 'bar',
    stack: 'total',
    barWidth: '60%',
    itemStyle: { color: categoryColors[c] },
    emphasis: { focus: 'series' },
    data: depts.map((d) => weekTickets.filter((tk) => tk.dept === d && tk.category === c).length),
  }))

  const option = {
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      backgroundColor: t.tooltipBg,
      borderColor: t.tooltipBorder,
      textStyle: { color: t.tooltipText },
      formatter: (params: { name: string; value: number; seriesName: string; marker: string }[]) => {
        const dept = params[0].name
        const deptTickets = weekTickets.filter((tk) => tk.dept === dept)
        const catLines = params
          .filter((p) => p.value > 0)
          .map((p) => `${p.marker}${p.seriesName}：${p.value} 单`)
          .join('<br/>')
        const areaMap: Record<string, number> = {}
        deptTickets.forEach((tk) => {
          const key = tk.area === '—' ? '未细分区域' : tk.area
          areaMap[key] = (areaMap[key] || 0) + 1
        })
        const areaLines = Object.entries(areaMap)
          .sort((a, b) => b[1] - a[1])
          .map(([a, c]) => `${dept}-${a}：${c} 单`)
          .join('<br/>')
        return `<b>${dept}（共 ${deptTickets.length} 单）</b><br/>${catLines}<br/>—— 区域明细 ——<br/>${areaLines}`
      },
    },
    legend: {
      bottom: 0,
      icon: 'circle',
      textStyle: { color: t.text, fontSize: 13 },
    },
    grid: { left: 16, right: 24, top: 16, bottom: 56, containLabel: true },
    xAxis: {
      type: 'value',
      minInterval: 1,
      axisLine: { show: false },
      axisTick: { show: false },
      splitLine: { lineStyle: { color: t.splitLine } },
      axisLabel: { color: t.text, fontSize: 13 },
    },
    yAxis: {
      type: 'category',
      data: depts,
      axisLine: { lineStyle: { color: t.axisLine } },
      axisTick: { show: false },
      axisLabel: { color: t.text, fontSize: 13 },
    },
    series,
  }

  return <ReactECharts option={option} notMerge style={{ height: '100%', width: '100%' }} />
}
