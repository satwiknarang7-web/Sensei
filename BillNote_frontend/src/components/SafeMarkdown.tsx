import { memo } from 'react'
import ReactMarkdown from 'react-markdown'
import gfm from 'remark-gfm'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'
import rehypeSlug from 'rehype-slug'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { atomDark as codeStyle } from 'react-syntax-highlighter/dist/esm/styles/prism'
import Zoom from 'react-medium-image-zoom'
import 'react-medium-image-zoom/dist/styles.css'
import 'katex/dist/katex.min.css'
import 'github-markdown-css/github-markdown-light.css'

/** A YouTube link's video id and start second, if it is one. */
export function parseYouTubeLink(href: string): { videoId: string; t: number } | null {
  try {
    const url = new URL(href)
    const host = url.hostname.replace(/^www\.|^m\./, '')
    let id = ''
    if (host === 'youtu.be') id = url.pathname.slice(1, 12)
    else if (host === 'youtube.com' && url.pathname === '/watch') id = url.searchParams.get('v') || ''
    if (!/^[A-Za-z0-9_-]{11}$/.test(id)) return null
    const raw = url.searchParams.get('t') || url.searchParams.get('start') || '0'
    return { videoId: id, t: parseInt(raw.replace(/s$/, ''), 10) || 0 }
  } catch {
    return null
  }
}

// Only these link types are allowed (no javascript:, data: and the like). Relative links stay on the site.
function safeUri(uri: string) {
  const value = (uri || '').trim()
  if (/^(https?:|mailto:)/i.test(value) || value.startsWith('#') || value.startsWith('/')) return value
  return ''
}

interface Props {
  markdown: string
  /** When set, YouTube links with a time call this instead of leaving the page. */
  onSeek?: (videoId: string, seconds: number) => void
  /** When set, citation chips (links to `#cite-N`) call this with N. */
  onCite?: (index: number) => void
  className?: string
}

/**
 * Markdown from the AI, rendered safely: raw HTML in the text is shown as text (never run), and only
 * web, mail and in-page links are kept.
 */
function SafeMarkdown({ markdown, onSeek, onCite, className = '' }: Props) {
  return (
    <div className={`markdown-body sensei-notes ${className}`}>
      <ReactMarkdown
        remarkPlugins={[gfm, remarkMath]}
        rehypePlugins={[rehypeKatex, rehypeSlug]}
        skipHtml
        urlTransform={safeUri}
        components={{
          a({ href = '', children, node: _node, ...props }: any) {
            const yt = onSeek ? parseYouTubeLink(href) : null
            if (yt && onSeek) {
              return (
                <a
                  href={href}
                  onClick={e => {
                    if (e.metaKey || e.ctrlKey) return
                    e.preventDefault()
                    onSeek(yt.videoId, yt.t)
                  }}
                  className="sensei-time-link"
                >
                  {children}
                </a>
              )
            }
            const cite = /^#cite-(\d+)$/.exec(href)
            if (cite) {
              return (
                <button
                  type="button"
                  className="sensei-cite"
                  title={`Open source ${String(Array.isArray(children) ? children.join('') : children)}`}
                  onClick={() => onCite?.(Number(cite[1]))}
                >
                  {children}
                </button>
              )
            }
            if (href.startsWith('#')) return <a href={href} {...props}>{children}</a>
            return (
              <a href={href} target="_blank" rel="noopener noreferrer nofollow" {...props}>
                {children}
              </a>
            )
          },
          img({ src = '', alt = '' }: any) {
            return (
              <Zoom>
                <img src={src} alt={alt} loading="lazy" className="mx-auto max-h-[480px] rounded-lg" />
              </Zoom>
            )
          },
          code({ className: lang, children, ...props }: any) {
            const match = /language-(\w+)/.exec(lang || '')
            // Fenced blocks carry a language-xxx class; inline code never does.
            if (match) {
              return (
                <SyntaxHighlighter style={codeStyle} language={match[1]} PreTag="div" customStyle={{ borderRadius: 10, fontSize: 13 }}>
                  {String(children).replace(/\n$/, '')}
                </SyntaxHighlighter>
              )
            }
            const { node: _n, ...rest } = props
            return <code className={lang} {...rest}>{children}</code>
          },
          table({ children }: any) {
            return (
              <div className="overflow-x-auto">
                <table>{children}</table>
              </div>
            )
          },
        }}
      >
        {markdown}
      </ReactMarkdown>
    </div>
  )
}

export default memo(SafeMarkdown)
