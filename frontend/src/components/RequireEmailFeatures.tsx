import { Link, Outlet } from 'react-router-dom'
import { useAuthConfig } from '../api/hooks'
import { AuthLayout } from './AuthLayout'
import { Spinner } from './ui'

/**
 * Route guard for the pages that only make sense with an email service behind them
 * (verify email, forgot password, reset password): with EMAIL_FEATURES_ENABLED off
 * on the server, their backend routes all answer 404, so a form here could only
 * ever fail - show a plain explanation instead. If the config can't be read at all
 * the pages render anyway and surface their own request errors, rather than this
 * guessing "off" from a network hiccup.
 */
export function RequireEmailFeatures() {
  const config = useAuthConfig()
  if (config.isPending) return <Spinner />
  if (config.data && !config.data.email_features_enabled) {
    return (
      <AuthLayout title="Not available here" subtitle="Email is turned off on this server.">
        <p className="text-ink-700">
          Email verification and emailed password resets aren’t in use on this server. If you’re locked out of your
          account, ask whoever runs this club’s server to reset your password for you.
        </p>
        <Link
          to="/login"
          className="mt-4 inline-block text-sm font-semibold text-burgundy-800 underline underline-offset-2 hover:text-burgundy-900"
        >
          Back to sign in
        </Link>
      </AuthLayout>
    )
  }
  return <Outlet />
}
