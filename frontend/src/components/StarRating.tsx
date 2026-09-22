import { useState } from 'react'

const STARS = [1, 2, 3, 4, 5]

/** Read-only stars, e.g. on History cards. */
export function Stars({ rating }: { rating: number | null }) {
  if (rating === null) return <span className="text-sm text-ink-400">Not rated</span>
  return (
    // brass-800, not the lighter spec brass tone: a star glyph is text (it needs to
    // clear WCAG's 3:1-for-large-text on its own), and the paler brass doesn't.
    <span role="img" aria-label={`${rating} out of 5 stars`} className="text-brass-800">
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
          className={`rounded px-0.5 text-2xl leading-none transition-colors duration-200 focus-visible:outline-2 focus-visible:outline-burgundy-700 ${
            n <= shown ? 'text-brass-800' : 'text-ink-300'
          }`}
        >
          ★
        </button>
      ))}
      {value !== null && <span className="ml-2 text-xs text-ink-600">click again to clear</span>}
    </div>
  )
}
