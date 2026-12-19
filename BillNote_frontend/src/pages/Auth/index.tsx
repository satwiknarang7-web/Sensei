import { FormEvent, ReactNode, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Loader2 } from 'lucide-react'
import hero from '@/assets/sensei-hero.jpg'
import SenseiBrand from '@/components/SenseiBrand'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useAuthStore } from '@/store/authStore'
import { getSenseiStatus } from '@/services/auth'

interface Props {
  mode: 'login' | 'signup'
}

export default function AuthPage({ mode }: Props) {
  const isSignup = mode === 'signup'
  const navigate = useNavigate()
  const logIn = useAuthStore(s => s.logIn)
  const signUp = useAuthStore(s => s.signUp)

  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [invite, setInvite] = useState('')
  const [needsInvite, setNeedsInvite] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    setError('')
    if (isSignup) {
      getSenseiStatus()
        .then(s => setNeedsInvite(s.signup_needs_invite))
        .catch(() => undefined)
    }
  }, [isSignup])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      if (isSignup) {
        await signUp(email.trim(), password, name.trim(), invite.trim())
        navigate('/account?welcome=1', { replace: true })
      } else {
        await logIn(email.trim(), password)
        navigate('/notebooks', { replace: true })
      }
    } catch (err: any) {
      setError(err?.msg || 'Something went wrong. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthShell>
          <h1 className="font-display text-3xl font-bold">
            {isSignup ? 'Create your account' : 'Welcome back'}
          </h1>
          <p className="mt-2 text-neutral-600">
            {isSignup
              ? "Free, and it takes a minute. You'll add your Gemini key next."
              : 'Log in to see your notes and make new ones.'}
          </p>

          <form onSubmit={submit} className="mt-8 space-y-4">
            {isSignup && (
              <div className="space-y-1.5">
                <Label htmlFor="name">Name</Label>
                <Input id="name" value={name} onChange={e => setName(e.target.value)} autoComplete="name" placeholder="What should Sensei call you?" />
              </div>
            )}
            <div className="space-y-1.5">
              <Label htmlFor="email">Email</Label>
              <Input id="email" type="email" required value={email} onChange={e => setEmail(e.target.value)} autoComplete="email" />
            </div>
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <Label htmlFor="password">Password</Label>
                {!isSignup && (
                  <Link
                    to="/forgot-password"
                    state={{ email: email.trim() }}
                    className="text-xs font-medium text-[var(--color-seal)] hover:underline"
                  >
                    Forgot password?
                  </Link>
                )}
              </div>
              <Input
                id="password"
                type="password"
                required
                minLength={isSignup ? 8 : undefined}
                value={password}
                onChange={e => setPassword(e.target.value)}
                autoComplete={isSignup ? 'new-password' : 'current-password'}
              />
              {isSignup && <p className="text-xs text-neutral-500">At least 8 characters.</p>}
            </div>
            {isSignup && needsInvite && (
              <div className="space-y-1.5">
                <Label htmlFor="invite">Invite code</Label>
                <Input id="invite" required value={invite} onChange={e => setInvite(e.target.value)} />
              </div>
            )}

            {error && (
              <p role="alert" className="rounded-lg bg-[var(--color-seal)]/10 px-3 py-2 text-sm text-[var(--color-seal)]">
                {error}
              </p>
            )}

            <button
              type="submit"
              disabled={busy}
              className="sensei-seal flex w-full items-center justify-center gap-2 rounded-xl py-2.5 font-semibold transition hover:brightness-110 disabled:opacity-60"
            >
              {busy && <Loader2 className="h-4 w-4 animate-spin" />}
              {isSignup ? 'Create account' : 'Log in'}
            </button>
          </form>

          <p className="mt-6 text-sm text-neutral-600">
            {isSignup ? 'Already have an account? ' : 'New to Sensei? '}
            <Link to={isSignup ? '/login' : '/signup'} className="font-semibold text-[var(--color-seal)] hover:underline">
              {isSignup ? 'Log in' : 'Create a free account'}
            </Link>
          </p>
    </AuthShell>
  )
}

/** The two-column layout shared by the login, sign-up and password pages. */
export function AuthShell({ children }: { children: ReactNode }) {
  return (
    <div className="sensei-paper grid h-screen overflow-y-auto md:grid-cols-[1fr_1.1fr]">
      <div className="flex flex-col px-6 py-8 sm:px-12">
        <SenseiBrand />
        <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-10">{children}</div>
      </div>
      <div className="relative hidden overflow-hidden md:block">
        <img src={hero} alt="" className="absolute inset-0 h-full w-full object-cover object-[75%_center]" />
        <div className="absolute inset-0 bg-gradient-to-r from-[#f7f1e5] via-transparent to-transparent" />
        <blockquote className="font-display absolute bottom-8 left-16 rounded-2xl bg-[#f7f1e5]/90 px-6 py-4 text-2xl leading-snug font-semibold text-[var(--color-ink)]/85 shadow-sm ring-1 ring-black/5 backdrop-blur">
          “Watch once. Understand for good.”
        </blockquote>
      </div>
    </div>
  )
}
