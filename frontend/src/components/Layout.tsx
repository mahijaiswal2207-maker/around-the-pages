import { useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { useLogout, useMyGroups } from '../api/hooks'
import { useRequiredSession } from '../useSession'
import { useAuth } from '../useAuth'
import { btnSecondary } from '../styles'

const links = [
  { to: '/', label: 'Dashboard', end: true },
  { to: '/discussion', label: 'Discussion' },
  { to: '/history', label: 'History' },
  { to: '/vote', label: 'Vote for Next' },
  { to: '/settings', label: 'Settings' },
]

/** Shared chrome for every signed-in page: header, nav, and the page outlet. */
export function Layout() {
  const session = useRequiredSession()
  const { signOut } = useAuth()
  const logout = useLogout()
  // Only used to decide whether "Switch club" is worth showing at all - no
  // point offering a switcher to someone who's only ever in the one club.
  const groups = useMyGroups()
  const [copied, setCopied] = useState(false)
  const location = useLocation()

  function onSignOut() {
    // Order matters: clear local state (signOut, which wipes the query cache
    // and triggers useMe to refetch) only *after* POST /auth/logout has
    // actually cleared the server-side cookie, not alongside it. Firing both
    // at once let the refetch that clearing the cache triggers win the race
    // against the still-in-flight logout request often enough to matter: it
    // would hit /auth/me while the cookie was still valid, see the account
    // as still signed in, and undo the sign-out - caught by a real browser
    // test clicking "Sign out" and checking where it landed, not by anything
    // that mocks the request instead of actually racing it. onSettled, not
    // onSuccess, so a logout request that fails to even reach the server
    // still leaves someone able to sign out locally, not stuck.
    logout.mutate(undefined, { onSettled: signOut })
  }

  async function copyInvite() {
    try {
      await navigator.clipboard.writeText(session.inviteCode)
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      // Clipboard can be blocked (insecure context); the code is visible on screen anyway.
    }
  }

  return (
    <div className="min-h-screen">
      <header className="border-b border-brass-200 bg-parchment-card">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-3 px-4 py-3">
          <div>
            <p className="font-serif text-lg font-semibold leading-tight text-ink-900">{session.groupName}</p>
            <p className="text-xs text-ink-600">
              Signed in as {session.name}
              {groups.data && groups.data.length > 1 && (
                <>
                  {' · '}
                  <Link to="/join-club" className="underline underline-offset-2 hover:text-ink-800">
                    Switch club
                  </Link>
                </>
              )}
            </p>
          </div>
          <div className="flex items-center gap-2 text-sm">
            <span className="hidden text-ink-600 sm:inline">Invite code</span>
            <button
              type="button"
              onClick={copyInvite}
              title="Copy invite code"
              className="rounded-md bg-brass-100 px-2 py-1 font-mono text-xs tracking-wider text-ink-800 transition-colors duration-200 hover:bg-brass-200"
            >
              {copied ? 'Copied!' : session.inviteCode}
            </button>
            <button type="button" onClick={onSignOut} className={`${btnSecondary} !px-3 !py-1.5`}>
              Sign out
            </button>
          </div>
        </div>
        <nav aria-label="Main" className="mx-auto max-w-6xl overflow-x-auto px-4">
          <ul className="flex gap-1">
            {links.map((l) => (
              <li key={l.to}>
                <NavLink
                  to={l.to}
                  end={l.end}
                  className={({ isActive }) =>
                    `block whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-medium transition-colors duration-200 ${
                      isActive
                        ? 'border-burgundy-700 text-burgundy-800'
                        : 'border-transparent text-ink-600 hover:border-brass-300 hover:text-ink-900'
                    }`
                  }
                >
                  {l.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-8">
        {/* Keyed on the route so each page's content plays a soft fade-in when you
            switch tabs. Different pages are already different component types (React
            remounts on navigation regardless), so the key isn't load-bearing for that -
            it's here so this replays even if that ever stops being true. */}
        <div key={location.pathname} className="page-fade">
          <Outlet />
        </div>
      </main>
    </div>
  )
}
