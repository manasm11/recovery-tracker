import { useState } from 'react'
import { Modal, inputCls, labelCls } from './Modal'
import { errorText } from '../../lib/owner'
import { todayISO } from '../../lib/format'

/** One small form: a note, optionally a next call date. Used for escalate, handle, send back, hold, resolve. */
export function NoteModal({
  title,
  label,
  submitLabel,
  required = true,
  withDate = false,
  maxLength,
  onSubmit,
  onClose,
}: {
  title: string
  label: string
  submitLabel: string
  required?: boolean
  withDate?: boolean
  maxLength?: number
  onSubmit: (note: string, date: string) => Promise<unknown>
  onClose: () => void
}) {
  const [note, setNote] = useState('')
  const [date, setDate] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const submit = async () => {
    if (required && !note.trim()) {
      setError('Please write something')
      return
    }
    setBusy(true)
    setError('')
    try {
      await onSubmit(note.trim(), date)
      onClose()
    } catch (err) {
      setError(errorText(err))
      setBusy(false)
    }
  }

  const tomorrow = new Date(new Date(todayISO() + 'T00:00:00').getTime() + 86400000)
    .toISOString()
    .slice(0, 10)

  return (
    <Modal title={title} onClose={onClose}>
      <label className={labelCls}>
        {label}
        <textarea
          className={inputCls}
          rows={3}
          maxLength={maxLength}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          autoFocus
        />
      </label>
      {withDate && (
        <label className={`${labelCls} mt-3`}>
          Call again on (optional)
          <input
            type="date"
            className={inputCls}
            min={tomorrow}
            value={date}
            onChange={(e) => setDate(e.target.value)}
          />
        </label>
      )}
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
      <div className="mt-4 flex gap-2">
        <button
          onClick={submit}
          disabled={busy}
          className="flex-1 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {submitLabel}
        </button>
        <button onClick={onClose} className="rounded-lg border border-slate-300 px-4 py-2 text-sm">
          Cancel
        </button>
      </div>
    </Modal>
  )
}
