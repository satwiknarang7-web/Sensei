import { useEffect, useMemo, useRef, useState } from 'react'
import { Check, ChevronLeft, ChevronRight, Loader2, MessageCircle, RefreshCw, RotateCcw, Shuffle, Sparkles, Trophy, X } from 'lucide-react'
import SafeMarkdown from '@/components/SafeMarkdown'
import {
  Flashcard,
  fmtTime,
  getOutput,
  getProgress,
  isWorking,
  MindMapData,
  Output,
  OUTPUT_LABELS,
  QuizQuestion,
  saveProgress,
  Source,
  StudyCite,
} from '@/services/notebooks'
import { outputStatus } from './NotesReader'

interface Props {
  output: Output
  sources: Source[]
  onClose: () => void
  onCite: (cite: StudyCite) => void
  /** Ask the chat about something (mind map topics). */
  onAsk: (question: string) => void
  /** Make another one of these (a quiz with new questions). */
  onMakeAnother: () => void
}

function CiteChip({ cite, onCite, dark }: { cite: StudyCite | null; onCite: (c: StudyCite) => void; dark?: boolean }) {
  if (!cite) return null
  const where = cite.t !== undefined ? fmtTime(cite.t) : cite.page ? `p.${cite.page}` : ''
  return (
    <button type="button" onClick={e => { e.stopPropagation(); onCite(cite) }} title={`Open ${cite.title}${where ? ` at ${where}` : ''}`}
      className={`sensei-cite inline-flex max-w-full items-center gap-1 truncate ${dark ? 'sensei-cite-dark' : ''}`}>
      <span className="truncate">{cite.title.length > 32 ? `${cite.title.slice(0, 31)}…` : cite.title}</span>
      {where && <span className="shrink-0">· {where}</span>}
    </button>
  )
}

const md = (text: string, className = '') => <SafeMarkdown markdown={text} className={`sensei-chat ${className}`} />

// ---------- flashcards ----------

