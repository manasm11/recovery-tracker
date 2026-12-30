import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { formatDate, formatDateTime } from '../lib/format'
import {
  DISPUTE_KINDS,
  ownerApi,
  rupees,
  type DisputeRow,
  type EscalationRow,
  type HoldRow,
} from '../lib/owner'
import type { AlertItem } from '../lib/types'
import { NoteModal } from '../components/owner/NoteModal'

type Tab = 'escalated' | 'disputes' | 'holds' | 'alerts'

const card = 'rounded-xl border border-slate-200 bg-white p-3 shadow-sm'
const smallBtn = 'rounded-lg border px-3 py-1.5 text-sm font-medium'

function CustomerLink({ id, name }: { id: number; name?: string | null }) {
  return (
    <Link to={`/customers/${id}`} className="font-semibold text-blue-700">
      {name ?? `Customer ${id}`}
    </Link>
  )
}

function Escalated({ isAdmin }: { isAdmin: boolean }) {
  const [rows, setRows] = useState<EscalationRow[]>([])
  const [recent, setRecent] = useState<EscalationRow[]>([])
  const [modal, setModal] = useState<{ kind: 'handle' | 'return'; row: EscalationRow } | null>(null)

  const load = useCallback(() => {
    ownerApi.escalations('open').then(setRows)
    if (!isAdmin) {
      ownerApi.escalations('returned').then((all) => {
        const cutoff = Date.now() - 7 * 86400000
        setRecent(all.filter((e) => e.resolved_at && new Date(e.resolved_at + 'Z').getTime() > cutoff))
      })
    }
  }, [isAdmin])

  useEffect(load, [load])

  return (
    <div className="space-y-2">
      {rows.length === 0 && recent.length === 0 && (
        <p className="text-sm text-slate-500">{isAdmin ? 'Nothing escalated.' : 'You have nothing with the owner.'}</p>
      )}
      {rows.map((e) => (
        <div key={e.id} className={card}>
          <div className="flex items-start justify-between gap-2">
            <CustomerLink id={e.customer_id} name={e.customer_name} />
            <span className="text-sm text-slate-600">{rupees(e.balance)}</span>
          </div>
          <p className="mt-1 text-sm text-slate-800">{e.reason}</p>
          <p className="mt-1 text-xs text-slate-500">
            {e.raised_by_name ?? '—'} · {formatDateTime(e.raised_at)}
            {e.overdue_amount ? ` · overdue ${rupees(e.overdue_amount)}` : ''}
          </p>
          {isAdmin && (
            <div className="mt-2 flex gap-2">
              <button
                onClick={() => setModal({ kind: 'handle', row: e })}
                className={`${smallBtn} border-emerald-600 bg-emerald-600 text-white`}
              >
                Handled
              </button>
              <button
                onClick={() => setModal({ kind: 'return', row: e })}
                className={`${smallBtn} border-slate-300 bg-white text-slate-700`}
              >
                Send back
              </button>
            </div>
          )}
        </div>
      ))}
      {recent.length > 0 && (
        <>
          <h3 className="pt-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
            Sent back to you (last 7 days)
          </h3>
          {recent.map((e) => (
            <div key={e.id} className={`${card} border-amber-200 bg-amber-50`}>
              <CustomerLink id={e.customer_id} name={e.customer_name} />
              <p className="mt-1 text-sm text-slate-800">Owner: {e.resolution_note}</p>
              <p className="mt-1 text-xs text-slate-500">{formatDate(e.resolved_at)}</p>
            </div>
          ))}
        </>
      )}
      {modal?.kind === 'handle' && (
        <NoteModal
          title="Handled"
          label="What did you do / decide?"
          submitLabel="Mark handled"
          withDate
          onSubmit={(note, date) => ownerApi.handle(modal.row.id, note, date)}
          onClose={() => {
            setModal(null)
            load()
          }}
        />
      )}
      {modal?.kind === 'return' && (
        <NoteModal
          title="Send back to staff"
          label="Note for the staff"
          submitLabel="Send back"
          onSubmit={(note) => ownerApi.sendBack(modal.row.id, note)}
          onClose={() => {
            setModal(null)
            load()
          }}
        />
      )}
    </div>
  )
}

function Disputes({ isAdmin }: { isAdmin: boolean }) {
  const [rows, setRows] = useState<DisputeRow[]>([])
  const [role, setRole] = useState('')
  const [resolving, setResolving] = useState<DisputeRow | null>(null)

  const load = useCallback(() => {
    ownerApi.disputes('open', role).then(setRows)
  }, [role])
  useEffect(load, [load])

  return (
    <div className="space-y-2">
      <div className="flex gap-2">
        {[
          ['', 'All'],
          ['owner', 'Owner'],
          ['accounts', 'Accounts'],
        ].map(([v, l]) => (
          <button
            key={v}
            onClick={() => setRole(v)}
            className={`${smallBtn} ${role === v ? 'border-blue-600 bg-blue-600 text-white' : 'border-slate-300 bg-white text-slate-700'}`}
          >
            {l}
          </button>
        ))}
      </div>
      {rows.length === 0 && <p className="text-sm text-slate-500">No open disputes.</p>}
      {rows.map((d) => (
        <div key={d.id} className={card}>
          <div className="flex items-start justify-between gap-2">
            <CustomerLink id={d.customer_id} name={d.customer_name} />
            <span className="text-sm text-slate-600">{rupees(d.amount)}</span>
          </div>
          <p className="mt-1 text-sm text-slate-800">
            <b>{DISPUTE_KINDS[d.kind] ?? d.kind}</b>
            {d.bill_no ? ` · bill ${d.bill_no}` : ''} — {d.notes}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            For {d.assigned_role === 'owner' ? 'Owner' : 'Accounts'} · {d.raised_by_name ?? '—'} ·{' '}
            {formatDate(d.raised_at)}
          </p>
          {isAdmin && (
            <button
              onClick={() => setResolving(d)}
              className={`${smallBtn} mt-2 border-emerald-600 bg-emerald-600 text-white`}
            >
              Resolve
            </button>
          )}
        </div>
      ))}
      {resolving && (
        <NoteModal
          title="Resolve dispute"
          label="How was it resolved?"
          submitLabel="Resolve"
          onSubmit={(note) => ownerApi.resolveDispute(resolving.id, note)}
          onClose={() => {
            setResolving(null)
            load()
          }}
        />
      )}
    </div>
  )
}

