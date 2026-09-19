import { colorFor } from '../styles'
import type { User } from '../api/types'

const sizes = { sm: 'h-7 w-7 text-xs', md: 'h-10 w-10 text-sm' } as const

export function Avatar({ user, size = 'md' }: { user: User; size?: keyof typeof sizes }) {
  if (user.avatar_url) {
    return <img src={user.avatar_url} alt="" className={`${sizes[size]} rounded-full object-cover`} />
  }
  // No avatar is set by the join flow, so initials on a per-person colour is the norm.
  const initials = user.name
    .split(' ')
    .map((part) => part[0])
    .slice(0, 2)
    .join('')
    .toUpperCase()
  return (
    <span
      aria-hidden="true"
      className={`inline-flex shrink-0 items-center justify-center rounded-full font-semibold ${sizes[size]} ${colorFor(user.id).avatar}`}
    >
      {initials}
    </span>
  )
}
