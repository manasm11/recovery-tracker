import { useState, type FormEvent } from 'react'
import { api } from '../../lib/api'
import { dmy, inDays, OUTCOME_LABELS, QUICK_OUTCOMES } from '../../lib/calls'
import type { Outcome } from '../../lib/types'

const input =
  'w-full rounded-md border border-slate-300 px-3 py-2 text-sm outline-none focus:border-slate-900 focus:ring-1 focus:ring-slate-900'

const DISPUTE_KINDS = [
  { value: 'rate_difference', label: 'Rate difference' },
  { value: 'breakage_expiry', label: 'Breakage / expiry' },
  { value: 'other', label: 'Other' },
]

function apiError(e: unknown, fallback: string): string {
  const detail = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

/** One-tap answer buttons + only the fields that answer needs. */
export function CallForm({ customerId, onSaved }: { customerId: number; onSaved: () => void }) {
  const [outcome, setOutcome] = useState<Outcome | null>(null)
  const [date, setDate] = useState('')
  const [amount, setAmount] = useState('')
  const [notes, setNotes] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [showDispute, setShowDispute] = useState(false)

  function pick(o: Outcome) {
    setOutcome(o)
    setError(null)
    setAmount('')
    setDate(o === 'will_pay' ? inDays(1) : '')
  }

  function reset() {
    setOutcome(null)
    setDate('')
    setAmount('')
    setNotes('')
  }

  async function save(e: FormEvent) {
    e.preventDefault()
    if (!outcome) return
    setError(null)
    if (outcome === 'will_pay' && !date) {
      setError('Pick the date the customer will pay.')
      return
    }
    setSaving(true)
    try {
      await api.post(`/api/customers/${customerId}/reminders`, {
        outcome,
        notes: notes.trim(),
        next_date: date || null,
        promise_amount: outcome === 'will_pay' && amount ? Number(amount) : null,
      })
      const done = outcome
      reset()
      onSaved()
      if (done === 'dispute') setShowDispute(true)
      if (done === 'send_ledger') {
        setTimeout(() => {
          document.getElementById('share-statement')?.scrollIntoView({ behavior: 'smooth' })
        }, 300)
      }
    } catch (err) {
      setError(apiError(err, 'Could not save. Please try again.'))
    } finally {
      setSaving(false)
    }
  }

  const needsDate = outcome === 'will_pay' || outcome === 'not_picking' || outcome === 'send_ledger'
  const dateRequired = outcome === 'will_pay'
  const dateHint: Partial<Record<Outcome, string>> = {
    not_picking: 'Call again on (default tomorrow)',
    send_ledger: 'Call again on (default tomorrow)',
  }

  return (
    <div>
      <div className="grid grid-cols-2 gap-2">
        {QUICK_OUTCOMES.map((o) => (
          <button
            key={o}
            type="button"
            onClick={() => pick(o)}
            className={`min-h-12 rounded-lg border px-2 py-3 text-sm font-medium ${
              outcome === o
                ? 'border-slate-900 bg-slate-900 text-white'
                : 'border-slate-300 bg-white text-slate-800 hover:bg-slate-50'
            }`}
          >
            {OUTCOME_LABELS[o]}
          </button>
        ))}
      </div>

      {outcome && (
        <form onSubmit={save} className="mt-4 space-y-3">
          {outcome === 'payment_done' && (
            <p className="text-sm text-slate-500">
              We will look for the payment in Marg in 3 days.
            </p>
          )}
          {needsDate && (
            <div>
              <label className="mb-1 block text-sm font-medium text-slate-700">
                {dateRequired ? 'Will pay on' : dateHint[outcome]}
              </label>
              <input
                type="date"
                value={date}
                min={inDays(dateRequired ? 0 : 1)}
                max={inDays(60)}
                onChange={(e) => setDate(e.target.value)}
                className={input}
              />
              <div className="mt-2 flex gap-2">
                {[1, 3, 7].map((n) => (
                  <button
                    key={n}
                    type="button"
                    onClick={() => setDate(inDays(n))}
                    className="rounded-full border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    +{n} day{n > 1 ? 's' : ''}
                  </button>
                ))}
              </div>
              {date && <p className="mt-1 text-xs text-slate-500">{dmy(date)}</p>}
            </div>
          )}
          {outcome === 'will_pay' && (
            <div>
              <label className="mb-1 block text-sm font-medium text-slate-700">
                Amount (optional)
              </label>
              <input
                type="number"
                inputMode="decimal"
                min="1"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                placeholder="₹"
                className={input}
              />
            </div>
          )}
          <div>
            <label className="mb-1 block text-sm font-medium text-slate-700">Note (optional)</label>
            <textarea
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              rows={2}
              className={input}
            />
          </div>
          {error && <p className="text-sm text-red-600">{error}</p>}
          <div className="flex gap-2">
            <button
              type="submit"
              disabled={saving}
              className="flex-1 rounded-md bg-slate-900 px-4 py-3 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-60"
            >
              {saving ? 'Saving…' : 'Save'}
            </button>
            <button
              type="button"
              onClick={reset}
              className="rounded-md border border-slate-300 px-4 py-3 text-sm text-slate-700"
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {showDispute && (
        <DisputeForm
          customerId={customerId}
          onClose={() => setShowDispute(false)}
          onSaved={() => {
            setShowDispute(false)
            onSaved()
          }}
        />
      )}
    </div>
  )
}

function DisputeForm({
  customerId,
  onClose,
  onSaved,
}: {
  customerId: number
  onClose: () => void
  onSaved: () => void
}) {
  const [kind, setKind] = useState('rate_difference')
  const [amount, setAmount] = useState('')
  const [billNo, setBillNo] = useState('')
  const [notes, setNotes] = useState('')
  const [assigned, setAssigned] = useState<'owner' | 'accounts'>('owner')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError(null)
    try {
      await api.post('/api/disputes', {
        customer_id: customerId,
        kind,
        amount: amount ? Number(amount) : null,
        bill_no: billNo.trim() || null,
        notes: notes.trim(),
        assigned_role: assigned,
      })
      onSaved()
    } catch (err) {
      setError(apiError(err, 'Could not raise the dispute. Tell the owner.'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <form
      onSubmit={submit}
      className="mt-4 space-y-3 rounded-lg border border-amber-300 bg-amber-50 p-3"
    >
      <p className="text-sm font-semibold text-slate-900">Raise the dispute</p>
      <select value={kind} onChange={(e) => setKind(e.target.value)} className={input}>
        {DISPUTE_KINDS.map((k) => (
          <option key={k.value} value={k.value}>
            {k.label}
          </option>
        ))}
      </select>
      <div className="grid grid-cols-2 gap-2">
        <input
          type="number"
          inputMode="decimal"
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
          placeholder="Amount ₹"
          className={input}
        />
        <input
          value={billNo}
          onChange={(e) => setBillNo(e.target.value)}
          placeholder="Bill no"
          className={input}
        />
      </div>
      <textarea
        value={notes}
        onChange={(e) => setNotes(e.target.value)}
        rows={2}
        placeholder="What is the problem?"
        className={input}
      />
      <select
        value={assigned}
        onChange={(e) => setAssigned(e.target.value as 'owner' | 'accounts')}
        className={input}
      >
        <option value="owner">Owner sorts it</option>
        <option value="accounts">Accounts sorts it</option>
      </select>
      {error && <p className="text-sm text-red-600">{error}</p>}
      <div className="flex gap-2">
        <button
          type="submit"
          disabled={saving}
          className="flex-1 rounded-md bg-slate-900 px-4 py-3 text-sm font-medium text-white disabled:opacity-60"
        >
          {saving ? 'Saving…' : 'Raise dispute'}
        </button>
        <button
          type="button"
          onClick={onClose}
          className="rounded-md border border-slate-300 px-4 py-3 text-sm text-slate-700"
        >
          Skip
        </button>
      </div>
    </form>
  )
}
