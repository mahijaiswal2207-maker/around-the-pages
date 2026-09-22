import { useState } from 'react'
import { Link } from 'react-router-dom'
import { usePastPicks, usePickProgress } from '../api/hooks'
import type { BookPick, MemberProgress } from '../api/types'
import { Avatar } from '../components/Avatar'
import { BookCover } from '../components/BookCover'
import { Stars } from '../components/StarRating'
import { EmptyState, ErrorNote, PageHeading, Spinner } from '../components/ui'
import { formatDate } from '../format'
import { useRequiredSession } from '../useSession'
import { cardClass } from '../styles'

export default function History() {
  const session = useRequiredSession()
  const past = usePastPicks(session.groupId)

  if (past.isPending) return <Spinner />
  if (past.isError) return <ErrorNote error={past.error} />

  return (
    <>
      <PageHeading title="History" />
      {past.data.length === 0 ? (
        <EmptyState title="No finished books yet">
          <p>
            When your club finishes a book, it lands here with everyone’s ratings and thoughts. Mark the current book as
            finished from the{' '}
            <Link to="/" className="font-semibold text-amber-800 underline underline-offset-2">
              Dashboard
            </Link>
            .
          </p>
        </EmptyState>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          {past.data.map((pick) => (
            <PastPickCard key={pick.id} pick={pick} />
          ))}
        </div>
      )}
    </>
  )
}

// Each card loads its own members' ratings. That's one request per past book, which is
// fine for a club (a handful of books a year); if history grew large, the better fix
// would be a single endpoint that returns picks with their progress attached.
function PastPickCard({ pick }: { pick: BookPick }) {
  const progress = usePickProgress(pick.id)
  const { book } = pick

  const rated = progress.data?.filter((p) => p.rating !== null) ?? []
  const average = rated.length ? rated.reduce((sum, p) => sum + (p.rating ?? 0), 0) / rated.length : null

  return (
    <article className={cardClass}>
      <header className="flex gap-4">
        <BookCover book={book} className="w-24 shrink-0" />
        <div className="min-w-0">
          <h2 className="font-serif text-xl font-semibold leading-snug">{book.title}</h2>
          <p className="text-stone-600">by {book.author}</p>
          <p className="mt-2 text-sm text-stone-500">
            {pick.started_at && formatDate(pick.started_at)}
            {pick.started_at && pick.finished_at && ' → '}
            {pick.finished_at && formatDate(pick.finished_at)}
          </p>
          {average !== null && (
            <p className="mt-2 text-sm text-stone-600">
              Club average <span className="font-semibold text-stone-900">{average.toFixed(1)}</span> / 5
            </p>
          )}
        </div>
      </header>

      <div className="mt-5">
        {progress.isPending && <Spinner label="Loading ratings…" />}
        {progress.isError && <ErrorNote error={progress.error} />}
        {progress.data && (
          // auto-fit, same approach as the Dashboard's progress bars: one card per
          // member, as many per row as fit, wrapping rather than a column count
          // tuned for any particular club size.
          <ul className="grid grid-cols-[repeat(auto-fit,minmax(13rem,1fr))] gap-3">
            {progress.data.map((p) => (
              <MemberOpinion key={p.user.id} progress={p} />
            ))}
          </ul>
        )}
      </div>
    </article>
  )
}

const LONG_NOTE = 180

function MemberOpinion({ progress }: { progress: MemberProgress }) {
  const [expanded, setExpanded] = useState(false)
  const note = progress.thoughts_note.trim()
  const isLong = note.length > LONG_NOTE

  return (
    <li className="rounded-xl bg-stone-50 p-3">
      <div className="flex items-center gap-2">
        <Avatar user={progress.user} size="sm" />
        <span className="truncate text-sm font-semibold">{progress.user.name}</span>
      </div>
      <div className="mt-1.5">
        <Stars rating={progress.rating} />
      </div>
      {note ? (
        <>
          <p className={`mt-1.5 whitespace-pre-wrap break-words text-sm text-stone-700 ${expanded ? '' : 'line-clamp-4'}`}>
            {note}
          </p>
          {isLong && (
            <button
              type="button"
              onClick={() => setExpanded(!expanded)}
              className="mt-1 text-xs font-semibold text-amber-800 hover:underline"
            >
              {expanded ? 'Show less' : 'Read more'}
            </button>
          )}
        </>
      ) : (
        <p className="mt-1.5 text-sm italic text-stone-400">No thoughts shared</p>
      )}
    </li>
  )
}
