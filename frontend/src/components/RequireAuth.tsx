import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from '../useAuth'
import { Spinner } from './ui'

/** Route guard: anyone without a valid session cookie is sent to sign in. */
export function RequireAuth() {
  const { user, isLoading } = useAuth()
  // The very first GET /auth/me hasn't resolved yet - render nothing definite
  // rather than bouncing to /login and immediately back once it does.
  if (isLoading) return <Spinner />
  if (!user) return <Navigate to="/login" replace />
  return <Outlet />
}
