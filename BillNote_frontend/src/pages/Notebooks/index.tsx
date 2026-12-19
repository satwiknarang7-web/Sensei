import { FormEvent, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { Loader2, MoreHorizontal, Pencil, Plus, Search, Trash2 } from 'lucide-react'
import AppHeader from '@/components/AppHeader'
import hero from '@/assets/sensei-hero.jpg'
import {
  createNotebook,
  deleteNotebook,
  listNotebooks,
  NotebookSummary,
  renameNotebook,
  timeAgo,
} from '@/services/notebooks'

type Sort = 'recent' | 'name'

function NotebookCard({ nb, onRename, onDelete }: {
  nb: NotebookSummary
  onRename: (nb: NotebookSummary) => void
  onDelete: (nb: NotebookSummary) => void
}) {
  const [menu, setMenu] = useState(false)
  return (
    <div className="group relative">
      <Link
        to={`/notebooks/${nb.id}`}
        className="flex h-44 flex-col rounded-2xl bg-[#fffaf1] p-5 shadow-sm ring-1 ring-black/5 transition hover:-translate-y-0.5 hover:shadow-md hover:ring-[var(--color-seal)]/30"
      >
        <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-[var(--color-paper-deep)] text-2xl" aria-hidden>
          {nb.emoji || '📘'}
        </span>
        <h3 className="mt-4 line-clamp-2 font-display text-lg font-bold leading-snug text-neutral-900">{nb.title}</h3>
        <p className="mt-auto text-xs text-neutral-500">
          {nb.source_count} source{nb.source_count === 1 ? '' : 's'} · {timeAgo(nb.updated_at)}
        </p>
      </Link>
      <button
        type="button"
        aria-label={`Options for ${nb.title}`}
        onClick={() => setMenu(m => !m)}
        className="absolute right-3 top-3 rounded-lg p-1.5 text-neutral-500 opacity-0 transition hover:bg-black/5 hover:text-neutral-900 focus:opacity-100 group-hover:opacity-100"
      >
        <MoreHorizontal className="h-4 w-4" />
      </button>
      {menu && (
        <div
          className="absolute right-3 top-11 z-10 w-40 overflow-hidden rounded-xl bg-white py-1 text-sm shadow-lg ring-1 ring-black/10"
          onMouseLeave={() => setMenu(false)}
        >
          <button type="button" onClick={() => { setMenu(false); onRename(nb) }} className="flex w-full items-center gap-2 px-3 py-2 hover:bg-neutral-100">
            <Pencil className="h-4 w-4" /> Rename
          </button>
          <button type="button" onClick={() => { setMenu(false); onDelete(nb) }} className="flex w-full items-center gap-2 px-3 py-2 text-red-700 hover:bg-red-50">
            <Trash2 className="h-4 w-4" /> Delete
          </button>
        </div>
      )}
    </div>
  )
}

export default function NotebooksPage() {
  const navigate = useNavigate()
  const [items, setItems] = useState<NotebookSummary[] | null>(null)
  const [query, setQuery] = useState('')
  const [sort, setSort] = useState<Sort>('recent')
  const [creating, setCreating] = useState(false)
  const [renaming, setRenaming] = useState<NotebookSummary | null>(null)
  const [newTitle, setNewTitle] = useState('')

  useEffect(() => {
    listNotebooks().then(setItems).catch(() => setItems([]))
  }, [])

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase()
    const list = (items || []).filter(n => !q || n.title.toLowerCase().includes(q))
    return sort === 'name'
      ? [...list].sort((a, b) => a.title.localeCompare(b.title))
      : [...list].sort((a, b) => b.updated_at.localeCompare(a.updated_at))
  }, [items, query, sort])

  const create = async () => {
    setCreating(true)
    try {
      const nb = await createNotebook()
      navigate(`/notebooks/${nb.id}`, { state: { isNew: true } })
    } catch (err: any) {
      toast.error(err?.msg || 'Could not make a notebook.')
      setCreating(false)
    }
  }

  const remove = async (nb: NotebookSummary) => {
    if (!window.confirm(`Delete “${nb.title}” and all its sources and notes? This can't be undone.`)) return
    await deleteNotebook(nb.id)
    setItems(list => (list || []).filter(n => n.id !== nb.id))
    toast.success('Notebook deleted')
  }

  const saveRename = async (e: FormEvent) => {
    e.preventDefault()
    if (!renaming) return
    const title = newTitle.trim() || 'Untitled notebook'
    await renameNotebook(renaming.id, title)
    setItems(list => (list || []).map(n => (n.id === renaming.id ? { ...n, title } : n)))
    setRenaming(null)
  }

  return (
    <div className="sensei-paper min-h-screen">
      <AppHeader />
      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-10">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="font-display text-3xl font-bold text-neutral-900 sm:text-4xl">Your notebooks</h1>
            <p className="mt-1 text-neutral-600">One notebook per subject or topic. Add videos, PDFs and pages, then study them together.</p>
          </div>
          {items && items.length > 0 && (
            <div className="flex w-full items-center gap-2 sm:w-auto">
              <label className="relative flex-1 sm:w-64 sm:flex-none">
                <span className="sr-only">Search notebooks</span>
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-neutral-400" />
                <input
                  value={query}
                  onChange={e => setQuery(e.target.value)}
                  placeholder="Search notebooks"
                  className="h-10 w-full rounded-xl border border-neutral-300 bg-white pl-9 pr-3 text-sm outline-none focus:border-[var(--color-seal)]"
                />
              </label>
              <select
                value={sort}
                onChange={e => setSort(e.target.value as Sort)}
                aria-label="Sort notebooks"
                className="h-10 rounded-xl border border-neutral-300 bg-white px-3 text-sm outline-none focus:border-[var(--color-seal)]"
              >
                <option value="recent">Recent</option>
                <option value="name">Name</option>
              </select>
            </div>
          )}
        </div>

        {items === null ? (
          <div className="flex h-64 items-center justify-center text-neutral-500">
            <Loader2 className="mr-2 h-5 w-5 animate-spin" /> Loading your notebooks…
          </div>
        ) : items.length === 0 ? (
          <section className="mt-10 grid items-center gap-8 overflow-hidden rounded-3xl bg-[#fffaf1] p-6 shadow-sm ring-1 ring-black/5 sm:p-10 md:grid-cols-2">
            <div>
              <h2 className="font-display text-2xl font-bold">Start your first notebook</h2>
              <p className="mt-2 text-neutral-600">
                Add a YouTube lesson, your lecture slides as a PDF, a web article or your own notes. Sensei reads
                them and writes study notes with the video's own diagrams.
              </p>
              <button type="button" onClick={create} disabled={creating} className="sensei-seal mt-6 inline-flex items-center gap-2 rounded-xl px-5 py-3 font-semibold transition hover:brightness-110 disabled:opacity-60">
                {creating ? <Loader2 className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
                New notebook
              </button>
            </div>
            <img src={hero} alt="" className="h-56 w-full rounded-2xl object-cover md:h-72" />
          </section>
        ) : (
          <div className="mt-8 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            <button
              type="button"
              onClick={create}
              disabled={creating}
              className="flex h-44 flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-neutral-300 text-neutral-600 transition hover:border-[var(--color-seal)] hover:text-[var(--color-seal)] disabled:opacity-60"
            >
              {creating ? <Loader2 className="h-6 w-6 animate-spin" /> : <Plus className="h-6 w-6" />}
              <span className="font-semibold">New notebook</span>
            </button>
            {shown.map(nb => (
              <NotebookCard key={nb.id} nb={nb} onDelete={remove} onRename={n => { setRenaming(n); setNewTitle(n.title) }} />
            ))}
            {shown.length === 0 && (
              <p className="col-span-full py-10 text-center text-neutral-500">No notebook matches “{query}”.</p>
            )}
          </div>
        )}
      </main>

      {renaming && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4" onClick={() => setRenaming(null)}>
          <form onSubmit={saveRename} onClick={e => e.stopPropagation()} className="w-full max-w-sm rounded-2xl bg-[#fffaf1] p-6 shadow-xl">
            <h2 className="font-display text-xl font-bold">Rename notebook</h2>
            <input
              autoFocus
              value={newTitle}
              maxLength={200}
              onChange={e => setNewTitle(e.target.value)}
              className="mt-4 h-11 w-full rounded-xl border border-neutral-300 bg-white px-3 outline-none focus:border-[var(--color-seal)]"
            />
            <div className="mt-5 flex justify-end gap-2">
              <button type="button" onClick={() => setRenaming(null)} className="rounded-xl px-4 py-2 text-sm font-medium hover:bg-black/5">Cancel</button>
              <button type="submit" className="sensei-seal rounded-xl px-4 py-2 text-sm font-semibold">Save</button>
            </div>
          </form>
        </div>
      )}
    </div>
  )
}
