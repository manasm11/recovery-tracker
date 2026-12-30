// Marg data, the Today list, promises and the customer timeline (agent B).
import { api } from './api'
import type { CustomerStatus, OpenBill, Receipt, TimelineItem } from './types'

// ---------------------------------------------------------------- types
/** 1 promise due, 2 promise broken (last 14 days), 3 call date due, 4 overdue in Marg */
export type TodayGroup = 1 | 2 | 3 | 4

export interface TodayItem extends CustomerStatus {
  reason: string
  group: TodayGroup
  promise_amount: number | null
  promise_date: string | null
}

export interface OpenBillRow extends OpenBill {
  /** unpaid and older than the customer's credit days */
  overdue: boolean
}

export interface ReceiptsResponse {
  receipts: Receipt[]
  /** receipts dated after the last call, newest first */
  since_last_call: Receipt[]
  last_call_date: string | null
}

export type PromiseTab = 'due' | 'broken' | 'kept'

export interface PromiseRow {
  id: number
  customer_id: number
  customer_name: string
  amount: number | null
  promised_on: string
  pay_by: string | null
  by: string | null
  status: 'pending' | 'kept' | 'broken'
}

export interface SyncStatus {
  finished_at: string
  export_label: string
}

// ---------------------------------------------------------------- API
export async function fetchToday(userId?: number | null): Promise<TodayItem[]> {
  const params = userId ? { user_id: userId } : {}
  const res = await api.get<TodayItem[]>('/api/dashboard/today', { params })
  return res.data
}

export async function fetchSyncStatus(): Promise<SyncStatus | null> {
  const res = await api.get<SyncStatus | null>('/api/sync/status')
  return res.data
}

export async function fetchOpenBills(customerId: number): Promise<OpenBillRow[]> {
  const res = await api.get<OpenBillRow[]>(`/api/customers/${customerId}/open-bills`)
  return res.data
}

export async function fetchReceipts(customerId: number, limit = 20): Promise<ReceiptsResponse> {
  const res = await api.get<ReceiptsResponse>(`/api/customers/${customerId}/receipts`, {
    params: { limit },
  })
  return res.data
}

export async function fetchTimeline(customerId: number, limit = 100): Promise<TimelineItem[]> {
  const res = await api.get<TimelineItem[]>(`/api/customers/${customerId}/timeline`, {
    params: { limit },
  })
  return res.data
}

export async function fetchPromises(status: PromiseTab): Promise<PromiseRow[]> {
  const res = await api.get<PromiseRow[]>('/api/promises', { params: { status } })
  return res.data
}

// ---------------------------------------------------------------- formatting
const INR_WHOLE = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 })
const INR_PAISE = new Intl.NumberFormat('en-IN', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

/** "₹1,25,000"; paise only when there are any ("₹99.50"). */
export function formatINR(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) return '—'
  const paise = Math.round(Math.abs(amount) * 100) % 100
  return '₹' + (paise ? INR_PAISE : INR_WHOLE).format(amount)
}

/** Server datetimes are UTC; SQLite ones come without an offset. */
function parseServerTime(value: string): Date {
  const hasZone = /([zZ]|[+-]\d\d:?\d\d)$/.test(value)
  return new Date(hasZone ? value : value + 'Z')
}

const IST_DATETIME = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata',
  day: 'numeric',
  month: 'short',
  hour: 'numeric',
  minute: '2-digit',
  hour12: true,
})
const IST_DATETIME_YEAR = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata',
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
  hour12: true,
})

/** "27 Dec, 9:15 pm" in IST, whatever the phone's time zone; the year when it isn't this year. */
export function formatISTDateTime(value: string | null | undefined): string {
  if (!value) return '—'
  const d = parseServerTime(value)
  if (Number.isNaN(d.getTime())) return value
  const sameYear = d.getUTCFullYear() === new Date().getUTCFullYear()
  return (sameYear ? IST_DATETIME : IST_DATETIME_YEAR).format(d)
}

const IST_DAY = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata',
  day: 'numeric',
  month: 'short',
})
const IST_DAY_YEAR = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata',
  day: 'numeric',
  month: 'short',
  year: 'numeric',
})

/** The IST calendar day of a server datetime: "27 Dec" (with the year when it isn't this year). */
export function formatISTDay(value: string | null | undefined): string {
  if (!value) return '—'
  const d = parseServerTime(value)
  if (Number.isNaN(d.getTime())) return value
  const sameYear = d.getUTCFullYear() === new Date().getUTCFullYear()
  return (sameYear ? IST_DAY : IST_DAY_YEAR).format(d)
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** A plain date "2026-12-27" as "27 Dec" (with the year when it isn't this year). */
export function formatDay(value: string | null | undefined): string {
  if (!value) return '—'
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(value)
  if (!m) return value
  const [, y, mo, d] = m
  const thisYear = String(new Date().getFullYear())
  const day = `${Number(d)} ${MONTHS[Number(mo) - 1]}`
  return y === thisYear ? day : `${day} ${y}`
}

/** Digits for a tel: link; keeps a leading + . */
export function telHref(phone: string | null | undefined): string | null {
  if (!phone) return null
  const first = phone.split(/[,;/]/)[0].trim()
  const digits = first.replace(/[^\d+]/g, '')
  return digits.replace(/\D/g, '').length >= 6 ? `tel:${digits}` : null
}

export const TIMELINE_LABELS: Record<string, { label: string; className: string }> = {
  call: { label: 'Call', className: 'bg-slate-100 text-slate-700' },
  receipt: { label: 'Payment', className: 'bg-emerald-100 text-emerald-800' },
  sale: { label: 'Bill', className: 'bg-blue-100 text-blue-800' },
  whatsapp_in: { label: 'WA in', className: 'bg-green-100 text-green-800' },
  whatsapp_out: { label: 'WA out', className: 'bg-teal-100 text-teal-800' },
  missed_call: { label: 'Missed call', className: 'bg-amber-100 text-amber-800' },
  escalation: { label: 'Escalated', className: 'bg-red-100 text-red-700' },
  dispute: { label: 'Dispute', className: 'bg-orange-100 text-orange-800' },
}
