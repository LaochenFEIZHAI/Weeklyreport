import type { Category } from '../data/tickets'

export type CategoryValue = Category

export interface WeekDateItem {
  iso: string
  label: string
}

export interface WeekOption {
  key: string
  range: string
  dates: { iso: string; label: string }[]
  hasData: boolean
  total: number
  isLatestWithData: boolean
}

export interface DashboardWeekDate {
  iso: string
  label: string
  hasData: boolean
}

export interface DashboardWeek {
  key: string
  range: string
  total: number
  hasData: boolean
  dates: DashboardWeekDate[]
}

export interface CategoryCount {
  name: CategoryValue
  count: number
}

export interface CategoryPieItem {
  category: CategoryValue
  count: number
}

export interface DateBarItem {
  dateISO: string
  dateLabel: string
  total: number
  categories: Record<CategoryValue, number>
}

export interface DeptBarItem {
  dept: string
  total: number
  categories: Record<CategoryValue, number>
  areas: { area: string; count: number }[]
}

export interface DashboardTicket {
  id: number
  week: string
  date: string
  dateISO: string
  dept: string
  area: string
  category: CategoryValue
  desc: string
}

export interface DashboardPayload {
  week: DashboardWeek
  categories: CategoryCount[]
  charts: {
    categoryPie: CategoryPieItem[]
    dateBar: DateBarItem[]
    deptBar: DeptBarItem[]
  }
  tickets: DashboardTicket[]
}
