import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import { formatDate } from '../lib/format'
import { useAuth } from '../auth/AuthContext'
import { OwnerAlerts } from '../components/today/OwnerAlerts'
import { ChequesDue } from '../components/today/ChequesDue'
import { TargetProgress } from '../components/today/TargetProgress'
import { ReasonChip } from '../components/marg/ReasonChip'
import { MargAsOf } from '../components/marg/MargAsOf'
import { fetchToday, formatINR, telHref, type TodayItem, type TodayGroup } from '../lib/marg'
import type { CallDetail, MyActivity, User } from '../lib/types'

function ActivityCard({
  activity,
  selectedDate,
  onSelectDate,
  label,
}: {
  activity: MyActivity
  selectedDate: string | null
  onSelectDate: (date: string) => void
  label: string
}) {
  const maxCount = Math.max(...activity.daily_counts.map((d) => d.count), 1)
  const todayEntry = activity.daily_counts[activity.daily_counts.length - 1]
  const weekDays = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

  return (
    <div className="mb-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-sm font-medium text-slate-500">{label}</p>
          <p className="mt-1 text-4xl font-bold text-slate-900">{activity.calls_today}</p>
        </div>
        {activity.calls_today >= 10 && (
          <span className="text-3xl" title="Great job!">🔥</span>
        )}
        {activity.calls_today >= 5 && activity.calls_today < 10 && (
          <span className="text-3xl" title="Keep going!">💪</span>
        )}
      </div>

      <div className="mt-5">
        <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
          Last 30 days — click a bar to see details
        </p>
        <div className="flex items-end gap-[3px]" style={{ height: 64 }}>
          {activity.daily_counts.map((d) => {
            const h = d.count > 0 ? Math.max((d.count / maxCount) * 56, 4) : 2
            const dayDate = new Date(d.date + 'T00:00:00')
            const dayName = weekDays[dayDate.getDay()]
            const isToday = d.date === todayEntry?.date
            const isSelected = d.date === selectedDate
            return (
              <div
                key={d.date}
                className="group relative flex-1 cursor-pointer"
                style={{ height: 64 }}
                onClick={() => onSelectDate(d.date)}
              >
                <div
                  className={`absolute bottom-0 w-full rounded-sm transition-colors ${
                    isSelected
                      ? 'bg-blue-500'
                      : isToday
                        ? 'bg-emerald-500'
                        : d.count > 0
                          ? 'bg-slate-300 hover:bg-slate-400'
                          : 'bg-slate-100 hover:bg-slate-200'
                  }`}
                  style={{ height: h }}
                />
                <div className="pointer-events-none absolute -top-7 left-1/2 z-10 hidden -translate-x-1/2 whitespace-nowrap rounded bg-slate-800 px-2 py-1 text-xs text-white group-hover:block">
                  {dayName} · {d.count} call{d.count !== 1 ? 's' : ''}
                </div>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}

function CallDetailsList({
  date,
  calls,
  loading,
  onClose,
}: {
  date: string
  calls: CallDetail[]
  loading: boolean
  onClose: () => void
}) {
  const formatted = formatDate(date)
  return (
    <div className="mb-6 rounded-xl border border-blue-200 bg-blue-50 p-5 shadow-sm">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-slate-900">
          Calls on {formatted} ({calls.length})
        </h3>
        <button
          onClick={onClose}
          className="text-xs font-medium text-slate-500 hover:text-slate-700"
        >
          Close
        </button>
      </div>
      {loading ? (
        <p className="text-sm text-slate-500">Loading…</p>
      ) : calls.length === 0 ? (
        <p className="text-sm text-slate-500">No calls on this day.</p>
      ) : (
        <ul className="space-y-2">
          {calls.map((c, i) => (
            <li key={i} className="flex items-start gap-3 rounded-lg bg-white px-4 py-3 shadow-sm">
              <div className="flex-1">
                <Link
                  to={`/customers/${c.customer_id}`}
                  className="text-sm font-medium text-slate-900 hover:underline"
                >
                  {c.customer_name}
                </Link>
                {c.notes && (
                  <p className="mt-0.5 text-xs text-slate-500">{c.notes}</p>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

const GROUP_TITLES: Record<TodayGroup, string> = {
  1: 'Promised to pay',
  2: 'Promise broken',
  3: 'Call date due',
  4: 'Overdue in Marg',
}

function TodayCard({ c }: { c: TodayItem }) {
  const tel = telHref(c.phone)
  const overdue = c.overdue_amount ?? 0
  return (
    <li className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm sm:p-4">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <Link
            to={`/customers/${c.id}`}
            className="block truncate text-sm font-semibold text-slate-900 hover:underline"
          >
            {c.name}
          </Link>
          <div className="mt-1 flex flex-wrap items-center gap-1.5">
            <ReasonChip group={c.group} reason={c.reason} />
            {c.monopoly_flag && (
              <span
                className="inline-flex items-center rounded-full bg-purple-100 px-2 py-0.5 text-xs font-semibold text-purple-700"
                title="Ask for order"
              >
                Order
              </span>
            )}
          </div>
        </div>
        <div className="shrink-0 text-right">
          {overdue > 0 ? (
            <>
              <p className="text-sm font-bold text-red-700">{formatINR(overdue)}</p>
              <p className="text-[11px] text-slate-500">
                overdue{c.oldest_due_days != null ? ` · oldest ${c.oldest_due_days} days` : ''}
              </p>
            </>
          ) : null}
          {c.balance != null && (
            <p className="text-xs text-slate-600">Balance {formatINR(c.balance)}</p>
          )}
        </div>
      </div>

      {c.last_notes && (
        <p className="mt-2 truncate text-xs text-slate-500" title={c.last_notes}>
          Last: {c.last_notes}
        </p>
      )}

      <div className="mt-3 flex items-center gap-2">
        {tel ? (
          <a
            href={tel}
            className="inline-flex min-w-0 flex-1 items-center justify-center truncate rounded-md border border-emerald-600 px-3 py-2 text-sm font-medium text-emerald-700 hover:bg-emerald-50"
          >
            Call {c.phone}
          </a>
        ) : (
          <span className="flex-1 text-xs text-slate-400">No phone</span>
        )}
        <Link
          to={`/customers/${c.id}`}
          className="whitespace-nowrap rounded-md bg-slate-900 px-3 py-2 text-sm font-medium text-white hover:bg-slate-800"
        >
          Log call
        </Link>
      </div>
    </li>
  )
}

function TodayList({ items }: { items: TodayItem[] }) {
  // Consecutive runs of one group (the API returns them in group order).
  const sections: { group: TodayGroup; items: TodayItem[] }[] = []
  for (const c of items) {
    const last = sections[sections.length - 1]
    if (last && last.group === c.group) last.items.push(c)
    else sections.push({ group: c.group, items: [c] })
  }
  return (
    <div className="space-y-4">
      {sections.map((sec, i) => (
        <section key={`${sec.group}-${i}`}>
          <h2 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-400">
            {GROUP_TITLES[sec.group] ?? ''} · {sec.items.length}
          </h2>
          <ul className="space-y-2">
            {sec.items.map((c) => (
              <TodayCard key={c.id} c={c} />
            ))}
          </ul>
        </section>
      ))}
    </div>
  )
}

export function Today() {
  const { user: currentUser } = useAuth()
  const isAdmin = currentUser?.role === 'admin'

  const [items, setItems] = useState<TodayItem[]>([])
  const [listLoading, setListLoading] = useState(false)
  const [listError, setListError] = useState<string | null>(null)
  const [activity, setActivity] = useState<MyActivity | null>(null)
  const [loading, setLoading] = useState(true)
  const [selectedDate, setSelectedDate] = useState<string | null>(null)
  const [callDetails, setCallDetails] = useState<CallDetail[]>([])
  const [detailsLoading, setDetailsLoading] = useState(false)

  const [users, setUsers] = useState<User[]>([])
  const [viewingUserId, setViewingUserId] = useState<number | null>(null)

  function loadList(userId: number | null) {
    setListLoading(true)
    setListError(null)
    return fetchToday(userId)
      .then(setItems)
      .catch(() => setListError('Could not load the list. Reload the page to try again.'))
      .finally(() => setListLoading(false))
  }

  useEffect(() => {
    const promises: Promise<unknown>[] = [
      loadList(null),
      api.get<MyActivity>('/api/dashboard/my-activity').then((res) => setActivity(res.data)),
    ]
    if (isAdmin) {
      promises.push(
        api.get<User[]>('/api/dashboard/users').then((res) => setUsers(res.data)),
      )
    }
    Promise.allSettled(promises).finally(() => setLoading(false))
  }, [isAdmin])

  function loadActivity(userId: number | null) {
    setActivity(null)
    setSelectedDate(null)
    setCallDetails([])
    const params = userId ? { user_id: userId } : {}
    api
      .get<MyActivity>('/api/dashboard/my-activity', { params })
      .then((res) => setActivity(res.data))
  }

  function handleUserChange(e: React.ChangeEvent<HTMLSelectElement>) {
    const val = e.target.value
    const uid = val === '' ? null : Number(val)
    setViewingUserId(uid)
    loadActivity(uid)
    loadList(uid)
  }

  function handleSelectDate(date: string) {
    if (selectedDate === date) {
      setSelectedDate(null)
      setCallDetails([])
      return
    }
    setSelectedDate(date)
    setDetailsLoading(true)
    const params: Record<string, string | number> = { target_date: date }
    if (viewingUserId) params.user_id = viewingUserId
    api
      .get<CallDetail[]>('/api/dashboard/calls-on-date', { params })
      .then((res) => setCallDetails(res.data))
      .finally(() => setDetailsLoading(false))
  }

  const viewingUserName = viewingUserId
    ? users.find((u) => u.id === viewingUserId)?.username
    : null
  const activityLabel = viewingUserName
    ? `Calls made today by ${viewingUserName}`
    : 'Calls made today'

  return (
    <div>
      <div className="mb-5">
        <h1 className="text-2xl font-semibold text-slate-900">Who to call today</h1>
        <p className="mt-1 text-sm text-slate-500">
          Promises first, then broken promises, call dates and overdue bills.
        </p>
        <MargAsOf className="mt-1" />
      </div>

      <OwnerAlerts />
      <TargetProgress />
      <ChequesDue />

      {loading ? (
        <p className="text-sm text-slate-500">Loading…</p>
      ) : (
        <>
          {isAdmin && users.length > 0 && (
            <div className="mb-4 flex flex-wrap items-center gap-2">
              <label className="text-sm font-medium text-slate-600">View for:</label>
              <select
                value={viewingUserId ?? ''}
                onChange={handleUserChange}
                className="min-w-0 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 shadow-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
              >
                <option value="">Me (all customers)</option>
                {users.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.username} ({u.role})
                  </option>
                ))}
              </select>
            </div>
          )}

          {activity && (
            <ActivityCard
              activity={activity}
              selectedDate={selectedDate}
              onSelectDate={handleSelectDate}
              label={activityLabel}
            />
          )}

          {selectedDate && (
            <CallDetailsList
              date={selectedDate}
              calls={callDetails}
              loading={detailsLoading}
              onClose={() => { setSelectedDate(null); setCallDetails([]) }}
            />
          )}

          {viewingUserName && (
            <p className="mb-2 text-sm text-slate-600">
              List for {viewingUserName}: their customers and unassigned ones.
            </p>
          )}

          {listError ? (
            <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{listError}</p>
          ) : listLoading && items.length === 0 ? (
            <p className="text-sm text-slate-500">Loading list…</p>
          ) : items.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center">
              <p className="text-base font-medium text-slate-700">All caught up! 🎉</p>
              <p className="mt-1 text-sm text-slate-500">
                Nobody needs a call today. Check the{' '}
                <Link to="/customers" className="font-medium text-slate-900 underline">
                  customers
                </Link>{' '}
                list to add follow-ups.
              </p>
            </div>
          ) : (
            <div className={listLoading ? 'opacity-60' : ''}>
              <p className="mb-2 text-xs text-slate-500">
                {items.length} customer{items.length !== 1 ? 's' : ''}
              </p>
              <TodayList items={items} />
            </div>
          )}
        </>
      )}
    </div>
  )
}
