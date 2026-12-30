import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth/AuthContext'
import { Layout } from './components/Layout'
import { Login } from './pages/Login'
import { Today } from './pages/Today'
import { Customers } from './pages/Customers'
import { CustomerDetail } from './pages/CustomerDetail'
import { Dashboard } from './pages/Dashboard'
import { ImportCustomers } from './pages/ImportCustomers'
import { DeletedCustomers } from './pages/DeletedCustomers'
import { WhatsAppSetup } from './pages/WhatsAppSetup'
import { Owner } from './pages/Owner'
import { Promises } from './pages/Promises'
import { Cheques } from './pages/Cheques'
import { Team } from './pages/Team'
import type { JSX } from 'react'

function RequireAuth({ children }: { children: JSX.Element }) {
  const { user, loading } = useAuth()
  if (loading)
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-500">
        Loading…
      </div>
    )
  if (!user) return <Navigate to="/login" replace />
  return children
}

function RequireAdmin({ children }: { children: JSX.Element }) {
  const { user } = useAuth()
  if (user?.role !== 'admin') return <Navigate to="/" replace />
  return children
}

export default function App() {
  const { user } = useAuth()

  return (
    <Routes>
      <Route path="/login" element={user ? <Navigate to="/" replace /> : <Login />} />
      <Route
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      >
        <Route path="/" element={<Today />} />
        <Route path="/customers" element={<Customers />} />
        <Route path="/customers/deleted" element={<DeletedCustomers />} />
        <Route path="/customers/:id" element={<CustomerDetail />} />
        <Route path="/import" element={<ImportCustomers />} />
        <Route path="/whatsapp" element={<WhatsAppSetup />} />
        <Route path="/promises" element={<Promises />} />
        <Route path="/cheques" element={<Cheques />} />
        <Route path="/owner" element={<Owner />} />
        <Route
          path="/team"
          element={
            <RequireAdmin>
              <Team />
            </RequireAdmin>
          }
        />
        <Route
          path="/dashboard"
          element={
            <RequireAdmin>
              <Dashboard />
            </RequireAdmin>
          }
        />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
