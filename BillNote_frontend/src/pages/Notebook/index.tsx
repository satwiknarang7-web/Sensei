import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import toast from 'react-hot-toast'
import { ArrowLeft, Library, Loader2, MessageCircle, PanelLeftClose, PanelLeftOpen, PanelRightClose, PanelRightOpen, Sparkles } from 'lucide-react'
import AppHeader from '@/components/AppHeader'
import { Citation, createNote, deleteNote, listNotes, UserNote } from '@/services/chat'
import {
  cancelSource,
  deleteOutput,
  deleteSource,
  getNotebook,
  isWorking,
  makeOutput,
  NotebookDetail,
  Output,
  OutputKind,
  OUTPUT_LABELS,
  StudyCite,
  renameNotebook,
  retrySource,
  Source,
  updateSource,
} from '@/services/notebooks'
import AddSourceDialog, { AddTab, addedMessage } from './AddSourceDialog'
import ChatPanel from './ChatPanel'
import Guide from './Guide'
import NoteEditor from './NoteEditor'
import NotesReader from './NotesReader'
import SourcesPanel from './SourcesPanel'
import SourceViewer, { SourceFocus } from './SourceViewer'
import StudyPanel from './StudyPanel'
import StudyViewer from './StudyViewer'

type Opened = { kind: 'source' | 'output' | 'note'; id: string; focus?: SourceFocus } | null
type MobileTab = 'sources' | 'view' | 'study'

const POLL_MS = 3000
const DESKTOP = '(min-width: 1024px)'

/** Wide screen or not, so only one layout (and one chat) is mounted at a time. */
function useDesktop() {
  const [desktop, setDesktop] = useState(() => window.matchMedia(DESKTOP).matches)
  useEffect(() => {
    const query = window.matchMedia(DESKTOP)
    const change = () => setDesktop(query.matches)
    query.addEventListener('change', change)
    return () => query.removeEventListener('change', change)
  }, [])
  return desktop
}

function TitleEditor({ nb, onSaved }: { nb: NotebookDetail; onSaved: (title: string) => void }) {
  const [value, setValue] = useState(nb.title)
  useEffect(() => setValue(nb.title), [nb.title])
  const save = async () => {
    const title = value.trim() || 'Untitled notebook'
    setValue(title)
    if (title !== nb.title) {
      await renameNotebook(nb.id, title)
      onSaved(title)
    }
  }
  return (
    <input
      value={value}
      maxLength={200}
      aria-label="Notebook title"
      onChange={e => setValue(e.target.value)}
      onBlur={save}
      onKeyDown={e => e.key === 'Enter' && (e.target as HTMLInputElement).blur()}
      className="min-w-0 flex-1 truncate rounded-lg border border-transparent bg-transparent px-2 py-1 font-display text-base font-bold outline-none hover:border-neutral-300 focus:border-[var(--color-seal)] focus:bg-white sm:text-lg"
    />
  )
}

