import { useCallback, useEffect, useState } from 'react'
import type { CustomerWithReminders } from '../../lib/types'
import { useAuth } from '../../auth/AuthContext'
import { formatDate } from '../../lib/format'
import {
  DISPUTE_KINDS,
  ownerApi,
  rupees,
  type DisputeRow,
  type EscalationRow,
} from '../../lib/owner'
import { NoteModal } from '../owner/NoteModal'
import { DisputeModal } from '../owner/DisputeModal'

type ModalKind = 'escalate' | 'dispute' | 'handle' | 'return' | 'resolve' | 'hold' | null

const btn = 'rounded-lg border px-3 py-1.5 text-sm font-medium'

export function OwnerActions({
  customer,
  onChanged,
}: {
  customer: CustomerWithReminders
  onChanged: () => void
}) {
  const { user } = useAuth()
  const isAdmin = user?.role === 'admin'
  const [escs, setEscs] = useState<EscalationRow[]>([])
  const [disps, setDisps] = useState<DisputeRow[]>([])
  const [modal, setModal] = useState<ModalKind>(null)
  const [showHistory, setShowHistory] = useState(false)

  const loadHistory = useCallback(() => {
    ownerApi.customerEscalations(customer.id).then(setEscs).catch(() => setEscs([]))
    ownerApi.customerDisputes(customer.id).then(setDisps).catch(() => setDisps([]))
  }, [customer.id])

  useEffect(() => {
    loadHistory()
  }, [loadHistory, customer.escalation_open, customer.dispute_open, customer.on_hold])

  const changed = () => {
    loadHistory()
    onChanged()
  }

  const openEsc = escs.find((e) => e.status === 'open')
  const openDisps = disps.filter((d) => d.status === 'open')
  const history = escs.length + disps.length

  return (
    <div className="mb-4 space-y-2">
      {customer.on_hold && (
        <div className="rounded-lg bg-slate-900 px-3 py-2 text-sm font-semibold text-white">
          ON HOLD — no goods: {customer.hold_reason}
        </div>
      )}
      {(openEsc || customer.escalation_open) && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          With owner{openEsc ? ` since ${formatDate(openEsc.raised_at)}` : ''}
          {openEsc ? `: ${openEsc.reason}` : ''}
        </div>
      )}
      {openDisps.map((d) => (
        <div
          key={d.id}
          className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900"
        >
          Dispute open: {DISPUTE_KINDS[d.kind] ?? d.kind}
          {d.amount != null ? ` ${rupees(d.amount)}` : ''}
          {d.bill_no ? ` (bill ${d.bill_no})` : ''} — for {d.assigned_role === 'owner' ? 'Owner' : 'Accounts'}
          {d.notes ? `: ${d.notes}` : ''}
        </div>
      ))}

      <div className="flex flex-wrap gap-2">
        {!customer.escalation_open && (
          <button
            onClick={() => setModal('escalate')}
            className={`${btn} border-red-300 bg-white text-red-700`}
          >
            Escalate to owner
          </button>
        )}
        <button onClick={() => setModal('dispute')} className={`${btn} border-amber-300 bg-white text-amber-800`}>
          Raise dispute
        </button>
        {isAdmin && openEsc && (
          <>
            <button onClick={() => setModal('handle')} className={`${btn} border-emerald-600 bg-emerald-600 text-white`}>
              Handled
            </button>
            <button onClick={() => setModal('return')} className={`${btn} border-slate-300 bg-white text-slate-700`}>
              Send back
            </button>
          </>
        )}
        {isAdmin && openDisps.length > 0 && (
          <button onClick={() => setModal('resolve')} className={`${btn} border-emerald-600 bg-white text-emerald-700`}>
            Resolve dispute
          </button>
        )}
        {isAdmin &&
          (customer.on_hold ? (
            <button
              onClick={() => ownerApi.setHold(customer.id, false).then(changed)}
              className={`${btn} border-slate-300 bg-white text-slate-700`}
            >
              Release hold
            </button>
          ) : (
            <button onClick={() => setModal('hold')} className={`${btn} border-slate-800 bg-slate-800 text-white`}>
              Hold orders
            </button>
          ))}
      </div>

      {history > 0 && (
        <div>
          <button onClick={() => setShowHistory(!showHistory)} className="text-xs font-medium text-slate-500">
            {showHistory ? '▾' : '▸'} Owner history ({history})
          </button>
          {showHistory && (
            <ul className="mt-1 space-y-1 text-xs text-slate-600">
              {escs.map((e) => (
                <li key={`e${e.id}`} className="rounded border border-slate-200 bg-white px-2 py-1">
                  <b>Escalated</b> {formatDate(e.raised_at)} by {e.raised_by_name ?? '—'}: {e.reason}
                  <br />
                  {e.status === 'open'
                    ? 'Still with owner'
                    : `${e.status === 'handled' ? 'Handled' : 'Sent back'} ${formatDate(e.resolved_at)}${
                        e.resolution_note ? `: ${e.resolution_note}` : ''
                      }${e.next_date ? ` (call on ${formatDate(e.next_date)})` : ''}`}
                </li>
              ))}
              {disps.map((d) => (
                <li key={`d${d.id}`} className="rounded border border-slate-200 bg-white px-2 py-1">
                  <b>Dispute</b> {formatDate(d.raised_at)} — {DISPUTE_KINDS[d.kind] ?? d.kind}
                  {d.amount != null ? ` ${rupees(d.amount)}` : ''}: {d.notes}
                  <br />
                  {d.status === 'open'
                    ? 'Open'
                    : `Resolved ${formatDate(d.resolved_at)}${d.resolution ? `: ${d.resolution}` : ''}`}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {modal === 'escalate' && (
        <NoteModal
          title="Escalate to owner"
          label="Why can't you handle this customer?"
          submitLabel="Send to owner"
          maxLength={500}
          onSubmit={(note) => ownerApi.escalate(customer.id, note)}
          onClose={() => {
            setModal(null)
            changed()
          }}
        />
      )}
      {modal === 'handle' && openEsc && (
        <NoteModal
          title="Handled"
          label="What did you do / decide?"
          submitLabel="Mark handled"
          withDate
          onSubmit={(note, date) => ownerApi.handle(openEsc.id, note, date)}
          onClose={() => {
            setModal(null)
            changed()
          }}
        />
      )}
      {modal === 'return' && openEsc && (
        <NoteModal
          title="Send back to staff"
          label="Note for the staff"
          submitLabel="Send back"
          onSubmit={(note) => ownerApi.sendBack(openEsc.id, note)}
          onClose={() => {
            setModal(null)
            changed()
          }}
        />
      )}
      {modal === 'resolve' && openDisps[0] && (
        <NoteModal
          title="Resolve dispute"
          label="How was it resolved?"
          submitLabel="Resolve"
          onSubmit={(note) => ownerApi.resolveDispute(openDisps[openDisps.length - 1].id, note)}
          onClose={() => {
            setModal(null)
            changed()
          }}
        />
      )}
      {modal === 'hold' && (
        <NoteModal
          title="Hold orders"
          label="Reason (no more goods until paid)"
          submitLabel="Hold orders"
          onSubmit={(note) => ownerApi.setHold(customer.id, true, note)}
          onClose={() => {
            setModal(null)
            changed()
          }}
        />
      )}
      {modal === 'dispute' && (
        <DisputeModal customerId={customer.id} onDone={changed} onClose={() => setModal(null)} />
      )}
    </div>
  )
}
