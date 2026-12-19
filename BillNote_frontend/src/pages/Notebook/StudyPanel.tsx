import { useState } from 'react'
import { AlertCircle, BookOpenText, Brain, Layers, ListChecks, Loader2, Network, NotebookPen, Plus, Trash2 } from 'lucide-react'
import type { UserNote } from '@/services/chat'
import { isWorking, Output, OutputKind, Source, timeAgo } from '@/services/notebooks'
import { outputStatus } from './NotesReader'

interface Props {
  sources: Source[]
  outputs: Output[]
  openId: string | null
  onMake: (kind: OutputKind) => Promise<void>
  onOpen: (o: Output) => void
  onDelete: (o: Output) => void
  notes: UserNote[]
  openNoteId: string | null
  onNewNote: () => Promise<void>
  onOpenNote: (n: UserNote) => void
}

const TOOLS = [
  { kind: 'flashcards' as const, label: 'Flashcards', hint: 'Flip, sort, repeat', icon: Layers },
  { kind: 'quiz' as const, label: 'Quiz', hint: '10 questions, explained', icon: ListChecks },
  { kind: 'mindmap' as const, label: 'Mind map', hint: 'Every topic at a glance', icon: Network },
]
const ICONS: Record<OutputKind, typeof Brain> = { notes: Brain, flashcards: Layers, quiz: ListChecks, mindmap: Network }

export default function StudyPanel({ sources, outputs, openId, onMake, onOpen, onDelete, notes, openNoteId, onNewNote, onOpenNote }: Props) {
  const [busy, setBusy] = useState<OutputKind | null>(null)
  const ticked = sources.filter(s => s.status === 'ready' && s.selected)
  const reading = sources.some(isWorking)

  const make = async (kind: OutputKind) => {
    setBusy(kind)
    try {
      await onMake(kind)
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="px-4 pb-2 pt-4">
        <h2 className="font-display text-lg font-bold">Study tools</h2>
        <p className="mt-0.5 text-xs text-neutral-500">
          {ticked.length
            ? `Uses your ${ticked.length} ticked source${ticked.length === 1 ? '' : 's'}.`
            : reading
              ? 'Your sources are still being read.'
              : 'Tick the sources to study.'}
        </p>
      </div>
      <div className="grid grid-cols-2 gap-2 px-4">
        <button
          type="button"
          onClick={() => make('notes')}
          disabled={!!busy || ticked.length === 0}
          className="col-span-2 flex items-center gap-3 rounded-xl bg-white p-3 text-left shadow-sm ring-1 ring-black/5 transition hover:ring-[var(--color-seal)]/40 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[var(--color-seal)]/10 text-[var(--color-seal)]">
            {busy === 'notes' ? <Loader2 className="h-5 w-5 animate-spin" /> : <BookOpenText className="h-5 w-5" />}
          </span>
          <span>
            <span className="block text-sm font-semibold">Study notes</span>
            <span className="block text-xs text-neutral-500">Explained step by step, with the videos' diagrams</span>
          </span>
        </button>
        {TOOLS.map(t => (
          <button
            key={t.kind}
            type="button"
            onClick={() => make(t.kind)}
            disabled={!!busy || ticked.length === 0}
            className={`${t.kind === 'mindmap' ? 'col-span-2' : ''} flex items-center gap-2.5 rounded-xl bg-white p-2.5 text-left shadow-sm ring-1 ring-black/5 transition hover:ring-[var(--color-seal)]/40 disabled:cursor-not-allowed disabled:opacity-50`}
          >
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--color-paper-deep)] text-neutral-700">
              {busy === t.kind ? <Loader2 className="h-4 w-4 animate-spin" /> : <t.icon className="h-4 w-4" />}
            </span>
            <span className="min-w-0">
              <span className="block text-sm font-semibold leading-tight">{t.label}</span>
              <span className="block truncate text-[11px] text-neutral-500">{t.hint}</span>
            </span>
          </button>
        ))}
      </div>

      <div className="mt-5 min-h-0 flex-1 overflow-y-auto pb-4">
      <h3 className="px-4 text-xs font-semibold uppercase tracking-wide text-neutral-500">Made for you</h3>
      <ul className="mt-1 space-y-1 px-2">
        {outputs.map(o => {
          const working = isWorking(o)
          const failed = o.status === 'failed'
          const Icon = ICONS[o.kind] || Brain
          return (
            <li key={o.id} className={`group flex items-start gap-1 rounded-xl ${openId === o.id ? 'bg-white shadow-sm ring-1 ring-[var(--color-seal)]/25' : 'hover:bg-white/70'}`}>
              <button type="button" onClick={() => onOpen(o)} className="flex min-w-0 flex-1 items-start gap-2.5 p-2.5 text-left">
                <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--color-paper-deep)] text-neutral-600">
                  {working ? <Loader2 className="h-4 w-4 animate-spin text-[var(--color-seal)]" /> : failed ? <AlertCircle className="h-4 w-4 text-red-700" /> : <Icon className="h-4 w-4" />}
                </span>
                <span className="min-w-0">
                  <span className="line-clamp-2 text-sm font-medium leading-snug">{o.title}</span>
                  <span className={`line-clamp-2 text-xs ${failed ? 'text-red-700' : working ? 'text-[var(--color-seal)]' : 'text-neutral-500'}`}>{outputStatus(o)}</span>
                </span>
              </button>
              <button
                type="button"
                onClick={() => window.confirm(`Delete “${o.title}”?`) && onDelete(o)}
                aria-label={`Delete ${o.title}`}
                className="mr-1 mt-2.5 rounded-md p-1.5 text-neutral-400 opacity-100 hover:bg-red-50 hover:text-red-700 sm:opacity-0 sm:group-hover:opacity-100 sm:focus:opacity-100"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </li>
          )
        })}
        {outputs.length === 0 && (
          <li className="mx-2 rounded-xl border border-dashed border-neutral-300 p-4 text-center text-xs text-neutral-500">
            Notes, flashcards, quizzes and mind maps you make appear here. A video gets study notes automatically once it's been read.
          </li>
        )}
      </ul>

      <div className="mt-5 flex items-center justify-between px-4">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-neutral-500">My notes</h3>
        <button type="button" onClick={() => onNewNote().catch(() => undefined)}
          className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-semibold text-[var(--color-seal)] hover:bg-[var(--color-seal)]/10">
          <Plus className="h-3.5 w-3.5" /> New note
        </button>
      </div>
      <ul className="mt-1 space-y-1 px-2">
        {notes.map(n => (
          <li key={n.id}>
            <button type="button" onClick={() => onOpenNote(n)}
              className={`flex w-full items-start gap-2.5 rounded-xl p-2.5 text-left ${openNoteId === n.id ? 'bg-white shadow-sm ring-1 ring-[var(--color-seal)]/25' : 'hover:bg-white/70'}`}>
              <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--color-paper-deep)] text-neutral-600">
                <NotebookPen className="h-4 w-4" />
              </span>
              <span className="min-w-0">
                <span className="line-clamp-2 text-sm font-medium leading-snug">{n.title}</span>
                <span className="text-xs text-neutral-500">Edited {timeAgo(n.updated_at)}</span>
              </span>
            </button>
          </li>
        ))}
        {notes.length === 0 && (
          <li className="mx-2 rounded-xl border border-dashed border-neutral-300 p-4 text-center text-xs text-neutral-500">
            Write your own notes, or save a chat answer with “Save to notes”.
          </li>
        )}
      </ul>
      </div>
    </div>
  )
}
