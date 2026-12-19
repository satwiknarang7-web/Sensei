import { useEffect, useRef, useState } from 'react'
import toast from 'react-hot-toast'
import { Copy, Download, Loader2, PlayCircle, X } from 'lucide-react'
import SafeMarkdown from '@/components/SafeMarkdown'
import YouTubePlayer, { PlayerHandle } from '@/components/YouTubePlayer'
import { getOutput, isWorking, ordinal, Output, OutputDetail, Source } from '@/services/notebooks'

interface Props {
  output: Output
  sources: Source[]
  onClose: () => void
}

export function outputStatus(o: Output) {
  if (o.status === 'queued') return o.queue_position && o.queue_position > 1 ? `Waiting · ${ordinal(o.queue_position)} in line` : 'Waiting to start'
  if (o.status === 'processing') return o.kind === 'notes' ? 'Writing…' : 'Making…'
  if (o.status === 'failed') return o.error || 'Could not be written'
  if (o.status === 'cancelled') return 'Cancelled'
  return new Date(o.created_at).toLocaleDateString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
}

export default function NotesReader({ output, sources, onClose }: Props) {
  const [detail, setDetail] = useState<OutputDetail | null>(null)
  const videos = sources.filter(s => output.source_ids.includes(s.id) && s.kind === 'youtube' && s.video_id)
  const [video, setVideo] = useState<{ id: string; start: number } | null>(null)
  const player = useRef<PlayerHandle>(null)

  useEffect(() => {
    setDetail(null)
    setVideo(null)
    if (output.status === 'ready') getOutput(output.id).then(setDetail).catch(() => undefined)
  }, [output.id, output.status])

  const seek = (videoId: string, t: number) => {
    if (video?.id === videoId) player.current?.seek(t)
    else setVideo({ id: videoId, start: t }) // opens (or switches) the player at that moment
  }

  const copy = async () => {
    if (!detail?.content) return
    await navigator.clipboard.writeText(detail.content)
    toast.success('Copied as Markdown')
  }

  const download = () => {
    if (!detail?.content) return
    const blob = new Blob([detail.content], { type: 'text/markdown;charset=utf-8' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = `${(detail.title || 'study-notes').replace(/[^\w\- ]+/g, '').trim() || 'study-notes'}.md`
    a.click()
    URL.revokeObjectURL(a.href)
  }

  const used = sources.filter(s => output.source_ids.includes(s.id))

  return (
    <article className="flex h-full min-h-0 flex-col">
      <div className="flex items-start justify-between gap-3 border-b border-black/5 px-5 py-4">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wide text-neutral-500">Study notes</p>
          <h2 className="mt-0.5 line-clamp-2 font-display text-xl font-bold leading-snug">{detail?.title || output.title}</h2>
          {used.length > 0 && (
            <p className="mt-1 line-clamp-1 text-xs text-neutral-500">From: {used.map(s => s.title).join(' · ')}</p>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {videos.length > 0 && !video && (
            <button type="button" onClick={() => setVideo({ id: videos[0].video_id!, start: 0 })} className="hidden items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-sm font-medium text-neutral-600 hover:bg-black/5 sm:inline-flex">
              <PlayCircle className="h-4 w-4" /> Video
            </button>
          )}
          {detail?.content && (
            <>
              <button type="button" onClick={copy} title="Copy as Markdown" className="rounded-lg p-2 text-neutral-600 hover:bg-black/5"><Copy className="h-4 w-4" /></button>
              <button type="button" onClick={download} title="Download as Markdown" className="rounded-lg p-2 text-neutral-600 hover:bg-black/5"><Download className="h-4 w-4" /></button>
            </>
          )}
          <button type="button" onClick={onClose} aria-label="Close notes" className="rounded-lg p-2 text-neutral-500 hover:bg-black/5"><X className="h-5 w-5" /></button>
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto">
        {video && (
          <div className="sticky top-0 z-10 border-b border-black/5 bg-[var(--color-paper)]/95 px-5 py-3 backdrop-blur">
            <div className="relative mx-auto max-w-xl">
              <YouTubePlayer key={`${video.id}-${video.start}`} ref={player} videoId={video.id} start={video.start} />
              <button type="button" onClick={() => setVideo(null)} aria-label="Hide video" className="absolute -right-2 -top-2 rounded-full bg-white p-1 shadow ring-1 ring-black/10 hover:bg-neutral-100">
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}
        {output.status !== 'ready' ? (
          <div className="m-5 flex items-start gap-3 rounded-2xl bg-white/70 p-4 text-sm text-neutral-700 ring-1 ring-black/5">
            {isWorking(output) && <Loader2 className="mt-0.5 h-4 w-4 shrink-0 animate-spin text-[var(--color-seal)]" />}
            <div>
              <p className="font-medium">{outputStatus(output)}</p>
              {isWorking(output) && <p className="mt-1 text-neutral-500">Notes for a long video can take a few minutes. This page updates by itself.</p>}
            </div>
          </div>
        ) : !detail ? (
          <div className="flex items-center justify-center py-16 text-neutral-500"><Loader2 className="mr-2 h-4 w-4 animate-spin" /> Opening…</div>
        ) : (
          <div className="mx-auto max-w-3xl px-5 py-6 sm:px-8">
            <SafeMarkdown markdown={detail.content || ''} onSeek={seek} />
          </div>
        )}
      </div>
    </article>
  )
}
