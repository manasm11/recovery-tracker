import { useEffect, useState } from 'react'
import { api } from '../../lib/api'
import { ChequeList } from '../calls/ChequeList'
import type { ChequeRow } from '../../lib/calls'

// Cheques to deposit today / bounced in the last 7 days.
export function ChequesDue() {
  const [due, setDue] = useState<ChequeRow[]>([])
  const [bounced, setBounced] = useState<ChequeRow[]>([])
  const [tick, setTick] = useState(0)

  useEffect(() => {
    let live = true
    Promise.all([
      api.get<ChequeRow[]>('/api/cheques?status=pending&due=today'),
      api.get<ChequeRow[]>('/api/cheques?status=bounced&due=all'),
    ])
      .then(([d, b]) => {
        if (!live) return
        const cutoff = Date.now() - 7 * 24 * 3600 * 1000
        setDue(d.data)
        setBounced(
          b.data.filter((c) => {
            const t = c.status_changed_at
            if (!t) return true
            return new Date(t.endsWith('Z') || t.includes('+') ? t : t + 'Z').getTime() >= cutoff
          }),
        )
      })
      .catch(() => {})
    return () => {
      live = false
    }
  }, [tick])

  if (due.length === 0 && bounced.length === 0) return null
  const reload = () => setTick((t) => t + 1)
  return (
    <div className="mb-6 space-y-4">
      {due.length > 0 && (
        <div>
          <h2 className="mb-2 text-sm font-semibold text-slate-900">Cheques to deposit today</h2>
          <ChequeList cheques={due} onChanged={reload} showCustomer />
        </div>
      )}
      {bounced.length > 0 && (
        <div>
          <h2 className="mb-2 text-sm font-semibold text-red-700">Bounced, not yet sorted</h2>
          <ChequeList cheques={bounced} onChanged={reload} showCustomer />
        </div>
      )}
    </div>
  )
}
