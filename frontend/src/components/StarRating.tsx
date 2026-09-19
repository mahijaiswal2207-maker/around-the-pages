import { useState } from 'react'

const STARS = [1, 2, 3, 4, 5]

/** Read-only stars, e.g. on History cards. */
export function Stars({ rating }: { rating: number | null }) {
  if (rating === null) return <span className="text-sm text-stone-400">Not rated</span>
  return (
    <span role="img" aria-label={`${rating} out of 5 stars`} className="text-amber-500">
      {STARS.map((n) => (
        <span key={n} aria-hidden="true">
          {n <= rating ? '★' : '☆'}
        </span>
      ))}
    </span>
  )
}

/** Clickable star input. Clicking the current rating again clears it. */
export function StarInput({ value, onChange }: { value: number | null; onChange: (v: number | null) => void }) {
  const [hover, setHover] = useState<number | null>(null)
  const shown = hover ?? value ?? 0
  return (
    <div role="radiogroup" aria-label="Your rating" className="flex items-center gap-0.5" onMouseLeave={() => setHover(null)}>
      {STARS.map((n) => (
        <button
          key={n}
          type="button"
          role="radio"
          aria-checked={value === n}
          aria-label={`${n} star${n > 1 ? 's' : ''}`}
          onMouseEnter={() => setHover(n)}
          onClick={() => onChange(value === n ? null : n)}
          className={`rounded px-0.5 text-2xl leading-none focus-visible:outline-2 focus-visible:outline-amber-600 ${
            n <= shown ? 'text-amber-500' : 'text-stone-300'
          }`}
        >
          ★
        </button>
      ))}
      {value !== null && <span className="ml-2 text-xs text-stone-500">click again to clear</span>}
    </div>
  )
}
