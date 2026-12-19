import { DragEvent, FormEvent, useEffect, useRef, useState } from 'react'
import { FileText, Globe, Loader2, Type, Upload, X, Youtube } from 'lucide-react'
import { addPdf, addText, addWebPage, addYouTube, ordinal, Source } from '@/services/notebooks'

export type AddTab = 'youtube' | 'pdf' | 'text' | 'web'

const TABS: { id: AddTab; label: string; icon: typeof Youtube }[] = [
  { id: 'youtube', label: 'YouTube', icon: Youtube },
  { id: 'pdf', label: 'PDF or slides', icon: FileText },
  { id: 'text', label: 'Paste text', icon: Type },
  { id: 'web', label: 'Web page', icon: Globe },
]

const MAX_PDF_MB = 4

interface Props {
  notebookId: string
  initialTab: AddTab
  onClose: () => void
  onAdded: (source: Source) => void
}

export default function AddSourceDialog({ notebookId, initialTab, onClose, onAdded }: Props) {
  const [tab, setTab] = useState<AddTab>(initialTab)
  const [url, setUrl] = useState('')
  const [title, setTitle] = useState('')
  const [text, setText] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [dragging, setDragging] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const fileInput = useRef<HTMLInputElement>(null)

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && !busy && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [busy, onClose])

  const switchTab = (t: AddTab) => {
    setTab(t)
    setError('')
  }

  const pickFile = (f: File | undefined | null) => {
    setError('')
    if (!f) return
    if (!/\.pdf$/i.test(f.name) && f.type !== 'application/pdf') {
      setError('Choose a PDF file. Slides can be saved as PDF from PowerPoint, Keynote or Google Slides.')
      return
    }
    if (f.size > MAX_PDF_MB * 1024 * 1024) {
      setError(`That file is ${(f.size / 1024 / 1024).toFixed(1)} MB; PDFs can be up to ${MAX_PDF_MB} MB.`)
      return
    }
    setFile(f)
  }

  const onDrop = (e: DragEvent) => {
    e.preventDefault()
    setDragging(false)
    pickFile(e.dataTransfer.files?.[0])
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      let source: Source
      if (tab === 'youtube') source = await addYouTube(notebookId, url.trim())
      else if (tab === 'web') source = await addWebPage(notebookId, url.trim())
      else if (tab === 'text') source = await addText(notebookId, title.trim(), text)
      else {
        if (!file) throw { msg: 'Choose a PDF first.' }
        source = await addPdf(notebookId, file)
      }
      onAdded(source)
    } catch (err: any) {
      setError(err?.msg || 'That source could not be added. Please try again.')
      setBusy(false)
    }
  }

  const canSubmit =
    (tab === 'youtube' || tab === 'web') ? url.trim().length > 3 : tab === 'text' ? text.trim().length >= 20 : !!file

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/35 p-0 sm:items-center sm:p-4" onClick={() => !busy && onClose()}>
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="add-source-title"
        onClick={e => e.stopPropagation()}
        className="max-h-[92vh] w-full overflow-y-auto rounded-t-3xl bg-[#fffaf1] p-5 shadow-2xl sm:max-w-xl sm:rounded-3xl sm:p-7"
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id="add-source-title" className="font-display text-2xl font-bold">Add a source</h2>
            <p className="mt-1 text-sm text-neutral-600">Sensei reads it, then you can study it with your other sources.</p>
          </div>
          <button type="button" onClick={onClose} disabled={busy} aria-label="Close" className="rounded-lg p-1.5 text-neutral-500 hover:bg-black/5">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div role="tablist" className="mt-5 grid grid-cols-2 gap-2 sm:grid-cols-4">
          {TABS.map(t => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={tab === t.id}
              onClick={() => switchTab(t.id)}
              className={`flex flex-col items-center gap-1.5 rounded-xl border px-2 py-3 text-xs font-semibold transition ${
                tab === t.id
                  ? 'border-[var(--color-seal)] bg-[var(--color-seal)]/5 text-[var(--color-seal)]'
                  : 'border-neutral-200 bg-white text-neutral-600 hover:border-neutral-300'
              }`}
            >
              <t.icon className="h-5 w-5" />
              {t.label}
            </button>
          ))}
        </div>

        <form onSubmit={submit} className="mt-5 space-y-3">
          {(tab === 'youtube' || tab === 'web') && (
            <div>
              <label htmlFor="source-url" className="text-sm font-medium text-neutral-700">
                {tab === 'youtube' ? 'YouTube link' : 'Web page address'}
              </label>
              <input
                id="source-url"
                autoFocus
                type="url"
                inputMode="url"
                value={url}
                onChange={e => setUrl(e.target.value)}
                placeholder={tab === 'youtube' ? 'https://www.youtube.com/watch?v=…' : 'https://en.wikipedia.org/wiki/…'}
                className="mt-1.5 h-11 w-full rounded-xl border border-neutral-300 bg-white px-3 outline-none focus:border-[var(--color-seal)]"
              />
              <p className="mt-1.5 text-xs text-neutral-500">
                {tab === 'youtube'
                  ? 'Public videos up to 2 hours. Sensei watches it, grabs its diagrams and writes study notes. If videos are already being read, yours waits in line.'
                  : 'Articles and other pages with readable text. Pages behind a login or built only with JavaScript can be pasted as text instead.'}
              </p>
            </div>
          )}

          {tab === 'text' && (
            <>
              <div>
                <label htmlFor="source-title" className="text-sm font-medium text-neutral-700">Title (optional)</label>
                <input
                  id="source-title"
                  value={title}
                  maxLength={200}
                  onChange={e => setTitle(e.target.value)}
                  placeholder="e.g. Lecture 3 notes"
                  className="mt-1.5 h-11 w-full rounded-xl border border-neutral-300 bg-white px-3 outline-none focus:border-[var(--color-seal)]"
                />
              </div>
              <div>
                <label htmlFor="source-text" className="text-sm font-medium text-neutral-700">Text</label>
                <textarea
                  id="source-text"
                  autoFocus
                  value={text}
                  onChange={e => setText(e.target.value)}
                  rows={9}
                  placeholder="Paste your notes, an article or a chapter here…"
                  className="mt-1.5 w-full resize-y rounded-xl border border-neutral-300 bg-white p-3 text-sm outline-none focus:border-[var(--color-seal)]"
                />
                <p className="mt-1 text-right text-xs text-neutral-500">{text.length.toLocaleString()} / 200,000 characters</p>
              </div>
            </>
          )}

          {tab === 'pdf' && (
            <div
              onDragOver={e => { e.preventDefault(); setDragging(true) }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
              onClick={() => fileInput.current?.click()}
              onKeyDown={e => (e.key === 'Enter' || e.key === ' ') && fileInput.current?.click()}
              role="button"
              tabIndex={0}
              className={`flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-4 py-10 text-center transition ${
                dragging ? 'border-[var(--color-seal)] bg-[var(--color-seal)]/5' : 'border-neutral-300 bg-white hover:border-neutral-400'
              }`}
            >
              <Upload className="h-7 w-7 text-neutral-500" />
              {file ? (
                <p className="mt-3 font-medium text-neutral-800">{file.name} <span className="text-neutral-500">({(file.size / 1024 / 1024).toFixed(1)} MB)</span></p>
              ) : (
                <p className="mt-3 font-medium text-neutral-800">Drop a PDF here, or click to choose one</p>
              )}
              <p className="mt-1 text-xs text-neutral-500">Up to {MAX_PDF_MB} MB and 100 pages. Scanned pages are read too.</p>
              <input ref={fileInput} type="file" accept="application/pdf,.pdf" className="hidden" onChange={e => pickFile(e.target.files?.[0])} />
            </div>
          )}

          {error && <p role="alert" className="rounded-xl bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p>}

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={onClose} disabled={busy} className="rounded-xl px-4 py-2.5 text-sm font-medium hover:bg-black/5">Cancel</button>
            <button type="submit" disabled={!canSubmit || busy} className="sensei-seal inline-flex items-center gap-2 rounded-xl px-5 py-2.5 text-sm font-semibold transition hover:brightness-110 disabled:opacity-50">
              {busy && <Loader2 className="h-4 w-4 animate-spin" />}
              {tab === 'pdf' && busy ? 'Uploading…' : 'Add source'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export function addedMessage(s: Source) {
  if (s.status === 'queued' && s.queue_position && s.queue_position > 1) {
    return `Added. It's ${ordinal(s.queue_position)} in line: videos are read two at a time.`
  }
  return s.status === 'ready' ? 'Source added' : 'Added. Sensei is reading it now.'
}
