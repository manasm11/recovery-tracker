import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { ChequeList } from '../components/calls/ChequeList'
import type { ChequeRow } from '../lib/calls'

const STATUSES = ['pending', 'deposited', 'cleared', 'bounced', 'cancelled', 'all']
const DUES = [
  { value: 'all', label: 'Any date' },
  { value: 'today', label: 'Due today' },
  { value: 'week', label: 'Next 7 days' },
]

const sel =
  'rounded-md border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-slate-900'

// All post-dated cheques.
export function Cheques() {
  const [status, setStatus] = useState('pending')
  const [due, setDue] = useState('all')
  const [rows, setRows] = useState<ChequeRow[]>([])
  const [loading, setLoading] = useState(true)
  const [tick, setTick] = useState(0)

  useEffect(() => {
    let live = true
    api
      .get<ChequeRow[]>(`/api/cheques?status=${status}&due=${due}`)
      .then((r) => live && setRows(r.data))
      .catch(() => live && setRows([]))
      .finally(() => live && setLoading(false))
    return () => {
      live = false
    }
  }, [status, due, tick])

  const total = rows.reduce((a, c) => a + c.amount, 0)
  return (
    <div>
      <h1 className="text-2xl font-semibold text-slate-900">Cheques</h1>
      <div className="mt-3 flex flex-wrap gap-2">
        <select value={status} onChange={(e) => setStatus(e.target.value)} className={sel}>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s === 'all' ? 'All statuses' : s[0].toUpperCase() + s.slice(1)}
            </option>
          ))}
        </select>
        <select value={due} onChange={(e) => setDue(e.target.value)} className={sel}>
          {DUES.map((d) => (
            <option key={d.value} value={d.value}>
              {d.label}
            </option>
          ))}
        </select>
      </div>
      {loading ? (
        <p className="mt-4 text-sm text-slate-500">Loading…</p>
      ) : rows.length === 0 ? (
        <p className="mt-4 text-sm text-slate-500">No cheques.</p>
      ) : (
        <>
          <p className="mt-3 text-sm text-slate-500">
            {rows.length} cheque{rows.length > 1 ? 's' : ''} · ₹{Math.round(total).toLocaleString('en-IN')}
          </p>
          <div className="mt-2">
            <ChequeList cheques={rows} onChanged={() => setTick((t) => t + 1)} showCustomer />
          </div>
        </>
      )}
    </div>
  )
}
