import { addDays, format, parseISO } from 'date-fns'
import type { Cheque, Outcome } from './types'

export type ChequeRow = Cheque & { status_changed_at?: string | null }

export const OUTCOME_LABELS: Record<Outcome, string> = {
  payment_done: 'Payment done',
  will_pay: 'Will pay on date',
  not_picking: 'Not picking up',
  dispute: 'Dispute',
  send_ledger: 'Send ledger',
  wrong_number: 'Wrong number',
  other: 'Other',
}

/** The six quick-answer buttons, in display order. */
export const QUICK_OUTCOMES: Outcome[] = [
  'payment_done',
  'will_pay',
  'not_picking',
  'dispute',
  'send_ledger',
  'wrong_number',
]

export function inDays(n: number): string {
  return format(addDays(new Date(), n), 'yyyy-MM-dd')
}

export function dmy(value: string | null | undefined): string {
  if (!value) return ''
  try {
    return format(parseISO(value), 'dd-MM-yyyy')
  } catch {
    return value
  }
}

export function rupees(n: number): string {
  return '₹' + Math.round(n).toLocaleString('en-IN')
}

/** Plain digits -> wa.me link (opens the phone's own WhatsApp). */
export function waLink(phone: string, text: string): string {
  let digits = phone.replace(/\D/g, '')
  if (digits.length > 10) digits = digits.slice(-10)
  return `https://wa.me/91${digits}?text=${encodeURIComponent(text)}`
}

export type ChequeStatus = 'pending' | 'deposited' | 'cleared' | 'bounced' | 'cancelled'

export const CHEQUE_STATUS_STYLE: Record<ChequeStatus, string> = {
  pending: 'bg-amber-100 text-amber-800',
  deposited: 'bg-blue-100 text-blue-800',
  cleared: 'bg-green-100 text-green-800',
  bounced: 'bg-red-100 text-red-800',
  cancelled: 'bg-slate-100 text-slate-600',
}

/** Buttons shown for a cheque in each status. */
export const CHEQUE_NEXT: Record<ChequeStatus, ChequeStatus[]> = {
  pending: ['deposited', 'cancelled'],
  deposited: ['cleared', 'bounced'],
  cleared: [],
  bounced: [],
  cancelled: [],
}
