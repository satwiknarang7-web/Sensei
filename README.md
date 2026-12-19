# 🥋 Sensei

**A study notebook for students. Add YouTube lectures, PDFs, web pages or your own text, and Sensei
writes study notes (with the videos' own diagrams), answers questions with links to the exact moment or
page, and makes flashcards, quizzes and mind maps.**

- **Notebooks with sources.** Each notebook holds up to 10 sources: YouTube videos, PDFs and slides, web
  pages and pasted text. Tick the ones to study from. Videos wait in a queue instead of failing when the
  server is busy.
- **Study notes with real figures.** Gemini watches the video, Sensei grabs the frames where each diagram
  is complete and puts them next to the explanation, with "watch from" links that play the video on the page.
- **Chat with your sources.** Answers come only from the ticked sources, with chips like `2 · 14:05` that
  open that video at that second or that PDF page. Save any answer to your own notes.
- **Flashcards, quizzes, mind maps.** Flashcards remember what you know; quizzes explain every answer and
  can make new questions; clicking a mind-map topic asks the chat about it.
- **Accounts, own keys.** Students sign up and add their own free Gemini key (stored encrypted), so the
  site stays free for the owner.
- **Safe by default.** Cookie sessions with CSRF protection, rate limits, ownership checks on everything,
  sanitized Markdown, a guarded web fetcher, security headers, and per-student limits the owner can change.
- **Private.** Students can download all their data or delete their account; the owner can pause or delete
  accounts from a dashboard.
- **$0 to run.** Free Gemini tier, Render for the backend, Vercel for the site and Neon for the database.
  See **[DEPLOY.md](DEPLOY.md)**.

Sensei started as a fork of [BiliNote](https://github.com/JefferyHcool/BiliNote) (MIT); v2 replaced
most of it. Sensei's code lives in `backend/app/sensei/` and `BillNote_frontend/src/pages/`. The v2
design is in [docs/SENSEI_V2_PLAN.md](docs/SENSEI_V2_PLAN.md).

## Run it locally

```powershell
cd backend
pip install -r requirements.txt
$env:SENSEI_ADMIN_EMAILS = "you@example.com"   # this account becomes the owner
python main.py
```

```powershell
cd BillNote_frontend
pnpm install
pnpm dev
```

Open http://localhost:3015, sign up (with the owner email to get the **Owner** dashboard), add your free
Gemini key from https://aistudio.google.com/apikey under **Account**, then make a notebook and add a source.

Tests: `cd backend; python -m pytest -q`. Every push runs the tests, the frontend build and dependency
audits (`.github/workflows/checks.yml`); Dependabot proposes updates weekly.

## For the owner

The **Owner** link (top right, owners only) opens the dashboard:

- **Overview**: accounts, who was active today, today's use, the job queue, and database size against
  Neon's free 0.5 GB.
- **Setup and safety**: warns if `SENSEI_PROXY_SECRET` isn't set (so the server answers anyone, not only
  your site), if invite-only sign-up has no `SENSEI_SIGNUP_CODE`, and whether reset emails are set up.
- **Students**: search by email, make a password reset link, pause (signs them out and blocks log-in) or
  delete an account and everything in it.
- **Limits**: sign-up open / invite-only / closed, and every per-student and server limit, with defaults.

## Privacy

Sensei stores a student's notebooks, sources, chats, notes and study progress only to show them back to
that student, plus daily usage counts for the limits. Gemini keys are encrypted; passwords are hashed.
Under **Account → Your data**, students can download everything as JSON or delete their account, which
removes all of it at once. Sources are sent to Google Gemini to be read, using the student's own key.

## License

MIT, like BiliNote. See [LICENSE](LICENSE).
