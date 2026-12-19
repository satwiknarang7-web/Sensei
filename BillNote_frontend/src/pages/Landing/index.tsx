import { Link } from 'react-router-dom'
import { ArrowRight, BookOpenText, Eye, KeyRound, Link2, ShieldCheck, Sparkles } from 'lucide-react'
import hero from '@/assets/sensei-hero.jpg'
import SenseiBrand from '@/components/SenseiBrand'
import SplitText from '@/components/SplitText'
import ShinyText from '@/components/ShinyText'
import SpotlightCard from '@/components/SpotlightCard'
import FadeContent from '@/components/FadeContent'

const steps = [
  {
    icon: Link2,
    title: 'Paste a YouTube link',
    body: 'Any educational video: a 10-minute explainer or a 3-hour lecture.',
  },
  {
    icon: Eye,
    title: 'Sensei watches all of it',
    body: 'Gemini watches the video itself, not just the captions, so it sees what the teacher draws and shows.',
  },
  {
    icon: BookOpenText,
    title: 'Study from clear notes',
    body: "Plain-language explanations, key terms, worked examples and the video's own diagrams, right where they belong.",
  },
]

const cardStyle = {
  '--spotlight-card-surface': '#fffaf1',
  '--spotlight-card-border': 'rgba(31, 27, 22, 0.1)',
} as React.CSSProperties

