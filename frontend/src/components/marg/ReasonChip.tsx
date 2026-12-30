import type { TodayGroup } from '../../lib/marg'

const GROUP_STYLE: Record<TodayGroup, string> = {
  1: 'bg-blue-100 text-blue-800 ring-blue-600/20',
  2: 'bg-red-100 text-red-700 ring-red-600/20',
  3: 'bg-amber-100 text-amber-800 ring-amber-600/20',
  4: 'bg-slate-100 text-slate-700 ring-slate-500/20',
}

/** Why a customer is on today's list. */
export function ReasonChip({ group, reason }: { group: TodayGroup; reason: string }) {
  return (
    <span
      className={`inline-flex max-w-full items-center truncate rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${GROUP_STYLE[group] ?? GROUP_STYLE[4]}`}
      title={reason}
    >
      {reason}
    </span>
  )
}
