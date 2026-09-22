/** A small flourish used as a section divider - one shared touch of decoration
 * applied consistently wherever PageHeading appears, rather than scattered
 * one-off details per page. */
export function Ornament({ className = '' }: { className?: string }) {
  return (
    <svg viewBox="0 0 120 12" aria-hidden="true" className={`ornament block h-3 w-24 ${className}`}>
      <line x1="0" y1="6" x2="52" y2="6" stroke="currentColor" strokeWidth="1" />
      <path d="M60 0 L66 6 L60 12 L54 6 Z" fill="currentColor" />
      <line x1="68" y1="6" x2="120" y2="6" stroke="currentColor" strokeWidth="1" />
    </svg>
  )
}
