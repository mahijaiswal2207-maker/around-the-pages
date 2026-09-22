// Shared Tailwind class strings so buttons and inputs look the same on every page.
// Palette tokens (burgundy/brass/forest/ink/parchment) are defined in index.css;
// see the comment there for how each was chosen and contrast-checked.

export const btnPrimary =
  'inline-flex items-center justify-center gap-2 rounded-lg bg-burgundy-700 px-4 py-2 text-sm font-semibold text-white shadow-sm ' +
  'transition-colors duration-200 hover:bg-burgundy-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy-700 ' +
  'disabled:cursor-not-allowed disabled:opacity-50'

export const btnSecondary =
  'inline-flex items-center justify-center gap-2 rounded-lg border border-brass-700 bg-parchment-card px-4 py-2 text-sm font-semibold text-ink-800 shadow-sm ' +
  'transition-colors duration-200 hover:bg-brass-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy-700 ' +
  'disabled:cursor-not-allowed disabled:opacity-50'

export const inputClass =
  'block w-full rounded-lg border border-brass-700 bg-parchment-card px-3 py-2 text-sm shadow-sm placeholder:text-ink-400 ' +
  'transition-colors duration-200 focus:border-burgundy-600 focus:outline-2 focus:outline-burgundy-600/30'

// A soft, gilt-edged card: brass-tinted border instead of a plain gray one, and
// `appear` (defined in index.css) so it fades/slides in the first time it mounts -
// e.g. the moment loading data resolves into real content. Since that's a CSS
// `animation`, it only plays on actual DOM insertion, not on every re-render of an
// already-mounted card, so a card whose data changes later doesn't re-animate.
export const cardClass = 'appear rounded-2xl border border-brass-200 bg-parchment-card p-5 shadow-sm'

// Opt-in hover lift for cards that represent one interactive "thing" someone might
// hover - a book cover, a member's progress - layered on top of cardClass rather
// than baked into it, since not every card (e.g. a static form) should lift.
export const cardLift = 'card-lift'

// One colour per member, chosen by user id, so a person keeps the same colour on
// every page. Hand-picked "dusty"/antique tones (desaturated, warm-leaning) rather
// than Tailwind's stock swatches, to match the vintage palette; each avatar
// text/background pair was contrast-checked (all clear 5.6:1+, well past WCAG AA's
// 4.5:1). Exact hex, not theme tokens: this is the one place arbitrary-value
// classes are worth it rather than growing the shared palette for a single use.
//
// 12 entries: comfortably distinct for any club that fits on a screen without
// scrolling forever. It still cycles past 12 (colorFor is a plain modulo), so a
// 13th member reuses the first colour - a shared colour is a minor cosmetic
// coincidence, never ambiguous, since every avatar and progress bar is also
// labelled with the member's name right next to it.
export const memberColors = [
  { avatar: 'bg-[#e6c7ca] text-[#5d282e]', bar: 'bg-[#a74450]' }, // dusty rose
  { avatar: 'bg-[#c7d7e6] text-[#28435d]', bar: 'bg-[#4477a7]' }, // slate blue
  { avatar: 'bg-[#c9e6c7] text-[#2c5d28]', bar: 'bg-[#4ca744]' }, // sage
  { avatar: 'bg-[#dec7e6] text-[#4f285d]', bar: 'bg-[#8d44a7]' }, // plum
  { avatar: 'bg-[#e6cfc7] text-[#5d3628]', bar: 'bg-[#a75f44]' }, // terracotta
  { avatar: 'bg-[#c7e6e6] text-[#285d5d]', bar: 'bg-[#44a7a7]' }, // teal
  { avatar: 'bg-[#e6dbc7] text-[#5d4b28]', bar: 'bg-[#a78544]' }, // ochre
  { avatar: 'bg-[#c7cae6] text-[#282d5d]', bar: 'bg-[#444ea7]' }, // periwinkle
  { avatar: 'bg-[#d2e6c7] text-[#3c5d28]', bar: 'bg-[#69a744]' }, // moss
  { avatar: 'bg-[#e6cac7] text-[#5d2e28]', bar: 'bg-[#a75044]' }, // brick
  { avatar: 'bg-[#d1c7e6] text-[#39285d]', bar: 'bg-[#6444a7]' }, // heather
  { avatar: 'bg-[#e6e0c7] text-[#5d5328]', bar: 'bg-[#a79444]' }, // mustard
] as const

export function colorFor(userId: number) {
  return memberColors[userId % memberColors.length]
}
