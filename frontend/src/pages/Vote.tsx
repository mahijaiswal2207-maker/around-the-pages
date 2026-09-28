import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  useBookSearch,
  useDeleteNomination,
  useNominate,
  useNominations,
  usePromoteNomination,
  useTrendingBooks,
  useVote,
} from '../api/hooks'
import type { BookCandidate, Nomination } from '../api/types'
import { BookCover } from '../components/BookCover'
import { EmptyState, ErrorNote, PageHeading, Spinner } from '../components/ui'
import { useRequiredSession } from '../useSession'
import { btnPrimary, btnSecondary, cardClass, cardLift, inputClass } from '../styles'

export default function Vote() {
  const session = useRequiredSession()
  const nominations = useNominations(session.groupId)

  return (
    <>
      <PageHeading title="Vote for Next" />
      <div className="space-y-10">
        <section aria-labelledby="ballot-heading">
          <h2 id="ballot-heading" className="mb-3 font-serif text-xl font-semibold">
            The ballot
          </h2>
          {nominations.isPending && <Spinner label="Loading nominations…" />}
          {nominations.isError && <ErrorNote error={nominations.error} />}
          {nominations.data?.length === 0 && (
            <EmptyState title="No nominations yet">Search for a book below and nominate the first one.</EmptyState>
          )}
          {nominations.data && nominations.data.length > 0 && (
            <ul className="space-y-3">
              {nominations.data.map((n, i) => (
                <NominationRow
                  key={n.id}
                  nomination={n}
                  groupId={session.groupId}
                  // The list arrives sorted by votes, so index 0 with any votes is the front-runner.
                  leading={i === 0 && n.vote_count > 0}
                />
              ))}
            </ul>
          )}
        </section>

        <NominateSearch groupId={session.groupId} nominations={nominations.data ?? []} />
      </div>
    </>
  )
}

function NominationRow({
  nomination: n,
  groupId,
  leading,
}: {
  nomination: Nomination
  groupId: number
  leading: boolean
}) {
  // Hooks live in the row so each book has independent pending/error state: voting on
  // one doesn't grey out the buttons on the others.
  const vote = useVote(groupId)
  const promote = usePromoteNomination()
  const withdraw = useDeleteNomination(groupId)
  const navigate = useNavigate()

  function onStart() {
    // No "finish the current book first" check: a group can be reading any number
    // of books at once, so starting this one never touches whatever else is
    // already current.
    if (window.confirm(`Start reading “${n.book.title}”? It will leave the ballot.`)) {
      // Once started, the book is now current, so take them to where it lives.
      promote.mutate(n.id, { onSuccess: () => navigate('/') })
    }
  }

  function onWithdraw() {
    // Any member may withdraw any nomination - matches this app's low-friction
    // model (same reasoning as "Start reading" above needing no ownership check).
    if (window.confirm(`Remove “${n.book.title}” from the ballot? Its votes go with it. This can’t be undone.`)) {
      withdraw.mutate(n.id)
    }
  }

  return (
    <li className={`${cardClass} ${cardLift} flex flex-wrap gap-4 ${leading ? 'ring-2 ring-burgundy-600/40' : ''}`}>
      <BookCover book={n.book} className="w-16 shrink-0 sm:w-20" />
      <div className="flex min-w-0 flex-1 flex-col gap-3 sm:flex-row sm:items-center">
        <div className="min-w-0 flex-1">
          {leading && (
            <p className="mb-1 text-xs font-semibold uppercase tracking-wider text-burgundy-800">Currently leading</p>
          )}
          <h3 className="font-serif text-lg font-semibold leading-snug text-ink-900">{n.book.title}</h3>
          <p className="text-ink-600">by {n.book.author}</p>
          <p className="mt-1 text-xs text-ink-600">
            {n.book.total_pages ? `${n.book.total_pages} pages · ` : ''}nominated by {n.nominator.name}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <p className="min-w-16 text-center" aria-label={`${n.vote_count} votes`}>
            <span className="block font-serif text-3xl font-semibold leading-none tabular-nums text-ink-900">
              {n.vote_count}
            </span>
            <span className="text-xs text-ink-600">{n.vote_count === 1 ? 'vote' : 'votes'}</span>
          </p>
          <button
            type="button"
            onClick={() => vote.mutate({ nominationId: n.id, vote: !n.has_voted })}
            disabled={vote.isPending}
            aria-pressed={n.has_voted}
            className={n.has_voted ? btnSecondary : btnPrimary}
          >
            {n.has_voted ? 'Remove my vote' : 'Vote'}
          </button>
          <button type="button" onClick={onStart} disabled={promote.isPending} className={btnSecondary}>
            {promote.isPending ? 'Starting…' : 'Start reading'}
          </button>
          <button
            type="button"
            onClick={onWithdraw}
            disabled={withdraw.isPending}
            className="text-sm font-medium text-ink-500 transition-colors duration-200 hover:text-red-700 disabled:opacity-50"
          >
            {withdraw.isPending ? 'Removing…' : 'Withdraw'}
          </button>
        </div>
      </div>
      {(vote.isError || promote.isError || withdraw.isError) && (
        <div className="basis-full">
          <ErrorNote error={vote.error ?? promote.error ?? withdraw.error} />
        </div>
      )}
    </li>
  )
}

