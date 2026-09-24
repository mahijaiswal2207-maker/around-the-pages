import { useState, type FormEvent } from 'react'
import { useUpdateBook } from '../api/hooks'
import { ErrorNote } from './ui'

interface Props {
  page: number
  total: number | null
  barClass: string
  label: string
  /** The book this progress is against - needed only to fill in a missing page
   * count (see AddPageCountForm below); every ProgressBar caller has one to hand. */
  bookId: number
}

/** "Page X of Y" bar. With no known page count there's nothing to fill, so show text
 * only, plus a small inline control any member can use to fill it in. */
export function ProgressBar({ page, total, barClass, label, bookId }: Props) {
  if (total === null) {
    // No known page count (it's optional at nomination time - see Vote.tsx) means
    // there's no fraction to compute, so this deliberately never renders a bar at
    // 0% or any other guessed width - that would read as real progress it isn't.
    // Two lines rather than one, so this card's content roughly matches the height
    // of a sibling's bar+label pair (a card without a total sits in the same
    // grid row as cards with one, and a lopsided one-liner left a visible gap
    // underneath it once the grid stretched the card to match its neighbours).
    return (
      <div>
        <p className="text-sm text-ink-600">Page {page}</p>
        <p className="mt-1.5 text-xs italic text-ink-500">Total pages unknown</p>
        <AddPageCountForm bookId={bookId} />
      </div>
    )
  }
  const percent = total > 0 ? Math.min(100, Math.round((page / total) * 100)) : 0
  return (
    <div>
      <div
        role="progressbar"
        aria-label={`${label}'s reading progress`}
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={page}
        aria-valuetext={`Page ${page} of ${total}`}
        className="h-2.5 overflow-hidden rounded-full bg-ink-100"
      >
        <div className={`h-full rounded-full transition-[width] duration-500 ${barClass}`} style={{ width: `${percent}%` }} />
      </div>
      <p className="mt-1.5 flex justify-between text-sm text-ink-600">
        <span>
          Page {page} of {total}
        </span>
        <span className="tabular-nums">{percent}%</span>
      </p>
    </div>
  )
}

/** A small "fill in the page count" control, shown wherever a book's total_pages
 * is unknown - visible to any member, not just whoever nominated it. Once saved,
 * the parent's `total` prop stops being null on the next render (the mutation
 * invalidates the picks/nominations lists that embed this book - see useUpdateBook),
 * so this form simply disappears and the real bar takes its place; nothing here
 * needs to know that happened.
 */
function AddPageCountForm({ bookId }: { bookId: number }) {
  const update = useUpdateBook()
  const [value, setValue] = useState('')

  const parsed = Number(value)
  const valid = value.trim() !== '' && Number.isInteger(parsed) && parsed > 0

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (!valid) return
    update.mutate({ bookId, totalPages: parsed })
  }

  return (
    <form onSubmit={onSubmit} className="mt-1.5 flex flex-wrap items-center gap-1.5">
      <label htmlFor={`add-pages-${bookId}`} className="sr-only">
        Add this book's page count
      </label>
      <input
        id={`add-pages-${bookId}`}
        type="number"
        min={1}
        inputMode="numeric"
        placeholder="Pages"
        value={value}
        onChange={(e) => {
          update.reset()
          setValue(e.target.value)
        }}
        className="w-20 rounded-md border border-brass-700 bg-parchment-card px-2 py-1 text-xs shadow-sm transition-colors duration-200 focus:border-burgundy-600 focus:outline-2 focus:outline-burgundy-600/30"
      />
      <button
        type="submit"
        disabled={!valid || update.isPending}
        className="text-xs font-semibold text-burgundy-800 transition-colors duration-200 hover:text-burgundy-900 disabled:opacity-50"
      >
        {update.isPending ? 'Saving…' : 'Add page count'}
      </button>
      {update.isError && <ErrorNote error={update.error} />}
    </form>
  )
}
