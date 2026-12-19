import { FormEvent, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import toast from 'react-hot-toast'
import { ArrowLeft, CheckCircle2, Download, ExternalLink, KeyRound, Loader2, LogOut, ShieldCheck, Trash2 } from 'lucide-react'
import SenseiBrand from '@/components/SenseiBrand'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useAuthStore } from '@/store/authStore'
import { changePassword, deleteMyAccount, downloadMyData, removeGeminiKey, saveGeminiKey, SenseiUser } from '@/services/auth'

const card = 'rounded-2xl bg-[#fffaf1] p-6 shadow-sm ring-1 ring-black/5 sm:p-8'
const sealButton =
  'sensei-seal inline-flex items-center justify-center gap-2 rounded-xl px-5 py-2.5 font-semibold transition hover:brightness-110 disabled:opacity-60'

function mb(bytes: number) {
  return bytes < 1024 * 1024 ? `${Math.max(0, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

function Meter({ label, used, limit, text }: { label: string; used: number; limit: number; text: string }) {
  const pct = Math.min(100, limit ? (used / limit) * 100 : 0)
  return (
    <div>
      <div className="flex justify-between text-xs text-neutral-600">
        <span className="font-medium">{label}</span>
        <span>{text}</span>
      </div>
      <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-neutral-200">
        <div className={`h-full rounded-full ${pct >= 90 ? 'bg-[var(--color-seal)]' : 'bg-neutral-600'}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  )
}

/** Today's use against this Sensei's limits (they keep the free server running for everyone). */
function UsageSummary({ usage }: { usage: SenseiUser['usage'] }) {
  if (!usage) return null
  if (usage.unlimited) {
    return <p className="mt-6 border-t border-neutral-200 pt-4 text-sm text-neutral-600">As the owner, you have no daily limits.</p>
  }
  return (
    <div className="mt-6 space-y-3 border-t border-neutral-200 pt-4">
      <Meter label="New sources and study tools today" used={usage.generations_today} limit={usage.generations_limit}
        text={`${usage.generations_today} of ${usage.generations_limit}`} />
      <Meter label="Storage" used={usage.storage_bytes} limit={usage.storage_limit_bytes}
        text={`${mb(usage.storage_bytes)} of ${mb(usage.storage_limit_bytes)}`} />
      <p className="text-xs text-neutral-500">Daily counts reset at midnight UTC.</p>
    </div>
  )
}

