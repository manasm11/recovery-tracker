import { api } from './api'
import type { AlertItem, Dispute, Escalation } from './types'

export interface EscalationRow extends Escalation {
  resolved_by_name?: string | null
  balance?: number | null
  overdue_amount?: number | null
}

export interface DisputeRow extends Dispute {
  raised_by_name?: string | null
  resolved_by_name?: string | null
}

export interface HoldRow {
  customer_id: number
  customer_name: string
  reason: string | null
  since: string | null
  set_by_name: string | null
  balance: number | null
  overdue_amount: number | null
}

export interface ReturnedEscalation {
  id: number
  customer_id: number
  customer_name: string | null
  resolution_note: string | null
  resolved_at: string | null
}

export interface OwnerSummary {
  open_escalations: number
  open_disputes: number
  on_hold: number
  unseen_alerts: number
  my_returned_7d: ReturnedEscalation[]
}

export const DISPUTE_KINDS: Record<string, string> = {
  rate_difference: 'Rate difference',
  breakage_expiry: 'Breakage / expiry',
  other: 'Other',
}

export function rupees(v: number | null | undefined): string {
  if (v == null) return '—'
  return '₹' + Math.round(v).toLocaleString('en-IN')
}

export function errorText(err: unknown, fallback = 'Something went wrong'): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail[0]?.msg) return String(detail[0].msg)
  return fallback
}

export const ownerApi = {
  summary: () => api.get<OwnerSummary>('/api/owner/summary').then((r) => r.data),
  escalations: (status: string) =>
    api.get<EscalationRow[]>('/api/escalations', { params: { status } }).then((r) => r.data),
  customerEscalations: (id: number) =>
    api.get<EscalationRow[]>(`/api/customers/${id}/escalations`).then((r) => r.data),
  escalate: (customer_id: number, reason: string) =>
    api.post('/api/escalations', { customer_id, reason }),
  handle: (id: number, note: string, next_date?: string) =>
    api.post(`/api/escalations/${id}/handle`, { note, next_date: next_date || null }),
  sendBack: (id: number, note: string) => api.post(`/api/escalations/${id}/return`, { note }),
  disputes: (status: string, assigned_role?: string) =>
    api
      .get<DisputeRow[]>('/api/disputes', { params: { status, assigned_role: assigned_role || undefined } })
      .then((r) => r.data),
  customerDisputes: (id: number) =>
    api.get<DisputeRow[]>(`/api/customers/${id}/disputes`).then((r) => r.data),
  raiseDispute: (body: {
    customer_id: number
    kind: string
    amount: number | null
    bill_no: string | null
    notes: string
    assigned_role: string
  }) => api.post('/api/disputes', body),
  resolveDispute: (id: number, resolution: string) =>
    api.post(`/api/disputes/${id}/resolve`, { resolution }),
  holds: () => api.get<HoldRow[]>('/api/holds').then((r) => r.data),
  setHold: (id: number, on_hold: boolean, reason?: string) =>
    api.patch(`/api/customers/${id}/hold`, { on_hold, reason }),
  alerts: (unseen: boolean) =>
    api.get<AlertItem[]>('/api/alerts', { params: { unseen } }).then((r) => r.data),
  seen: (id: number) => api.post(`/api/alerts/${id}/seen`),
  seenAll: () => api.post('/api/alerts/seen-all'),
}
