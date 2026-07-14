import ReactECharts from 'echarts-for-react'
import { categories, categoryColors, type Ticket } from '../data/tickets'
import { chartThemes, type Theme } from '../chartTheme'

interface Props {
  theme: Theme
  weekTickets: Ticket[]
  weekDates: string[]
}

export default function DateBar({ theme, weekTickets, weekDates }: Props) {
  const t = chartThemes[theme]
  // 仅保留当日有工单的日期
  const activeDates = weekDates.filter(
    (d) => weekTickets.some((tk) => tk.date === d),
  )
  const activeCategories = categories.filter((c) =>
    weekTickets.some((tk) => tk.category === c),
  )
  const series = activeCategories.map((c) => ({
    name: c,
    type: 'bar',
    stack: 'total',
    barWidth: '46%',
    itemStyle: { color: categoryColors[c] },
    emphasis: { focus: 'series' },
    data: activeDates.map((d) => weekTickets.filter((tk) => tk.date === d && tk.category === c).length),
  }))

  const option = {
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      backgroundColor: t.tooltipBg,
      borderColor: t.tooltipBorder,
      textStyle: { color: t.tooltipText },
    },
    legend: {
      bottom: 0,
      icon: 'circle',
      textStyle: { color: t.text, fontSize: 13 },
    },
    grid: { left: 40, right: 24, top: 24, bottom: 56, containLabel: true },
    xAxis: {
      type: 'category',
      data: activeDates,
      axisLine: { lineStyle: { color: t.axisLine } },
      axisLabel: { color: t.text, fontSize: 13 },
    },
    yAxis: {
      type: 'value',
      minInterval: 1,
      axisLine: { show: false },
      axisTick: { show: false },
      splitLine: { lineStyle: { color: t.splitLine } },
      axisLabel: { color: t.text, fontSize: 13 },
    },
    series,
  }

  return <ReactECharts option={option} notMerge style={{ height: '100%', width: '100%' }} />
}
