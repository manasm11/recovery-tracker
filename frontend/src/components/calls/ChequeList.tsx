import { api } from '../../lib/api'
import {
  CHEQUE_NEXT,
  CHEQUE_STATUS_STYLE,
  dmy,
  rupees,
  type ChequeRow,
  type ChequeStatus,
} from '../../lib/calls'
import { Link } from 'react-router-dom'

export function ChequeList({
  cheques,
  onChanged,
  showCustomer = false,
}: {
  cheques: ChequeRow[]
  onChanged: () => void
  showCustomer?: boolean
}) {
  async function setStatus(c: ChequeRow, status: ChequeStatus) {
    if (status === 'bounced' && !confirm('Mark this cheque as bounced? The owner will be told.')) return
    if (status === 'cancelled' && !confirm('Cancel this cheque?')) return
    try {
      await api.patch(`/api/cheques/${c.id}`, { status })
    } catch {
      alert('Could not update the cheque. Please try again.')
    }
    onChanged()
  }

  return (
    <ul className="space-y-2">
      {cheques.map((c) => (
        <li key={c.id} className="rounded-lg border border-slate-200 bg-white p-3">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              {showCustomer && (
                <Link
                  to={`/customers/${c.customer_id}`}
                  className="block truncate text-sm font-semibold text-slate-900 hover:underline"
                >
                  {c.customer_name}
                </Link>
              )}
              <p className="text-sm text-slate-800">
                <span className="font-semibold">{rupees(c.amount)}</span> · dated{' '}
                {dmy(c.cheque_date)}
              </p>
              <p className="truncate text-xs text-slate-500">
                No {c.cheque_no || '—'} · {c.bank || 'bank not noted'}
              </p>
              {c.notes && <p className="text-xs text-slate-500">{c.notes}</p>}
            </div>
            <span
              className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${CHEQUE_STATUS_STYLE[c.status]}`}
            >
              {c.status}
            </span>
          </div>
          {CHEQUE_NEXT[c.status].length > 0 && (
            <div className="mt-2 flex flex-wrap gap-2">
              {CHEQUE_NEXT[c.status].map((s) => (
                <button
                  key={s}
                  onClick={() => setStatus(c, s)}
                  className="min-h-9 rounded-md border border-slate-300 px-3 text-xs font-medium capitalize text-slate-700 hover:bg-slate-50"
                >
                  Mark {s}
                </button>
              ))}
            </div>
          )}
        </li>
      ))}
    </ul>
  )
}
