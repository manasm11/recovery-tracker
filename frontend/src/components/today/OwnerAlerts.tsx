import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../../auth/AuthContext'
import { ownerApi, type OwnerSummary } from '../../lib/owner'
import { formatDate } from '../../lib/format'

export function OwnerAlerts() {
  const { user } = useAuth()
  const [s, setS] = useState<OwnerSummary | null>(null)

  useEffect(() => {
    ownerApi.summary().then(setS).catch(() => setS(null))
  }, [])

  if (!s || !user) return null

  if (user.role === 'admin') {
    const parts = [
      s.open_escalations > 0 && `${s.open_escalations} escalated`,
      s.open_disputes > 0 && `${s.open_disputes} dispute${s.open_disputes > 1 ? 's' : ''}`,
      s.unseen_alerts > 0 && `${s.unseen_alerts} alert${s.unseen_alerts > 1 ? 's' : ''}`,
    ].filter(Boolean)
    if (parts.length === 0) return null
    return (
      <Link
        to="/owner"
        className="mb-4 block rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm font-medium text-red-800"
      >
        {parts.join(' · ')} →
      </Link>
    )
  }

  if (s.my_returned_7d.length === 0) return null
  return (
    <div className="mb-4 space-y-2">
      {s.my_returned_7d.map((r) => (
        <Link
          key={r.id}
          to={`/customers/${r.customer_id}`}
          className="block rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900"
        >
          <b>{r.customer_name}</b> sent back by owner ({formatDate(r.resolved_at)}):{' '}
          {r.resolution_note || 'no note'}
        </Link>
      ))}
    </div>
  )
}
