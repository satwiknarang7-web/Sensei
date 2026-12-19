import { useEffect, useMemo, useRef, useState } from 'react'
import { ExternalLink, Image as ImageIcon, Loader2, ScrollText, X } from 'lucide-react'
import YouTubePlayer, { PlayerHandle } from '@/components/YouTubePlayer'
import { fmtTime, getSource, isWorking, Segment, Source, SourceDetail } from '@/services/notebooks'
import { statusLine } from './SourcesPanel'

/** Group short caption lines into readable paragraphs of about 30 seconds. */
function paragraphs(segments: Segment[]) {
  const out: { start: number; text: string }[] = []
  let buf: string[] = []
  let start = 0
  for (const seg of segments) {
    if (!buf.length) start = seg.start
    buf.push(seg.text)
    if (seg.end - start >= 30) {
      out.push({ start, text: buf.join(' ') })
      buf = []
    }
  }
  if (buf.length) out.push({ start, text: buf.join(' ') })
  return out
}

/** Where a citation points: a second of the video or a page of the PDF. `nonce` makes repeat clicks count. */
export interface SourceFocus {
  t?: number
  page?: number
  nonce: number
}

export default function SourceViewer({ source, focus, onClose }: { source: Source; focus?: SourceFocus; onClose: () => void }) {
  const [detail, setDetail] = useState<SourceDetail | null>(null)
  const [tab, setTab] = useState<'transcript' | 'figures'>('transcript')
  const player = useRef<PlayerHandle>(null)

  useEffect(() => {
    setDetail(null)
    if (source.status === 'ready') getSource(source.id).then(setDetail).catch(() => undefined)
  }, [source.id, source.status])

  const paras = useMemo(() => paragraphs(detail?.content.segments || []), [detail])

  // A citation was clicked: play from that moment, or bring that page into view and mark it.
  useEffect(() => {
    if (!focus) return
    if (focus.t !== undefined) {
      setTab('transcript')
      player.current?.seek(focus.t)
      const para = [...paras].reverse().find(p => p.start <= focus.t!)
      if (para) document.getElementById(`t-${source.id}-${para.start}`)?.scrollIntoView({ behavior: 'smooth', block: 'end' })
    }
    if (focus.page) {
      const el = document.getElementById(`page-${source.id}-${focus.page}`)
      el?.scrollIntoView({ behavior: 'smooth', block: 'start' })
      el?.classList.add('sensei-flash')
      window.setTimeout(() => el?.classList.remove('sensei-flash'), 1600)
    }
  }, [focus?.nonce, detail]) // eslint-disable-line react-hooks/exhaustive-deps
  const seek = (t: number) => player.current?.seek(t)

  return (
    <article className="flex h-full min-h-0 flex-col">
      <div className="flex items-start justify-between gap-3 border-b border-black/5 px-5 py-4">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wide text-neutral-500">Source</p>
          <h2 className="mt-0.5 line-clamp-2 font-display text-xl font-bold leading-snug">{source.title}</h2>
          {source.url && (
            <a href={source.url} target="_blank" rel="noopener noreferrer" className="mt-1 inline-flex items-center gap-1 text-xs text-neutral-500 hover:text-neutral-800">
              Open original <ExternalLink className="h-3 w-3" />
            </a>
          )}
        </div>
        <button type="button" onClick={onClose} aria-label="Close source" className="rounded-lg p-1.5 text-neutral-500 hover:bg-black/5">
          <X className="h-5 w-5" />
        </button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto">
        {source.kind === 'youtube' && source.video_id && (
          <div className="sticky top-0 z-10 bg-[#fffaf1] px-5 pb-2 pt-4">
            <YouTubePlayer key={source.video_id} ref={player} videoId={source.video_id} title={source.title} start={focus?.t} />
          </div>
        )}

        {source.status !== 'ready' ? (
          <div className="m-5 flex items-start gap-3 rounded-2xl bg-white/70 p-4 text-sm text-neutral-700 ring-1 ring-black/5">
            {isWorking(source) && <Loader2 className="mt-0.5 h-4 w-4 shrink-0 animate-spin text-[var(--color-seal)]" />}
            <div>
              <p className="font-medium">{statusLine(source)}</p>
              {isWorking(source) && (
                <p className="mt-1 text-neutral-500">
                  You can keep using your other sources meanwhile. This page updates by itself.
                </p>
              )}
            </div>
          </div>
        ) : !detail ? (
          <div className="flex items-center justify-center py-16 text-neutral-500">
            <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Opening…
          </div>
        ) : source.kind === 'youtube' ? (
          <div className="px-5 pb-6 pt-4">
            <div role="tablist" className="mb-3 flex gap-1 rounded-xl bg-[var(--color-paper-deep)] p-1 text-sm">
              <button type="button" role="tab" aria-selected={tab === 'transcript'} onClick={() => setTab('transcript')}
                className={`flex flex-1 items-center justify-center gap-1.5 rounded-lg py-1.5 font-medium ${tab === 'transcript' ? 'bg-white shadow-sm' : 'text-neutral-600'}`}>
                <ScrollText className="h-4 w-4" /> Transcript
              </button>
              <button type="button" role="tab" aria-selected={tab === 'figures'} onClick={() => setTab('figures')}
                className={`flex flex-1 items-center justify-center gap-1.5 rounded-lg py-1.5 font-medium ${tab === 'figures' ? 'bg-white shadow-sm' : 'text-neutral-600'}`}>
                <ImageIcon className="h-4 w-4" /> Diagrams ({detail.figures.filter(f => f.has_image).length})
              </button>
            </div>
            {tab === 'transcript' ? (
              <ol className="space-y-3">
                {paras.map(p => (
                  <li key={p.start} id={`t-${source.id}-${p.start}`} className="flex gap-3 text-[15px] leading-relaxed">
                    <button type="button" onClick={() => seek(p.start)} className="h-fit shrink-0 rounded-md bg-[var(--color-seal)]/10 px-1.5 py-0.5 font-mono text-xs font-semibold text-[var(--color-seal)] hover:bg-[var(--color-seal)]/20">
                      {fmtTime(p.start)}
                    </button>
                    <span className="text-neutral-800">{p.text}</span>
                  </li>
                ))}
              </ol>
            ) : detail.figures.some(f => f.has_image) ? (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                {detail.figures.filter(f => f.has_image).map(f => (
                  <figure key={f.id} className="overflow-hidden rounded-xl bg-white ring-1 ring-black/5">
                    <button type="button" onClick={() => seek(f.t)} className="block w-full" title="Play from this moment">
                      <img src={`/api/figures/${f.id}`} alt={f.caption || f.description} loading="lazy" className="w-full" />
                    </button>
                    <figcaption className="p-3 text-xs text-neutral-600">
                      <span className="mr-1 font-mono font-semibold text-[var(--color-seal)]">{fmtTime(f.t)}</span>
                      {f.caption || f.description}
                    </figcaption>
                  </figure>
                ))}
              </div>
            ) : (
              <p className="rounded-xl bg-white/70 p-4 text-sm text-neutral-600">No diagrams were found in this video.</p>
            )}
          </div>
        ) : source.kind === 'pdf' ? (
          <div className="space-y-6 px-5 py-5">
            {(detail.content.pages || []).map(p => (
              <section key={p.page} id={`page-${source.id}-${p.page}`} className="scroll-mt-4 rounded-lg transition-colors">
                <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-neutral-500">Page {p.page}</h3>
                <p className="whitespace-pre-wrap text-[15px] leading-relaxed text-neutral-800">{p.text}</p>
              </section>
            ))}
          </div>
        ) : (
          <p className="whitespace-pre-wrap px-5 py-5 text-[15px] leading-relaxed text-neutral-800">{detail.content.text}</p>
        )}
      </div>
    </article>
  )
}
