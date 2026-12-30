import { useEffect, useState } from 'react'
import { useAuth } from '../../auth/AuthContext'
import { assign, getUsers, type TeamUser } from '../../lib/team'
import type { CustomerWithReminders } from '../../lib/types'

export function AssignPanel({
  customer,
  onChanged,
}: {
  customer: CustomerWithReminders
  onChanged: () => void
}) {
  const { user } = useAuth()
  const isAdmin = user?.role === 'admin'
  const [users, setUsers] = useState<TeamUser[]>([])
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    getUsers().then(setUsers).catch(() => setUsers([]))
  }, [])

  const owner = users.find((u) => u.id === customer.assigned_to)
  const ownerName = customer.assigned_to == null ? 'Unassigned' : (owner?.username ?? `User ${customer.assigned_to}`)

  async function change(value: string) {
    setSaving(true)
    try {
      await assign({ user_id: value ? Number(value) : null, customer_ids: [customer.id] })
      onChanged()
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="mb-3 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-slate-600">
      <span>
        Area: {customer.area ?? '—'} · Assigned to: {ownerName}
      </span>
      {isAdmin && (
        <select
          value={customer.assigned_to ?? ''}
          disabled={saving}
          onChange={(e) => change(e.target.value)}
          className="rounded-md border border-slate-300 px-2 py-1 text-sm"
        >
          <option value="">Unassigned</option>
          {users.map((u) => (
            <option key={u.id} value={u.id}>
              {u.username}
            </option>
          ))}
        </select>
      )}
    </div>
  )
}
