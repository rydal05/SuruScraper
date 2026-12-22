import { Navigate, Outlet } from 'react-router-dom'
import { authHome, useSession } from '../lib/session'

export default function RequireAuth() {
  const { loading, user, accountExists } = useSession()
  if (loading) return null
  if (!user) return <Navigate to={authHome(accountExists)} replace />
  return <Outlet />
}
