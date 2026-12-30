import { api } from './api'

export interface AreaAssignee {
  user_id: number
  username: string
  count: number
}

export interface AreaRow {
  area: string | null
  customers: number
  balance: number
  overdue: number
  assigned: AreaAssignee[]
  unassigned: number
}

export interface DashboardRow {
  user_id: number
  username: string
  role: string
  daily_target: number | null
  assigned_customers: number
  assigned_overdue: number
  calls_today: number
  calls_this_week: number
  calls_last_week: number
  promises_this_week: { count: number; amount: number }
  promises_kept: number
  promises_broken: number
  collected_this_week: number
  collected_last_week: number
}

export interface TeamMe {
  daily_target: number | null
  calls_today: number
  assigned_customers: number
}

export interface TeamUser {
  id: number
  username: string
  role: string
}

export const getAreas = () => api.get<AreaRow[]>('/api/team/areas').then((r) => r.data)
export const getDashboard = () => api.get<DashboardRow[]>('/api/team/dashboard').then((r) => r.data)
export const getMe = () => api.get<TeamMe>('/api/team/me').then((r) => r.data)
export const getUsers = () => api.get<TeamUser[]>('/api/dashboard/users').then((r) => r.data)
export const setTarget = (id: number, daily_target: number | null) =>
  api.patch(`/api/team/users/${id}`, { daily_target })
export const assign = (body: {
  user_id: number | null
  areas?: (string | null)[]
  customer_ids?: number[]
  only_unassigned?: boolean
}) => api.post<{ updated: number }>('/api/team/assign', body).then((r) => r.data)

export const inr = (n: number) => `₹ ${Math.round(n).toLocaleString('en-IN')}`
