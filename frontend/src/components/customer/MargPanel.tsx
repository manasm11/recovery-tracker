import { useEffect, useState } from 'react'
import type { CustomerWithReminders, Receipt } from '../../lib/types'
import { AgingBars } from '../marg/AgingBars'
import {
  fetchOpenBills,
  fetchReceipts,
  formatDay,
  formatINR,
  formatISTDateTime,
  type OpenBillRow,
} from '../../lib/marg'

function PaymentSinceCall({ receipts }: { receipts: Receipt[] }) {
  if (receipts.length === 0) return null
  const total = receipts.reduce((sum, r) => sum + r.amount, 0)
  const latest = receipts[0]
  return (
    <div className="mb-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
      <span className="font-semibold">Payment aaya since last call:</span>{' '}
      {receipts.length === 1
        ? `${formatINR(total)} on ${formatDay(latest.receipt_date)}`
        : `${formatINR(total)} in ${receipts.length} payments, latest on ${formatDay(latest.receipt_date)}`}
    </div>
  )
}

function OpenBillsTable({ bills }: { bills: OpenBillRow[] }) {
  if (bills.length === 0) {
    return <p className="mt-2 text-sm text-slate-500">No open bills in Marg.</p>
  }
  return (
    <div className="mt-2 overflow-x-auto rounded-lg border border-slate-200">
      <table className="min-w-full divide-y divide-slate-200 text-sm">
        <thead className="bg-slate-50 text-left text-[11px] font-semibold uppercase tracking-wide text-slate-500">
          <tr>
            <th className="px-2 py-1.5">Bill</th>
            <th className="px-2 py-1.5">Date</th>
            <th className="px-2 py-1.5 text-right">Days</th>
            <th className="px-2 py-1.5 text-right">Unpaid</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {bills.map((b) => (
            <tr key={b.id} className={b.overdue ? 'bg-red-50/60' : ''}>
              <td className="whitespace-nowrap px-2 py-1.5 font-medium text-slate-900">{b.bill_no}</td>
              <td className="whitespace-nowrap px-2 py-1.5 text-slate-600">{formatDay(b.bill_date)}</td>
              <td
                className={`px-2 py-1.5 text-right ${b.overdue ? 'font-semibold text-red-700' : 'text-slate-600'}`}
              >
                {b.age_days}
              </td>
              <td
                className={`whitespace-nowrap px-2 py-1.5 text-right ${b.balance < 0 ? 'text-emerald-700' : 'text-slate-900'}`}
                title={b.balance < 0 ? 'Credit not yet adjusted' : `Bill amount ${formatINR(b.amount)}`}
              >
                {formatINR(b.balance)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

// Marg data for one customer: overdue vs balance, aging, receipts, open bills (features 3, 4).
export function MargPanel({ customer }: { customer: CustomerWithReminders; onChanged: () => void }) {
  const [sinceCall, setSinceCall] = useState<Receipt[]>([])
  const [bills, setBills] = useState<OpenBillRow[] | null>(null)
  const [billsOpen, setBillsOpen] = useState(false)
  const [billsLoading, setBillsLoading] = useState(false)
  const linked = Boolean(customer.marg_code)
  // A new call changes what counts as "since the last call".
  const callsKey = customer.reminders?.length ?? 0

  useEffect(() => {
    if (!linked) return
    let alive = true
    fetchReceipts(customer.id, 20)
      .then((r) => alive && setSinceCall(r.since_last_call))
      .catch(() => alive && setSinceCall([]))
    return () => {
      alive = false
    }
  }, [customer.id, linked, callsKey])

  useEffect(() => {
    setBills(null)
    setBillsOpen(false)
  }, [customer.id, customer.marg_synced_at])

  function toggleBills() {
    const next = !billsOpen
    setBillsOpen(next)
    if (next && bills === null) {
      setBillsLoading(true)
      fetchOpenBills(customer.id)
        .then(setBills)
        .catch(() => setBills([]))
        .finally(() => setBillsLoading(false))
    }
  }

  if (!linked) {
    return (
      <div className="mb-6 rounded-xl border border-dashed border-slate-300 bg-white px-4 py-3 text-sm text-slate-500">
        Not linked to Marg
      </div>
    )
  }

  const overdue = customer.overdue_amount
  return (
    <div className="mb-6 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 className="text-base font-semibold text-slate-900">
          Marg <span className="text-xs font-normal text-slate-400">{customer.marg_code}</span>
        </h2>
        <p className="text-xs text-slate-500">
          Synced from Marg {formatISTDateTime(customer.marg_synced_at)}
        </p>
      </div>

      <PaymentSinceCall receipts={sinceCall} />

      <div className="mb-3 grid grid-cols-2 gap-3">
        <div className="rounded-lg bg-red-50 px-3 py-2">
          <p className="text-[11px] font-medium uppercase tracking-wide text-red-700">Overdue</p>
          <p className="text-lg font-bold text-red-700">{formatINR(overdue ?? 0)}</p>
          <p className="text-[11px] text-red-700/80">
            {customer.oldest_due_days != null
              ? `oldest ${customer.oldest_due_days} days`
              : 'nothing past credit days'}
          </p>
        </div>
        <div className="rounded-lg bg-slate-50 px-3 py-2">
          <p className="text-[11px] font-medium uppercase tracking-wide text-slate-500">Balance</p>
          <p className="text-lg font-bold text-slate-900">{formatINR(customer.balance ?? 0)}</p>
          <p className="text-[11px] text-slate-500">
            {customer.credit_days != null ? `credit ${customer.credit_days} days` : 'credit days not set'}
          </p>
        </div>
      </div>

      <AgingBars customer={customer} />

      <p className="mt-3 text-xs text-slate-600">
        Last receipt:{' '}
        {customer.last_receipt_date
          ? `${formatINR(customer.last_receipt_amount)} on ${formatDay(customer.last_receipt_date)}`
          : 'none in Marg'}
      </p>

      <button
        type="button"
        onClick={toggleBills}
        aria-expanded={billsOpen}
        className="mt-3 text-sm font-medium text-blue-700 hover:underline"
      >
        {billsOpen ? 'Hide open bills' : `Show open bills${bills ? ` (${bills.length})` : ''}`}
      </button>
      {billsOpen &&
        (billsLoading || bills === null ? (
          <p className="mt-2 text-sm text-slate-500">Loading…</p>
        ) : (
          <OpenBillsTable bills={bills} />
        ))}
    </div>
  )
}
