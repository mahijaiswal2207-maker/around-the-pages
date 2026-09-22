/** A small rounded corner ornament, used in mirrored pairs to frame the join card
 * like an old bookplate. Purely decorative. */
export function CornerFlourish({ flip = false, className = '' }: { flip?: boolean; className?: string }) {
  return (
    <svg
      viewBox="0 0 44 44"
      aria-hidden="true"
      className={`text-brass-500 ${flip ? '-scale-x-100' : ''} ${className}`}
    >
      <path d="M4 4 C 4 20, 20 20, 20 4" stroke="currentColor" strokeWidth="1.25" fill="none" strokeLinecap="round" />
      <path d="M4 4 C 20 4, 20 20, 4 20" stroke="currentColor" strokeWidth="1.25" fill="none" strokeLinecap="round" />
      <circle cx="4" cy="4" r="1.75" fill="currentColor" />
    </svg>
  )
}
