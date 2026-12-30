import { format, parseISO } from 'date-fns'

export function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  try {
    return format(parseISO(value), 'dd MMM yyyy')
  } catch {
    return value
  }
}

/** Format a UTC ISO timestamp as IST (UTC+5:30), whatever the device's time zone. */
export function formatDateTime(value: string | null | undefined): string {
  if (!value) return '—'
  try {
    const isoStr = value.endsWith('Z') || value.includes('+') ? value : value + 'Z'
    const utc = parseISO(isoStr)
    // date-fns formats in the device's zone: shift by IST minus that zone's offset,
    // so a phone already on IST shifts by 0 (it used to add 5.5 h twice).
    const ist = new Date(utc.getTime() + (330 + utc.getTimezoneOffset()) * 60 * 1000)
    return format(ist, "dd MMM yyyy, hh:mm a") + ' IST'
  } catch {
    return value
  }
}

export function todayISO(): string {
  return format(new Date(), 'yyyy-MM-dd')
}
