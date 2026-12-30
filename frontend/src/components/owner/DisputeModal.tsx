import { useState } from 'react'
import { Modal, inputCls, labelCls } from './Modal'
import { DISPUTE_KINDS, errorText, ownerApi } from '../../lib/owner'

export function DisputeModal({
  customerId,
  onDone,
  onClose,
}: {
  customerId: number
  onDone: () => void
  onClose: () => void
}) {
  const [kind, setKind] = useState('rate_difference')
  const [amount, setAmount] = useState('')
  const [billNo, setBillNo] = useState('')
  const [notes, setNotes] = useState('')
  const [role, setRole] = useState('owner')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const submit = async () => {
    if (!notes.trim()) {
      setError('Please write what the problem is')
      return
    }
    setBusy(true)
    setError('')
    try {
      await ownerApi.raiseDispute({
        customer_id: customerId,
        kind,
        amount: amount ? Number(amount) : null,
        bill_no: billNo.trim() || null,
        notes: notes.trim(),
        assigned_role: role,
      })
      onDone()
      onClose()
    } catch (err) {
      setError(errorText(err))
      setBusy(false)
    }
  }

  return (
    <Modal title="Raise dispute" onClose={onClose}>
      <div className="space-y-3">
        <label className={labelCls}>
          Type
          <select className={inputCls} value={kind} onChange={(e) => setKind(e.target.value)}>
            {Object.entries(DISPUTE_KINDS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <div className="grid grid-cols-2 gap-2">
          <label className={labelCls}>
            Amount (₹)
            <input
              type="number"
              inputMode="decimal"
              className={inputCls}
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
            />
          </label>
          <label className={labelCls}>
            Bill no
            <input className={inputCls} value={billNo} onChange={(e) => setBillNo(e.target.value)} />
          </label>
        </div>
        <label className={labelCls}>
          What is the problem
          <textarea className={inputCls} rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} />
        </label>
        <label className={labelCls}>
          Send to
          <select className={inputCls} value={role} onChange={(e) => setRole(e.target.value)}>
            <option value="owner">Owner</option>
            <option value="accounts">Accounts (Marg correction)</option>
          </select>
        </label>
      </div>
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
      <div className="mt-4 flex gap-2">
        <button
          onClick={submit}
          disabled={busy}
          className="flex-1 rounded-lg bg-amber-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          Raise dispute
        </button>
        <button onClick={onClose} className="rounded-lg border border-slate-300 px-4 py-2 text-sm">
          Cancel
        </button>
      </div>
    </Modal>
  )
}
