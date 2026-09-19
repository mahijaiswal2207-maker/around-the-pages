interface Props {
  page: number
  total: number | null
  barClass: string
  label: string
}

/** "Page X of Y" bar. With no known page count there's nothing to fill, so show text only. */
export function ProgressBar({ page, total, barClass, label }: Props) {
  if (total === null) {
    return <p className="text-sm text-stone-600">Page {page}</p>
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
        className="h-2.5 overflow-hidden rounded-full bg-stone-200"
      >
        <div className={`h-full rounded-full transition-[width] duration-500 ${barClass}`} style={{ width: `${percent}%` }} />
      </div>
      <p className="mt-1.5 flex justify-between text-sm text-stone-600">
        <span>
          Page {page} of {total}
        </span>
        <span className="tabular-nums">{percent}%</span>
      </p>
    </div>
  )
}
