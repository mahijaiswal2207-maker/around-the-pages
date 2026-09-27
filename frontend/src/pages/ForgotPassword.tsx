import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { useForgotPassword } from '../api/hooks'
import { AuthLayout } from '../components/AuthLayout'
import { ErrorNote } from '../components/ui'
import { btnPrimary, inputClass } from '../styles'

export default function ForgotPassword() {
  const forgot = useForgotPassword()
  const [email, setEmail] = useState('')

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    forgot.mutate(email)
  }

  return (
    <AuthLayout title="Reset your password" subtitle="We'll email you a link to choose a new one.">
      {forgot.isSuccess ? (
        // The backend deliberately returns this same message whether or not the
        // email is registered (see routers/auth.py's forgot_password) - showing
        // anything more specific here would undo that on the frontend.
        <p role="status" className="text-sm text-ink-700">
          {forgot.data.message}
        </p>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4">
          <div>
            <label htmlFor="email" className="mb-1 block text-sm font-medium">
              Email
            </label>
            <input
              id="email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              autoComplete="email"
              placeholder="you@example.com"
              className={inputClass}
            />
          </div>
          {forgot.isError && <ErrorNote error={forgot.error} />}
          <button type="submit" disabled={forgot.isPending} className={`${btnPrimary} w-full`}>
            {forgot.isPending ? 'Sending…' : 'Send reset link'}
          </button>
        </form>
      )}

      <p className="mt-5 text-center text-sm text-ink-600">
        <Link to="/login" className="font-semibold text-burgundy-800 underline underline-offset-2 hover:text-burgundy-900">
          Back to sign in
        </Link>
      </p>
    </AuthLayout>
  )
}
