import { forwardRef, useImperativeHandle, useRef, useState } from 'react'

export interface PlayerHandle {
  seek: (seconds: number) => void
}

interface Props {
  videoId: string
  start?: number
  title?: string
  className?: string
}

const ORIGIN = 'https://www.youtube-nocookie.com'

/**
 * The video embedded from youtube-nocookie.com. Seeking uses the player's postMessage commands, so no
 * extra YouTube script is loaded into Sensei's page.
 */
const YouTubePlayer = forwardRef<PlayerHandle, Props>(({ videoId, start = 0, title = 'Video', className = '' }, ref) => {
  const frame = useRef<HTMLIFrameElement>(null)
  const [loaded, setLoaded] = useState(false)
  const [initialStart, setInitialStart] = useState(start)

  const command = (func: string, args: unknown[] = []) =>
    frame.current?.contentWindow?.postMessage(JSON.stringify({ event: 'command', func, args }), ORIGIN)

  useImperativeHandle(ref, () => ({
    seek(seconds: number) {
      if (!loaded) {
        setInitialStart(seconds) // not ready yet: start there instead
        return
      }
      command('seekTo', [Math.max(0, seconds), true])
      command('playVideo')
    },
  }))

  const params = new URLSearchParams({
    enablejsapi: '1',
    rel: '0',
    modestbranding: '1',
    playsinline: '1',
    origin: window.location.origin,
  })
  if (initialStart > 0) params.set('start', String(Math.floor(initialStart)))

  return (
    <div className={`relative aspect-video w-full overflow-hidden rounded-xl bg-black ${className}`}>
      <iframe
        ref={frame}
        key={`${videoId}-${initialStart}`}
        src={`${ORIGIN}/embed/${videoId}?${params.toString()}`}
        title={title}
        className="absolute inset-0 h-full w-full"
        allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
        referrerPolicy="strict-origin-when-cross-origin"
        allowFullScreen
        onLoad={() => setLoaded(true)}
      />
    </div>
  )
})

YouTubePlayer.displayName = 'YouTubePlayer'
export default YouTubePlayer
