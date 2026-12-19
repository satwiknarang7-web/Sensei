import { BookOpenText, FileText, Globe, Type, Youtube } from 'lucide-react'
import { isWorking, NotebookDetail, Output } from '@/services/notebooks'
import type { AddTab } from './AddSourceDialog'

const STARTS: { tab: AddTab; title: string; text: string; icon: typeof Youtube }[] = [
  { tab: 'youtube', title: 'A YouTube lesson', text: 'Notes with the video\'s own diagrams', icon: Youtube },
  { tab: 'pdf', title: 'PDF or slides', text: 'Lecture slides, handouts, chapters', icon: FileText },
  { tab: 'web', title: 'A web page', text: 'Articles, Wikipedia, documentation', icon: Globe },
  { tab: 'text', title: 'Your own text', text: 'Paste notes or a reading', icon: Type },
]

/** What the middle of a notebook shows when nothing is open. */
export default function Guide({ nb, onAdd, onOpenOutput }: {
  nb: NotebookDetail
  onAdd: (tab: AddTab) => void
  onOpenOutput: (o: Output) => void
}) {
  const latest = nb.outputs.find(o => o.status === 'ready')
  const reading = nb.sources.filter(isWorking)

  return (
    <div className="flex h-full items-start justify-center overflow-y-auto px-5 py-10 sm:py-16">
      <div className="w-full max-w-xl text-center">
        <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-[var(--color-paper-deep)] text-3xl">{nb.emoji || '📘'}</span>
        {nb.sources.length === 0 ? (
          <>
            <h2 className="mt-4 font-display text-2xl font-bold">What are you studying?</h2>
            <p className="mt-2 text-neutral-600">Add your first source. You can mix videos, PDFs and pages in one notebook.</p>
            <div className="mt-6 grid grid-cols-1 gap-3 text-left sm:grid-cols-2">
              {STARTS.map(s => (
                <button key={s.tab} type="button" onClick={() => onAdd(s.tab)}
                  className="flex items-center gap-3 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-black/5 transition hover:-translate-y-0.5 hover:ring-[var(--color-seal)]/40">
                  <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[var(--color-seal)]/10 text-[var(--color-seal)]"><s.icon className="h-5 w-5" /></span>
                  <span>
                    <span className="block font-semibold">{s.title}</span>
                    <span className="block text-xs text-neutral-500">{s.text}</span>
                  </span>
                </button>
              ))}
            </div>
          </>
        ) : (
          <>
            <h2 className="mt-4 font-display text-2xl font-bold">{nb.title}</h2>
            <p className="mt-2 text-neutral-600">
              {reading.length
                ? `Sensei is reading ${reading.length} source${reading.length === 1 ? '' : 's'}. You can open the others meanwhile.`
                : 'Open a source to read or watch it, or make study notes from the ticked sources.'}
            </p>
            {latest && (
              <button type="button" onClick={() => onOpenOutput(latest)}
                className="mx-auto mt-6 flex max-w-md items-center gap-3 rounded-2xl bg-white p-4 text-left shadow-sm ring-1 ring-black/5 transition hover:ring-[var(--color-seal)]/40">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[var(--color-seal)]/10 text-[var(--color-seal)]"><BookOpenText className="h-5 w-5" /></span>
                <span className="min-w-0">
                  <span className="block text-xs font-semibold uppercase tracking-wide text-neutral-500">Continue reading</span>
                  <span className="block truncate font-semibold">{latest.title}</span>
                </span>
              </button>
            )}
            <p className="mt-8 text-xs text-neutral-500">Chat with your sources is coming next.</p>
          </>
        )}
      </div>
    </div>
  )
}
