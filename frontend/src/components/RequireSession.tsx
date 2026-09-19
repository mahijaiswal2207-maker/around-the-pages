import { Navigate, Outlet } from 'react-router-dom'
import { useSession } from '../useSession'

/** Route guard: anyone without a saved identity is sent to the join screen. */
export function RequireSession() {
  const { session } = useSession()
  if (!session) return <Navigate to="/join" replace />
  return <Outlet />
}
