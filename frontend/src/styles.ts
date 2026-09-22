// Shared Tailwind class strings so buttons and inputs look the same on every page.

export const btnPrimary =
  'inline-flex items-center justify-center gap-2 rounded-lg bg-amber-700 px-4 py-2 text-sm font-semibold text-white shadow-sm ' +
  'hover:bg-amber-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-700 ' +
  'disabled:cursor-not-allowed disabled:opacity-50'

export const btnSecondary =
  'inline-flex items-center justify-center gap-2 rounded-lg border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-stone-700 shadow-sm ' +
  'hover:bg-stone-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-700 ' +
  'disabled:cursor-not-allowed disabled:opacity-50'

export const inputClass =
  'block w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm shadow-sm placeholder:text-stone-400 ' +
  'focus:border-amber-600 focus:outline-2 focus:outline-amber-600/30'

export const cardClass = 'rounded-2xl border border-stone-200 bg-white p-5 shadow-sm'

// One colour per member, chosen by user id, so a person keeps the same colour on
// every page. Full class names (not built by string concatenation) so Tailwind's
// scanner can see them and include the CSS.
//
// 12 entries: comfortably distinct for any club that fits on a screen without
// scrolling forever. It still cycles past 12 (colorFor is a plain modulo), so a
// 13th member reuses the first colour - a shared colour is a minor cosmetic
// coincidence, never ambiguous, since every avatar and progress bar is also
// labelled with the member's name right next to it.
export const memberColors = [
  { avatar: 'bg-rose-200 text-rose-900', bar: 'bg-rose-500' },
  { avatar: 'bg-sky-200 text-sky-900', bar: 'bg-sky-500' },
  { avatar: 'bg-emerald-200 text-emerald-900', bar: 'bg-emerald-500' },
  { avatar: 'bg-violet-200 text-violet-900', bar: 'bg-violet-500' },
  { avatar: 'bg-orange-200 text-orange-900', bar: 'bg-orange-500' },
  { avatar: 'bg-teal-200 text-teal-900', bar: 'bg-teal-500' },
  { avatar: 'bg-amber-200 text-amber-900', bar: 'bg-amber-500' },
  { avatar: 'bg-cyan-200 text-cyan-900', bar: 'bg-cyan-500' },
  { avatar: 'bg-fuchsia-200 text-fuchsia-900', bar: 'bg-fuchsia-500' },
  { avatar: 'bg-lime-200 text-lime-900', bar: 'bg-lime-600' },
  { avatar: 'bg-indigo-200 text-indigo-900', bar: 'bg-indigo-500' },
  { avatar: 'bg-pink-200 text-pink-900', bar: 'bg-pink-500' },
] as const

export function colorFor(userId: number) {
  return memberColors[userId % memberColors.length]
}
