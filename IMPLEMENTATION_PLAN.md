# Sensei — Implementation Plan (BiliNote fork, zero cost)

> **One line:** Paste a YouTube link to any educational video. Sensei "watches" it (what's said *and* what's shown) and gives you clear study notes, with the video's own diagrams placed where they help explain each topic.
>
> **Constraints:** costs **$0** to build and use. Runs on this laptop (2-core i7-7600U, 16 GB RAM, no NVIDIA GPU, ~34 GB free disk).
>
> **Decision:** don't start from scratch. **Fork [BiliNote](https://github.com/JefferyHcool/BiliNote)** (MIT license, ~8k★, actively maintained) and build Sensei's diagram-aware, study-focused features on top of it.

---

## 1. Why fork BiliNote

BiliNote already does the plumbing that would have taken Sensei weeks to build:

| Sensei needs | BiliNote already has | Where in BiliNote |
|---|---|---|
| YouTube link in → notes out | ✅ Full pipeline: download → transcript → LLM → Markdown | `backend/app/services/note.py` (`NoteGenerator`) |
| Use captions, fall back to speech-to-text | ✅ YouTube captions first; Whisper / Groq fallback | `downloaders/youtube_subtitle.py`, `transcriber/` |
| Screenshots in the notes | ✅ LLM writes `*Screenshot-[mm:ss]` markers, FFmpeg grabs the frame | `utils/screenshot_marker.py`, `utils/video_helper.py` |
| AI looks at the video frames | ✅ "Video understanding": frames every N s tiled into grids, sent to a vision model | `note.py` (`video_understanding`, `grid_size`) |
| Pluggable AI providers | ✅ Factory + any OpenAI-compatible provider, configured in the UI | `gpt/gpt_factory.py`, `gpt/universal_gpt.py` |
| Long transcripts | ✅ Chunking | `gpt/request_chunker.py` |
| Job queue, history, SQLite | ✅ | `services/task_serial_executor.py`, `db/` |
| Notes viewer, mind map, export | ✅ Markdown viewer, Markmap mind map, PDF/DOCX export | `BillNote_frontend/src/pages/HomePage/`, `utils/export.py` |
| Q&A about the notes | ✅ RAG chat | `services/chat_service.py` |
| Desktop app, browser extension | ✅ Tauri desktop build, Chrome/Firefox extension | `BillNote_frontend/src-tauri`, `BillNote_extension/` |

### What's missing (this is Sensei's work)

| Gap in BiliNote | Sensei's fix |
|---|---|
| **Screenshots are guessed from text.** The LLM picks timestamps from the transcript; nothing checks the image shows a diagram. | Gemini **watches the YouTube video** and lists the exact moments a diagram/slide/equation/code is shown complete. Frames are grabbed there and **checked** by AI. |
| Downloads the **whole video** whenever screenshots are on. | Grab **only a few seconds** around each diagram moment from the stream. |
| UI and several prompts are **Chinese-only** (no translation system on `main`, though its CLAUDE.md mentions one). | Add English UI (react-i18next) and English study-note prompts. |
| Notes are general summaries. | **Study-note style**: why-it-matters intros, simple explanations, figure next to the text it explains, glossary, flashcards, quiz, fact-check pass. |
| Timestamp markers are `mm:ss`, so they break on videos over ~100 minutes. | Support `hh:mm:ss` and figure IDs. |
| No free-tier rate-limit handling. | Gemini free-tier quota tracking, auto-wait and resume. |

---

## 2. The zero-cost setup

| Piece | Free choice | Notes |
|---|---|---|
| **AI** | **Google Gemini API free tier** (AI Studio key, no credit card) | Can take a public YouTube URL directly as video input. |
| Notes text generation (Phase 0) | Gemini through its **OpenAI-compatible endpoint**, added as a custom provider in BiliNote's settings UI | Works with zero code changes for a first test. Check the current base URL in Google's docs. |
| Watching YouTube URLs (Phase 2) | Gemini via the official **`google-genai`** Python SDK | YouTube URL input is a Gemini-native feature, so it needs a small native provider. |
| Speech-to-text fallback | Local `fast-whisper` **tiny/base** model (CPU) or **Groq free tier** (BiliNote supports both) | Most educational videos have captions, so this rarely runs. |
| App | Runs locally: Python backend + React frontend in your browser | No Docker: Docker Desktop is heavy for a 2-core / 16 GB laptop. |
| Code hosting | Your public GitHub fork | Free. |
| Sharing later | Open-source fork + free Tauri desktop builds via GitHub Releases | Each user uses their own free Gemini key, so it never costs you. |

