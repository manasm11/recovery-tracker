import { useState } from 'react'
import { setTarget, type DashboardRow } from '../../lib/team'

function TargetInput({ row }: { row: DashboardRow }) {
  const [value, setValue] = useState(row.daily_target?.toString() ?? '')
  const [state, setState] = useState<'' | 'saved' | 'error'>('')

  async function save() {
    const n = value.trim() === '' ? null : Number(value)
    if (n !== null && (!Number.isInteger(n) || n < 0 || n > 500)) {
      setState('error')
      return
    }
    try {
      await setTarget(row.user_id, n)
      setState('saved')
    } catch {
      setState('error')
    }
  }

  return (
    <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white p-3">
      <span className="min-w-0 flex-1 truncate text-sm font-medium text-slate-800">{row.username}</span>
      <input
        type="number"
        min={0}
        max={500}
        inputMode="numeric"
        value={value}
        placeholder="none"
        onChange={(e) => {
          setValue(e.target.value)
          setState('')
        }}
        onBlur={save}
        className="w-20 rounded-md border border-slate-300 px-2 py-1 text-sm"
      />
      <span className="w-12 text-xs text-slate-500">
        {state === 'saved' ? 'Saved' : state === 'error' ? '0–500' : 'calls/day'}
      </span>
    </div>
  )
}

export function Targets({ rows }: { rows: DashboardRow[] }) {
  return (
    <section className="mb-8">
      <h2 className="mb-2 text-lg font-semibold text-slate-900">Daily call targets</h2>
      <div className="grid gap-2 sm:grid-cols-2">
        {rows.map((r) => (
          <TargetInput key={r.user_id} row={r} />
        ))}
      </div>
    </section>
  )
}
