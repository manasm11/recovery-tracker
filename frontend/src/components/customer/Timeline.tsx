import { useEffect, useState } from 'react'
import type { CustomerWithReminders, TimelineItem } from '../../lib/types'
import { TIMELINE_LABELS, fetchTimeline, formatISTDateTime, formatISTDay } from '../../lib/marg'

const FIRST_PAGE = 30
const ALL = 500
const DAY_ONLY = new Set(['receipt', 'sale']) // stored at midnight: the time means nothing
const LONG_TEXT = new Set(['whatsapp_in', 'whatsapp_out'])
const TRUNCATE_AT = 120

function TimelineRow({ item }: { item: TimelineItem }) {
  const [open, setOpen] = useState(false)
  const cfg = TIMELINE_LABELS[item.kind] ?? { label: item.kind, className: 'bg-slate-100 text-slate-700' }
  const long = LONG_TEXT.has(item.kind) && item.summary.length > TRUNCATE_AT
  const text = long && !open ? item.summary.slice(0, TRUNCATE_AT).trimEnd() + '…' : item.summary
  return (
    <li className="flex gap-2 py-2">
      <span
        className={`mt-0.5 inline-flex h-5 w-20 shrink-0 items-center justify-center rounded-full text-[11px] font-medium ${cfg.className}`}
      >
        {cfg.label}
      </span>
      <div className="min-w-0 flex-1">
        <p className="break-words text-sm text-slate-800">
          {text || '—'}
          {long && (
            <button
              type="button"
              onClick={() => setOpen(!open)}
              className="ml-1 text-xs font-medium text-blue-700 hover:underline"
            >
              {open ? 'less' : 'more'}
            </button>
          )}
        </p>
        <p className="text-[11px] text-slate-400">
          {DAY_ONLY.has(item.kind) ? formatISTDay(item.ts) : formatISTDateTime(item.ts)}
          {item.by ? ` · ${item.by}` : ''}
        </p>
      </div>
    </li>
  )
}

// Calls, payments, bills, WhatsApp, missed calls, escalations and disputes, newest first (feature 11).
export function Timeline({ customer }: { customer: CustomerWithReminders; onChanged: () => void }) {
  const [items, setItems] = useState<TimelineItem[] | null>(null)
  const [limit, setLimit] = useState(FIRST_PAGE)
  const [error, setError] = useState(false)
  // Reload when a call is logged or the Marg data changes.
  const key = `${customer.reminders?.length ?? 0}|${customer.marg_synced_at ?? ''}|${customer.escalation_open}|${customer.dispute_open}`

  useEffect(() => {
    let alive = true
    setError(false)
    fetchTimeline(customer.id, limit)
      .then((rows) => alive && setItems(rows))
      .catch(() => alive && setError(true))
    return () => {
      alive = false
    }
  }, [customer.id, limit, key])

  return (
    <div className="mb-6 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
      <h2 className="text-base font-semibold text-slate-900">Timeline</h2>
      {error ? (
        <p className="mt-2 text-sm text-red-700">Could not load the timeline.</p>
      ) : items === null ? (
        <p className="mt-2 text-sm text-slate-500">Loading…</p>
      ) : items.length === 0 ? (
        <p className="mt-2 text-sm text-slate-500">Nothing yet.</p>
      ) : (
        <>
          <ul className="mt-1 divide-y divide-slate-100">
            {items.map((item, i) => (
              <TimelineRow key={`${item.kind}-${item.ts}-${i}`} item={item} />
            ))}
          </ul>
          {items.length >= limit && limit < ALL && (
            <button
              type="button"
              onClick={() => setLimit(ALL)}
              className="mt-2 text-sm font-medium text-blue-700 hover:underline"
            >
              Show older
            </button>
          )}
        </>
      )}
    </div>
  )
}
