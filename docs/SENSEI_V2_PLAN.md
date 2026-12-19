# Sensei v2: notebooks for learning

A rebuild of Sensei around **notebooks**, like NotebookLM: a student makes a notebook for a course or topic,
adds sources (YouTube lectures, PDFs, pasted text, web pages), chats with them, and turns them into study
notes, flashcards, quizzes and a mind map. YouTube + Gemini only; the BiliNote extras are removed.

Decisions so far: YouTube + Gemini only · sources: YouTube, PDF/slides, pasted text, web pages · study tools:
notes, chat, flashcards and quizzes, mind map · moderate limits.

---

## 1. What students see

### Home: `/notebooks`
A grid of notebook cards (title, emoji/colour, number of sources, last opened), a **New notebook** card,
search, and sort by recent or name. Empty state explains the idea in one line with the ink illustration.

### A notebook: `/notebooks/:id` (three panels, collapsible)

| Sources (left) | Conversation (centre) | Study tools (right) |
|---|---|---|
| List of sources with type icon, status (reading… / ready / failed) and a checkbox: only ticked sources are used. **+ Add source** opens a dialog with tabs: YouTube link · Upload PDF · Paste text · Web page. Clicking a source opens it: the video player with its transcript, or the document text. | Chat grounded in the ticked sources. Every answer has citation chips like `[2] 14:05`; clicking one opens that video at that second (or that page of the PDF). Suggested questions after a source is added. **Save to notes** on any answer. | Buttons: **Study notes**, **Flashcards**, **Quiz**, **Mind map**. Each run is saved in a list below (title, date, which sources). Opening one shows it full-width in a reader with the video beside it. |

- **My notes**: the student's own notes per notebook (written, or saved from chat), editable Markdown.
- **Reader**: study notes keep today's style (the video's own diagrams next to the explanation, "watch this
  moment" links that seek the embedded player instead of leaving the site).
- **Flashcards**: flip cards, "knew it / again" sorting, progress kept per student.
- **Quiz**: multiple choice with explanations and a score; retake with new questions.
- **Mind map**: clickable topics across all ticked sources; clicking a topic asks the chat about it.
- **Mobile**: the three panels become tabs (Sources · Chat · Study tools).

### Account `/account`
Gemini key (as today), usage against limits, change password, **download my data**, **delete my account**.

### Owner dashboard `/owner` (replaces the BiliNote Settings pages)
Users (search, disable, delete, reset link), today's usage, storage used in Neon, every limit editable,
sign-up open/closed/invite-only, and whether students may use your server key.

---

## 2. How it works

### Data (Postgres on Neon)
- `notebooks` (owner, title, emoji, timestamps)
- `sources` (notebook, kind `youtube|pdf|text|web`, title, url, status, duration/pages, extracted text,
  figures, error, size)
- `outputs` (notebook, kind `notes|flashcards|quiz|mindmap`, source ids, content, created)
- `chat_messages` (notebook, role, content, citations)
- `user_notes` (notebook, title, Markdown)
- `study_progress` (flashcard/quiz results)
- `usage_events` and `app_settings` (limits the owner can change)
- Existing notes are migrated: each old note becomes a notebook with one YouTube source and its notes.

### Reading sources
- **YouTube**: today's pipeline (Gemini watches the video, ffmpeg grabs the real diagrams) produces the
  transcript, sections and figures.
- **PDF / slides**: text extracted with `pypdf`; Gemini reads scanned pages. Only the text is kept, to save
  space.
- **Web page**: fetched by the server through a guarded fetcher (see security), main text extracted.
- **Pasted text**: stored as is.

### Chat without the broken index
"Ask AI" fails today because it needs a local search index (Chroma and an 80 MB model) that doesn't fit
Render's free server, and its files are wiped on every restart. v2 drops it: Gemini can read about a
million tokens at once, so the ticked sources' text goes straight into the request, each line tagged with
its source and time so answers can cite them. Very large notebooks fall back to picking the most relevant
sections first. Removing Chroma and onnxruntime also makes the server image much smaller and deploys faster.

### The video queue
The free server reads 2 videos at a time. A student who adds a video while both slots are busy is never
turned away: the source appears straight away in their list as **Queued · 3rd in line** (position updates
live), then **Reading…** with a progress step, then **Ready**. Students can keep chatting with their other
sources meanwhile, and can cancel a queued video. Queued jobs are saved in the database, so a server restart
doesn't lose them. Study tools wait for any queued source they need and say so.

