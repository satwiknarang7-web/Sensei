import { FormEvent, useState } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { Loader2, MailCheck } from 'lucide-react'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { forgotPassword } from '@/services/auth'
import { useAuthStore } from '@/store/authStore'
import { AuthShell } from '@/pages/Auth'

const buttonClass =
  'sensei-seal flex w-full items-center justify-center gap-2 rounded-xl py-2.5 font-semibold transition hover:brightness-110 disabled:opacity-60'

function ErrorNote({ text }: { text: string }) {
  if (!text) return null
  return (
    <p role="alert" className="rounded-lg bg-[var(--color-seal)]/10 px-3 py-2 text-sm text-[var(--color-seal)]">
      {text}
    </p>
  )
}

export function ForgotPasswordPage() {
  const location = useLocation()
  const [email, setEmail] = useState<string>((location.state as any)?.email || '')
  const [busy, setBusy] = useState(false)
  const [sent, setSent] = useState(false)
  const [error, setError] = useState('')

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      await forgotPassword(email.trim())
      setSent(true)
    } catch (err: any) {
      setError(err?.msg || 'Something went wrong. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthShell>
      {sent ? (
        <>
          <div className="mb-5 flex h-12 w-12 items-center justify-center rounded-full bg-[var(--color-seal)]/10 text-[var(--color-seal)]">
            <MailCheck className="h-6 w-6" />
          </div>
          <h1 className="font-display text-3xl font-bold">Check your inbox</h1>
          <p className="mt-2 text-neutral-600">
            If an account uses <span className="font-medium text-neutral-800">{email.trim()}</span>, we've
            sent it a link to choose a new password. The link works for one hour.
          </p>
          <p className="mt-4 text-sm text-neutral-500">
            Nothing after a few minutes? Check your spam folder, or{' '}
            <button type="button" onClick={() => setSent(false)} className="font-medium text-[var(--color-seal)] hover:underline">
              try again
            </button>
            .
          </p>
        </>
      ) : (
        <>
          <h1 className="font-display text-3xl font-bold">Forgot your password?</h1>
          <p className="mt-2 text-neutral-600">
            Enter the email you signed up with and we'll send you a link to choose a new one.
          </p>
          <form onSubmit={submit} className="mt-8 space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="email">Email</Label>
              <Input
                id="email"
                type="email"
                required
                autoFocus
                value={email}
                onChange={e => setEmail(e.target.value)}
                autoComplete="email"
              />
            </div>
            <ErrorNote text={error} />
            <button type="submit" disabled={busy} className={buttonClass}>
              {busy && <Loader2 className="h-4 w-4 animate-spin" />}
              Send reset link
            </button>
          </form>
        </>
      )}
      <p className="mt-6 text-sm text-neutral-600">
        Remembered it?{' '}
        <Link to="/login" className="font-semibold text-[var(--color-seal)] hover:underline">
          Back to log in
        </Link>
      </p>
    </AuthShell>
  )
}

export function ResetPasswordPage() {
  const [params] = useSearchParams()
  const token = params.get('token') || ''
  const navigate = useNavigate()
  const resetPassword = useAuthStore(s => s.resetPassword)
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    if (password !== confirm) {
      setError("The two passwords don't match.")
      return
    }
    setBusy(true)
    try {
      await resetPassword(token, password)
      navigate('/notebooks', { replace: true })
    } catch (err: any) {
      setError(err?.msg || 'Something went wrong. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  if (!token) {
    return (
      <AuthShell>
        <h1 className="font-display text-3xl font-bold">This link is incomplete</h1>
        <p className="mt-2 text-neutral-600">
          Open the link from your email again, or ask for a new one.
        </p>
        <Link to="/forgot-password" className={`${buttonClass} mt-8`}>
          Get a new link
        </Link>
      </AuthShell>
    )
  }

  return (
    <AuthShell>
      <h1 className="font-display text-3xl font-bold">Choose a new password</h1>
      <p className="mt-2 text-neutral-600">
        You'll be logged in afterwards, and signed out everywhere else.
      </p>
      <form onSubmit={submit} className="mt-8 space-y-4">
        <div className="space-y-1.5">
          <Label htmlFor="password">New password</Label>
          <Input
            id="password"
            type="password"
            required
            minLength={8}
            autoFocus
            value={password}
            onChange={e => setPassword(e.target.value)}
            autoComplete="new-password"
          />
          <p className="text-xs text-neutral-500">At least 8 characters.</p>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="confirm">Type it again</Label>
          <Input
            id="confirm"
            type="password"
            required
            minLength={8}
            value={confirm}
            onChange={e => setConfirm(e.target.value)}
            autoComplete="new-password"
          />
        </div>
        <ErrorNote text={error} />
        <button type="submit" disabled={busy} className={buttonClass}>
          {busy && <Loader2 className="h-4 w-4 animate-spin" />}
          Save new password
        </button>
      </form>
      {error && /expired|used/i.test(error) && (
        <p className="mt-4 text-sm text-neutral-600">
          <Link to="/forgot-password" className="font-semibold text-[var(--color-seal)] hover:underline">
            Send me a new link
          </Link>
        </p>
      )}
    </AuthShell>
  )
}
