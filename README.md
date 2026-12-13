# PS2 AI Sitcom Automation (`/storage/emulated/0/Shorts`)

100% free, zero-billing **GitHub Actions** pipeline that procedurally renders PS2-style low-poly 3D sitcom Shorts (`Three.js` + `Playwright` + `edge-tts`), edits them (`ffmpeg`), burns yellow subtitles, and uploads them to **YouTube Shorts**.

## How It Works (No Paid APIs / No Browser Login Hacks)

1. **`scripts/generate_prompts.py`** — Stores 25 episode scripts (`episodes/<slug>/episode.json`) with cast lines, locations, props, YouTube titles, descriptions, and `#Shorts` hashtags.
2. **`renderer/tts_builder.py`** — Synthesizes distinct voices for **Dante** (`"Mm."` deadpan), **Rocco** (hyped bro), and **Lucia** (sharp logic) via free `edge-tts` (with `espeak-ng` fallback) and measures exact millisecond timings into `timeline.json`.
3. **`renderer/scene.html` + `renderer/render_clip.mjs`** — Renders low-poly flat-shaded PS2 3D characters, episode props, lip-sync jaw motion, camera cuts, and Lucia's facepalm in headless Chromium (`480x854` WebGL SwiftShader) piped into `ffmpeg`.
4. **`scripts/finish.sh` + `scripts/make_srt.py` + `scripts/burn_subs.sh`** — Applies the PS2 nearest-neighbor scale, `1.5x` speed-up, exact timed `.srt`, and bold yellow `9:16` subtitles → `final.mp4`.
5. **`scripts/youtube_upload.py`** — Uploads `final.mp4` via YouTube Data API v3 with title, description, and `#Shorts` hashtags.

## GitHub Actions Setup

- Workflow file: `.github/workflows/ps2-sitcom.yml`
- Required GitHub Secrets (*Settings → Secrets and variables → Actions*):
  - `YOUTUBE_CLIENT_ID`
  - `YOUTUBE_CLIENT_SECRET`
  - `YOUTUBE_REFRESH_TOKEN`
- Run manually anytime under **Actions → PS2 Sitcom Render & YouTube Shorts → Run workflow** (`episode: next` picks the next un-uploaded episode automatically), or let the daily `14:00 UTC` schedule publish one episode per day.
