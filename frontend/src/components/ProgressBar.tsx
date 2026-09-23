interface Props {
  page: number
  total: number | null
  barClass: string
  label: string
}

/** "Page X of Y" bar. With no known page count there's nothing to fill, so show text only. */
export function ProgressBar({ page, total, barClass, label }: Props) {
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
