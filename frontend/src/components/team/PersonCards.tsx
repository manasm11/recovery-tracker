import { inr, type DashboardRow } from '../../lib/team'

function Delta({ now, before }: { now: number; before: number }) {
  if (now === before) return <span className="text-slate-400">=</span>
  const up = now > before
  return <span className={up ? 'text-green-600' : 'text-red-600'}>{up ? '▲' : '▼'}</span>
}

function Line({
  label,
  now,
  before,
  fmt = (n: number) => String(n),
}: {
  label: string
  now: number
  before: number
  fmt?: (n: number) => string
}) {
  return (
    <div className="flex items-baseline justify-between gap-2 text-sm">
      <span className="text-slate-600">{label}</span>
      <span className="text-slate-900">
        {fmt(now)} <Delta now={now} before={before} />{' '}
        <span className="text-xs text-slate-400">last wk {fmt(before)}</span>
      </span>
    </div>
  )
}

export function PersonCards({ rows }: { rows: DashboardRow[] }) {
  return (
    <section>
      <h2 className="mb-2 text-lg font-semibold text-slate-900">This week</h2>
      <div className="grid gap-3 md:grid-cols-2">
        {rows.map((r) => (
          <div key={r.user_id} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="mb-2 flex items-baseline justify-between">
              <h3 className="font-semibold text-slate-900">{r.username}</h3>
              <span className="text-xs text-slate-500">
                Today {r.calls_today}
                {r.daily_target ? ` / ${r.daily_target}` : ''}
              </span>
            </div>
            <div className="space-y-1">
              <Line label="Calls" now={r.calls_this_week} before={r.calls_last_week} />
              <Line
                label="Collected"
                now={r.collected_this_week}
                before={r.collected_last_week}
                fmt={inr}
              />
              <div className="flex justify-between text-sm">
                <span className="text-slate-600">Promises</span>
                <span className="text-slate-900">
                  {r.promises_this_week.count} ({inr(r.promises_this_week.amount)}) · kept{' '}
                  {r.promises_kept} · broken {r.promises_broken}
                </span>
              </div>
              <div className="flex justify-between text-sm">
                <span className="text-slate-600">Assigned</span>
                <span className="text-slate-900">
                  {r.assigned_customers} · overdue {inr(r.assigned_overdue)}
                </span>
              </div>
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}