export default function LandingPage() {
  return (
    <div className="sensei-paper relative h-screen overflow-y-auto text-[var(--color-ink)]">
      {/* Top bar */}
      <header className="absolute inset-x-0 top-0 z-20">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-5">
          <SenseiBrand />
          <nav className="flex items-center gap-2">
            <Link
              to="/login"
              className="rounded-full bg-white/70 px-4 py-2 text-sm font-medium text-neutral-800 ring-1 ring-black/5 backdrop-blur hover:bg-white"
            >
              Log in
            </Link>
            <Link
              to="/signup"
              className="sensei-seal rounded-full px-5 py-2 text-sm font-semibold transition hover:brightness-110"
            >
              Start free
            </Link>
          </nav>
        </div>
      </header>

      {/* Hero */}
      <section className="relative isolate min-h-[92vh] overflow-hidden">
        <img
          src={hero}
          alt="Ink painting of a student studying at a low desk beneath a pine tree, mountains behind"
          className="absolute inset-0 -z-20 h-full w-full object-cover object-[70%_center]"
        />
        <div className="absolute inset-0 -z-10 bg-gradient-to-r from-[#f7f1e5] via-[#f7f1e5]/85 to-transparent md:via-[#f7f1e5]/60" />
        <div className="mx-auto flex min-h-[92vh] max-w-6xl flex-col justify-center px-6 pt-24 pb-16">
          <div className="max-w-xl">
            <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-[var(--color-seal)]/25 bg-white/60 px-3 py-1 text-xs font-medium backdrop-blur">
              <Sparkles className="h-3.5 w-3.5 text-[var(--color-seal)]" />
              <ShinyText
                text="Free forever · runs on your own free Gemini key"
                color="#862e23"
                shineColor="#f6c7bd"
                speed={3}
              />
            </div>
            <SplitText
              tag="h1"
              text="Every lecture, distilled into notes you'll actually study."
              className="font-display pb-2 text-4xl leading-[1.15] font-extrabold md:text-6xl"
              splitType="words"
              effect="rise"
              delay={60}
              duration={0.9}
              trigger="load"
              textAlign="left"
            />
            <p className="mt-6 max-w-lg text-lg leading-relaxed text-neutral-700">
              Paste a YouTube link. Sensei watches the whole video and writes clear study notes, with
              the diagrams from the video placed next to the ideas they explain.
            </p>
            <div className="mt-9 flex flex-wrap items-center gap-3">
              <Link
                to="/signup"
                className="sensei-seal group inline-flex items-center gap-2 rounded-full px-6 py-3 text-base font-semibold transition hover:brightness-110"
              >
                Create your free account
                <ArrowRight className="h-4 w-4 transition group-hover:translate-x-0.5" />
              </Link>
              <Link
                to="/login"
                className="rounded-full border border-neutral-300 bg-white/70 px-6 py-3 text-base font-medium backdrop-blur hover:bg-white"
              >
                I have an account
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* How it works */}
      <section className="mx-auto max-w-6xl px-6 py-20">
        <FadeContent effect="develop" trigger="scroll" duration={0.9}>
          <p className="text-sm font-semibold tracking-[0.2em] text-[var(--color-seal)] uppercase">
            How it works
          </p>
          <h2 className="font-display mt-2 text-3xl font-bold md:text-4xl">
            Three steps from video to study guide
          </h2>
        </FadeContent>
        <div className="mt-10 grid gap-5 md:grid-cols-3">
          {steps.map((step, i) => (
            <FadeContent key={step.title} effect="fade" trigger="scroll" delay={i * 0.12}>
              <SpotlightCard
                theme="light"
                spotlightColor="rgba(196, 66, 48, 0.22)"
                className="h-full rounded-2xl p-7"
                style={cardStyle}
              >
                <div className="flex items-center gap-3">
                  <span className="font-display text-3xl font-extrabold text-[var(--color-seal)]">
                    {i + 1}
                  </span>
                  <step.icon className="h-5 w-5 text-neutral-500" />
                </div>
                <h3 className="font-display mt-4 text-xl font-bold">{step.title}</h3>
                <p className="mt-2 leading-relaxed text-neutral-600">{step.body}</p>
              </SpotlightCard>
            </FadeContent>
          ))}
        </div>
      </section>

      {/* Your own key */}
      <section className="border-y border-neutral-200 bg-[var(--color-paper-deep)]/60">
        <div className="mx-auto grid max-w-6xl gap-10 px-6 py-20 md:grid-cols-2">
          <FadeContent effect="develop" trigger="scroll">
            <h2 className="font-display text-3xl font-bold md:text-4xl">Why bring your own key?</h2>
            <p className="mt-4 text-lg leading-relaxed text-neutral-700">
              Google gives everyone a free Gemini API key. Sensei uses yours, so the app stays free,
              your usage is yours alone, and nobody runs out of a shared allowance.
            </p>
            <p className="mt-4 leading-relaxed text-neutral-600">
              Getting one takes about a minute and needs only a Google account. No card required.
            </p>
          </FadeContent>
          <FadeContent effect="fade" trigger="scroll" delay={0.1}>
            <ol className="space-y-4">
              {[
                ['Open Google AI Studio', 'Sign in with your Google account at aistudio.google.com/apikey.'],
                ['Create an API key', 'Click "Create API key" and copy it.'],
                ['Paste it into Sensei', 'Sensei checks it with Google and stores it encrypted.'],
              ].map(([title, body], i) => (
                <li key={title} className="flex gap-4 rounded-2xl bg-[#fffaf1] p-5 shadow-sm ring-1 ring-black/5">
                  <span className="sensei-seal flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-sm font-bold">
                    {i + 1}
                  </span>
                  <div>
                    <p className="font-semibold">{title}</p>
                    <p className="text-sm text-neutral-600">{body}</p>
                  </div>
                </li>
              ))}
            </ol>
            <div className="mt-5 flex items-center gap-2 text-sm text-neutral-600">
              <ShieldCheck className="h-4 w-4 text-[var(--color-seal)]" />
              Your key is encrypted on the server and never shown again in full.
            </div>
          </FadeContent>
        </div>
      </section>

      {/* Closing call to action */}
      <section className="mx-auto max-w-6xl px-6 py-20 text-center">
        <FadeContent effect="develop" trigger="scroll">
          <KeyRound className="mx-auto h-8 w-8 text-[var(--color-seal)]" />
          <h2 className="font-display mt-4 text-3xl font-bold md:text-4xl">Your next lecture is waiting</h2>
          <p className="mx-auto mt-3 max-w-xl text-neutral-600">
            Make an account, add your free key, and turn your first video into notes in a few minutes.
          </p>
          <Link
            to="/signup"
            className="sensei-seal mt-8 inline-flex items-center gap-2 rounded-full px-7 py-3 text-base font-semibold hover:brightness-110"
          >
            Start free <ArrowRight className="h-4 w-4" />
          </Link>
        </FadeContent>
      </section>

      <footer className="border-t border-neutral-200">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-3 px-6 py-8 text-sm text-neutral-500 md:flex-row">
          <SenseiBrand size="sm" />
          <p>
            Built on the open-source{' '}
            <a className="underline hover:text-neutral-800" href="https://github.com/JefferyHcool/BiliNote" target="_blank" rel="noreferrer">
              BiliNote
            </a>{' '}
            (MIT). Notes are AI-generated: check important facts.
          </p>
        </div>
      </footer>
    </div>
  )
}
