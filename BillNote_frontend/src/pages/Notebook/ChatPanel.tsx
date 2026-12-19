import { FormEvent, KeyboardEvent, useEffect, useRef, useState } from 'react'
import toast from 'react-hot-toast'
import { ArrowUp, BookmarkPlus, Check, Copy, Loader2, MessageCircle, Sparkles, Trash2 } from 'lucide-react'
import SafeMarkdown from '@/components/SafeMarkdown'
import {
  askChat,
  ChatMessage,
  Citation,
  clearChat,
  createNote,
  getChat,
  getSuggestions,
  noteTitle,
  portableAnswer,
  UserNote,
} from '@/services/chat'
import { isWorking, Source } from '@/services/notebooks'

interface Props {
  notebookId: string
  sources: Source[]
  onCite: (cite: Citation) => void
  onNoteSaved: (note: UserNote) => void
  /** A question sent from elsewhere (a mind map topic); `nonce` makes the same question count twice. */
  ask?: { text: string; nonce: number } | null
}

function Answer({ msg, question, onCite, onSave }: {
  msg: ChatMessage
  question?: string
  onCite: (cite: Citation) => void
  onSave: () => Promise<void>
}) {
  const [copied, setCopied] = useState(false)
  const [saved, setSaved] = useState(false)
  const copy = async () => {
    await navigator.clipboard.writeText(portableAnswer(msg))
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }
  const save = async () => {
    await onSave()
    setSaved(true)
  }
  return (
    <div className="group">
      <SafeMarkdown
        markdown={msg.content}
        className="sensei-chat text-[15px]"
        onCite={i => msg.citations[i] && onCite(msg.citations[i])}
      />
      <div className="mt-2 flex gap-1 text-xs text-neutral-500">
        <button type="button" onClick={save} disabled={saved} title={`Save “${noteTitle(question)}” to your notes`}
          className="inline-flex items-center gap-1 rounded-lg px-2 py-1 hover:bg-black/5 disabled:text-[var(--color-seal)]">
          {saved ? <Check className="h-3.5 w-3.5" /> : <BookmarkPlus className="h-3.5 w-3.5" />}
          {saved ? 'Saved' : 'Save to notes'}
        </button>
        <button type="button" onClick={copy} className="inline-flex items-center gap-1 rounded-lg px-2 py-1 hover:bg-black/5">
          {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
          {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
    </div>
  )
}

export default function ChatPanel({ notebookId, sources, onCite, onNoteSaved, ask }: Props) {
  const [messages, setMessages] = useState<ChatMessage[] | null>(null)
  const [suggestions, setSuggestions] = useState<string[]>([])
  const [draft, setDraft] = useState('')
  const [pending, setPending] = useState<string | null>(null)
  const [error, setError] = useState('')
  const bottom = useRef<HTMLDivElement>(null)
  const box = useRef<HTMLTextAreaElement>(null)

  const ticked = sources.filter(s => s.status === 'ready' && s.selected)
  const tickedKey = ticked.map(s => s.id).sort().join(',')
  const reading = sources.some(isWorking)

  useEffect(() => {
    setMessages(null)
    getChat(notebookId).then(setMessages).catch(() => setMessages([]))
  }, [notebookId])

  // Suggested questions for the ticked sources (asked once per set; the server remembers them).
  useEffect(() => {
    setSuggestions([])
    if (!tickedKey) return
    getSuggestions(notebookId).then(setSuggestions).catch(() => undefined)
  }, [notebookId, tickedKey])

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, pending])

  const send = async (text: string) => {
    const question = text.trim()
    if (!question || pending) return
    setError('')
    setPending(question)
    setDraft('')
    try {
      const { question: q, answer } = await askChat(notebookId, question)
      setMessages(cur => [...(cur || []), q, answer])
    } catch (err: any) {
      setError(err?.msg || 'Sensei could not answer just now. Please try again.')
      setDraft(question) // give the question back so nothing is lost
    } finally {
      setPending(null)
      box.current?.focus()
    }
  }

  useEffect(() => {
    if (ask?.text) send(ask.text)
  }, [ask?.nonce]) // eslint-disable-line react-hooks/exhaustive-deps

  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    send(draft)
  }
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      send(draft)
    }
  }

  const clear = async () => {
    if (!window.confirm('Clear this chat? Notes you saved stay.')) return
    await clearChat(notebookId)
    setMessages([])
  }

  const saveAnswer = async (msg: ChatMessage, question?: string) => {
    const note = await createNote(notebookId, noteTitle(question), portableAnswer(msg))
    toast.success('Saved to your notes')
    onNoteSaved(note)
  }

  const empty = messages !== null && messages.length === 0 && !pending

  return (
    <section className="flex h-full min-h-0 flex-col" aria-label="Chat with your sources">
      <div className="flex items-center justify-between gap-3 border-b border-black/5 px-5 py-3 lg:px-12">
        <div className="min-w-0">
          <h2 className="font-display text-lg font-bold">Chat</h2>
          <p className="truncate text-xs text-neutral-500">
            {ticked.length
              ? `Answers come only from your ${ticked.length} ticked source${ticked.length === 1 ? '' : 's'}, with links to where.`
              : reading ? 'Your sources are still being read.' : 'Tick a ready source to chat about it.'}
          </p>
        </div>
        {!!messages?.length && (
          <button type="button" onClick={clear} title="Clear chat" className="rounded-lg p-2 text-neutral-500 hover:bg-black/5 hover:text-neutral-900">
            <Trash2 className="h-4 w-4" />
          </button>
        )}
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto max-w-3xl space-y-6 px-5 py-6 sm:px-8">
          {messages === null && (
            <div className="flex justify-center py-10 text-neutral-500"><Loader2 className="h-5 w-5 animate-spin" /></div>
          )}

          {empty && (
            <div className="py-6 text-center">
              <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-[var(--color-seal)]/10 text-[var(--color-seal)]">
                <MessageCircle className="h-6 w-6" />
              </span>
              <h3 className="mt-3 font-display text-xl font-bold">Ask about your sources</h3>
              <p className="mx-auto mt-1 max-w-md text-sm text-neutral-600">
                Every answer links to the moment in the video or the page it came from.
              </p>
              {suggestions.length > 0 && (
                <div className="mx-auto mt-5 flex max-w-lg flex-col gap-2">
                  {suggestions.map(q => (
                    <button key={q} type="button" onClick={() => send(q)}
                      className="flex items-center gap-2 rounded-xl bg-white px-4 py-2.5 text-left text-sm shadow-sm ring-1 ring-black/5 transition hover:ring-[var(--color-seal)]/40">
                      <Sparkles className="h-4 w-4 shrink-0 text-[var(--color-seal)]" /> {q}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

          {messages?.map((m, i) =>
            m.role === 'user' ? (
              <div key={m.id} className="flex justify-end">
                <p className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-[var(--color-ink)] px-4 py-2.5 text-[15px] text-white">
                  {m.content}
                </p>
              </div>
            ) : (
              <Answer key={m.id} msg={m} question={messages[i - 1]?.content} onCite={onCite}
                onSave={() => saveAnswer(m, messages[i - 1]?.content)} />
            ),
          )}

          {pending && (
            <>
              <div className="flex justify-end">
                <p className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-[var(--color-ink)] px-4 py-2.5 text-[15px] text-white">{pending}</p>
              </div>
              <div className="flex items-center gap-2 text-sm text-neutral-500">
                <Loader2 className="h-4 w-4 animate-spin text-[var(--color-seal)]" /> Reading your sources…
              </div>
            </>
          )}
          <div ref={bottom} />
        </div>
      </div>

      <form onSubmit={onSubmit} className="border-t border-black/5 px-4 py-3 sm:px-8">
        {error && <p role="alert" className="mx-auto mb-2 max-w-3xl rounded-xl bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p>}
        <div className="mx-auto flex max-w-3xl items-end gap-2 rounded-2xl bg-white p-2 shadow-sm ring-1 ring-black/10 focus-within:ring-[var(--color-seal)]/50">
          <textarea
            ref={box}
            value={draft}
            onChange={e => setDraft(e.target.value)}
            onKeyDown={onKey}
            rows={1}
            maxLength={4000}
            disabled={!ticked.length}
            aria-label="Your question"
            placeholder={ticked.length ? 'Ask a question…' : 'Tick a ready source first'}
            className="max-h-40 min-h-[2.5rem] flex-1 resize-none bg-transparent px-2 py-2 text-[15px] outline-none [field-sizing:content] disabled:cursor-not-allowed"
          />
          <button type="submit" disabled={!draft.trim() || !!pending || !ticked.length} aria-label="Send"
            className="sensei-seal flex h-10 w-10 shrink-0 items-center justify-center rounded-xl transition hover:brightness-110 disabled:opacity-40">
            {pending ? <Loader2 className="h-4 w-4 animate-spin" /> : <ArrowUp className="h-5 w-5" />}
          </button>
        </div>
        <p className="mx-auto mt-1.5 max-w-3xl text-center text-[11px] text-neutral-500">
          Enter to send, Shift+Enter for a new line. Check important facts in the source.
        </p>
      </form>
    </section>
  )
}
