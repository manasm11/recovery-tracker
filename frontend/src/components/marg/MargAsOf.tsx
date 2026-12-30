import { useEffect, useState } from 'react'
import { fetchSyncStatus, formatISTDateTime, type SyncStatus } from '../../lib/marg'

/** "Marg data as of <time>" from the last successful sync. */
export function MargAsOf({ className = '' }: { className?: string }) {
  const [status, setStatus] = useState<SyncStatus | null | undefined>(undefined)

  useEffect(() => {
    let alive = true
    fetchSyncStatus()
      .then((s) => alive && setStatus(s))
      .catch(() => alive && setStatus(null))
    return () => {
      alive = false
    }
  }, [])

  if (status === undefined) return null
  return (
    <p className={`text-xs text-slate-500 ${className}`}>
      {status
        ? `Marg data as of ${formatISTDateTime(status.finished_at)}`
        : 'No Marg data yet'}
    </p>
  )
}
