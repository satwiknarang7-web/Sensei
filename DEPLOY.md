# Deploying Sensei for free (Vercel + Render + Neon)

```
Browser ──► Vercel (React UI + /api proxy) ──► Render free web service (Python backend, ffmpeg)
                                                   │
                                                   ├─► Gemini API (watches the YouTube video)
                                                   └─► Neon Postgres (tasks, settings, notes, figures)
```

Vercel can't run the backend: it needs ffmpeg and runs jobs for several minutes. So the backend
runs as a Docker web service on Render's free tier, and Vercel forwards `/api/*` and `/static/*` to it.
Render's free disk is wiped on every restart, so the backend copies its files (notes, settings,
screenshots) into a `sensei_files` table in Neon and restores them on startup.

## 1. Neon (database)
1. Create a project at https://neon.tech and copy the **connection string**
   (`postgresql://...neon.tech/neondb?sslmode=require`). The pooled connection string works too.
2. Nothing else: tables are created automatically on first start.

## 2. Gemini (the AI)
Create a free API key at https://aistudio.google.com/apikey.
Free tier: up to 8 hours of YouTube video per day, public videos only. Google may use free-tier
requests to improve its products.

## 3. Render (backend)
1. Sign in at https://render.com with GitHub.
2. **New → Blueprint**, pick the `Sensei` repo. Render reads `render.yaml` and proposes a free
   web service called `sensei-backend`.
3. It asks for three values; paste them there (they stay private):

   | Name | Value |
   |---|---|
   | `DATABASE_URL` | Neon connection string |
   | `GEMINI_API_KEY` | your Gemini key |
   | `SENSEI_ACCESS_TOKEN` | a password you choose (people enter it once in the app) |

4. **Apply**. The first build takes ~5–10 minutes. Your backend URL is shown at the top of the service,
   e.g. `https://sensei-backend.onrender.com`; `…/api/sys_check` should return JSON.
5. Every push to `main` that changes `backend/` redeploys automatically.

## 4. Vercel (frontend)
1. Import this GitHub repo in Vercel.
2. **Root Directory:** `BillNote_frontend` (framework Vite is detected; `vercel.json` sets the rest).
3. Environment variable: `SENSEI_BACKEND_URL` = your Render URL, e.g. `https://sensei-backend.onrender.com`
   (no trailing slash). Do **not** set `VITE_API_BASE_URL`.
4. Deploy, open the site, paste a YouTube link, and enter your `SENSEI_ACCESS_TOKEN` when asked.

## Good to know
- **Render's free tier sleeps** after 15 minutes without visits; the first request then takes about a minute.
  It has 512 MB of memory: plenty for Sensei study notes (the backend idles at ~150 MB), but local Whisper
  transcription with larger models or the "Ask AI" embedding model may run out.
- **YouTube often blocks cloud servers** (Render and Hugging Face included) for captions and downloads. Sensei is
  built for this: Gemini watches the video on Google's side, and if captions can't be fetched Gemini also
  writes the narration. Figures are cut from the video stream; if YouTube blocks that, figures become
  "watch this moment" links instead of images. Adding YouTube cookies under Settings → Downloads helps.
- The "Sensei study notes" style is the default. Other BiliNote styles still work with any model you add
  under Settings → AI models.

## Alternative: Hugging Face Spaces
If your Hugging Face account has free CPU quota, the backend can run there instead.

1. Create a Space at https://huggingface.co/new-space: SDK **Docker**, template **Blank**, hardware
   **CPU basic (free)**. Name it, e.g. `sensei-backend`.
2. In the Space → **Settings → Variables and secrets**, add these **secrets**:

   | Name | Value |
   |---|---|
   | `DATABASE_URL` | Neon connection string |
   | `GEMINI_API_KEY` | your Gemini key |
   | `SENSEI_ACCESS_TOKEN` | a password you choose (people enter it once in the app) |
   | `GEMINI_MODEL` | optional, e.g. `gemini-2.5-flash` |

3. Create a Hugging Face access token with **write** permission (https://huggingface.co/settings/tokens).
4. In this GitHub repo → **Settings → Secrets and variables → Actions**:
   - Secret `HF_TOKEN` = that token
   - Variable `HF_SPACE` = `<your-hf-username>/sensei-backend`
5. Run the **Deploy backend to Hugging Face Space** workflow (Actions tab → Run workflow).
   After that it redeploys automatically whenever `backend/` changes on `main`.
6. The first build takes ~5–10 minutes. Your backend URL is
   `https://<your-hf-username>-sensei-backend.hf.space`; `…/api/sys_check` should return JSON.

If the Space stays paused with `Quota exceeded for flavor cpu-basic ... limit=0`, the account has no free
CPU quota; use Render.
