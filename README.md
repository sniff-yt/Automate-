# PS2 AI Sitcom Automation (`/storage/emulated/0/Shorts`)

100% free, zero-billing **GitHub Actions** pipeline that writes stories via a local LLM (`Ollama`), generates custom 3D props (`Hunyuan3D-2` via `gradio_client` with CC0 `.glb` fallbacks), animates rigged CC0 humanoid `.glb` characters (`Three.js` + `Playwright` + `edge-tts`), edits with `ffmpeg`, burns yellow subtitles, and uploads to **YouTube Shorts**.

## How It Works

1. **`renderer/ai_builder.py`**
   - `--new-episode`: Runs `ollama run qwen2.5:1.5b` directly inside GitHub Actions to invent a brand-new PS2 `"Mm."` episode (`episodes/ai-.../episode.json`).
   - `--gen-prop`: Generates a reference image via `black-forest-labs/FLUX.1-schnell` and calls HF 3D Spaces (`tencent/Hunyuan3D-2`, `trellis-community/TRELLIS`, `microsoft/TRELLIS.2`, `Hunyuan3D-2.1`, `Hunyuan3D-2mv`, `Flux-TRELLIS`, `hysts/Shap-E`) with infinite timeout to produce `prop.glb`, falling back cleanly to bundled CC0 `.glb` props in `renderer/assets/`.
2. **`renderer/tts_builder.py`** — Synthesizes distinct voices for **Dante**, **Rocco**, and **Lucia** via free `edge-tts` (`espeak-ng` fallback) and saves exact speech timestamps to `timeline.json`.
3. **`renderer/scene.html` + `renderer/render_clip.mjs` + `renderer/props_gallery.html`** — Loads rigged CC0 humanoid `.glb` models (`dante.glb`, `rocco.glb`, `lucia.glb`) and 3D sets/props via Three.js `GLTFLoader` in headless Chromium (`720x1280` piped to `ffmpeg`, or `--gallery <out.png>` for the CC0 prop showcase).
4. **`scripts/finish.sh` + `scripts/make_srt.py` + `scripts/burn_subs.sh`** — Applies the `480x854` → `720x1280` PS2 look, `1.5x` speed-up, exact timed `.srt`, and bold yellow `9:16` subtitles → `final.mp4`.
5. **`scripts/youtube_upload.py`** — Uploads `final.mp4` via YouTube Data API v3 with title, description, and `#Shorts` hashtags.

## GitHub Actions Setup

- Workflow: `.github/workflows/ps2-sitcom.yml`
- Secrets (*Settings → Secrets and variables → Actions*):
  - `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN`
  - `HF_TOKEN` (optional free Hugging Face token to avoid anonymous ZeroGPU rate limits on `Hunyuan3D-2`)
- Run manually under **Actions → PS2 Sitcom Render & YouTube Shorts → Run workflow** (`episode: ai` for an Ollama-written story, `next` for the next un-uploaded episode, or a specific slug like `03-arizona-boat`).