export default function NotebookPage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const location = useLocation()
  const [nb, setNb] = useState<NotebookDetail | null>(null)
  const [missing, setMissing] = useState(false)
  const [opened, setOpened] = useState<Opened>(null)
  const [adding, setAdding] = useState<AddTab | null>((location.state as any)?.isNew ? 'youtube' : null)
  const [mobileTab, setMobileTab] = useState<MobileTab>('sources')
  const [showLeft, setShowLeft] = useState(true)
  const [showRight, setShowRight] = useState(true)
  const [notes, setNotes] = useState<UserNote[]>([])
  const [ask, setAsk] = useState<{ text: string; nonce: number } | null>(null)
  const desktop = useDesktop()
  const busy = useRef(false)

  const refresh = useCallback(async () => {
    if (busy.current) return
    busy.current = true
    try {
      setNb(await getNotebook(id))
    } catch (err: any) {
      if (err?.code === 404) setMissing(true)
    } finally {
      busy.current = false
    }
  }, [id])

  useEffect(() => {
    setNb(null)
    setOpened(null)
    setNotes([])
    refresh()
    listNotes(id).then(setNotes).catch(() => undefined)
  }, [refresh, id])

  // "Just created" opens the Add source dialog once; clear it so a reload doesn't reopen it.
  useEffect(() => {
    if ((location.state as any)?.isNew) navigate(location.pathname, { replace: true, state: null })
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // Poll while something is waiting or being read, so places in line and progress update by themselves.
  const working = !!nb && (nb.sources.some(isWorking) || nb.outputs.some(isWorking))
  useEffect(() => {
    if (!working) return
    const timer = window.setInterval(() => document.visibilityState === 'visible' && refresh(), POLL_MS)
    return () => window.clearInterval(timer)
  }, [working, refresh])

  // Tell the student when their notes are ready.
  const lastOutputs = useRef<Record<string, string>>({})
  const openedId = useRef<string | null>(null)
  openedId.current = opened?.id || null
  useEffect(() => {
    if (!nb) return
    for (const o of nb.outputs) {
      const before = lastOutputs.current[o.id]
      if (before && before !== 'ready' && o.status === 'ready' && openedId.current !== o.id) {
        toast.success(t => (
          <span>
            {o.kind === 'notes' ? 'Your notes are' : o.kind === 'quiz' ? 'Your quiz is' : o.kind === 'mindmap' ? 'Your mind map is' : 'Your flashcards are'} ready.{' '}
            <button type="button" className="font-semibold underline" onClick={() => { toast.dismiss(t.id); openOutput(o) }}>Open</button>
          </span>
        ), { duration: 8000 })
      }
      lastOutputs.current[o.id] = o.status
    }
  }, [nb]) // eslint-disable-line react-hooks/exhaustive-deps

  if (missing) {
    return (
      <div className="sensei-paper min-h-screen">
        <AppHeader />
        <div className="mx-auto max-w-md px-5 py-20 text-center">
          <h1 className="font-display text-2xl font-bold">Notebook not found</h1>
          <p className="mt-2 text-neutral-600">It may have been deleted.</p>
          <Link to="/notebooks" className="sensei-seal mt-6 inline-flex rounded-xl px-5 py-2.5 font-semibold">Back to notebooks</Link>
        </div>
      </div>
    )
  }
  if (!nb) {
    return (
      <div className="sensei-paper min-h-screen">
        <AppHeader />
        <div className="flex h-[60vh] items-center justify-center text-neutral-500"><Loader2 className="mr-2 h-5 w-5 animate-spin" /> Opening notebook…</div>
      </div>
    )
  }

  const openSource = (s: Source, focus?: SourceFocus) => { setOpened({ kind: 'source', id: s.id, focus }); setMobileTab('view') }
  const openNote = (n: UserNote) => { setOpened({ kind: 'note', id: n.id }); setMobileTab('view') }
  const backToChat = () => { setOpened(null); setMobileTab('view') }
  const cite = (c: Citation | StudyCite) => {
    const src = nb.sources.find(s => s.id === c.source_id)
    if (!src) return toast('That source was removed from this notebook.')
    openSource(src, { t: c.t, page: c.page, nonce: Date.now() })
  }
  // Time links inside saved notes: play that video here if it's in the notebook, else on YouTube.
  const seekVideo = (videoId: string, seconds: number) => {
    const src = nb.sources.find(s => s.video_id === videoId && s.status === 'ready')
    if (src) openSource(src, { t: seconds, nonce: Date.now() })
    else window.open(`https://www.youtube.com/watch?v=${videoId}&t=${seconds}s`, '_blank', 'noopener,noreferrer')
  }
  const newNote = async () => {
    const note = await createNote(nb.id, 'Untitled note', '')
    setNotes(cur => [note, ...cur])
    openNote(note)
  }
  function openOutput(o: Output) { setOpened({ kind: 'output', id: o.id }); setMobileTab('view') }
  const patchSource = (sid: string, patch: Partial<Source>) =>
    setNb(cur => cur && { ...cur, sources: cur.sources.map(s => (s.id === sid ? { ...s, ...patch } : s)) })

  const handlers = {
    onOpen: openSource,
    onAdd: () => setAdding('youtube'),
    onToggle: async (s: Source, selected: boolean) => {
      patchSource(s.id, { selected })
      await updateSource(s.id, { selected }).catch(() => patchSource(s.id, { selected: !selected }))
    },
    onToggleAll: async (selected: boolean) => {
      const ready = nb.sources.filter(s => s.status === 'ready' && s.selected !== selected)
      ready.forEach(s => patchSource(s.id, { selected }))
      await Promise.all(ready.map(s => updateSource(s.id, { selected }).catch(() => undefined)))
    },
    onCancel: async (s: Source) => {
      await cancelSource(s.id).catch(() => undefined)
      refresh()
    },
    onRetry: async (s: Source) => {
      await retrySource(s.id).catch(() => undefined)
      refresh()
    },
    onRemove: async (s: Source) => {
      if (!window.confirm(`Remove “${s.title}” from this notebook?`)) return
      await deleteSource(s.id)
      if (opened?.id === s.id) setOpened(null)
      refresh()
    },
  }

  const askChat = (text: string) => { setOpened(null); setMobileTab('view'); setAsk({ text, nonce: Date.now() }) }
  const onMake = async (kind: OutputKind) => {
    try {
      const out = await makeOutput(nb.id, kind)
      toast.success(`${kind === 'notes' ? 'Writing your notes' : `Making your ${OUTPUT_LABELS[kind].toLowerCase()}`}. It appears under “Made for you”.`)
      await refresh()
      openOutput(out)
    } catch {
      /* the request helper already showed the reason */
    }
  }

  const openedSource = opened?.kind === 'source' ? nb.sources.find(s => s.id === opened.id) : undefined
  const openedOutput = opened?.kind === 'output' ? nb.outputs.find(o => o.id === opened.id) : undefined
  const openedNote = opened?.kind === 'note' ? notes.find(n => n.id === opened.id) : undefined
  const overlay = openedSource ? (
    <SourceViewer source={openedSource} focus={opened?.focus} onClose={backToChat} />
  ) : openedOutput?.kind === 'notes' ? (
    <NotesReader output={openedOutput} sources={nb.sources} onClose={backToChat} />
  ) : openedOutput ? (
    <StudyViewer output={openedOutput} sources={nb.sources} onClose={backToChat} onCite={cite} onAsk={askChat}
      onMakeAnother={() => onMake(openedOutput.kind)} />
  ) : openedNote ? (
    <NoteEditor
      note={openedNote}
      onSeek={seekVideo}
      onClose={backToChat}
      onChange={n => setNotes(cur => cur.map(x => (x.id === n.id ? n : x)))}
      onDelete={async n => {
        await deleteNote(n.id)
        setNotes(cur => cur.filter(x => x.id !== n.id))
        backToChat()
      }}
    />
  ) : null
  // The chat stays mounted under whatever is open, so a conversation isn't lost when a source is viewed.
  const centre = nb.sources.length === 0 ? (
    overlay || <Guide nb={nb} onAdd={tab => setAdding(tab)} onOpenOutput={openOutput} />
  ) : (
    <>
      {overlay && <div className="h-full">{overlay}</div>}
      <div className={overlay ? 'hidden' : 'h-full'}>
        <ChatPanel notebookId={nb.id} sources={nb.sources} onCite={cite} ask={ask}
          onNoteSaved={n => setNotes(cur => [n, ...cur])} />
      </div>
    </>
  )

  const sourcesPanel = <SourcesPanel sources={nb.sources} openId={openedSource?.id || null} {...handlers} />
  const studyPanel = (
    <StudyPanel
      sources={nb.sources}
      outputs={nb.outputs}
      openId={openedOutput?.id || null}
      onMake={onMake}
      onOpen={openOutput}
      notes={notes}
      openNoteId={openedNote?.id || null}
      onNewNote={newNote}
      onOpenNote={openNote}
      onDelete={async o => {
        await deleteOutput(o.id)
        if (opened?.id === o.id) setOpened(null)
        refresh()
      }}
    />
  )
  const panel = 'min-h-0 overflow-hidden rounded-2xl bg-[var(--color-paper-deep)]/50 ring-1 ring-black/5'

  return (
    <div className="sensei-paper flex h-[100dvh] flex-col">
      <AppHeader>
        <button type="button" onClick={() => navigate('/notebooks')} aria-label="Back to notebooks" title="All notebooks" className="rounded-lg p-1.5 text-neutral-600 hover:bg-black/5">
          <ArrowLeft className="h-4 w-4" />
        </button>
        <span className="text-lg" aria-hidden>{nb.emoji || '📘'}</span>
        <TitleEditor nb={nb} onSaved={title => setNb(cur => cur && { ...cur, title })} />
      </AppHeader>

      {/* Wide screens: three panels side by side, the outer two can be folded away. */}
      {desktop ? (
      <div className="flex min-h-0 flex-1 gap-3 p-3">
        {showLeft && <aside className={`${panel} w-[300px] shrink-0 xl:w-[330px]`}>{sourcesPanel}</aside>}
        <main className="relative min-w-0 flex-1 overflow-hidden rounded-2xl bg-[#fffaf1] shadow-sm ring-1 ring-black/5">
          <div className="absolute left-2 top-2 z-20 flex gap-1">
            <button type="button" onClick={() => setShowLeft(v => !v)} title={showLeft ? 'Hide sources' : 'Show sources'} className="rounded-lg bg-white/80 p-1.5 text-neutral-500 shadow-sm ring-1 ring-black/5 hover:text-neutral-900">
              {showLeft ? <PanelLeftClose className="h-4 w-4" /> : <PanelLeftOpen className="h-4 w-4" />}
            </button>
          </div>
          <div className="absolute right-2 top-2 z-20">
            <button type="button" onClick={() => setShowRight(v => !v)} title={showRight ? 'Hide study tools' : 'Show study tools'} className="rounded-lg bg-white/80 p-1.5 text-neutral-500 shadow-sm ring-1 ring-black/5 hover:text-neutral-900">
              {showRight ? <PanelRightClose className="h-4 w-4" /> : <PanelRightOpen className="h-4 w-4" />}
            </button>
          </div>
          <div className="h-full [&_article>div:first-child]:px-12">{centre}</div>
        </main>
        {showRight && <aside className={`${panel} w-[300px] shrink-0 xl:w-[330px]`}>{studyPanel}</aside>}
      </div>

      ) : (
      /* Phones and tablets: one panel at a time, chosen with tabs at the bottom. */
      <div className="flex min-h-0 flex-1 flex-col">
        <div className="min-h-0 flex-1 overflow-hidden">
          {mobileTab === 'sources' && sourcesPanel}
          <div className={mobileTab === 'view' ? 'h-full bg-[#fffaf1]' : 'hidden'}>{centre}</div>
          {mobileTab === 'study' && studyPanel}
        </div>
        <nav className="grid grid-cols-3 border-t border-black/10 bg-[var(--color-paper)] pb-[env(safe-area-inset-bottom)] text-xs font-medium">
          {([['sources', 'Sources', Library], ['view', nb.sources.length ? 'Chat' : 'Start', MessageCircle], ['study', 'Study', Sparkles]] as const).map(([key, label, Icon]) => (
            <button key={key} type="button" onClick={() => setMobileTab(key)} aria-current={mobileTab === key}
              className={`flex flex-col items-center gap-0.5 py-2 ${mobileTab === key ? 'text-[var(--color-seal)]' : 'text-neutral-500'}`}>
              <Icon className="h-5 w-5" />
              {label}
            </button>
          ))}
        </nav>
      </div>
      )}

      {adding && (
        <AddSourceDialog
          notebookId={nb.id}
          initialTab={adding}
          onClose={() => setAdding(null)}
          onAdded={source => {
            setAdding(null)
            toast.success(addedMessage(source), { duration: 5000 })
            setNb(cur => cur && { ...cur, sources: [...cur.sources, source] })
            refresh()
          }}
        />
      )}
    </div>
  )
}
