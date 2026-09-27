import { createContext, useContext } from 'react'
import type { Me } from './api/types'

export interface AuthContextValue {
  /** null while still checking (see isLoading) or genuinely signed out. */
  user: Me | null
  /** True only for the very first GET /auth/me check, on app load - not on
   * every later refetch (e.g. on window focus), so the app doesn't flash a
   * loading state every time a tab regains focus. */
  isLoading: boolean
  signOut: () => void
}

export const AuthContext = createContext<AuthContextValue | null>(null)

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>')
  return ctx
}

/** For pages that only render behind <RequireAuth>, so `user` always exists. */
export function useRequiredUser(): Me {
  const { user } = useAuth()
  if (!user) throw new Error('useRequiredUser used without a signed-in user')
  return user
}
