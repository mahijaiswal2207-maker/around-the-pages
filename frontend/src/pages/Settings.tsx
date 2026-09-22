import { useState } from 'react'
import { useMembers } from '../api/hooks'
import { Avatar } from '../components/Avatar'
import { ErrorNote, PageHeading, Spinner } from '../components/ui'
import { formatDate } from '../format'
import { useRequiredSession } from '../useSession'
import { btnPrimary, cardClass } from '../styles'

/**
 * Group settings / "invite" page. Read-only: there's nothing to edit here yet
 * (renaming a group, removing a member, ...), just the two things people actually
 * come looking for - "what's our invite code again?" and "who's already in?".
 *
 * Reachable only via the signed-in nav (Layout, behind RequireSession), so there's
 * no separate membership check here: getting this far already proves you're a
 * member of *some* group, and useRequiredSession supplies which one.
 */
export default function Settings() {
  const session = useRequiredSession()
  const members = useMembers(session.groupId)

  return (
    <>
      <PageHeading title="Settings" />
      <div className="space-y-6">
        <section className={cardClass}>
          <h2 className="font-serif text-xl font-semibold">{session.groupName}</h2>
          <p className="mt-1 text-sm text-stone-600">
            Share this code with friends so they can join your book club. It also works on the join screen's
            "Forgot your invite code?" link if anyone loses it.
          </p>
          <InviteCode code={session.inviteCode} />
        </section>

        <section aria-labelledby="members-heading" className={cardClass}>
          <h2 id="members-heading" className="font-serif text-xl font-semibold">
            Members
          </h2>
          <div className="mt-4">
            {members.isPending && <Spinner label="Loading members…" />}
            {members.isError && <ErrorNote error={members.error} />}
            {members.data && (
              <ul className="divide-y divide-stone-200">
                {members.data.map((m) => (
                  <li key={m.user.id} className="flex items-center gap-3 py-3">
                    <Avatar user={m.user} />
                    <div className="min-w-0">
                      <p className="truncate font-medium">
                        {m.user.name}
                        {m.user.id === session.userId && (
                          <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900">
                            you
                          </span>
                        )}
                      </p>
                      <p className="text-xs text-stone-500">Joined {formatDate(m.joined_at)}</p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      </div>
    </>
  )
}

function InviteCode({ code }: { code: string }) {
  const [copied, setCopied] = useState(false)

  async function copy() {
    try {
      await navigator.clipboard.writeText(code)
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      // Clipboard can be blocked (insecure context); the code is still shown on screen.
    }
  }

  return (
    <div className="mt-4 flex flex-wrap items-center gap-3">
      <p aria-label="Invite code" className="rounded-lg bg-stone-100 px-4 py-2 font-mono text-lg tracking-widest">
        {code}
      </p>
      <button type="button" onClick={copy} className={btnPrimary}>
        {copied ? 'Copied ✓' : 'Copy to clipboard'}
      </button>
    </div>
  )
}
