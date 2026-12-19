import { useState } from 'react'
import { AlertCircle, FileText, Globe, Loader2, MoreVertical, Plus, RotateCcw, Trash2, Type, X, Youtube } from 'lucide-react'
import { fmtTime, isWorking, ordinal, Source } from '@/services/notebooks'

const ICONS = { youtube: Youtube, pdf: FileText, text: Type, web: Globe }

export function statusLine(s: Source): string {
  if (s.status === 'queued') {
    if (!s.queue_position || s.queue_position <= 1) return s.kind === 'youtube' ? 'Queued · next in line' : 'Queued'
    return `Queued · ${ordinal(s.queue_position)} in line`
  }
  if (s.status === 'processing') return s.progress ? `${s.progress}…` : 'Reading…'
  if (s.status === 'failed') return s.error || 'Could not be read'
  if (s.status === 'cancelled') return 'Cancelled'
  if (s.kind === 'youtube') return [s.duration_seconds ? fmtTime(s.duration_seconds) : null, s.channel].filter(Boolean).join(' · ') || 'Video'
  if (s.kind === 'pdf') return s.pages ? `PDF · ${s.pages} page${s.pages === 1 ? '' : 's'}` : 'PDF'
  if (s.kind === 'web') {
    try {
      return new URL(s.url || '').hostname.replace(/^www\./, '')
    } catch {
      return 'Web page'
    }
  }
  return 'Pasted text'
}

interface Props {
  sources: Source[]
  openId: string | null
  onOpen: (s: Source) => void
  onAdd: () => void
  onToggle: (s: Source, selected: boolean) => void
  onToggleAll: (selected: boolean) => void
  onCancel: (s: Source) => void
  onRetry: (s: Source) => void
  onRemove: (s: Source) => void
}

