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
    baseOption: {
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
        textStyle: { color: t.text, fontSize: 12 },
      },
      series: [
        {
          type: 'pie',
          radius: ['42%', '68%'],
          center: ['50%', '44%'],
          avoidLabelOverlap: true,
          itemStyle: { borderColor: t.pieBorder, borderWidth: 2 },
          label: {
            formatter: '{b}\n{c} 单 · {d}%',
            color: t.textStrong,
            fontSize: 12,
            width: 100,
            overflow: 'break',
            lineHeight: 16,
          },
          labelLine: { length: 10, length2: 10 },
          data,
        },
      ],
    },
    media: [
      {
        query: { maxWidth: 430 },
        option: {
          legend: { bottom: 0, itemGap: 10, textStyle: { fontSize: 11 } },
          series: [
            {
              radius: ['42%', '68%'],
              center: ['50%', '42%'],
              label: { show: false },
              labelLine: { show: false },
            },
          ],
        },
      },
    ],
  }

  return <ReactECharts option={option} notMerge style={{ height: '100%', width: '100%' }} />
}
