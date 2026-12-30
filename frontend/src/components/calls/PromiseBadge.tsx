import { dmy, rupees } from '../../lib/calls'
import type { Reminder } from '../../lib/types'

const STYLE = {
  pending: 'bg-amber-100 text-amber-800',
  kept: 'bg-green-100 text-green-800',
  broken: 'bg-red-100 text-red-800',
}

export function PromiseBadge({ r }: { r: Reminder }) {
  const st = (r.promise_status ?? 'pending') as keyof typeof STYLE
  const amt = r.promise_amount ? ` ${rupees(r.promise_amount)}` : ''
  const text =
    st === 'pending'
      ? `Promise${amt} by ${dmy(r.next_date)}`
      : st === 'kept'
        ? `Promise kept${amt}`
        : `Promise broken${amt}`
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${STYLE[st]}`}>{text}</span>
  )
}
