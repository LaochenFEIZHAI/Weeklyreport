export type Theme = 'light' | 'dark'

export interface ChartTheme {
  text: string
  textStrong: string
  axisLine: string
  splitLine: string
  tooltipBg: string
  tooltipText: string
  tooltipBorder: string
  pieBorder: string
}

export const chartThemes: Record<Theme, ChartTheme> = {
  light: {
    text: '#3d3d4f',
    textStrong: '#1a1a2e',
    axisLine: '#dfe1e6',
    splitLine: '#ebedf0',
    tooltipBg: '#ffffff',
    tooltipText: '#1a1a2e',
    tooltipBorder: '#e5e4e7',
    pieBorder: '#ffffff',
  },
  dark: {
    text: '#c5c7d1',
    textStrong: '#f3f4f6',
    axisLine: '#3a3c46',
    splitLine: '#2e303a',
    tooltipBg: '#1e1f26',
    tooltipText: '#f3f4f6',
    tooltipBorder: '#2e303a',
    pieBorder: '#1e1f26',
  },
}
