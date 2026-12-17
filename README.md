# PS2 AI Sitcom Automation (`/storage/emulated/0/Shorts`)

100% free, zero-billing **GitHub Actions** pipeline that writes stories via a local LLM (`Ollama`), generates custom 3D props (`Hunyuan3D-2` via `gradio_client` with CC0 `.glb` fallbacks), animates rigged CC0 humanoid `.glb` characters (`Three.js` + `Playwright` + `edge-tts`), edits with `ffmpeg`, burns yellow subtitles, and uploads to **YouTube Shorts**.

## How It Works

1. **`renderer/ai_builder.py`**
   - `--new-episode`: Runs `ollama run qwen2.5:1.5b` (via strict JSON API + retries) directly inside GitHub Actions to invent a brand-new PS2 `"Mm."` episode (`episodes/ai-.../episode.json`).
   - `--gen-prop`: Generates a reference image (`FLUX.1-schnell`, `Z-Image-Turbo`, `Pollinations.ai`), prioritizes unlimited local/Colab GPUs (`MODLY_URL` / `COMFYUI_URL`) when configured, cascades across HF AI 3D Spaces (`Hunyuan3D-2`, `TRELLIS`, `TRELLIS.2`, `Hi3DGen`, `Hunyuan3D-2.1`, `Hunyuan3D-2mv`, `TripoSG`, `InstantMesh`, `Flux-TRELLIS`, `Shap-E`) with infinite timeout, then searches 8,500+ realistic CC0 GLB models (`mintdotgg/free-3d-models`), and finally falls back offline to curated CC0 props in `renderer/assets/`.
2. **`renderer/tts_builder.py`** — Synthesizes distinct voices for **Dante**, **Rocco**, and **Lucia** via free `edge-tts` (`espeak-ng` fallback) and saves exact speech timestamps to `timeline.json`.
3. **`renderer/scene.html` + `renderer/render_clip.mjs` + `renderer/props_gallery.html`** — Loads custom rigged human `.glb` cast models (`lucia.glb` tailored single-breasted open blazer + black scoop tee + stern brows + full ponytail, `dante.glb` smooth salt-and-pepper hair + wire glasses + high mock-turtleneck + belted charcoal slacks, `rocco.glb` fitted Kelly green Adidas tracksuit with 3D-rasterized 512×512 double white stripes & piping + pot-belly undershirt + auburn curls) with natural arm-down poses, finger pointing & lip-sync morphs, covered wooden porch desert ranch house with balustrade spindles, continuous undulating terracotta desert terrain with Monument Valley sandstone mesas, textured `boat.glb` cabin sailboat on a weathered rusty A-frame trailer with caster wheel, and 20+ CC0 props via Three.js `GLTFLoader` + `MeshoptDecoder` in headless Chromium (`720x1280` piped to `ffmpeg`, or `--gallery <out.png>`).
4. **`scripts/finish.sh` + `scripts/make_srt.py` + `scripts/burn_subs.sh`** — Applies the `406x720` bilinear-filtered PS2 look, `1.5x` speed-up, exact timed `.srt`, and compact yellow single-line `9:16` subtitles → `final.mp4`.
5. **`scripts/youtube_upload.py`** — Uploads `final.mp4` via YouTube Data API v3 with title, description, and `#Shorts` hashtags.

## GitHub Actions Setup

- Workflow: `.github/workflows/ps2-sitcom.yml`
- Secrets (*Settings → Secrets and variables → Actions*):
  - `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN`
  - `HF_TOKEN` (optional free Hugging Face token to avoid anonymous ZeroGPU rate limits)
  - `MODLY_URL` / `COMFYUI_URL` (optional tunnel URLs to your PC/Colab/Kaggle GPU running Modly or ComfyUI for unlimited AI 3D generation)
- Run manually under **Actions → PS2 Sitcom Render & YouTube Shorts → Run workflow** (`episode: ai` for an Ollama-written story, `next` for the next un-uploaded episode, or a specific slug like `03-arizona-boat`).
