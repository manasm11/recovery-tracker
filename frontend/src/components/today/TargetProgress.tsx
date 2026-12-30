import { useEffect, useState } from 'react'
import { getMe, type TeamMe } from '../../lib/team'

export function TargetProgress() {
  const [me, setMe] = useState<TeamMe | null>(null)
  useEffect(() => {
    getMe().then(setMe).catch(() => setMe(null))
  }, [])
  if (!me || !me.daily_target) return null
  const pct = Math.min(100, Math.round((me.calls_today / me.daily_target) * 100))
  return (
    <div className="mb-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-sm font-medium text-slate-700">
        Calls today {me.calls_today} / {me.daily_target}
      </p>
      <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100">
        <div
          className={`h-full ${pct >= 100 ? 'bg-green-600' : 'bg-slate-900'}`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  )
}
