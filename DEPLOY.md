# Deploying Sensei for free (Vercel + Hugging Face + Neon)

```
Browser ──► Vercel (React UI + /api proxy) ──► Hugging Face Space (Python backend, ffmpeg)
                                                   │
                                                   ├─► Gemini API (watches the YouTube video)
                                                   └─► Neon Postgres (tasks, settings, notes, figures)
```

Vercel can't run the backend: it needs ffmpeg and runs jobs for several minutes. So the backend
runs as a Docker Space on Hugging Face's free CPU tier, and Vercel forwards `/api/*` and `/static/*` to it.
Hugging Face wipes its disk on every restart, so the backend copies its files (notes, settings,
screenshots) into a `sensei_files` table in Neon and restores them on startup.

## 1. Neon (database)
1. Create a project at https://neon.tech and copy the **connection string**
   (`postgresql://...neon.tech/neondb?sslmode=require`). The pooled connection string works too.
2. Nothing else: tables are created automatically on first start.

## 2. Gemini (the AI)
Create a free API key at https://aistudio.google.com/apikey.
Free tier: up to 8 hours of YouTube video per day, public videos only. Google may use free-tier
requests to improve its products.

## 3. Hugging Face Space (backend)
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

## 4. Vercel (frontend)
1. Import this GitHub repo in Vercel.
2. **Root Directory:** `BillNote_frontend` (framework Vite is detected; `vercel.json` sets the rest).
3. Environment variable: `SENSEI_BACKEND_URL` = `https://<your-hf-username>-sensei-backend.hf.space`
   (no trailing slash). Do **not** set `VITE_API_BASE_URL`.
4. Deploy, open the site, paste a YouTube link, and enter your `SENSEI_ACCESS_TOKEN` when asked.

## Good to know
- **Free Spaces sleep** after ~48h without visits; the first request then takes a minute or two.
- **YouTube often blocks cloud servers** (Hugging Face included) for captions and downloads. Sensei is
  built for this: Gemini watches the video on Google's side, and if captions can't be fetched Gemini also
  writes the narration. Figures are cut from the video stream; if YouTube blocks that, figures become
  "watch this moment" links instead of images. Adding YouTube cookies under Settings → Downloads helps.
- The "Sensei study notes" style is the default. Other BiliNote styles still work with any model you add
  under Settings → AI models.
