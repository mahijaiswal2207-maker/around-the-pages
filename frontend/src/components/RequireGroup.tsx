import { Navigate, Outlet } from 'react-router-dom'
import { useActiveGroupContext } from '../useActiveGroup'

/**
 * Route guard: signed in, but no club chosen yet (a brand-new account, or one
 * whose previously-active club just came back 403 - see api/client.ts's
 * onGroupInvalid) - sent to the club picker instead of straight into pages
 * that assume a group_id.
 */
export function RequireGroup() {
  const { activeGroup } = useActiveGroupContext()
  if (!activeGroup) return <Navigate to="/join-club" replace />
  return <Outlet />
}
