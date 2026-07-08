// ISO 8601 周次工具：周一起始，周日结束

// 将 Date 对象调整为当周周一（原地修改的副本）
export function getMonday(d: Date): Date {
  const date = new Date(d)
  const day = date.getDay()
  const diff = (day === 0 ? -6 : 1 - day) // 周日->-6, 周一->0, 周二->-1 ...
  date.setDate(date.getDate() + diff)
  date.setHours(0, 0, 0, 0)
  return date
}

// ISO 周号计算（返回 { year, week }）
export function getISOWeek(d: Date): { year: number; week: number } {
  const date = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()))
  const dayNum = date.getUTCDay() || 7
  date.setUTCDate(date.getUTCDate() + 4 - dayNum)
  const yearStart = new Date(Date.UTC(date.getUTCFullYear(), 0, 1))
  const week = Math.ceil(((date.getTime() - yearStart.getTime()) / 86400000 + 1) / 7)
  return { year: date.getUTCFullYear(), week }
}

// 生成周次 key，如 "2026-W27"
export function getWeekKey(d: Date): string {
  const { year, week } = getISOWeek(d)
  return `${year}-W${String(week).padStart(2, '0')}`
}

// 格式化日期为 M.D
export function formatShort(d: Date): string {
  return `${d.getMonth() + 1}.${d.getDate()}`
}

// 根据周一日期，生成本周 7 天的短日期列表 ["6.29","6.30","7.1","7.2","7.3","7.4","7.5"]
export function getWeekDates(monday: Date): string[] {
  return Array.from({ length: 7 }, (_, i) => {
    const d = new Date(monday)
    d.setDate(d.getDate() + i)
    return formatShort(d)
  })
}

// 生成周次区间显示文本，如 "6.29 - 7.5"
export function getWeekRange(monday: Date): string {
  const sun = new Date(monday)
  sun.setDate(sun.getDate() + 6)
  return `${formatShort(monday)} - ${formatShort(sun)}`
}

// 根据 "M.D" 短日期和年份，返回完整 Date 对象
export function parseDate(short: string, year: number): Date {
  const [m, d] = short.split('.').map(Number)
  return new Date(year, m - 1, d)
}

export interface WeekInfo {
  key: string
  monday: Date
  range: string
  dates: string[]
  hasData: boolean
}

// 从 tickets 数据中提取所有出现过的周次 key，并生成周次信息列表
// 同时在前后各扩展若干周，方便翻阅
export function buildWeekList(
  dataWeekKeys: string[],
  padBefore = 3,
  padAfter = 6,
): WeekInfo[] {
  const allKeys = new Set<string>(dataWeekKeys)

  // 找到数据中最早的周一，往前 padBefore 周
  // 找到数据中最晚的周一，往后 padAfter 周
  const sortedKeys = [...allKeys].sort()
  const earliest = sortedKeys[0]
  const latest = sortedKeys[sortedKeys.length - 1]

  if (!earliest || !latest) return []

  const earliestMon = mondayFromKey(earliest)
  const latestMon = mondayFromKey(latest)

  const start = new Date(earliestMon)
  start.setDate(start.getDate() - padBefore * 7)
  const end = new Date(latestMon)
  end.setDate(end.getDate() + padAfter * 7)

  const weeks: WeekInfo[] = []
  const cur = new Date(start)
  const dataKeySet = new Set(dataWeekKeys)
  while (cur <= end) {
    const key = getWeekKey(cur)
    weeks.push({
      key,
      monday: new Date(cur),
      range: getWeekRange(cur),
      dates: getWeekDates(cur),
      hasData: dataKeySet.has(key),
    })
    cur.setDate(cur.getDate() + 7)
  }
  return weeks
}

// 从 "2026-W27" 解析出周一日期
export function mondayFromKey(key: string): Date {
  const match = key.match(/^(\d{4})-W(\d{2})$/)
  if (!match) throw new Error(`Invalid week key: ${key}`)
  const year = parseInt(match[1])
  const week = parseInt(match[2])
  // ISO 周：第1周的周四所在年的1月4日
  const jan4 = new Date(year, 0, 4)
  const week1Mon = getMonday(jan4)
  const mon = new Date(week1Mon)
  mon.setDate(mon.getDate() + (week - 1) * 7)
  return mon
}