### Study tools
Gemini returns structured JSON for flashcards, quizzes and mind maps (checked against a schema before
saving), and Markdown for notes.

---

## 3. What gets removed (fixes the screens that don't work)

| Screen today | Why it breaks | v2 |
|---|---|---|
| Ask AI "Indexing failed" | Local index doesn't fit the free server | Long-context chat with citations |
| Advanced options (video understanding, grid, screenshots) | BiliNote features Sensei doesn't use | Removed |
| AI models (OpenAI, DeepSeek, Claude, ollama…) | Needs keys you don't use | Removed; Gemini only |
| Transcription (Faster Whisper, model downloads) | Too big for 512 MB | Removed; Gemini watches the video |
| Downloads & cookies (Bilibili, Douyin, Kuaishou) | Other platforms | Removed; YouTube only |
| System status (CUDA, Whisper) | Desktop-app checks | Owner dashboard |

Removed code: BiliNote's note page, settings pages, provider/model/config routers, other downloaders,
transcribers, Chroma, the local-file upload endpoint, and the BiliNote prompts. The browser extension folder
stays but isn't deployed.

---

## 4. Security

- **Sessions in HttpOnly cookies**, not `localStorage`, so injected scripts can't steal them. This works
  because Vercel already forwards `/api` to Render on the same site. Cookies are `Secure`,
  `SameSite=Lax`, and every write request must also send a custom header (CSRF protection).
- **No raw HTML from AI or sources**: all Markdown is rendered through a sanitizer, so a web page or PDF
  can't inject scripts into a student's notes.
- **Security headers** on the site and the API: Content-Security-Policy, HSTS, `frame-ancestors`, nosniff,
  Referrer-Policy, Permissions-Policy.
- **Rate limits** per IP and per account on login, sign-up, password reset, adding sources, chat and study
  tools (on top of the daily limits).
- **Guarded fetching** for web pages and images: http(s) only, DNS checked so private and internal
  addresses (and redirects to them) are refused, size and time caps.
- **Upload checks**: real PDF signature, size and page caps, no other file types.
- **Strict inputs**: only `youtube.com` / `youtu.be` links reach yt-dlp; every request body validated.
- **Ownership checks** on every notebook, source and output (one student can never see another's).
- **Smaller attack surface**: the removed BiliNote routes are gone, CORS limited to your site.
- **Secrets**: Gemini keys stay encrypted; keys and tokens are scrubbed from logs.
- **Privacy**: download-my-data and delete-my-account.
- **Supply chain**: `pip-audit` and `pnpm audit` in a GitHub Action, Dependabot updates.
- Sources are treated as data: the AI has no tools or access, so a page saying "ignore your instructions"
  can at most change that student's own answer.

---

## 5. Limits on your resources (moderate; editable in the owner dashboard)

| Limit | Default |
|---|---|
| Accounts on the site | 200 (then sign-up closes) |
| Notebooks per student | 20 |
| Sources per notebook | 10 |
| YouTube video length | 2 hours |
| Sources added + study tools run, per student per day | 10 |
| Chat messages per student per day | 100 |
| PDF size / pages | 4 MB / 100 pages (Vercel's forwarding limit is 4.5 MB) |
| Pasted text / web page | 200,000 characters |
| Storage per student | 50 MB |
| Videos processed at once on the server | 2 (more are never refused: they join a queue, see below) |
| Your server Gemini key | Owners only unless you allow sharing, then a daily cap for everyone combined |

---

## 6. Build order (each phase is tested, committed and shown to you before pushing)

1. **Foundation**: remove BiliNote extras, new database tables and migration, limits engine, cookie
   sessions, sanitized Markdown, security headers, rate limits, guarded fetcher.
2. **Notebooks and sources**: notebook home, three-panel notebook page, adding YouTube/PDF/text/web
   sources, source viewer with embedded player.
3. **Chat**: grounded answers with citation chips, save to notes, my notes.
4. **Study tools**: study notes, flashcards, quizzes, mind map, reader view.
5. **Owner and privacy**: owner dashboard, data download, account deletion, dependency audits, docs.

Rough size: a large rebuild, several working sessions. The live site keeps working until phase 2 is ready.

## Open questions
- PDFs over 4 MB would need uploads sent straight to Render with a one-time link; worth it later?
- Should notebooks be shareable read-only with classmates (a later phase)?
