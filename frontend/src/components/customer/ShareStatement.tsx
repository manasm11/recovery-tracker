import { useEffect, useState } from 'react'
import { api } from '../../lib/api'
import { waLink } from '../../lib/calls'
import type { Contact, CustomerWithReminders } from '../../lib/types'

// Statement PDF + WhatsApp share (feature 6).
export function ShareStatement({
  customer,
  onChanged,
}: {
  customer: CustomerWithReminders
  onChanged: () => void
}) {
  const [contacts, setContacts] = useState<Contact[]>([])
  const [phone, setPhone] = useState(customer.phone || '')
  const [connected, setConnected] = useState(false)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)

  useEffect(() => {
    api
      .get<Contact[]>(`/api/customers/${customer.id}/contacts`)
      .then((r) => {
        setContacts(r.data)
        setPhone((p) => p || r.data[0]?.phone || '')
      })
      .catch(() => {})
    api
      .get<{ connected: boolean }>('/api/whatsapp/status')
      .then((r) => setConnected(r.data.connected))
      .catch(() => {})
  }, [customer.id])

  const options = [
    ...(customer.phone ? [{ label: `${customer.name} · ${customer.phone}`, phone: customer.phone }] : []),
    ...contacts.map((c) => ({ label: `${c.contact_name || 'Contact'} · ${c.phone}`, phone: c.phone })),
  ]

  async function pdfBlob(): Promise<Blob> {
    const r = await api.get(`/api/customers/${customer.id}/statement.pdf`, { responseType: 'blob' })
    return r.data as Blob
  }

  async function download() {
    setBusy(true)
    setMsg(null)
    try {
      const url = URL.createObjectURL(await pdfBlob())
      const a = document.createElement('a')
      a.href = url
      a.download = `statement-${customer.name.replace(/[^a-z0-9]+/gi, '-').toLowerCase()}.pdf`
      a.click()
      setTimeout(() => URL.revokeObjectURL(url), 10000)
    } catch {
      setMsg('Could not make the PDF.')
    } finally {
      setBusy(false)
    }
  }

  async function shareText() {
    if (!phone.trim()) {
      setMsg('Choose a phone number first.')
      return
    }
    setBusy(true)
    setMsg(null)
    try {
      const { data } = await api.get<{ text: string }>(`/api/customers/${customer.id}/statement-text`)
      window.open(waLink(phone, data.text), '_blank')
    } catch {
      setMsg('Could not make the message.')
    } finally {
      setBusy(false)
    }
  }

  async function sendPdf() {
    if (!phone.trim()) {
      setMsg('Choose a phone number first.')
      return
    }
    setBusy(true)
    setMsg(null)
    try {
      await api.post(`/api/customers/${customer.id}/statement/send`, { phone })
      setMsg('Statement sent.')
      onChanged()
    } catch {
      setMsg('Could not send the PDF.')
    } finally {
      setBusy(false)
    }
  }

  const btn =
    'min-h-11 rounded-md border border-slate-300 bg-white px-4 text-sm font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-60'
  return (
    <section id="share-statement" className="mt-8 rounded-xl border border-slate-200 bg-white p-4">
      <h2 className="text-base font-semibold text-slate-900">Send statement</h2>
      <div className="mt-3 space-y-3">
        {options.length > 0 && (
          <select
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
          >
            {options.map((o, i) => (
              <option key={i} value={o.phone}>
                {o.label}
              </option>
            ))}
          </select>
        )}
        <div className="flex flex-wrap gap-2">
          <button disabled={busy} onClick={download} className={btn}>
            Download PDF
          </button>
          <button disabled={busy} onClick={shareText} className={btn}>
            Share on WhatsApp
          </button>
          {connected && (
            <button disabled={busy} onClick={sendPdf} className={btn}>
              Send PDF on WhatsApp
            </button>
          )}
        </div>
        {msg && <p className="text-sm text-slate-600">{msg}</p>}
      </div>
    </section>
  )
}