function NominateSearch({ groupId, nominations }: { groupId: number; nominations: Nomination[] }) {
  const [text, setText] = useState('')
  // Search runs on submit, not on every keystroke: Open Library takes a few seconds
  // per request, so as-you-type search would just queue up slow calls. `submitted` is
  // null before anything's been searched, or once the box is cleared back to empty -
  // both cases fall back to the trending list below.
  const [submitted, setSubmitted] = useState<string | null>(null)
  const search = useBookSearch(submitted)
  const trending = useTrendingBooks()

  const isSearching = submitted !== null
  // Whichever list is actually on screen right now. Both hooks fetch through the same
  // BookCandidate shape, so from here on the two modes render identically - one list,
  // one CandidateRow, just a different data source and heading feeding it.
  const results = isSearching ? search : trending

  const nominatedIds = new Set(nominations.map((n) => n.book.open_library_id).filter(Boolean))

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    const term = text.trim()
    if (term.length >= 2) setSubmitted(term)
  }

  function onTextChange(value: string) {
    setText(value)
    if (value.trim() === '') setSubmitted(null) // cleared -> back to trending
  }

  return (
    <section aria-labelledby="search-heading">
      <h2 id="search-heading" className="mb-3 font-serif text-xl font-semibold">
        Nominate a book
      </h2>
      <form onSubmit={onSubmit} role="search" className="flex gap-2">
        <label htmlFor="book-search" className="sr-only">
          Search Open Library by title
        </label>
        <input
          id="book-search"
          type="search"
          value={text}
          onChange={(e) => onTextChange(e.target.value)}
          placeholder="Search by title, e.g. The Left Hand of Darkness"
          className={inputClass}
        />
        <button type="submit" disabled={text.trim().length < 2 || search.isFetching} className={btnPrimary}>
          {search.isFetching ? 'Searching…' : 'Search'}
        </button>
      </form>

      <div className="mt-4">
        <h3 className="mb-2 text-sm font-semibold text-ink-600">
          {isSearching ? `Results for “${submitted}”` : 'Popular right now'}
        </h3>

        {results.isFetching && (
          <Spinner
            label={isSearching
                ? 'Searching Open Library… this can take a few seconds'
                : 'Loading popular books… the first load in a while can take several seconds'}
          />
        )}
        {results.isError && (
          <div className="space-y-2">
            <ErrorNote error={results.error} />
            {!isSearching && (
              // Trending failing shouldn't feel like a dead end: searching still works.
              <p className="text-sm text-ink-600">You can still search for a book by title above.</p>
            )}
            <button type="button" onClick={() => results.refetch()} className={btnSecondary}>
              Try again
            </button>
          </div>
        )}
        {!results.isFetching && results.data?.length === 0 && (
          <p className="py-6 text-center text-ink-600">
            {isSearching ? `No books found for “${submitted}”. Try a different title.` : 'No trending books to show right now.'}
          </p>
        )}
        {!results.isFetching && results.data && results.data.length > 0 && (
          <ul className="space-y-3">
            {results.data.map((candidate) => (
              <CandidateRow
                key={candidate.open_library_id}
                candidate={candidate}
                groupId={groupId}
                alreadyNominated={nominatedIds.has(candidate.open_library_id)}
              />
            ))}
          </ul>
        )}
      </div>
    </section>
  )
}

