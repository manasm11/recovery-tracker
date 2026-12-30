export type Role = 'employee' | 'admin'

export interface User {
  id: number
  username: string
  role: Role
}

export type CustomerStatusValue =
  | 'due_today'
  | 'overdue'
  | 'upcoming'
  | 'no_followup'
  | 'never_contacted'

export type Outcome =
  | 'payment_done'
  | 'will_pay'
  | 'not_picking'
  | 'dispute'
  | 'send_ledger'
  | 'wrong_number'
  | 'other'

export interface Reminder {
  id: number
  customer_id: number
  reminder_date: string
  notes: string
  next_date: string | null
  created_at: string
  deleted_at: string | null
  created_by: number | null
  outcome: Outcome | null
  promise_amount: number | null
  /** Set by the Marg sync: null/'pending', 'kept', 'broken' */
  promise_status: 'pending' | 'kept' | 'broken' | null
}

export interface Customer {
  id: number
  name: string
  phone: string | null
  created_at: string
  deleted_at: string | null
  balance: number | null
  monopoly_flag: boolean
  // v2 (Marg sync, aging, assignment, holds, escalation)
  marg_code: string | null
  area: string | null
  marg_synced_at: string | null
  credit_days: number | null
  overdue_amount: number | null
  oldest_due_days: number | null
  aging_0_30: number | null
  aging_31_60: number | null
  aging_61_90: number | null
  aging_90_plus: number | null
  last_receipt_date: string | null
  last_receipt_amount: number | null
  assigned_to: number | null
  on_hold: boolean
  hold_reason: string | null
  hold_set_at: string | null
  escalation_open: boolean
  dispute_open: boolean
}

export interface CustomerStatus extends Customer {
  last_reminder_date: string | null
  next_date: string | null
  last_notes: string | null
  reminders_count: number
  status: CustomerStatusValue
}

export interface Contact {
  id: number
  customer_id: number
  contact_name: string
  phone: string
  created_at: string
  deleted_at: string | null
}

export interface CustomerWithReminders extends Customer {
  contacts: Contact[]
  reminders: Reminder[]
}

export interface DeletedCustomer {
  id: number
  name: string
  phone: string
  created_at: string
  deleted_at: string
  balance: number | null
  days_until_purge: number
}

export interface DashboardStats {
  total_customers: number
  due_today: number
  overdue: number
  never_contacted: number
  no_followup: number
}

export interface DailyCount {
  date: string
  count: number
}

export interface MyActivity {
  calls_today: number
  daily_counts: DailyCount[]
}

export interface CallDetail {
  customer_id: number
  customer_name: string
  notes: string
  reminder_date: string
}

// ---- v2 shared types ----

export interface Escalation {
  id: number
  customer_id: number
  customer_name?: string
  raised_by: number | null
  raised_by_name?: string | null
  reason: string
  raised_at: string
  status: 'open' | 'handled' | 'returned'
  resolved_by: number | null
  resolved_at: string | null
  resolution_note: string | null
  next_date: string | null
}

export interface Dispute {
  id: number
  customer_id: number
  customer_name?: string
  kind: 'rate_difference' | 'breakage_expiry' | 'other'
  amount: number | null
  bill_no: string | null
  notes: string
  assigned_role: 'owner' | 'accounts'
  raised_by: number | null
  raised_at: string
  status: 'open' | 'resolved'
  resolved_at: string | null
  resolution: string | null
}

export interface OpenBill {
  id: number
  bill_no: string
  bill_date: string
  amount: number
  balance: number
  age_days: number
}

export interface Receipt {
  id: number
  receipt_date: string
  amount: number
  voucher: string
  narration: string
}

export interface Cheque {
  id: number
  customer_id: number
  customer_name?: string
  cheque_no: string
  bank: string
  amount: number
  cheque_date: string
  status: 'pending' | 'deposited' | 'cleared' | 'bounced' | 'cancelled'
  notes: string
  created_at: string
}

export interface AlertItem {
  id: number
  kind: string
  customer_id: number | null
  customer_name?: string | null
  message: string
  created_at: string
  seen_at: string | null
}

export interface TimelineItem {
  ts: string
  kind: string
  summary: string
  by?: string | null
}
