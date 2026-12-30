import { useCallback, useEffect, useState } from 'react'
import { AreasTable } from '../components/team/AreasTable'
import { PersonCards } from '../components/team/PersonCards'
import { Targets } from '../components/team/Targets'
import {
  getAreas,
  getDashboard,
  getUsers,
  type AreaRow,
  type DashboardRow,
  type TeamUser,
} from '../lib/team'

export function Team() {
  const [areas, setAreas] = useState<AreaRow[]>([])
  const [rows, setRows] = useState<DashboardRow[]>([])
  const [users, setUsers] = useState<TeamUser[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)

  const load = useCallback(async () => {
    try {
      const [a, d, u] = await Promise.all([getAreas(), getDashboard(), getUsers()])
      setAreas(a)
      setRows(d)
      setUsers(u)
      setError(false)
    } catch {
      setError(true)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  return (
    <div>
      <h1 className="mb-4 text-2xl font-semibold text-slate-900">Team</h1>
      {loading ? (
        <p className="text-sm text-slate-500">Loading…</p>
      ) : error ? (
        <p className="text-sm text-red-600">Could not load team data.</p>
      ) : (
        <>
          <PersonCards rows={rows} />
          <div className="h-8" />
          <Targets rows={rows} />
          <AreasTable areas={areas} users={users} onChanged={load} />
        </>
      )}
    </div>
  )
}
