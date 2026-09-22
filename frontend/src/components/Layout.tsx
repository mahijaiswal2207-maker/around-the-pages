import { useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import { useRequiredSession, useSession } from '../useSession'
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
  const { signOut } = useSession()
  const [copied, setCopied] = useState(false)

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
      <header className="border-b border-stone-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-3 px-4 py-3">
          <div>
            <p className="font-serif text-lg font-semibold leading-tight">{session.groupName}</p>
            <p className="text-xs text-stone-500">Signed in as {session.name}</p>
          </div>
          <div className="flex items-center gap-2 text-sm">
            <span className="hidden text-stone-500 sm:inline">Invite code</span>
            <button
              type="button"
              onClick={copyInvite}
              title="Copy invite code"
              className="rounded-md bg-stone-100 px-2 py-1 font-mono text-xs tracking-wider hover:bg-stone-200"
            >
              {copied ? 'Copied!' : session.inviteCode}
            </button>
            <button type="button" onClick={signOut} className={`${btnSecondary} !px-3 !py-1.5`}>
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
                    `block whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-medium ${
                      isActive
                        ? 'border-amber-700 text-amber-800'
                        : 'border-transparent text-stone-600 hover:border-stone-300 hover:text-stone-900'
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
        <Outlet />
      </main>
    </div>
  )
}
