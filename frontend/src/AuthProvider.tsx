import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, type ReactNode } from 'react'
import { setAuthInvalidHandler } from './api/client'
import { useMe } from './api/hooks'
import { clearActiveGroup } from './activeGroup'
import { AuthContext } from './useAuth'

/**
 * Whether the browser is signed in at all - determined by asking the backend
 * (GET /auth/me), not by reading anything out of localStorage: identity lives
 * in an httpOnly cookie this app never touches directly (see api/client.ts).
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const me = useMe()

  const signOut = useCallback(() => {
    // The active-club choice belonged to this identity; a different account
    // signing in on the same browser shouldn't inherit it.
    clearActiveGroup()
    // Every cached answer (progress, comments, who's-in-this-club) belonged to
    // whoever was just signed in - never let it leak into the next session.
    queryClient.clear()
  }, [queryClient])

  // Lets the API client sign us all the way out when the server says our
  // cookie is missing/expired/invalid (a 401 from any request, not just /auth/me).
  useEffect(() => {
    setAuthInvalidHandler(signOut)
    return () => setAuthInvalidHandler(null)
  }, [signOut])

  const value = useMemo(
    () => ({ user: me.data ?? null, isLoading: me.isPending, signOut }),
    [me.data, me.isPending, signOut],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
