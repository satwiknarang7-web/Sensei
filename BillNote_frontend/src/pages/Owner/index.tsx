import { FormEvent, ReactNode, useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import toast from 'react-hot-toast'
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Database,
  KeyRound,
  Link2,
  Loader2,
  Pause,
  Play,
  RefreshCw,
  Search,
  Trash2,
  Users,
} from 'lucide-react'
import SenseiBrand from '@/components/SenseiBrand'
import { Input } from '@/components/ui/input'
import { makeResetLink } from '@/services/auth'
import { timeAgo } from '@/services/notebooks'
import {
  deleteUser,
  getLimits,
  getOverview,
  Limit,
  LimitsData,
  listUsers,
  Overview,
  OwnerUser,
  pauseUser,
  saveLimits,
} from '@/services/owner'

const card = 'rounded-2xl bg-[#fffaf1] p-5 shadow-sm ring-1 ring-black/5 sm:p-6'
const sealButton =
  'sensei-seal inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition hover:brightness-110 disabled:opacity-60'

function size(bytes: number | null | undefined) {
  if (bytes === null || bytes === undefined) return '—'
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`
  return `${(bytes / 1024 / 1024 / 1024).toFixed(2)} GB`
}

function Stat({ label, value, note }: { label: string; value: ReactNode; note?: ReactNode }) {
  return (
    <div className="rounded-xl bg-white p-4 ring-1 ring-black/5">
      <p className="text-xs font-medium text-neutral-500">{label}</p>
      <p className="mt-1 font-display text-2xl font-bold">{value}</p>
      {note && <p className="mt-0.5 text-xs text-neutral-500">{note}</p>}
    </div>
  )
}

function Check({ ok, children, fix }: { ok: boolean; children: ReactNode; fix?: ReactNode }) {
  return (
    <li className="flex items-start gap-2.5 text-sm">
      {ok ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" /> : <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />}
      <span>
        {children}
        {!ok && fix && <span className="block text-xs text-neutral-500">{fix}</span>}
      </span>
    </li>
  )
}

// ---------- overview ----------

function OverviewPanel({ data }: { data: Overview }) {
  const { people, content, today, queue, storage, setup } = data
  const video = queue.video || { queued: 0, running: 0 }
  const light = queue.light || { queued: 0, running: 0 }
  const dbPct = storage.database_bytes && storage.database_limit_bytes ? (storage.database_bytes / storage.database_limit_bytes) * 100 : null
  return (
    <>
      <section className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Accounts" value={people.accounts} note={`of ${people.max_accounts} allowed · ${people.paused} paused`} />
        <Stat label="Active in the last day" value={people.active_today} />
        <Stat label="Sources & study tools today" value={today.generations} note={`${today.chat} chat messages`} />
        <Stat label="Working now" value={video.running + light.running}
          note={`${video.queued + light.queued} waiting · ${today.failed_jobs_24h} failed in 24 h`} />
      </section>

      <section className="grid gap-4 md:grid-cols-2">
        <div className={card}>
          <h2 className="flex items-center gap-2 font-display text-lg font-bold"><Database className="h-5 w-5 text-[var(--color-seal)]" /> Storage</h2>
          <p className="mt-3 text-sm text-neutral-600">{storage.database_kind} database</p>
          <p className="font-display text-2xl font-bold">
            {size(storage.database_bytes)}
            {storage.database_limit_bytes && <span className="text-base font-normal text-neutral-500"> of {size(storage.database_limit_bytes)} free</span>}
          </p>
          {dbPct !== null && (
            <div className="mt-2 h-2 overflow-hidden rounded-full bg-neutral-200">
              <div className={`h-full rounded-full ${dbPct > 80 ? 'bg-[var(--color-seal)]' : 'bg-neutral-700'}`} style={{ width: `${Math.min(100, dbPct)}%` }} />
            </div>
          )}
          <p className="mt-3 text-xs text-neutral-500">
            Students' sources and diagrams: {size(storage.content_bytes)} · {content.notebooks} notebooks, {content.sources} sources,{' '}
            {content.study_tools} study tools, {content.chat_messages} chat messages, {content.my_notes} notes
          </p>
        </div>

        <div className={card}>
          <h2 className="flex items-center gap-2 font-display text-lg font-bold"><KeyRound className="h-5 w-5 text-[var(--color-seal)]" /> Setup and safety</h2>
          <ul className="mt-3 space-y-2">
            <Check ok={setup.proxy_secret_set} fix="Add SENSEI_PROXY_SECRET (the same random value) in Render and in Vercel, so only your site can reach the server.">
              Server only accepts requests from your site
            </Check>
            <Check ok={!(setup.signup_mode === 'invite' && !setup.invite_code_set)} fix="Invite-only needs SENSEI_SIGNUP_CODE set on Render; until then nobody can sign up.">
              Sign-up is <b>{setup.signup_mode === 'open' ? 'open to anyone' : setup.signup_mode === 'invite' ? 'invite-only' : 'closed'}</b>
            </Check>
            <Check ok={setup.password_reset_email} fix="Without email, make reset links yourself in the Students list below.">
              Password reset emails
            </Check>
            <Check ok={setup.server_key_set} fix="Optional: GEMINI_API_KEY on Render lets you (and, if you allow it, students) use your key.">
              Your server Gemini key {today.shared_key_limit > 0 ? `is shared: ${today.shared_key_generations} of ${today.shared_key_limit} used today` : 'is only for you'}
            </Check>
          </ul>
        </div>
      </section>
    </>
  )
}

// ---------- students ----------

function UsersPanel({ onChanged }: { onChanged: () => void }) {
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(0)
  const [data, setData] = useState<Awaited<ReturnType<typeof listUsers>> | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [link, setLink] = useState<{ email: string; link: string } | null>(null)

  const load = useCallback(async (q: string, p: number) => {
    try {
      setData(await listUsers(q, p))
    } catch (err: any) {
      toast.error(err?.msg || 'Could not load accounts.')
    }
  }, [])
  useEffect(() => { load('', 0) }, [load])

  const search = (e: FormEvent) => {
    e.preventDefault()
    setPage(0)
    load(query, 0)
  }
  const act = async (u: OwnerUser, what: 'pause' | 'resume' | 'delete' | 'link') => {
    if (what === 'delete' && !window.confirm(`Delete ${u.email} and all their notebooks? This can't be undone.`)) return
    if (what === 'pause' && !window.confirm(`Pause ${u.email}? They are signed out and can't log in until you resume them.`)) return
    setBusy(u.id)
    try {
      if (what === 'link') {
        const res = await makeResetLink(u.email)
        setLink({ email: u.email, link: res.link })
        await navigator.clipboard?.writeText(res.link).catch(() => undefined)
        toast.success('Reset link copied. Send it to them yourself.')
      } else {
        if (what === 'delete') await deleteUser(u.id)
        else await pauseUser(u.id, what === 'pause')
        toast.success(what === 'delete' ? `Deleted ${u.email}` : what === 'pause' ? `Paused ${u.email}` : `${u.email} can log in again`)
        await load(query, page)
        onChanged()
      }
    } catch (err: any) {
      toast.error(err?.msg || 'That didn’t work.')
    } finally {
      setBusy(null)
    }
  }

  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1
  return (
    <section className={card}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="flex items-center gap-2 font-display text-lg font-bold"><Users className="h-5 w-5 text-[var(--color-seal)]" /> Students</h2>
        <form onSubmit={search} className="flex min-w-0 flex-1 justify-end gap-2 sm:max-w-sm">
          <div className="relative min-w-0 flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-neutral-400" />
            <Input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search by email" aria-label="Search by email" className="bg-white pl-9" />
          </div>
          <button type="submit" className="rounded-xl px-3 py-2 text-sm font-semibold ring-1 ring-black/10 hover:bg-white">Search</button>
        </form>
      </div>

      {link && (
        <div className="mt-3 rounded-xl bg-white p-3 text-xs ring-1 ring-black/5">
          <p className="font-medium text-neutral-700">Reset link for {link.email} (works once, for 24 hours):</p>
          <p className="mt-1 break-all font-mono text-neutral-600">{link.link}</p>
        </div>
      )}

      {!data ? (
        <div className="flex justify-center py-10 text-neutral-500"><Loader2 className="h-5 w-5 animate-spin" /></div>
      ) : data.users.length === 0 ? (
        <p className="py-8 text-center text-sm text-neutral-500">No accounts match.</p>
      ) : (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[640px] text-left text-sm">
            <thead className="text-xs uppercase tracking-wide text-neutral-500">
              <tr className="border-b border-black/10">
                <th className="py-2 pr-3 font-semibold">Account</th>
                <th className="py-2 pr-3 font-semibold">Last active</th>
                <th className="py-2 pr-3 font-semibold">Notebooks</th>
                <th className="py-2 pr-3 font-semibold">Storage</th>
                <th className="py-2 pr-3 font-semibold">Today</th>
                <th className="py-2 font-semibold"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {data.users.map(u => (
                <tr key={u.id} className="border-b border-black/5 last:border-0">
                  <td className="py-2.5 pr-3">
                    <p className="font-medium">{u.email}</p>
                    <p className="text-xs text-neutral-500">
                      {u.is_owner ? 'Owner' : u.paused ? <span className="font-semibold text-amber-700">Paused</span> : 'Student'}
                      {' · '}{u.has_gemini_key ? 'own Gemini key' : 'no key yet'} · joined {timeAgo(u.created_at)}
                    </p>
                  </td>
                  <td className="py-2.5 pr-3 text-neutral-600">{u.last_seen_at ? timeAgo(u.last_seen_at) : 'never'}</td>
                  <td className="py-2.5 pr-3 text-neutral-600">{u.notebooks}</td>
                  <td className="py-2.5 pr-3 text-neutral-600">{size(u.storage_bytes)}</td>
                  <td className="py-2.5 pr-3 text-neutral-600">{u.generations_today} made · {u.chat_today} chat</td>
                  <td className="py-2.5">
                    {!u.is_owner && (
                      <div className="flex justify-end gap-1">
                        {busy === u.id ? <Loader2 className="m-2 h-4 w-4 animate-spin text-neutral-400" /> : (
                          <>
                            <button type="button" onClick={() => act(u, 'link')} title={`Make a password reset link for ${u.email}`} className="rounded-lg p-2 text-neutral-500 hover:bg-black/5 hover:text-neutral-900"><Link2 className="h-4 w-4" /></button>
                            <button type="button" onClick={() => act(u, u.paused ? 'resume' : 'pause')} title={u.paused ? `Let ${u.email} log in again` : `Pause ${u.email}`} className="rounded-lg p-2 text-neutral-500 hover:bg-black/5 hover:text-neutral-900">
                              {u.paused ? <Play className="h-4 w-4" /> : <Pause className="h-4 w-4" />}
                            </button>
                            <button type="button" onClick={() => act(u, 'delete')} title={`Delete ${u.email}`} className="rounded-lg p-2 text-neutral-500 hover:bg-red-50 hover:text-red-700"><Trash2 className="h-4 w-4" /></button>
                          </>
                        )}
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && pages > 1 && (
        <div className="mt-3 flex items-center justify-end gap-2 text-sm">
          <button type="button" disabled={page === 0} onClick={() => { setPage(page - 1); load(query, page - 1) }} className="rounded-lg px-2 py-1 hover:bg-black/5 disabled:opacity-30">Previous</button>
          <span className="text-neutral-500">Page {page + 1} of {pages}</span>
          <button type="button" disabled={page + 1 >= pages} onClick={() => { setPage(page + 1); load(query, page + 1) }} className="rounded-lg px-2 py-1 hover:bg-black/5 disabled:opacity-30">Next</button>
        </div>
      )}
    </section>
  )
}

// ---------- limits ----------

const GROUPS: { title: string; names: string[] }[] = [
  { title: 'Accounts', names: ['max_accounts'] },
  { title: 'Each student', names: ['daily_generations', 'daily_chat_messages', 'max_notebooks', 'max_sources_per_notebook', 'max_storage_mb'] },
  { title: 'Sources', names: ['max_video_minutes', 'max_pdf_mb', 'max_pdf_pages', 'max_text_chars'] },
  { title: 'Your server', names: ['concurrent_videos', 'shared_key_daily_generations'] },
]

function LimitsPanel({ onSaved }: { onSaved: () => void }) {
  const [data, setData] = useState<LimitsData | null>(null)
  const [values, setValues] = useState<Record<string, string>>({})
  const [saving, setSaving] = useState(false)

  const apply = (d: LimitsData) => {
    setData(d)
    setValues({ signup_mode: d.signup_mode, ...Object.fromEntries(d.limits.map(l => [l.name, String(l.value)])) })
  }
  useEffect(() => { getLimits().then(apply).catch(() => toast.error('Could not load limits.')) }, [])
  if (!data) return <section className={card}><Loader2 className="mx-auto h-5 w-5 animate-spin text-neutral-500" /></section>

  const byName = Object.fromEntries(data.limits.map(l => [l.name, l])) as Record<string, Limit>
  const changed = Object.entries(values).filter(([k, v]) => (k === 'signup_mode' ? v !== data.signup_mode : String(byName[k]?.value) !== v))

  const save = async (e: FormEvent) => {
    e.preventDefault()
    setSaving(true)
    try {
      const updates = Object.fromEntries(changed.map(([k, v]) => [k, k === 'signup_mode' ? v : Number(v)]))
      apply(await saveLimits(updates))
      toast.success('Saved. New limits apply within a few seconds.')
      onSaved()
    } catch (err: any) {
      toast.error(err?.msg || 'Could not save.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={save} className={card}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-display text-lg font-bold">Limits</h2>
          <p className="text-sm text-neutral-600">They keep your free server, database and Gemini key within their limits. You aren't limited yourself.</p>
        </div>
        <button type="submit" disabled={saving || changed.length === 0} className={sealButton}>
          {saving && <Loader2 className="h-4 w-4 animate-spin" />}
          {changed.length ? `Save ${changed.length} change${changed.length === 1 ? '' : 's'}` : 'Saved'}
        </button>
      </div>

      <div className="mt-5 grid gap-6 md:grid-cols-2">
        <fieldset>
          <legend className="text-xs font-semibold uppercase tracking-wide text-neutral-500">Sign-up</legend>
          <div className="mt-2 flex flex-wrap gap-2">
            {(['open', 'invite', 'closed'] as const).map(mode => (
              <label key={mode} className={`cursor-pointer rounded-xl px-3 py-2 text-sm ring-1 ${values.signup_mode === mode ? 'bg-[var(--color-ink)] text-white ring-transparent' : 'bg-white ring-black/10 hover:bg-neutral-50'}`}>
                <input type="radio" name="signup_mode" value={mode} checked={values.signup_mode === mode} onChange={() => setValues(v => ({ ...v, signup_mode: mode }))} className="sr-only" />
                {mode === 'open' ? 'Open to anyone' : mode === 'invite' ? 'Invite code only' : 'Closed'}
              </label>
            ))}
          </div>
        </fieldset>
        {GROUPS.map(group => (
          <fieldset key={group.title}>
            <legend className="text-xs font-semibold uppercase tracking-wide text-neutral-500">{group.title}</legend>
            <div className="mt-2 space-y-2">
              {group.names.filter(n => byName[n]).map(n => {
                const l = byName[n]
                return (
                  <label key={n} className="flex items-center justify-between gap-3 text-sm">
                    <span className="min-w-0">
                      {l.description}
                      {String(l.default) !== values[n] && <span className="block text-[11px] text-neutral-400">Default {l.default}</span>}
                    </span>
                    <Input type="number" min={l.min} max={l.max} required value={values[n] ?? ''}
                      onChange={e => setValues(v => ({ ...v, [n]: e.target.value }))}
                      className="w-24 shrink-0 bg-white text-right" aria-label={l.description} />
                  </label>
                )
              })}
            </div>
          </fieldset>
        ))}
      </div>
    </form>
  )
}

// ---------- page ----------

export default function OwnerPage() {
  const [overview, setOverview] = useState<Overview | null>(null)
  const [error, setError] = useState('')
  const refresh = useCallback(() => {
    getOverview().then(setOverview).catch((err: any) => setError(err?.msg || 'Could not load the dashboard.'))
  }, [])
  useEffect(refresh, [refresh])

  return (
    <div className="sensei-paper h-screen overflow-y-auto">
      <header className="border-b border-neutral-200 bg-[var(--color-paper)]/80 backdrop-blur">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-4">
          <SenseiBrand to="/notebooks" size="sm" />
          <Link to="/notebooks" className="inline-flex items-center gap-1.5 text-sm font-medium text-neutral-600 hover:text-neutral-900">
            <ArrowLeft className="h-4 w-4" /> Back to notebooks
          </Link>
        </div>
      </header>
      <main className="mx-auto max-w-5xl space-y-5 px-6 py-8">
        <div className="flex items-end justify-between gap-3">
          <div>
            <h1 className="font-display text-3xl font-bold">Owner dashboard</h1>
            <p className="mt-1 text-neutral-600">Who uses your Sensei, how much, and the limits that keep it free.</p>
          </div>
          <button type="button" onClick={refresh} title="Refresh" className="rounded-xl p-2 text-neutral-500 ring-1 ring-black/10 hover:bg-white"><RefreshCw className="h-4 w-4" /></button>
        </div>
        {error && <p className="rounded-xl bg-red-50 p-4 text-sm text-red-800">{error}</p>}
        {overview ? <OverviewPanel data={overview} /> : !error && <div className="flex justify-center py-10 text-neutral-500"><Loader2 className="h-5 w-5 animate-spin" /></div>}
        <UsersPanel onChanged={refresh} />
        <LimitsPanel onSaved={refresh} />
      </main>
    </div>
  )
}