function Holds() {
  const [rows, setRows] = useState<HoldRow[]>([])
  useEffect(() => {
    ownerApi.holds().then(setRows)
  }, [])
  return (
    <div className="space-y-2">
      {rows.length === 0 && <p className="text-sm text-slate-500">No customer is on hold.</p>}
      {rows.map((h) => (
        <div key={h.customer_id} className={`${card} border-slate-800`}>
          <div className="flex items-start justify-between gap-2">
            <CustomerLink id={h.customer_id} name={h.customer_name} />
            <span className="text-sm text-slate-600">{rupees(h.balance)}</span>
          </div>
          <p className="mt-1 text-sm text-slate-800">{h.reason}</p>
          <p className="mt-1 text-xs text-slate-500">
            Since {formatDate(h.since)} · by {h.set_by_name ?? '—'}
            {h.overdue_amount ? ` · overdue ${rupees(h.overdue_amount)}` : ''}
          </p>
        </div>
      ))}
    </div>
  )
}

function Alerts({ onChange }: { onChange: () => void }) {
  const [rows, setRows] = useState<AlertItem[]>([])
  const load = useCallback(() => {
    ownerApi.alerts(true).then(setRows)
  }, [])
  useEffect(load, [load])
  const done = () => {
    load()
    onChange()
  }
  return (
    <div className="space-y-2">
      {rows.length > 1 && (
        <button
          onClick={() => ownerApi.seenAll().then(done)}
          className={`${smallBtn} border-slate-300 bg-white text-slate-700`}
        >
          Mark all seen
        </button>
      )}
      {rows.length === 0 && <p className="text-sm text-slate-500">No new alerts.</p>}
      {rows.map((a) => (
        <div key={a.id} className={`${card} border-red-200`}>
          <p className="text-sm text-slate-800">{a.message}</p>
          <p className="mt-1 text-xs text-slate-500">
            {a.customer_id && <CustomerLink id={a.customer_id} name={a.customer_name} />}
            {a.customer_id ? ' · ' : ''}
            {formatDateTime(a.created_at)}
          </p>
          <button
            onClick={() => ownerApi.seen(a.id).then(done)}
            className={`${smallBtn} mt-2 border-slate-300 bg-white text-slate-700`}
          >
            Seen
          </button>
        </div>
      ))}
    </div>
  )
}

export function Owner() {
  const { user } = useAuth()
  const isAdmin = user?.role === 'admin'
  const [tab, setTab] = useState<Tab>('escalated')
  const [counts, setCounts] = useState({ e: 0, d: 0, h: 0, a: 0 })

  const loadCounts = useCallback(() => {
    ownerApi
      .summary()
      .then((s) =>
        setCounts({ e: s.open_escalations, d: s.open_disputes, h: s.on_hold, a: s.unseen_alerts }),
      )
      .catch(() => undefined)
  }, [])
  useEffect(loadCounts, [loadCounts, tab])

  const tabs: [Tab, string, number][] = [
    ['escalated', isAdmin ? 'Escalated' : 'My escalations', counts.e],
    ['disputes', 'Disputes', counts.d],
    ['holds', 'Hold list', counts.h],
  ]
  if (isAdmin) tabs.push(['alerts', 'Alerts', counts.a])

  return (
    <div>
      <h1 className="mb-3 text-2xl font-semibold text-slate-900">{isAdmin ? 'Owner desk' : 'Escalated'}</h1>
      <div className="mb-4 flex gap-1 overflow-x-auto border-b border-slate-200">
        {tabs.map(([key, label, n]) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            className={`whitespace-nowrap px-3 py-2 text-sm font-medium ${
              tab === key ? 'border-b-2 border-blue-600 text-blue-700' : 'text-slate-500'
            }`}
          >
            {label}
            {n > 0 && <span className="ml-1 rounded-full bg-slate-200 px-1.5 text-xs text-slate-700">{n}</span>}
          </button>
        ))}
      </div>
      {tab === 'escalated' && <Escalated isAdmin={isAdmin} />}
      {tab === 'disputes' && <Disputes isAdmin={isAdmin} />}
      {tab === 'holds' && <Holds />}
      {tab === 'alerts' && isAdmin && <Alerts onChange={loadCounts} />}
    </div>
  )
}
