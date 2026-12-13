# PS2 AI Sitcom Automation (`/storage/emulated/0/Shorts`)

Automated workspace and **GitHub Actions** pipeline for generating, rendering, subtitling, and uploading PS2-style 3D AI sitcom Shorts to YouTube.

## Layout

- `.github/workflows/ps2-sitcom.yml` — Cloud GitHub Actions workflow (installs `ffmpeg` + `faster-whisper`, renders `final.mp4`, uploads build artifacts, and optionally posts to YouTube Shorts).
- `cast/` — Cast turnaround prompts (`cast_sheets.md`) and generated character reference sheets (`lucia.png`, `dante.png`, `rocco.png`).
- `episodes/<slug>/` — Per-episode workspaces containing `prompts/` (`location.txt`, `clip1.txt`, `clip2.txt`), `episode.json` (with `youtube_title`, `youtube_description`, `youtube_tags`), raw clips (`clip1.mp4`, `clip2.mp4`), and outputs.
- `scripts/`
  - `generate_prompts.py` — Generates `cast/cast_sheets.md` and episode prompts/manifests for all 25 ideas (`--all-ideas`), one idea (`--idea N`), or a custom episode (`--slug ...`).
  - `finish.sh` — Trims trailing fade-to-black, concatenates `clip1.mp4` + `clip2.mp4`, applies the 480x854 → 720x1280 nearest-neighbor PS2 look, and speeds up 1.5x (pitch preserved).
  - `make_srt.py` — Builds `ep.srt` via `faster-whisper` (used on GitHub Actions), OpenAI Whisper API (`OPENAI_API_KEY`), or deterministic 1.5x-scaled timings from `episode.json`.
  - `burn_subs.sh` — Burns bold yellow 9:16 subtitles onto `ep-ps2.mp4` → `final.mp4`.
  - `youtube_upload.py` — Zero-dependency YouTube Data API v3 Shorts uploader + one-time OAuth helper (`--auth`).
  - `pipeline.py` — Orchestrates generation (`--generate`), rendering, and uploading (`--upload --privacy private|unlisted|public`).

## GitHub Actions Setup

1. **Create a GitHub repository** and push this folder:
   ```bash
   export GIT_CONFIG_NOSYSTEM=1
   git config --global --add safe.directory "/storage/emulated/0/Shorts"
   git init
   git add .
   git commit -m "feat: initial PS2 AI sitcom automation"
   git branch -M main
   git remote add origin https://github.com/<your-user>/<your-repo>.git
   git push -u origin main
   ```
   *(Secrets in `config.env` and `.env` are automatically ignored via `.gitignore`.)*

2. **Add GitHub Repository Secrets** (*Settings → Secrets and variables → Actions*):
   - **Media generation (optional if you push `clip1.mp4` & `clip2.mp4` directly):**
     - `GEMINI_API_KEY` (requires Google billing enabled for `gemini-nano-banana-3` / `gemini-omni-1.2-flash`) or `FAL_KEY`
     - `OPENAI_API_KEY` (optional; GitHub Actions already installs `faster-whisper` locally!)
   - **YouTube Shorts auto-upload:**
     - `YOUTUBE_CLIENT_ID`
     - `YOUTUBE_CLIENT_SECRET`
     - `YOUTUBE_REFRESH_TOKEN` (run `python3 scripts/youtube_upload.py --auth` once after adding Client ID & Secret to `config.env` to get this token)

3. **Run in GitHub:**
   - Either push `episodes/<slug>/clip1.mp4` + `clip2.mp4` to trigger automatic cloud rendering, or go to **Actions → PS2 Sitcom Render & YouTube Shorts → Run workflow**.

## Local Usage (Android)

Because `/storage/emulated/0` is mounted `noexec`, always invoke scripts with `python3` or `bash`:

```bash
python3 scripts/generate_prompts.py --all-ideas
python3 scripts/pipeline.py 03-arizona-boat --notify
python3 scripts/youtube_upload.py 03-arizona-boat --privacy private
```