function SourceRow({ s, open, ...p }: { s: Source; open: boolean } & Omit<Props, 'sources' | 'openId' | 'onAdd' | 'onToggleAll'>) {
  const [menu, setMenu] = useState(false)
  const Icon = ICONS[s.kind]
  const working = isWorking(s)
  const ready = s.status === 'ready'
  const bad = s.status === 'failed' || s.status === 'cancelled'

  return (
    <li className={`group relative rounded-xl transition ${open ? 'bg-white shadow-sm ring-1 ring-[var(--color-seal)]/25' : 'hover:bg-white/70'}`}>
      <div className="flex items-start gap-2.5 p-2.5">
        <input
          type="checkbox"
          checked={ready && s.selected}
          disabled={!ready}
          onChange={e => p.onToggle(s, e.target.checked)}
          aria-label={`Use “${s.title}” in study tools`}
          className="mt-2.5 h-4 w-4 shrink-0 accent-[var(--color-seal)] disabled:opacity-30"
        />
        <button type="button" onClick={() => p.onOpen(s)} className="flex min-w-0 flex-1 items-start gap-2.5 text-left">
          {s.kind === 'youtube' && s.cover ? (
            <span className="relative mt-0.5 h-9 w-14 shrink-0 overflow-hidden rounded-md bg-neutral-200">
              <img src={s.cover} alt="" className="h-full w-full object-cover" loading="lazy" />
              <Youtube className="absolute bottom-0.5 right-0.5 h-3 w-3 text-white drop-shadow" />
            </span>
          ) : (
            <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-[var(--color-paper-deep)] text-neutral-600">
              <Icon className="h-4 w-4" />
            </span>
          )}
          <span className="min-w-0 flex-1">
            <span className="line-clamp-2 text-sm font-medium leading-snug text-neutral-900">{s.title}</span>
            <span className={`mt-0.5 flex items-start gap-1 text-xs ${bad ? 'text-red-700' : working ? 'text-[var(--color-seal)]' : 'text-neutral-500'}`}>
              {working && <Loader2 className={`mt-0.5 h-3 w-3 shrink-0 ${s.status === 'processing' ? 'animate-spin' : 'opacity-60'}`} />}
              {s.status === 'failed' && <AlertCircle className="mt-0.5 h-3 w-3 shrink-0" />}
              <span className="line-clamp-3">{statusLine(s)}</span>
            </span>
          </span>
        </button>
        <button
          type="button"
          aria-label={`Options for ${s.title}`}
          onClick={() => setMenu(m => !m)}
          className="mt-1 rounded-md p-1 text-neutral-400 opacity-100 hover:bg-black/5 hover:text-neutral-800 sm:opacity-0 sm:group-hover:opacity-100 sm:focus:opacity-100"
        >
          <MoreVertical className="h-4 w-4" />
        </button>
      </div>

      {(s.status === 'queued' || bad) && (
        <div className="flex gap-2 px-2.5 pb-2.5 pl-[3.25rem]">
          {s.status === 'queued' && (
            <button type="button" onClick={() => p.onCancel(s)} className="inline-flex items-center gap-1 rounded-lg border border-neutral-300 bg-white px-2 py-1 text-xs font-medium hover:bg-neutral-50">
              <X className="h-3 w-3" /> Cancel
            </button>
          )}
          {bad && s.kind !== 'text' && (
            <button type="button" onClick={() => p.onRetry(s)} className="inline-flex items-center gap-1 rounded-lg border border-neutral-300 bg-white px-2 py-1 text-xs font-medium hover:bg-neutral-50">
              <RotateCcw className="h-3 w-3" /> Try again
            </button>
          )}
          {bad && (
            <button type="button" onClick={() => p.onRemove(s)} className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-red-700 hover:bg-red-50">
              <Trash2 className="h-3 w-3" /> Remove
            </button>
          )}
        </div>
      )}

      {menu && (
        <div className="absolute right-2 top-10 z-10 w-44 overflow-hidden rounded-xl bg-white py-1 text-sm shadow-lg ring-1 ring-black/10" onMouseLeave={() => setMenu(false)}>
          {s.status === 'processing' && (
            <button type="button" onClick={() => { setMenu(false); p.onCancel(s) }} className="flex w-full items-center gap-2 px-3 py-2 hover:bg-neutral-100">
              <X className="h-4 w-4" /> Stop reading
            </button>
          )}
          <button type="button" onClick={() => { setMenu(false); p.onRemove(s) }} className="flex w-full items-center gap-2 px-3 py-2 text-red-700 hover:bg-red-50">
            <Trash2 className="h-4 w-4" /> Remove source
          </button>
        </div>
      )}
    </li>
  )
}

export default function SourcesPanel({ sources, openId, onAdd, onToggleAll, ...rest }: Props) {
  const ready = sources.filter(s => s.status === 'ready')
  const allTicked = ready.length > 0 && ready.every(s => s.selected)

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-center justify-between gap-2 px-4 pb-2 pt-4">
        <h2 className="font-display text-lg font-bold">Sources</h2>
        <button type="button" onClick={onAdd} className="sensei-seal inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-semibold transition hover:brightness-110">
          <Plus className="h-4 w-4" /> Add
        </button>
      </div>
      {ready.length > 0 && (
        <label className="mx-4 mb-1 flex cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-neutral-600 hover:bg-white/60">
          <input type="checkbox" checked={allTicked} onChange={e => onToggleAll(e.target.checked)} className="h-4 w-4 accent-[var(--color-seal)]" />
          Use all ready sources ({ready.filter(s => s.selected).length}/{ready.length} ticked)
        </label>
      )}
      <ul className="min-h-0 flex-1 space-y-1 overflow-y-auto px-2 pb-4">
        {sources.map(s => (
          <SourceRow key={s.id} s={s} open={openId === s.id} {...rest} />
        ))}
        {sources.length === 0 && (
          <li className="mx-2 mt-2 rounded-xl border border-dashed border-neutral-300 p-4 text-center text-sm text-neutral-500">
            No sources yet. Add a video, PDF, web page or your own text.
          </li>
        )}
      </ul>
    </div>
  )
}
