import type { Customer } from '../../lib/types'
import { formatINR } from '../../lib/marg'

const BUCKETS = [
  { key: 'aging_0_30', label: '0–30 d', bar: 'bg-emerald-400' },
  { key: 'aging_31_60', label: '31–60 d', bar: 'bg-amber-400' },
  { key: 'aging_61_90', label: '61–90 d', bar: 'bg-orange-500' },
  { key: 'aging_90_plus', label: '90+ d', bar: 'bg-red-600' },
] as const

/** Unpaid bills by age, as four small bars (widths relative to the largest bucket). */
export function AgingBars({ customer }: { customer: Customer }) {
  const values = BUCKETS.map((b) => customer[b.key] ?? 0)
  const max = Math.max(...values, 1)
  return (
    <div className="grid grid-cols-4 gap-2">
      {BUCKETS.map((b, i) => (
        <div key={b.key} className="min-w-0">
          <div className="h-1.5 w-full rounded-full bg-slate-100">
            <div
              className={`h-1.5 rounded-full ${b.bar}`}
              style={{ width: `${values[i] > 0 ? Math.max((values[i] / max) * 100, 6) : 0}%` }}
            />
          </div>
          <p className="mt-1 text-[11px] text-slate-500">{b.label}</p>
          <p className={`truncate text-xs font-semibold ${values[i] > 0 ? 'text-slate-900' : 'text-slate-400'}`}>
            {formatINR(values[i])}
          </p>
        </div>
      ))}
    </div>
  )
}
