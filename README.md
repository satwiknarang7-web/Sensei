# 🥋 Sensei

**Paste a YouTube link to any educational video. Sensei watches the whole thing and writes study notes
you can actually learn from, with the video's own diagrams placed next to the explanations.**

- **Watches the video, not just the transcript.** Gemini looks at the slides, whiteboard and diagrams and
  notes when each one is complete.
- **Real figures from the video.** Sensei grabs those exact frames, checks each one is sharp and readable,
  and puts it right under the paragraph it explains, with a caption and a "watch this moment" link.
- **Notes built for studying.** Plain-language explanations, bold definitions, worked examples, a TL;DR and
  "check yourself" questions per topic, then key terms, flashcards and a short quiz.
- **Any length.** Long lectures are watched in parts and merged.
- **$0 to run.** Free Gemini tier, Render (or a Hugging Face Space) for the backend, Vercel for the site and Neon for
  the database. See **[DEPLOY.md](DEPLOY.md)**.

Sensei is built on [BiliNote](https://github.com/JefferyHcool/BiliNote) (MIT). Everything BiliNote does
still works: other platforms, other note styles, any OpenAI-compatible model, mind maps, export and
Q&A over your notes. Sensei's own code lives in `backend/app/sensei/`, and every change to BiliNote's
files is marked `# SENSEI` so upstream updates can be merged. BiliNote's original README is in
[README.BiliNote.md](README.BiliNote.md). The design and roadmap are in
[IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).

## How it works

1. **Watch.** Gemini receives the YouTube URL (in ~30-minute parts for long videos) and returns the
   sections, every teaching visual with the second it is most complete, and the narration when captions
   aren't available.
2. **Grab.** ffmpeg pulls those frames from the video stream, picks the sharpest of three nearby frames
   and drops near-duplicates.
3. **Check.** Gemini looks at the grabbed frames, rejects bad ones and writes captions.
4. **Write.** The notes model gets the transcript plus the list of figures and places
   `*Figure-[f_001]` markers where each one helps; Sensei swaps the markers for images.

## Run it locally

```powershell
cd backend
pip install -r requirements.txt
$env:GEMINI_API_KEY = "<your free key from aistudio.google.com>"
python main.py
```

```powershell
cd BillNote_frontend
pnpm install
pnpm dev
```

Open http://localhost:3015, keep the style on **Sensei study notes**, and paste a YouTube link.
