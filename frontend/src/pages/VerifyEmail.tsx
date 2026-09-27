import { useEffect, useRef } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useVerifyEmail } from '../api/hooks'
import { AuthLayout } from '../components/AuthLayout'
import { ErrorNote, Spinner } from '../components/ui'
import { btnPrimary } from '../styles'

/** Lands here from the link a verification email sends (see
 * backend/app/services/email.py's verify_url, {FRONTEND_URL}/verify-email?token=...).
 * Calls the endpoint itself, once, on mount - there's nothing for the person to
 * fill in, the token in the URL is the whole request. */
export default function VerifyEmail() {
  const [params] = useSearchParams()
  const token = params.get('token')
  const verify = useVerifyEmail()
  // StrictMode double-invokes effects in dev, and a token is single-use (see
  // routers/auth.py's verify_email) - without this guard the second call would
  // show a confusing "invalid or expired" error immediately after a real success.
  const requested = useRef(false)

  useEffect(() => {
    if (token && !requested.current) {
      requested.current = true
      verify.mutate(token)
    }
  }, [token, verify])

  return (
    <AuthLayout title="Verifying your email" subtitle="Almost there.">
      {!token && (
        <ErrorNote error={new Error('This link is missing its verification token. Check the link in your email, or request a new one.')} />
      )}
      {token && verify.isPending && <Spinner label="Verifying…" />}
      {token && verify.isError && <ErrorNote error={verify.error} />}
      {verify.isSuccess && (
        <p role="status" className="text-sm font-medium text-forest-700">
          {verify.data.message}
        </p>
      )}
      {(verify.isSuccess || verify.isError || !token) && (
        <Link to="/login" className={`${btnPrimary} mt-4 inline-flex`}>
          Go to sign in
        </Link>
      )}
    </AuthLayout>
  )
}