function Flashcards({ output, cards, onCite }: { output: Output; cards: Flashcard[]; onCite: (c: StudyCite) => void }) {
  const [known, setKnown] = useState<number[]>([])
  const [order, setOrder] = useState<number[]>(() => cards.map((_, i) => i))
  const [pos, setPos] = useState(0)
  const [flipped, setFlipped] = useState(false)
  const [loaded, setLoaded] = useState(false)

  // Pick up where the student left off: the cards they haven't marked "knew it" yet.
  useEffect(() => {
    getProgress(output.id).then(p => {
      const k: number[] = Array.isArray(p.known) ? p.known.filter((i: number) => i < cards.length) : []
      setKnown(k)
      const left = cards.map((_, i) => i).filter(i => !k.includes(i))
      setOrder(left.length ? left : cards.map((_, i) => i))
    }).catch(() => undefined).finally(() => setLoaded(true))
  }, [output.id, cards])

  const save = (k: number[]) => saveProgress(output.id, { known: k, updated: Date.now() }).catch(() => undefined)
  const done = pos >= order.length
  const card = cards[order[pos]]

  const mark = (knewIt: boolean) => {
    const i = order[pos]
    const k = knewIt ? [...new Set([...known, i])] : known.filter(x => x !== i)
    setKnown(k)
    save(k)
    setFlipped(false)
    setPos(p => p + 1)
  }
  const restart = (only: 'missed' | 'all' | 'shuffle') => {
    let next = cards.map((_, i) => i)
    if (only === 'missed') next = next.filter(i => !known.includes(i))
    if (only === 'all') { setKnown([]); save([]) }
    if (only === 'shuffle') next = next.sort(() => Math.random() - 0.5)
    setOrder(next.length ? next : cards.map((_, i) => i))
    setPos(0)
    setFlipped(false)
  }

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.closest('input, textarea') || done) return
      if (e.key === ' ') { e.preventDefault(); setFlipped(f => !f) }
      if (flipped && e.key === '1') mark(false)
      if (flipped && e.key === '2') mark(true)
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  })

  if (!loaded) return <Opening />
  const knownCount = known.length

  return (
    <div className="mx-auto flex max-w-2xl flex-col px-5 py-6">
      <div className="mb-4 flex items-center gap-3 text-xs text-neutral-500">
        <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-black/5" role="progressbar" aria-valuenow={knownCount} aria-valuemax={cards.length}>
          <div className="h-full rounded-full bg-[var(--color-seal)] transition-all" style={{ width: `${(knownCount / cards.length) * 100}%` }} />
        </div>
        <span>{knownCount} of {cards.length} known</span>
      </div>

      {done ? (
        <div className="rounded-3xl bg-white p-8 text-center shadow-sm ring-1 ring-black/5">
          <Trophy className="mx-auto h-10 w-10 text-[var(--color-seal)]" />
          <h3 className="mt-3 font-display text-2xl font-bold">
            {knownCount === cards.length ? 'You know every card!' : 'Round done'}
          </h3>
          <p className="mt-1 text-neutral-600">You knew {knownCount} of {cards.length} cards.</p>
          <div className="mt-6 flex flex-wrap justify-center gap-2">
            {knownCount < cards.length && (
              <button type="button" onClick={() => restart('missed')} className="sensei-seal inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold">
                <RotateCcw className="h-4 w-4" /> Practise the {cards.length - knownCount} left
              </button>
            )}
            <button type="button" onClick={() => restart('shuffle')} className="inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2 text-sm font-semibold ring-1 ring-black/10 hover:bg-neutral-50">
              <Shuffle className="h-4 w-4" /> Shuffle all
            </button>
            <button type="button" onClick={() => restart('all')} className="inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-medium text-neutral-600 hover:bg-black/5">
              Start over
            </button>
          </div>
        </div>
      ) : (
        <>
          <p className="mb-2 text-center text-xs text-neutral-500">Card {pos + 1} of {order.length}</p>
          <div
            role="button"
            tabIndex={0}
            onClick={() => setFlipped(f => !f)}
            onKeyDown={e => e.key === 'Enter' && setFlipped(f => !f)}
            aria-label={flipped ? 'Answer shown. Activate to show the question' : 'Question shown. Activate to show the answer'}
            className="group relative min-h-[260px] w-full cursor-pointer rounded-3xl outline-none [perspective:1200px] focus-visible:ring-2 focus-visible:ring-[var(--color-seal)]"
          >
            <div className={`relative h-full min-h-[260px] w-full transition-transform duration-500 [transform-style:preserve-3d] ${flipped ? '[transform:rotateY(180deg)]' : ''}`}>
              <div inert={flipped} className="absolute inset-0 flex flex-col items-center justify-center rounded-3xl bg-white p-8 text-center shadow-sm ring-1 ring-black/5 [backface-visibility:hidden]">
                <span className="mb-3 text-[11px] font-semibold uppercase tracking-wider text-[var(--color-seal)]">Question</span>
                {md(card.front, 'text-xl font-semibold')}
                <span className="absolute bottom-4 text-xs text-neutral-400">Tap or press Space to flip</span>
              </div>
              <div inert={!flipped} className="absolute inset-0 flex flex-col items-center justify-center rounded-3xl bg-[var(--color-ink)] p-8 text-center text-white shadow-sm [backface-visibility:hidden] [transform:rotateY(180deg)]">
                <span className="mb-3 text-[11px] font-semibold uppercase tracking-wider text-white/60">Answer</span>
                {md(card.back, 'text-lg [&_*]:!text-white')}
                {card.cite && <div className="mt-4"><CiteChip cite={card.cite} onCite={onCite} dark /></div>}
              </div>
            </div>
          </div>
          <div className={`mt-5 grid grid-cols-2 gap-3 transition-opacity ${flipped ? 'opacity-100' : 'pointer-events-none opacity-0'}`}>
            <button type="button" onClick={() => mark(false)} className="inline-flex items-center justify-center gap-2 rounded-xl bg-white py-3 font-semibold text-neutral-700 ring-1 ring-black/10 hover:bg-neutral-50">
              <RotateCcw className="h-4 w-4" /> Again <kbd className="hidden text-xs text-neutral-400 sm:inline">1</kbd>
            </button>
            <button type="button" onClick={() => mark(true)} className="sensei-seal inline-flex items-center justify-center gap-2 rounded-xl py-3 font-semibold">
              <Check className="h-4 w-4" /> Knew it <kbd className="hidden text-xs opacity-70 sm:inline">2</kbd>
            </button>
          </div>
          <div className="mt-3 flex justify-between text-sm text-neutral-500">
            <button type="button" disabled={pos === 0} onClick={() => { setPos(p => p - 1); setFlipped(false) }} className="inline-flex items-center gap-1 rounded-lg px-2 py-1 hover:bg-black/5 disabled:opacity-30">
              <ChevronLeft className="h-4 w-4" /> Back
            </button>
            <button type="button" onClick={() => { setPos(p => p + 1); setFlipped(false) }} className="inline-flex items-center gap-1 rounded-lg px-2 py-1 hover:bg-black/5">
              Skip <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        </>
      )}
    </div>
  )
}

