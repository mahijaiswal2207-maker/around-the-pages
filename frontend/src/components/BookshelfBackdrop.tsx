/**
 * A decorative shelf of book spines for the join screen. Pure inline SVG (no image
 * asset to ship or fetch): a fixed, hand-picked list of spines - not Math.random()
 * at render time - so the layout is reviewable and doesn't shift between renders.
 * Muted tints from the main palette (the light 200/300 stops, not the saturated
 * anchors) keep it in the background rather than competing with the join form.
 */

interface Spine {
  x: number
  w: number
  h: number
  color: string
  tilt: number
}

// Bottom-aligned to a shelf line at y=200. Widths/heights/tilts vary just enough to
// read as "a shelf of different books", not a repeating tile.
const SPINES: Spine[] = [
  { x: 8, w: 16, h: 113, color: '#D2B87F', tilt: 0 },
  { x: 27, w: 18, h: 123, color: '#E5BFBC', tilt: -3 },
  { x: 49, w: 14, h: 113, color: '#E5BFBC', tilt: 0 },
  { x: 66, w: 16, h: 113, color: '#BDCCBF', tilt: 3 },
  { x: 86, w: 20, h: 167, color: '#D2B87F', tilt: 0 },
  { x: 109, w: 26, h: 153, color: '#D2B87F', tilt: 0 },
  { x: 138, w: 24, h: 123, color: '#E5BFBC', tilt: 0 },
  { x: 164, w: 24, h: 154, color: '#D2B87F', tilt: 0 },
  { x: 192, w: 16, h: 125, color: '#C3B4A5', tilt: 0 },
  { x: 211, w: 18, h: 156, color: '#BDCCBF', tilt: 3 },
  { x: 231, w: 14, h: 139, color: '#D2B87F', tilt: 0 },
  { x: 248, w: 16, h: 158, color: '#D2B87F', tilt: 0 },
  { x: 267, w: 18, h: 157, color: '#E3CEA5', tilt: 0 },
  { x: 288, w: 16, h: 131, color: '#BDCCBF', tilt: 0 },
  { x: 308, w: 26, h: 144, color: '#BDCCBF', tilt: 3 },
  { x: 337, w: 14, h: 139, color: '#D49A96', tilt: 0 },
  { x: 355, w: 22, h: 118, color: '#BDCCBF', tilt: -3 },
  { x: 380, w: 20, h: 173, color: '#C3B4A5', tilt: 3 },
  { x: 404, w: 18, h: 143, color: '#96AC99', tilt: 0 },
  { x: 425, w: 18, h: 164, color: '#C3B4A5', tilt: 0 },
  { x: 446, w: 18, h: 175, color: '#DCD3C9', tilt: 0 },
  { x: 466, w: 16, h: 129, color: '#96AC99', tilt: 3 },
  { x: 486, w: 18, h: 118, color: '#C3B4A5', tilt: 0 },
  { x: 508, w: 16, h: 142, color: '#D49A96', tilt: 3 },
  { x: 526, w: 16, h: 144, color: '#E3CEA5', tilt: 0 },
  { x: 545, w: 26, h: 130, color: '#DCD3C9', tilt: 0 },
  { x: 574, w: 16, h: 132, color: '#E5BFBC', tilt: 3 },
  { x: 593, w: 16, h: 135, color: '#96AC99', tilt: 0 },
  { x: 612, w: 16, h: 177, color: '#D49A96', tilt: -3 },
  { x: 631, w: 14, h: 112, color: '#E5BFBC', tilt: 0 },
  { x: 648, w: 20, h: 117, color: '#BDCCBF', tilt: -3 },
  { x: 670, w: 16, h: 172, color: '#E5BFBC', tilt: -3 },
  { x: 689, w: 18, h: 170, color: '#96AC99', tilt: 0 },
  { x: 711, w: 20, h: 179, color: '#BDCCBF', tilt: 3 },
  { x: 734, w: 26, h: 157, color: '#DCD3C9', tilt: -3 },
  { x: 764, w: 16, h: 141, color: '#BDCCBF', tilt: 0 },
]

const SHELF_Y = 200

export function BookshelfBackdrop({ className = '' }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 800 210"
      preserveAspectRatio="xMidYMax slice"
      aria-hidden="true"
      className={className}
    >
      {SPINES.map((s, i) => (
        <g key={i} transform={`rotate(${s.tilt} ${s.x + s.w / 2} ${SHELF_Y})`}>
          <rect x={s.x} y={SHELF_Y - s.h} width={s.w} height={s.h} rx={1.5} fill={s.color} />
          {/* a thin lighter band near the top, suggesting an embossed title */}
          <rect x={s.x + 2} y={SHELF_Y - s.h + 14} width={s.w - 4} height={2} fill="#FBF6EC" opacity={0.5} />
        </g>
      ))}
      {/* the shelf itself, plus a soft shadow cast onto it */}
      <rect x={0} y={SHELF_Y} width={800} height={5} fill="#C3B4A5" opacity={0.6} />
      <rect x={0} y={SHELF_Y + 5} width={800} height={14} fill="#2B2420" opacity={0.06} />
    </svg>
  )
}
