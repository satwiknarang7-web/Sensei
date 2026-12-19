import { useEffect, useRef, useState } from 'react'
import { Check, Eye, Loader2, Pencil, Trash2, X } from 'lucide-react'
import SafeMarkdown from '@/components/SafeMarkdown'
import { updateNote, UserNote } from '@/services/chat'

const SAVE_AFTER_MS = 800

interface Props {
  note: UserNote
  onChange: (note: UserNote) => void
  onDelete: (note: UserNote) => void
  onClose: () => void
  onSeek: (videoId: string, seconds: number) => void
}

/** A student's own note: Markdown that saves itself as they type. */
export default function NoteEditor({ note, onChange, onDelete, onClose, onSeek }: Props) {
  const [title, setTitle] = useState(note.title)
  const [body, setBody] = useState(note.body)
  const [mode, setMode] = useState<'edit' | 'read'>(note.body ? 'read' : 'edit')
  const [state, setState] = useState<'saved' | 'saving' | 'unsaved' | 'error'>('saved')
  const timer = useRef<number | undefined>(undefined)
  const latest = useRef({ title, body })
  latest.current = { title, body }

  useEffect(() => {
    setTitle(note.title)
    setBody(note.body)
    setMode(note.body ? 'read' : 'edit')
    setState('saved')
  }, [note.id]) // eslint-disable-line react-hooks/exhaustive-deps

  const save = async () => {
    window.clearTimeout(timer.current)
    const { title: t, body: b } = latest.current
    if (t === note.title && b === note.body) return setState('saved')
    setState('saving')
    try {
      onChange(await updateNote(note.id, { title: t, body: b }))
      setState('saved')
    } catch {
      setState('error')
    }
  }

  const changed = () => {
    setState('unsaved')
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(save, SAVE_AFTER_MS)
  }

  // Save anything pending when the note is closed or switched.
  useEffect(() => () => {
    window.clearTimeout(timer.current)
    const { title: t, body: b } = latest.current
    if (t !== note.title || b !== note.body) updateNote(note.id, { title: t, body: b }).then(onChange).catch(() => undefined)
  }, [note.id]) // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <article className="flex h-full min-h-0 flex-col">
      <div className="border-b border-black/5 px-5 py-3">
        <div className="flex items-center justify-between gap-2">
          <p className="text-xs font-semibold uppercase tracking-wide text-neutral-500">My note</p>
          <div className="flex items-center gap-1">
            <div role="tablist" className="flex rounded-lg bg-[var(--color-paper-deep)] p-0.5 text-xs font-medium">
              <button type="button" role="tab" aria-selected={mode === 'edit'} onClick={() => setMode('edit')}
                className={`flex items-center gap-1 rounded-md px-2 py-1 ${mode === 'edit' ? 'bg-white shadow-sm' : 'text-neutral-600'}`}>
                <Pencil className="h-3.5 w-3.5" /> Write
              </button>
              <button type="button" role="tab" aria-selected={mode === 'read'} onClick={() => { save(); setMode('read') }}
                className={`flex items-center gap-1 rounded-md px-2 py-1 ${mode === 'read' ? 'bg-white shadow-sm' : 'text-neutral-600'}`}>
                <Eye className="h-3.5 w-3.5" /> Read
              </button>
            </div>
            <button type="button" onClick={() => window.confirm(`Delete “${title}”?`) && onDelete(note)} title="Delete note"
              className="rounded-lg p-2 text-neutral-500 hover:bg-red-50 hover:text-red-700">
              <Trash2 className="h-4 w-4" />
            </button>
            <button type="button" onClick={() => { save(); onClose() }} aria-label="Close note" className="rounded-lg p-2 text-neutral-500 hover:bg-black/5">
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>
        <input
          value={title}
          maxLength={300}
          aria-label="Note title"
          onChange={e => { setTitle(e.target.value); changed() }}
          onBlur={save}
          className="mt-1 w-full rounded-lg border border-transparent bg-transparent px-1 py-0.5 font-display text-xl font-bold outline-none hover:border-neutral-300 focus:border-[var(--color-seal)] focus:bg-white"
        />
        <p className="mt-0.5 flex items-center gap-1 px-1 text-xs text-neutral-500" aria-live="polite">
          {state === 'saving' && <><Loader2 className="h-3 w-3 animate-spin" /> Saving…</>}
          {state === 'saved' && <><Check className="h-3 w-3" /> Saved</>}
          {state === 'unsaved' && 'Editing…'}
          {state === 'error' && <span className="text-red-700">Couldn't save. Check your connection; it will retry as you type.</span>}
        </p>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {mode === 'edit' ? (
          <textarea
            autoFocus={!note.body}
            value={body}
            onChange={e => { setBody(e.target.value); changed() }}
            onBlur={save}
            aria-label="Note text"
            placeholder={'Write in Markdown: # Heading, **bold**, - lists, $x^2$ for maths…'}
            className="block h-full min-h-[300px] w-full resize-none bg-transparent px-5 py-5 font-mono text-sm leading-relaxed outline-none sm:px-8"
          />
        ) : (
          <div className="mx-auto max-w-3xl px-5 py-6 sm:px-8">
            {body.trim() ? <SafeMarkdown markdown={body} onSeek={onSeek} /> : <p className="text-sm text-neutral-500">This note is empty.</p>}
          </div>
        )}
      </div>
    </article>
  )
}