/** Download everything, or delete the account and everything in it. */
function YourData({ isOwner, onDeleted }: { isOwner: boolean; onDeleted: () => void }) {
  const [confirming, setConfirming] = useState(false)
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const remove = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await deleteMyAccount(password)
      toast.success('Your account and everything in it has been deleted.')
      onDeleted()
    } catch (err: any) {
      setError(err?.msg || 'Could not delete the account.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className={card}>
      <h2 className="font-display text-xl font-bold">Your data</h2>
      <p className="mt-1 text-sm text-neutral-600">
        Sensei keeps your notebooks, sources, chats and notes only to show them to you. Your Gemini key is stored encrypted.
      </p>
      <div className="mt-4 flex flex-wrap gap-3">
        <button type="button" onClick={downloadMyData} className="inline-flex items-center gap-2 rounded-xl border border-neutral-300 px-4 py-2 text-sm font-medium hover:bg-white">
          <Download className="h-4 w-4" /> Download my data
        </button>
        {!isOwner && !confirming && (
          <button type="button" onClick={() => setConfirming(true)} className="inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-medium text-red-700 hover:bg-red-50">
            <Trash2 className="h-4 w-4" /> Delete my account
          </button>
        )}
      </div>
      {confirming && (
        <form onSubmit={remove} className="mt-4 rounded-xl bg-red-50 p-4 ring-1 ring-red-200">
          <p className="text-sm font-semibold text-red-900">Delete your account for good?</p>
          <p className="mt-1 text-sm text-red-900/80">
            Every notebook, source, chat, note, flashcard and quiz is deleted right away and can't be brought back.
            Download your data first if you want a copy.
          </p>
          <Label htmlFor="delete-password" className="mt-3 block text-red-900">Type your password to confirm</Label>
          <div className="mt-1.5 flex flex-wrap gap-2">
            <Input id="delete-password" type="password" required autoComplete="current-password" value={password}
              onChange={e => setPassword(e.target.value)} className="min-w-0 flex-1 bg-white" />
            <button type="submit" disabled={busy || !password} className="inline-flex items-center gap-2 rounded-xl bg-red-700 px-4 py-2 text-sm font-semibold text-white hover:bg-red-800 disabled:opacity-60">
              {busy && <Loader2 className="h-4 w-4 animate-spin" />} Delete everything
            </button>
            <button type="button" onClick={() => { setConfirming(false); setPassword(''); setError('') }} className="rounded-xl px-3 py-2 text-sm text-neutral-700 hover:bg-white">
              Cancel
            </button>
          </div>
          {error && <p className="mt-2 text-sm text-red-800">{error}</p>}
        </form>
      )}
      {isOwner && <p className="mt-3 text-xs text-neutral-500">Owner accounts can't be deleted from here.</p>}
    </section>
  )
}

export default function AccountPage() {
  const [params] = useSearchParams()
  const welcome = params.get('welcome') === '1'
  const navigate = useNavigate()
  const user = useAuthStore(s => s.user)
  const setUser = useAuthStore(s => s.setUser)
  const refresh = useAuthStore(s => s.refresh)
  const logOut = useAuthStore(s => s.logOut)

  const [key, setKey] = useState('')
  const [savingKey, setSavingKey] = useState(false)
  const [keyError, setKeyError] = useState('')

  const [currentPw, setCurrentPw] = useState('')
  const [newPw, setNewPw] = useState('')
  const [savingPw, setSavingPw] = useState(false)

  if (!user) return null

  const submitKey = async (e: FormEvent) => {
    e.preventDefault()
    setKeyError('')
    setSavingKey(true)
    try {
      const updated = await saveGeminiKey(key.trim())
      setUser(updated)
      setKey('')
      toast.success('Gemini key saved')
      if (welcome) navigate('/notebooks', { replace: true })
    } catch (err: any) {
      setKeyError(err?.msg || 'Could not save the key.')
    } finally {
      setSavingKey(false)
    }
  }

  const deleteKey = async () => {
    if (!window.confirm('Remove your Gemini key from Sensei? You can add it again any time.')) return
    try {
      await removeGeminiKey()
      await refresh()
      toast.success('Gemini key removed')
    } catch (err: any) {
      toast.error(err?.msg || 'Could not remove the key.')
    }
  }

  const submitPassword = async (e: FormEvent) => {
    e.preventDefault()
    setSavingPw(true)
    try {
      await changePassword(currentPw, newPw)
      setCurrentPw('')
      setNewPw('')
      toast.success('Password changed')
    } catch (err: any) {
      toast.error(err?.msg || 'Could not change the password.')
    } finally {
      setSavingPw(false)
    }
  }

  const doLogOut = async () => {
    await logOut()
    navigate('/', { replace: true })
  }

  return (
    <div className="sensei-paper h-screen overflow-y-auto">
      <header className="border-b border-neutral-200 bg-[var(--color-paper)]/80 backdrop-blur">
        <div className="mx-auto flex max-w-3xl items-center justify-between px-6 py-4">
          <SenseiBrand to="/notebooks" size="sm" />
          <Link to="/notebooks" className="inline-flex items-center gap-1.5 text-sm font-medium text-neutral-600 hover:text-neutral-900">
            <ArrowLeft className="h-4 w-4" /> Back to notebooks
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-3xl space-y-6 px-6 py-10">
        <div>
          <h1 className="font-display text-3xl font-bold">
            {welcome ? `Welcome${user.name ? `, ${user.name}` : ''}!` : 'Your account'}
          </h1>
          <p className="mt-1 text-neutral-600">
            {welcome ? 'One last step: add your free Gemini key so Sensei can watch videos for you.' : user.email}
          </p>
        </div>

        {/* Gemini key */}
        <section className={card}>
          <div className="flex items-start justify-between gap-4">
            <div>
              <h2 className="font-display flex items-center gap-2 text-xl font-bold">
                <KeyRound className="h-5 w-5 text-[var(--color-seal)]" /> Gemini API key
              </h2>
              <p className="mt-1 text-sm text-neutral-600">
                Sensei uses your own free key from Google to watch videos and write your notes.
              </p>
            </div>
            {user.has_gemini_key && (
              <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700 ring-1 ring-emerald-200">
                <CheckCircle2 className="h-3.5 w-3.5" /> Key saved
              </span>
            )}
          </div>

          {!user.has_gemini_key && (
            <ol className="mt-5 space-y-2 text-sm text-neutral-700">
              <li>
                1. Open{' '}
                <a
                  href="https://aistudio.google.com/apikey"
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 font-semibold text-[var(--color-seal)] hover:underline"
                >
                  Google AI Studio <ExternalLink className="h-3.5 w-3.5" />
                </a>{' '}
                and sign in with Google.
              </li>
              <li>2. Click “Create API key” and copy it.</li>
              <li>3. Paste it below. Sensei checks it with Google before saving it, encrypted.</li>
            </ol>
          )}

          <form onSubmit={submitKey} className="mt-5 flex flex-col gap-3 sm:flex-row">
            <Input
              type="password"
              value={key}
              onChange={e => setKey(e.target.value)}
              placeholder={user.has_gemini_key ? 'Paste a new key to replace the saved one' : 'Paste your key (starts with AIza…)'}
              autoComplete="off"
              spellCheck={false}
              className="flex-1 bg-white"
            />
            <button type="submit" disabled={savingKey || !key.trim()} className={sealButton}>
              {savingKey && <Loader2 className="h-4 w-4 animate-spin" />}
              {savingKey ? 'Checking…' : user.has_gemini_key ? 'Replace key' : 'Save key'}
            </button>
          </form>
          {keyError && <p className="mt-2 text-sm text-[var(--color-seal)]">{keyError}</p>}

          {user.has_gemini_key && (
            <button onClick={deleteKey} className="mt-4 text-sm text-neutral-500 underline hover:text-neutral-800">
              Remove my key
            </button>
          )}
          {user.uses_shared_key && (
            <p className="mt-4 text-sm text-neutral-500">
              Until you add one, this Sensei lets you use its shared key for a few notes a day.
            </p>
          )}

          <UsageSummary usage={user.usage} />
        </section>

        {welcome && !user.has_gemini_key && (
          <p className="text-center text-sm text-neutral-500">
            <Link to="/notebooks" className="underline hover:text-neutral-800">Skip for now</Link>: you can add it later from your account.
          </p>
        )}

        {!welcome && (
          <>
            <section className={card}>
              <h2 className="font-display text-xl font-bold">Change password</h2>
              <form onSubmit={submitPassword} className="mt-4 grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="current">Current password</Label>
                  <Input id="current" type="password" required value={currentPw} onChange={e => setCurrentPw(e.target.value)} autoComplete="current-password" className="bg-white" />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="new">New password</Label>
                  <Input id="new" type="password" required minLength={8} value={newPw} onChange={e => setNewPw(e.target.value)} autoComplete="new-password" className="bg-white" />
                </div>
                <div className="sm:col-span-2">
                  <button type="submit" disabled={savingPw} className={sealButton}>
                    {savingPw && <Loader2 className="h-4 w-4 animate-spin" />}
                    Change password
                  </button>
                </div>
              </form>
            </section>

            {user.is_admin && (
              <Link to="/owner" className={`${card} flex items-center gap-4 transition hover:ring-[var(--color-seal)]/40`}>
                <ShieldCheck className="h-8 w-8 shrink-0 text-[var(--color-seal)]" />
                <span>
                  <span className="block font-display text-xl font-bold">Owner dashboard</span>
                  <span className="block text-sm text-neutral-600">Students, usage, storage, limits and reset links.</span>
                </span>
              </Link>
            )}

            <YourData isOwner={user.is_admin} onDeleted={() => { useAuthStore.setState({ status: 'signed_out', user: null }); navigate('/', { replace: true }) }} />

            <section className={`${card} flex flex-wrap items-center justify-between gap-4`}>
              <div>
                <p className="font-semibold">{user.name || user.email}</p>
                <p className="text-sm text-neutral-500">{user.is_admin ? 'Owner' : 'Student'} · {user.email}</p>
              </div>
              <div className="flex gap-2">
                <button onClick={doLogOut} className="inline-flex items-center gap-2 rounded-xl border border-neutral-300 px-4 py-2 text-sm font-medium hover:bg-white">
                  <LogOut className="h-4 w-4" /> Log out
                </button>
              </div>
            </section>
          </>
        )}
      </main>
    </div>
  )
}
