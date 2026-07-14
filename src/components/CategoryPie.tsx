import ReactECharts from 'echarts-for-react'
import { categories, categoryColors, type Ticket } from '../data/tickets'
import { chartThemes, type Theme } from '../chartTheme'

interface Props {
  theme: Theme
  weekTickets: Ticket[]
}

export default function CategoryPie({ theme, weekTickets }: Props) {
  const t = chartThemes[theme]
  const data = categories
    .map((c) => ({
      name: c,
      value: weekTickets.filter((tk) => tk.category === c).length,
      itemStyle: { color: categoryColors[c] },
    }))
    .filter((item) => item.value > 0)

  const option = {
    tooltip: {
      trigger: 'item',
      formatter: '{b}: {c} 单 ({d}%)',
      backgroundColor: t.tooltipBg,
      borderColor: t.tooltipBorder,
      textStyle: { color: t.tooltipText },
    },
    legend: {
      bottom: 0,
      icon: 'circle',
      textStyle: { color: t.text, fontSize: 13 },
    },
    series: [
      {
        type: 'pie',
        radius: ['42%', '70%'],
        center: ['50%', '45%'],
        avoidLabelOverlap: true,
        itemStyle: { borderColor: t.pieBorder, borderWidth: 2 },
        label: {
          formatter: '{b}\n{c} 单 · {d}%',
          color: t.textStrong,
          fontSize: 13,
        },
        labelLine: { length: 14, length2: 16 },
        data,
      },
    ],
  }

  return <ReactECharts option={option} notMerge style={{ height: '100%', width: '100%' }} />
}
