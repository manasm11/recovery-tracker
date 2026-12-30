import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { fetchPromises, formatDay, formatINR, type PromiseRow, type PromiseTab } from '../lib/marg'

const TABS: { key: PromiseTab; label: string; hint: string }[] = [
  { key: 'due', label: 'Due', hint: 'Promised to pay by today or earlier; no payment in Marg yet.' },
  { key: 'broken', label: 'Broken', hint: 'No payment within 2 days of the promised date (last 30 days).' },
  { key: 'kept', label: 'Kept', hint: 'Paid as promised (last 30 days).' },
]

function daysBetween(fromISO: string, toISO: string): number {
  const ms = Date.parse(toISO + 'T00:00:00Z') - Date.parse(fromISO + 'T00:00:00Z')
  return Math.round(ms / 86_400_000)
}

/** Today's date in India as YYYY-MM-DD. */
function todayIST(): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date())
}

function PromiseCard({ p, tab }: { p: PromiseRow; tab: PromiseTab }) {
  const late = tab === 'due' && p.pay_by ? daysBetween(p.pay_by, todayIST()) : 0
  return (
    <li>
      <Link
        to={`/customers/${p.customer_id}`}
        className="block rounded-xl border border-slate-200 bg-white px-3 py-2.5 shadow-sm hover:bg-slate-50 sm:px-4"
      >
        <div className="flex items-start justify-between gap-2">
          <p className="min-w-0 flex-1 truncate text-sm font-semibold text-slate-900">
            {p.customer_name}
          </p>
          <p className="shrink-0 text-sm font-bold text-slate-900">
            {p.amount ? formatINR(p.amount) : 'No amount'}
          </p>
        </div>
        <p className="mt-0.5 text-xs text-slate-600">
          Pay by {formatDay(p.pay_by)}
          {tab === 'due' && (
            <span className={late > 0 ? 'font-semibold text-red-700' : 'text-amber-700'}>
              {late > 0 ? ` · ${late} day${late !== 1 ? 's' : ''} late` : ' · today'}
            </span>
          )}
        </p>
        <p className="text-[11px] text-slate-400">
          Promised on {formatDay(p.promised_on)}
          {p.by ? ` to ${p.by}` : ''}
        </p>
      </Link>
    </li>
  )
}

// Promises made on calls: due, broken and kept (features 4, 11).
export function Promises() {
  const [params, setParams] = useSearchParams()
  const raw = params.get('tab')
  const tab: PromiseTab = raw === 'broken' || raw === 'kept' ? raw : 'due'
  const [rows, setRows] = useState<PromiseRow[] | null>(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    let alive = true
    setRows(null)
    setError(false)
    fetchPromises(tab)
      .then((r) => alive && setRows(r))
      .catch(() => alive && setError(true))
    return () => {
      alive = false
    }
  }, [tab])

  const current = TABS.find((t) => t.key === tab) ?? TABS[0]
  const total = rows?.reduce((sum, r) => sum + (r.amount ?? 0), 0) ?? 0

  return (
    <div>
      <h1 className="text-2xl font-semibold text-slate-900">Promises</h1>

      <div className="mt-3 flex gap-1 rounded-lg bg-slate-100 p-1" role="tablist">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={t.key === tab}
            onClick={() => setParams(t.key === 'due' ? {} : { tab: t.key }, { replace: true })}
            className={`flex-1 rounded-md px-3 py-1.5 text-sm font-medium ${
              t.key === tab ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>
      <p className="mt-2 text-xs text-slate-500">{current.hint}</p>

      {error ? (
        <p className="mt-4 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">
          Could not load promises. Reload the page to try again.
        </p>
      ) : rows === null ? (
        <p className="mt-4 text-sm text-slate-500">Loading…</p>
      ) : rows.length === 0 ? (
        <p className="mt-4 rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
          No {current.label.toLowerCase()} promises.
        </p>
      ) : (
        <>
          <p className="mt-3 text-xs text-slate-500">
            {rows.length} promise{rows.length !== 1 ? 's' : ''}
            {total > 0 ? ` · ${formatINR(total)}` : ''}
          </p>
          <ul className="mt-2 space-y-2">
            {rows.map((p) => (
              <PromiseCard key={p.id} p={p} tab={tab} />
            ))}
          </ul>
        </>
      )}
    </div>
  )
}