**Free-tier facts this depends on** (Google's docs, Dec 2026; recheck before relying on them):
- YouTube URL input is a **preview, "available at no charge"**; pricing and limits "are likely to change".
- Free tier: **≤ 8 hours of YouTube video per day**, **public videos only**.
- ~**100 tokens per second of video** at default resolution; a 1M-context model handles **~3 hours per request**.
- **Free-tier content may be used by Google to improve its products.** Fine for public videos.

---

## 3. How Sensei's pipeline changes BiliNote's

```
BiliNote today                         Sensei (fork)
──────────────                         ─────────────
URL                                    URL
 │                                      │
 ├─ captions / Whisper                  ├─ captions / Whisper            (unchanged)
 │                                      │
 ├─ [download full video]               ├─ NEW: Gemini WATCHES the YouTube URL
 ├─ [frames every 6 s → grids           │     → outline + "visual moments" JSON
 │    → vision model]  (optional)       │     (fallback: BiliNote's grid method)
 │                                      │
 │                                      ├─ NEW: targeted frame grab
 │                                      │     seek stream at each moment, best-of-3
 │                                      │     sharpness, dedupe, crop → figures f_001…
 │                                      │
 │                                      ├─ NEW: Gemini checks each figure
 │                                      │
 ├─ LLM writes notes with               ├─ LLM writes STUDY notes, placing
 │   *Screenshot-[mm:ss] guesses        │   *Figure-[f_012] markers from the
 │                                      │   verified figure list (no guessing)
 │                                      │
 ├─ replace markers with frames         ├─ replace markers with figures + captions
 │                                      ├─ NEW: glossary, flashcards, quiz
 │                                      ├─ NEW: verify pass (flag unsupported claims)
 └─ Markdown + mind map                 └─ Markdown + mind map + study tools
```

### 3.1 Gemini "watch" step (new)
- Input: YouTube URL (split into ≤ ~2.5 h parts with clip start/end offsets for long videos) + the transcript if available.
- Output (JSON schema, Gemini structured output):

```json
{
  "outline": [{"title": "What is TCP?", "start": 0, "end": 412}],
  "visual_moments": [
    {
      "t": 1834, "complete_at": 1841,
      "type": "diagram",
      "description": "Client/server sequence diagram of the three-way handshake",
      "on_screen_text": "SYN → SYN-ACK → ACK",
      "importance": "high"
    }
  ]
}
```

- Prompt rules: only visuals that teach something (no talking heads, intros, sponsor segments); each diagram once, at its most complete moment.
- **Fallback** when the YouTube URL feature is unavailable or today's 8 h are used: BiliNote's existing grid method (local frames every N s → Gemini vision) produces the same JSON.

### 3.2 Targeted frame grab (replaces full download for YouTube)
- `yt-dlp -g` → direct 720p stream URL → `ffmpeg -ss <t> -i <url> -frames:v 1` at `complete_at − 1 s`, `complete_at`, `+1 s`.
- Keep the sharpest (OpenCV Laplacian variance), drop duplicates across the video (perceptual hash, `imagehash`), crop webcam overlays.
- Save to BiliNote's `static/screenshots/` with IDs `f_001…`.
- If a grab fails: fall back to downloading the video (BiliNote's current path).

### 3.3 Figure check (new)
Send figures to Gemini in small batches: "Does this image show the described diagram? Is it complete and readable? Crop box?" Re-grab neighbors or drop bad ones.

### 3.4 Study-note prompt (new note style)
Add a **"Sensei study notes"** style next to BiliNote's existing styles. The prompt gets the transcript chunk plus the **verified figure list** (`f_012 @ 30:41: TCP handshake diagram …`) and follows these rules:
1. Open each section with *why this matters* in 1–2 sentences.
2. Explain simply first, then add detail; short paragraphs; define jargon on first use.
3. **Insert `*Figure-[f_ID]` right after the paragraph it supports**, followed by a one-line caption saying what to look at. Use every high-importance figure.
4. Spoken walk-throughs → numbered steps; comparisons → tables.
5. Keep the teacher's examples and analogies.
6. Copy equations (LaTeX) and code exactly as shown.
7. Don't invent facts; label extra background as "Extra context".
8. End each section with a **TL;DR** and 2–3 **Check yourself** questions; keep BiliNote's `*Content-[hh:mm:ss]` jump links.

Output stays **Markdown**, so BiliNote's viewer, mind map, exports and RAG chat keep working unchanged.

### 3.5 Study extras + verify (new)
- One extra call produces a **glossary**, **flashcards** (export to Anki via `genanki`) and a **10-question quiz**, appended as Markdown sections.
- **Verify pass**: compare each section against its transcript chunk and figure descriptions; add a `⚠ not clearly stated in the video` note on unsupported claims.

---

## 4. Code changes: where things go

**Principle:** keep Sensei code in **new files** and make **small, clearly marked edits** to BiliNote files. That keeps pulling upstream updates easy.

### New files
```
backend/app/sensei/
├── __init__.py
├── watch.py            # Gemini watches YouTube URL → visual moments (+ grid fallback)
├── frame_grab.py       # stream-seek grabs, sharpness pick, dedupe, crop
├── frame_check.py      # Gemini verifies figures
├── study_extras.py     # glossary, flashcards, quiz
├── verify.py           # unsupported-claim pass
├── quota.py            # free-tier counters, 429 backoff, resume-after
├── prompts/            # English prompts: watch, frame_check, study_notes, extras, verify
└── schemas.py          # Pydantic schemas for JSON outputs
backend/app/gpt/gemini_gpt.py          # native Gemini provider (google-genai SDK)
backend/app/db/models/sensei_*.py      # figures, visual_moments, quota_usage tables
backend/tests/sensei/                  # unit tests (marker parsing, dedupe, schemas)
BillNote_frontend/src/i18n/            # react-i18next setup + en.json (default) + zh.json
BillNote_frontend/src/pages/HomePage/StudyTools/   # glossary, flashcards, quiz views
```

### Edited BiliNote files (small, marked `# SENSEI:`)
| File | Change |
|---|---|
| `backend/app/services/note.py` | Call `sensei.watch` → `frame_grab` → `frame_check` before summarizing when the "Sensei study notes" style is chosen; skip full download for YouTube. |
| `backend/app/gpt/prompt.py` / `prompt_builder.py` | Register the Sensei style; inject the figure list. |
| `backend/app/utils/screenshot_marker.py` | Parse `*Figure-[f_ID]` and `hh:mm:ss`. |
| `backend/app/gpt/gpt_factory.py` | Register the Gemini provider. |
| `backend/app/enmus/note_enums.py` | Add the Sensei style enum. |
| `BillNote_frontend/src/pages/HomePage/NoteForm.tsx` | "Sensei study notes" option as default; depth option. |
| Frontend UI strings | Move to `t('…')` keys for English. |
| `README.md` | Sensei description, credit to BiliNote, keep MIT license notice. |

### SQLite additions
```
visual_moments (id, video_id, t, complete_at, type, description, on_screen_text, importance, source)
figures        (id, video_id, moment_id, path, sharpness, phash, ok BOOL, caption)
quota_usage    (date, provider, video_seconds, requests)
```

### Leave alone (still works, just not the focus)
Bilibili/Douyin/Kuaishou downloaders, the browser extension, PPT generator, MinIO support. Hide unused platforms in the UI rather than deleting them, to keep merges simple.

---

## 5. Roadmap

### Phase 0: Try BiliNote as-is (1–2 days)
- [ ] Fork BiliNote on GitHub as `sensei`; clone it; add `upstream` remote.
- [ ] Install Python 3.11, Node + pnpm, FFmpeg. Run backend (`python main.py`) and frontend (`pnpm dev`) without Docker.
- [ ] Add Gemini as a custom OpenAI-compatible provider in Settings with your free key.
- [ ] Generate notes for 3 videos (slide lecture, whiteboard, coding) with screenshots on, then with video understanding on.
- [ ] **Baseline:** how many screenshots show a real diagram? How many diagrams were missed? Write it in `evals/baseline.md`.

### Phase 1: English + free-tier ready (about 1 week)
- [ ] English study-note prompt (Sensei style) using existing screenshot markers; compare with baseline.
- [ ] Native `gemini_gpt.py` provider + `quota.py` (backoff on 429, daily 8 h counter, resume).
- [ ] react-i18next with English default; translate UI strings.
- [ ] `hh:mm:ss` marker support.

### Phase 2: Diagram awareness, Sensei's core (1–2 weeks)
- [ ] `watch.py` (YouTube URL → visual moments) with grid fallback.
- [ ] `frame_grab.py` targeted grabs; no full download for YouTube.
- [ ] `frame_check.py`.
- [ ] `*Figure-[f_ID]` placement in the study prompt + captions in the viewer.
- [ ] Long-video splitting.
- [ ] Re-run the Phase 0 videos; diagram hit rate should beat the baseline clearly.

### Phase 3: Study tools + quality (about 1 week)
- [ ] Glossary, flashcards (Anki export), quiz views.
- [ ] Verify pass + warning notes.
- [ ] `evals/` golden set of 10 videos with a simple scoring sheet: figure precision/recall, faithfulness, clarity.

### Phase 4: Share (optional)
- [ ] Public GitHub repo with English README and clear BiliNote credit.
- [ ] Tauri desktop build published on GitHub Releases (free).
- [ ] Optionally send generally useful fixes (e.g. `hh:mm:ss` markers, English i18n) back to BiliNote as pull requests, which also reduces future merge pain.

---

## 6. Working with upstream

- Remotes: `origin` = your fork, `upstream` = JefferyHcool/BiliNote.
- Every few weeks: `git fetch upstream` → merge into a branch → run tests → merge to `main`.
- Keep Sensei code in `backend/app/sensei/` and edits marked `# SENSEI:` so conflicts are easy to find.
- BiliNote is MIT: keep its `LICENSE` and copyright notice; add your own copyright line for Sensei changes.
- Don't copy code from AGPL projects (e.g. lecture2notes) into the fork; its terms would apply to all of Sensei.

---

## 7. Risks & mitigations

| Risk | Mitigation |
|---|---|
| Gemini YouTube URL input is a **preview**; free limits could change. | Grid-based fallback (BiliNote's own method) produces the same visual-moments JSON. |
| Free-tier **rate limits** | `quota.py`: backoff, daily counter, resume next day; cache every step in SQLite. |
| **Upstream drift**: BiliNote moves fast (187 open issues, frequent releases). | Isolated `sensei/` package, marked edits, regular small merges. |
| **Chinese code comments / docs** | Most code identifiers are English; use an AI assistant to translate comments when needed. |
| BiliNote's codebase has its own **bugs** | Pin to a release tag for your fork's base; check its issues before blaming your code. |
| **YouTube Terms of Service** on downloading | Gemini watches via Google's official API; locally only seconds around each diagram are read, for personal study; no re-hosting. Get proper advice if Sensei ever becomes a business. |
| AI mistakes / missed diagrams | Figure check, verify pass, timestamp links, golden-set testing. |
| Slow laptop | AI work runs on Google's side; Whisper tiny only when no captions; no Docker. |

---

## 8. Getting started (all free)

| Step | Command / place |
|---|---|
| Fork | github.com/JefferyHcool/BiliNote → **Fork** → name it `sensei` |
| Clone | `git clone https://github.com/<you>/sensei.git` then `git remote add upstream https://github.com/JefferyHcool/BiliNote.git` |
| Python 3.11 | python.org |
| Node.js + pnpm | nodejs.org, then `npm install -g pnpm` |
| FFmpeg | `winget install Gyan.FFmpeg` |
| Backend | `cd backend; pip install -r requirements.txt; python main.py` (port 8483) |
| Frontend | `cd BillNote_frontend; pnpm install; pnpm dev` (port 3015) |
| Gemini key | Google AI Studio → Get API key → add in BiliNote Settings as a provider |

**Total cost: $0.**

---

## Deployment (chosen: Vercel + Render + Neon, all free)

| Piece | Where | Notes |
|---|---|---|
| React UI | Vercel (Root Directory `BillNote_frontend`) | `vercel.json` routes `/api/*` and `/static/*` to `api/sensei-proxy.js`, which forwards to `SENSEI_BACKEND_URL` |
| FastAPI backend + ffmpeg | Render free web service (`render.yaml`); Hugging Face Docker Space as an alternative | Same image, `deploy/huggingface/Dockerfile`. Hugging Face gave this account no free CPU quota (`limit=0`), so Render is the default |
| Database | Neon Postgres via `DATABASE_URL` | BiliNote's tables, plus `sensei_files`: `app/sensei/file_sync.py` mirrors `note_results/`, `config/` and `static/` there, because the free hosts wipe their disk on restart |
| Access control | Accounts | Sign-up/login sessions (`Authorization: Bearer`); each user adds their own Gemini key; owners come from `SENSEI_ADMIN_EMAILS` |
| AI | `GEMINI_API_KEY` | The Gemini provider and model are configured automatically at startup |

Step-by-step instructions: [DEPLOY.md](DEPLOY.md).
