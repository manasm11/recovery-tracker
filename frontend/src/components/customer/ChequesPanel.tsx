import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { api } from '../../lib/api'
import { ChequeList } from '../calls/ChequeList'
import type { ChequeRow } from '../../lib/calls'
import { inDays } from '../../lib/calls'
import type { CustomerWithReminders } from '../../lib/types'

const input =
  'w-full rounded-md border border-slate-300 px-3 py-2 text-sm outline-none focus:border-slate-900 focus:ring-1 focus:ring-slate-900'

// Post-dated cheques (feature 8).
export function ChequesPanel({ customer }: { customer: CustomerWithReminders; onChanged: () => void }) {
  const [cheques, setCheques] = useState<ChequeRow[]>([])
  const [open, setOpen] = useState(false)
  const [no, setNo] = useState('')
  const [bank, setBank] = useState('')
  const [amount, setAmount] = useState('')
  const [date, setDate] = useState(inDays(0))
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const load = useCallback(async () => {
    try {
      const { data } = await api.get<ChequeRow[]>(`/api/customers/${customer.id}/cheques`)
      setCheques(data)
    } catch {
      setCheques([])
    }
  }, [customer.id])

  useEffect(() => {
    load()
  }, [load])

  async function add(e: FormEvent) {
    e.preventDefault()
    setError(null)
    if (!amount || Number(amount) <= 0) {
      setError('Enter the cheque amount.')
      return
    }
    setSaving(true)
    try {
      await api.post(`/api/customers/${customer.id}/cheques`, {
        cheque_no: no.trim(),
        bank: bank.trim(),
        amount: Number(amount),
        cheque_date: date,
      })
      setNo('')
      setBank('')
      setAmount('')
      setOpen(false)
      await load()
    } catch {
      setError('Could not save the cheque.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="mt-8">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-base font-semibold text-slate-900">Post-dated cheques ({cheques.length})</h2>
        <button
          onClick={() => setOpen((v) => !v)}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700"
        >
          {open ? 'Close' : 'Add cheque'}
        </button>
      </div>
      {open && (
        <form onSubmit={add} className="mb-3 space-y-2 rounded-lg border border-slate-200 bg-white p-3">
          <div className="grid grid-cols-2 gap-2">
            <input value={no} onChange={(e) => setNo(e.target.value)} placeholder="Cheque no" className={input} />
            <input value={bank} onChange={(e) => setBank(e.target.value)} placeholder="Bank" className={input} />
            <input
              type="number"
              inputMode="decimal"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              placeholder="Amount ₹"
              className={input}
            />
            <input type="date" value={date} onChange={(e) => setDate(e.target.value)} className={input} />
          </div>
          {error && <p className="text-sm text-red-600">{error}</p>}
          <button
            type="submit"
            disabled={saving}
            className="w-full rounded-md bg-slate-900 px-4 py-3 text-sm font-medium text-white disabled:opacity-60"
          >
            {saving ? 'Saving…' : 'Save cheque'}
          </button>
        </form>
      )}
      {cheques.length === 0 ? (
        <p className="text-sm text-slate-500">No cheques noted.</p>
      ) : (
        <ChequeList cheques={cheques} onChanged={load} />
      )}
    </section>
  )
}