function CandidateRow({
  candidate,
  groupId,
  alreadyNominated,
}: {
  candidate: BookCandidate
  groupId: number
  alreadyNominated: boolean
}) {
  const nominate = useNominate(groupId)
  // Whether to ask for a page count comes down to one thing: does this candidate
  // already have one. Popular-right-now books always do - the backend looks each
  // one up and drops any it can't (see open_library.trending) - so their cards
  // never show the field and nominating is a single click that sends the known
  // count along. A *search* result can lack one (nothing is filtered out there),
  // and that's the only place the field appears. It stays optional even then:
  // the Dashboard's "Add page count" (ProgressBar.tsx) covers a book nominated
  // without one, so a missing count never blocks nominating.
  const [pages, setPages] = useState('')
  const needsPages = candidate.total_pages === null

  function onNominate() {
    // A blank or invalid entry becomes null, never 0 or NaN - `Number('')` is 0,
    // which the backend rejects (total_pages must be > 0), and this field is no
    // longer required, so there's no "invalid" state to block on here either.
    const typed = Number(pages)
    const pagesToSend = pages.trim() !== '' && Number.isInteger(typed) && typed > 0 ? typed : null
    nominate.mutate({ ...candidate, total_pages: needsPages ? pagesToSend : candidate.total_pages })
  }

  return (
    <li className={`${cardClass} ${cardLift} flex flex-wrap gap-4 !p-4`}>
      <BookCover book={candidate} className="w-14 shrink-0" />
      <div className="flex min-w-0 flex-1 flex-col gap-3 sm:flex-row sm:items-center">
        <div className="min-w-0 flex-1">
          <h3 className="font-semibold leading-snug text-ink-900">{candidate.title}</h3>
          <p className="text-sm text-ink-600">by {candidate.author}</p>
          {!needsPages && <p className="text-xs text-ink-600">{candidate.total_pages} pages</p>}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {needsPages && !alreadyNominated && (
            <div>
              <label htmlFor={`pages-${candidate.open_library_id}`} className="mb-0.5 block text-xs font-medium text-ink-800">
                Total pages
              </label>
              <input
                id={`pages-${candidate.open_library_id}`}
                type="number"
                min={1}
                inputMode="numeric"
                value={pages}
                onChange={(e) => setPages(e.target.value)}
                placeholder="e.g. 320"
                aria-describedby={`pages-hint-${candidate.open_library_id}`}
                // Wide enough for the placeholder plus the number input's spinner
                // arrows, which ate into the old !w-32 and clipped its text.
                className={`${inputClass} !w-40`}
              />
              <p id={`pages-hint-${candidate.open_library_id}`} className="mt-0.5 text-xs text-ink-600">
                Needed for progress %
              </p>
            </div>
          )}
          <button
            type="button"
            onClick={onNominate}
            disabled={alreadyNominated || nominate.isPending || nominate.isSuccess}
            className={btnPrimary}
          >
            {alreadyNominated || nominate.isSuccess ? 'On the ballot ✓' : nominate.isPending ? 'Nominating…' : 'Nominate'}
          </button>
        </div>
      </div>
      {nominate.isError && (
        <div className="basis-full">
          <ErrorNote error={nominate.error} />
        </div>
      )}
    </li>
  )
}