// ---------- quiz ----------

function Quiz({ output, questions, onCite, onMakeAnother }: {
  output: Output
  questions: QuizQuestion[]
  onCite: (c: StudyCite) => void
  onMakeAnother: () => void
}) {
  const [picks, setPicks] = useState<(number | null)[]>(() => questions.map(() => null))
  const [pos, setPos] = useState(0)
  const [best, setBest] = useState<{ score: number; total: number } | null>(null)
  const top = useRef<HTMLDivElement>(null)

  useEffect(() => {
    getProgress(output.id).then(p => {
      const tries: { score: number; total: number }[] = Array.isArray(p.attempts) ? p.attempts : []
      if (tries.length) setBest(tries.reduce((a, b) => (b.score > a.score ? b : a)))
    }).catch(() => undefined)
  }, [output.id])

  const done = pos >= questions.length
  const score = picks.filter((p, i) => p === questions[i].answer).length

  const next = () => {
    const after = pos + 1
    setPos(after)
    top.current?.scrollIntoView({ block: 'start' })
    if (after === questions.length) {
      getProgress(output.id).catch(() => ({} as any)).then((p: any) => {
        const attempts = [...(Array.isArray(p?.attempts) ? p.attempts : []), { score, total: questions.length, at: Date.now() }].slice(-20)
        saveProgress(output.id, { attempts }).catch(() => undefined)
        setBest(b => (!b || score > b.score ? { score, total: questions.length } : b))
      })
    }
  }
  const retake = () => { setPicks(questions.map(() => null)); setPos(0) }

  if (done) {
    const missed = questions.map((q, i) => ({ q, i })).filter(({ q, i }) => picks[i] !== q.answer)
    const pct = Math.round((score / questions.length) * 100)
    return (
      <div ref={top} className="mx-auto max-w-2xl px-5 py-6">
        <div className="rounded-3xl bg-white p-8 text-center shadow-sm ring-1 ring-black/5">
          <p className="font-display text-5xl font-bold text-[var(--color-seal)]">{score}/{questions.length}</p>
          <p className="mt-2 font-semibold">{pct >= 90 ? 'Excellent!' : pct >= 70 ? 'Good work.' : pct >= 50 ? 'Getting there.' : 'Worth another look.'}</p>
          {best && <p className="mt-1 text-sm text-neutral-500">Best on this quiz: {best.score}/{best.total}</p>}
          <div className="mt-6 flex flex-wrap justify-center gap-2">
            <button type="button" onClick={onMakeAnother} className="sensei-seal inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold">
              <Sparkles className="h-4 w-4" /> New questions
            </button>
            <button type="button" onClick={retake} className="inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2 text-sm font-semibold ring-1 ring-black/10 hover:bg-neutral-50">
              <RefreshCw className="h-4 w-4" /> Retake this quiz
            </button>
          </div>
        </div>
        {missed.length > 0 && (
          <>
            <h3 className="mt-8 font-display text-lg font-bold">To review</h3>
            <ul className="mt-3 space-y-3">
              {missed.map(({ q, i }) => (
                <li key={i} className="rounded-2xl bg-white p-4 ring-1 ring-black/5">
                  {md(q.question, 'font-semibold')}
                  <p className="mt-2 text-sm"><span className="font-medium text-emerald-700">Answer:</span> {q.choices[q.answer]}</p>
                  <div className="mt-1 text-sm text-neutral-600">{md(q.explanation)}</div>
                  {q.cite && <div className="mt-2"><CiteChip cite={q.cite} onCite={onCite} /></div>}
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    )
  }

  const q = questions[pos]
  const pick = picks[pos]
  const answered = pick !== null
  return (
    <div ref={top} className="mx-auto max-w-2xl px-5 py-6">
      <div className="mb-4 flex items-center gap-3 text-xs text-neutral-500">
        <span>Question {pos + 1} of {questions.length}</span>
        <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-black/5">
          <div className="h-full rounded-full bg-[var(--color-seal)] transition-all" style={{ width: `${(pos / questions.length) * 100}%` }} />
        </div>
        {best && <span>Best {best.score}/{best.total}</span>}
      </div>
      <div className="rounded-3xl bg-white p-6 shadow-sm ring-1 ring-black/5">
        {md(q.question, 'text-lg font-semibold')}
        <div className="mt-5 space-y-2" role="radiogroup" aria-label="Choices">
          {q.choices.map((choice, i) => {
            const right = i === q.answer
            const state = !answered ? 'idle' : right ? 'right' : i === pick ? 'wrong' : 'other'
            return (
              <button
                key={i}
                type="button"
                role="radio"
                aria-checked={pick === i}
                disabled={answered}
                onClick={() => setPicks(cur => cur.map((p, j) => (j === pos ? i : p)))}
                className={`flex w-full items-start gap-3 rounded-xl px-4 py-3 text-left text-[15px] ring-1 transition ${
                  state === 'idle' ? 'ring-black/10 hover:bg-[var(--color-seal)]/5 hover:ring-[var(--color-seal)]/40'
                  : state === 'right' ? 'bg-emerald-50 ring-emerald-600/40'
                  : state === 'wrong' ? 'bg-red-50 ring-red-600/40'
                  : 'opacity-60 ring-black/5'}`}
              >
                <span className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${
                  state === 'right' ? 'bg-emerald-600 text-white' : state === 'wrong' ? 'bg-red-600 text-white' : 'bg-[var(--color-paper-deep)] text-neutral-600'}`}>
                  {state === 'right' ? <Check className="h-3.5 w-3.5" /> : state === 'wrong' ? <X className="h-3.5 w-3.5" /> : String.fromCharCode(65 + i)}
                </span>
                <span className="min-w-0 flex-1">{md(choice)}</span>
              </button>
            )
          })}
        </div>
        {answered && (
          <div className={`mt-5 rounded-xl p-4 text-sm ${pick === q.answer ? 'bg-emerald-50' : 'bg-amber-50'}`} aria-live="polite">
            <p className="font-semibold">{pick === q.answer ? 'Correct!' : `Not quite. The answer is ${String.fromCharCode(65 + q.answer)}.`}</p>
            <div className="mt-1 text-neutral-700">{md(q.explanation)}</div>
            {q.cite && <div className="mt-2"><CiteChip cite={q.cite} onCite={onCite} /></div>}
          </div>
        )}
      </div>
      <div className="mt-4 flex justify-end">
        <button type="button" disabled={!answered} onClick={next} className="sensei-seal inline-flex items-center gap-2 rounded-xl px-5 py-2.5 font-semibold disabled:opacity-40">
          {pos + 1 === questions.length ? 'See my score' : 'Next'} <ChevronRight className="h-4 w-4" />
        </button>
      </div>
    </div>
  )
}

// ---------- mind map ----------

const BRANCH_COLORS = ['#b7412e', '#3f5d8a', '#2f7d6d', '#b9822b', '#7a4f86', '#5e7a3a', '#a65471', '#4b6b7a']

/** Width of an element, kept up to date (the mind map switches layout when its panel is narrow). */
function useWidth() {
  const ref = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    if (!ref.current) return
    const watch = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width))
    watch.observe(ref.current)
    return () => watch.disconnect()
  }, [])
  return [ref, width] as const
}

function MindMap({ map, onAsk, onCite }: { map: MindMapData; onAsk: (q: string) => void; onCite: (c: StudyCite) => void }) {
  const [ref, width] = useWidth()
  const ask = (label: string, parent?: string) =>
    onAsk(parent ? `Explain “${label}” (part of ${parent}) from my sources.` : `Explain “${label}” from my sources.`)
  const narrow = width > 0 && width < 760
  return (
    <div ref={ref} className="px-5 py-6">
      <p className="mb-5 flex items-center justify-center gap-1.5 text-center text-xs text-neutral-500">
        <MessageCircle className="h-3.5 w-3.5" /> Click any topic to ask the chat about it.
      </p>
      {narrow ? (
        <div className="mx-auto max-w-2xl">
          <button type="button" onClick={() => ask(map.title)}
            className="w-full rounded-2xl bg-[var(--color-ink)] px-5 py-3 text-center font-display text-lg font-bold text-white shadow-md hover:brightness-110">
            {map.title}
          </button>
          <div className="mt-4 space-y-4">
            {map.topics.map((topic, ti) => {
              const color = BRANCH_COLORS[ti % BRANCH_COLORS.length]
              return (
                <section key={ti} className="rounded-2xl border-l-4 bg-white/60 p-3 ring-1 ring-black/5" style={{ borderLeftColor: color }}>
                  <div className="flex flex-wrap items-center gap-2">
                    <button type="button" onClick={() => ask(topic.label)} className="rounded-lg px-3 py-1.5 text-left text-[15px] font-semibold text-white hover:brightness-110" style={{ background: color }}>
                      {topic.label}
                    </button>
                    {topic.cite && <CiteChip cite={topic.cite} onCite={onCite} />}
                  </div>
                  <div className="mt-2 grid gap-2 sm:grid-cols-2">
                    {topic.subtopics.map((sub, si) => (
                      <div key={si} className="rounded-xl bg-white px-3 py-2 shadow-sm ring-1 ring-black/5">
                        <div className="flex flex-wrap items-center gap-x-2">
                          <button type="button" onClick={() => ask(sub.label, topic.label)} className="text-left text-sm font-semibold hover:underline" style={{ color }}>{sub.label}</button>
                          {sub.cite && <CiteChip cite={sub.cite} onCite={onCite} />}
                        </div>
                        <ul className="mt-1 space-y-0.5 text-xs leading-snug text-neutral-600">
                          {sub.points.map((pt, pi) => <li key={pi} className="flex gap-1.5"><span style={{ color }}>•</span><span>{pt}</span></li>)}
                        </ul>
                      </div>
                    ))}
                  </div>
                </section>
              )
            })}
          </div>
        </div>
      ) : (
      <div className="overflow-x-auto pb-4">
        <div className="mx-auto flex w-max min-w-full items-center justify-center">
          <button type="button" onClick={() => ask(map.title)}
            className="sensei-mm-root shrink-0 rounded-2xl bg-[var(--color-ink)] px-5 py-4 text-left font-display text-lg font-bold leading-tight text-white shadow-md hover:brightness-110"
            style={{ maxWidth: 200 }}>
            {map.title}
          </button>
          <span className="h-0.5 w-8 shrink-0 bg-black/15" aria-hidden />
          <div className="relative flex flex-col gap-4 border-l-2 border-black/15 py-2 pl-0">
            {map.topics.map((topic, ti) => {
              const color = BRANCH_COLORS[ti % BRANCH_COLORS.length]
              return (
                <div key={ti} className="relative flex items-center">
                  <span className="h-0.5 w-6 shrink-0" style={{ background: color }} aria-hidden />
                  <div className="flex shrink-0 flex-col items-start gap-1">
                    <button type="button" onClick={() => ask(topic.label)}
                      className="rounded-xl px-3.5 py-2 text-left text-[15px] font-semibold text-white shadow-sm hover:brightness-110"
                      style={{ background: color, maxWidth: 190 }}>
                      {topic.label}
                    </button>
                    {topic.cite && <CiteChip cite={topic.cite} onCite={onCite} />}
                  </div>
                  <div className="ml-5 flex flex-col gap-2 border-l-2 py-1 pl-0" style={{ borderColor: `${color}55` }}>
                    {topic.subtopics.map((sub, si) => (
                      <div key={si} className="flex items-start">
                        <span className="mt-4 h-0.5 w-4 shrink-0" style={{ background: `${color}88` }} aria-hidden />
                        <div className="rounded-xl bg-white px-3 py-2 shadow-sm ring-1" style={{ maxWidth: 280, ['--tw-ring-color' as any]: `${color}40` }}>
                          <div className="flex items-center gap-2">
                            <button type="button" onClick={() => ask(sub.label, topic.label)} className="text-left text-sm font-semibold hover:underline" style={{ color }}>
                              {sub.label}
                            </button>
                            {sub.cite && <CiteChip cite={sub.cite} onCite={onCite} />}
                          </div>
                          {sub.points.length > 0 && (
                            <ul className="mt-1 space-y-0.5 text-xs leading-snug text-neutral-600">
                              {sub.points.map((p, pi) => <li key={pi} className="flex gap-1.5"><span style={{ color }}>•</span><span>{p}</span></li>)}
                            </ul>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      </div>
      )}
    </div>
  )
}

// ---------- the viewer ----------

function Opening() {
  return <div className="flex items-center justify-center py-16 text-neutral-500"><Loader2 className="mr-2 h-4 w-4 animate-spin" /> Opening…</div>
}

export default function StudyViewer({ output, sources, onClose, onCite, onAsk, onMakeAnother }: Props) {
  const [content, setContent] = useState<any>(null)
  const [broken, setBroken] = useState(false)

  useEffect(() => {
    setContent(null)
    setBroken(false)
    if (output.status !== 'ready') return
    getOutput(output.id).then(d => {
      try {
        setContent(JSON.parse(d.content || ''))
      } catch {
        setBroken(true)
      }
    }).catch(() => setBroken(true))
  }, [output.id, output.status])

  const used = sources.filter(s => output.source_ids.includes(s.id))
  const label = OUTPUT_LABELS[output.kind]
  const title = output.title.startsWith(`${label}: `) ? output.title.slice(label.length + 2) : output.title
  const body = useMemo(() => {
    if (!content) return null
    if (output.kind === 'flashcards' && content.cards?.length) return <Flashcards output={output} cards={content.cards} onCite={onCite} />
    if (output.kind === 'quiz' && content.questions?.length) return <Quiz output={output} questions={content.questions} onCite={onCite} onMakeAnother={onMakeAnother} />
    if (output.kind === 'mindmap' && content.topics?.length) return <MindMap map={content} onAsk={onAsk} onCite={onCite} />
    return null
  }, [content, output, onCite, onAsk, onMakeAnother])

  return (
    <article className="flex h-full min-h-0 flex-col">
      <div className="flex items-start justify-between gap-3 border-b border-black/5 px-5 py-4">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wide text-neutral-500">{label}</p>
          <h2 className="mt-0.5 line-clamp-2 font-display text-xl font-bold leading-snug">{title}</h2>
          {used.length > 0 && <p className="mt-1 line-clamp-1 text-xs text-neutral-500">From: {used.map(s => s.title).join(' · ')}</p>}
        </div>
        <button type="button" onClick={onClose} aria-label={`Close ${label.toLowerCase()}`} className="shrink-0 rounded-lg p-2 text-neutral-500 hover:bg-black/5"><X className="h-5 w-5" /></button>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {output.status !== 'ready' ? (
          <div className="m-5 flex items-start gap-3 rounded-2xl bg-white/70 p-4 text-sm text-neutral-700 ring-1 ring-black/5">
            {isWorking(output) && <Loader2 className="mt-0.5 h-4 w-4 shrink-0 animate-spin text-[var(--color-seal)]" />}
            <div>
              <p className="font-medium">{outputStatus(output)}</p>
              {isWorking(output) && <p className="mt-1 text-neutral-500">This usually takes under a minute. This page updates by itself.</p>}
            </div>
          </div>
        ) : broken ? (
          <p className="m-5 rounded-2xl bg-red-50 p-4 text-sm text-red-800">This couldn't be opened. Try making it again.</p>
        ) : body || <Opening />}
      </div>
    </article>
  )
}
