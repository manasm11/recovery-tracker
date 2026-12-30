import { useState } from 'react'
import { assign, inr, type AreaRow, type TeamUser } from '../../lib/team'

export function AreasTable({
  areas,
  users,
  onChanged,
}: {
  areas: AreaRow[]
  users: TeamUser[]
  onChanged: () => void
}) {
  const [onlyUnassigned, setOnlyUnassigned] = useState(true)
  const [busy, setBusy] = useState<string | null>(null)

  async function pick(area: string | null, value: string) {
    if (value === '') return
    setBusy(area ?? '')
    try {
      await assign({
        user_id: value === 'none' ? null : Number(value),
        areas: [area],
        only_unassigned: value === 'none' ? false : onlyUnassigned,
      })
      onChanged()
    } finally {
      setBusy(null)
    }
  }

  return (
    <section className="mb-8">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold text-slate-900">Areas</h2>
        <label className="flex items-center gap-2 text-sm text-slate-600">
          <input
            type="checkbox"
            checked={onlyUnassigned}
            onChange={(e) => setOnlyUnassigned(e.target.checked)}
          />
          Only unassigned
        </label>
      </div>
      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
        <table className="min-w-full divide-y divide-slate-200 text-sm">
          <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
            <tr>
              <th className="px-3 py-2">Area</th>
              <th className="px-3 py-2 text-right">Customers</th>
              <th className="px-3 py-2 text-right">Overdue</th>
              <th className="px-3 py-2">Assigned</th>
              <th className="px-3 py-2">Assign to</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {areas.map((a) => (
              <tr key={a.area ?? '__none'}>
                <td className="px-3 py-2 font-medium text-slate-900">{a.area ?? 'No area'}</td>
                <td className="px-3 py-2 text-right">{a.customers}</td>
                <td className="px-3 py-2 text-right">{inr(a.overdue)}</td>
                <td className="px-3 py-2 text-slate-600">
                  {a.assigned.map((x) => `${x.username} ${x.count}`).join(', ')}
                  {a.unassigned > 0 && `${a.assigned.length ? ', ' : ''}unassigned ${a.unassigned}`}
                </td>
                <td className="px-3 py-2">
                  <select
                    value=""
                    disabled={busy === (a.area ?? '')}
                    onChange={(e) => pick(a.area, e.target.value)}
                    className="rounded-md border border-slate-300 px-2 py-1"
                  >
                    <option value="">Assign to…</option>
                    {users.map((u) => (
                      <option key={u.id} value={u.id}>
                        {u.username}
                      </option>
                    ))}
                    <option value="none">Unassign all</option>
                  </select>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
