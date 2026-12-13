#!/usr/bin/env python3
"""End-to-end PS2 sitcom episode pipeline runner.

Automates:
1. Optional AI image/video generation via Google Gemini API (GEMINI_API_KEY)
   using Nano Banana (`gemini-nano-banana-3`) and Gemini Omni (`gemini-omni-1.2-flash`),
   or fal.ai (FAL_KEY), if cast/location/clips are missing.
2. Post-processing with finish.sh (trim black fade, concat, PS2 pixelate, 1.5x speed).
3. Subtitle generation with make_srt.py.
4. Burning yellow 9:16 subtitles with burn_subs.sh -> final.mp4.
5. Optional Android notification via agy-notify.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent


def load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def notify(title: str, message: str) -> None:
    if shutil.which("agy-notify"):
        subprocess.run(["agy-notify", "post", "-t", title, "-m", message], check=False)


def download_file(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "ps2-sitcom-pipeline/1.0"})
    with urllib.request.urlopen(req, timeout=120) as resp, dest.open("wb") as fh:
        shutil.copyfileobj(resp, fh)


# ---------------------------------------------------------------------------
# Google Gemini API backend (Nano Banana 3 images + Gemini Omni 1.2 video)
# ---------------------------------------------------------------------------

def _gemini_post(path: str, api_key: str, payload: dict) -> dict:
    url = f"https://generativelanguage.googleapis.com/v1beta/{path.lstrip('/')}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Gemini API HTTP {exc.code} on {path}: {detail}") from exc


def _extract_gemini_media_bytes(resp: dict, kind: str) -> bytes | None:
    """Recursively find base64-encoded image or video bytes in Gemini responses."""
    # Interactions API steps / outputs
    for key in ("outputs", "steps", "candidates"):
        if key in resp and isinstance(resp[key], list):
            for item in resp[key]:
                found = _extract_gemini_media_bytes(item, kind)
                if found:
                    return found

    if "content" in resp:
        content = resp["content"]
        if isinstance(content, dict):
            found = _extract_gemini_media_bytes(content, kind)
            if found:
                return found
        elif isinstance(content, list):
            for part in content:
                if isinstance(part, dict):
                    found = _extract_gemini_media_bytes(part, kind)
                    if found:
                        return found

    if "parts" in resp and isinstance(resp["parts"], list):
        for part in resp["parts"]:
            if isinstance(part, dict):
                found = _extract_gemini_media_bytes(part, kind)
                if found:
                    return found

    # Direct media keys
    inline = resp.get("inlineData") or resp.get("inline_data")
    if isinstance(inline, dict) and inline.get("data"):
        mime = str(inline.get("mimeType") or inline.get("mime_type") or "")
        if not mime or kind in mime:
            return base64.b64decode(inline["data"])

    media_block = resp.get(kind)
    if isinstance(media_block, dict) and media_block.get("data"):
        return base64.b64decode(media_block["data"])

    if resp.get("type") == kind and resp.get("data"):
        return base64.b64decode(resp["data"])

    return None


def gemini_generate_image(prompt: str, aspect_ratio: str, dest: Path, api_key: str, model: str) -> None:
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
            "imageConfig": {
                "aspectRatio": aspect_ratio,
                "imageSize": "2K",
            },
        },
    }
    resp = _gemini_post(f"models/{model}:generateContent", api_key, payload)
    raw = _extract_gemini_media_bytes(resp, "image")
    if not raw:
        raise RuntimeError(f"No image bytes returned by {model}: {json.dumps(resp)[:500]}")
    dest.write_bytes(raw)


def gemini_generate_video(
    prompt: str,
    ref_images: list[Path],
    dest: Path,
    api_key: str,
    model: str,
) -> None:
    input_blocks: list[dict] = [{"type": "text", "text": prompt}]
    for img_path in ref_images:
        b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
        input_blocks.append(
            {
                "type": "image",
                "data": b64,
                "mime_type": "image/png",
            }
        )

    payload = {
        "model": model,
        "input": input_blocks,
        "response_format": {
            "type": "video",
            "duration": "15s",
            "resolution": "720p",
            "aspect_ratio": "9:16",
        },
    }
    resp = _gemini_post("interactions", api_key, payload)
    raw = _extract_gemini_media_bytes(resp, "video")
    if not raw:
        raise RuntimeError(f"No video bytes returned by {model}: {json.dumps(resp)[:500]}")
    dest.write_bytes(raw)


# ---------------------------------------------------------------------------
# fal.ai API backend (optional alternative)
# ---------------------------------------------------------------------------

def _fal_request(url: str, key: str, payload: dict | None = None) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method="POST" if payload is not None else "GET",
        headers={
            "Authorization": f"Key {key}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fal_run_queue(model_id: str, payload: dict, key: str) -> dict:
    submitted = _fal_request(f"https://queue.fal.run/{model_id}", key, payload)
    status_url = submitted["status_url"]
    response_url = submitted["response_url"]
    while True:
        st = _fal_request(status_url, key)
        if st.get("status") == "COMPLETED":
            return _fal_request(response_url, key)
        if st.get("status") in {"FAILED", "CANCELLED"}:
            raise RuntimeError(f"fal job failed for {model_id}: {st}")
        time.sleep(5)


def _to_data_uri(p: Path) -> str:
    return f"data:image/png;base64,{base64.b64encode(p.read_bytes()).decode('ascii')}"


# ---------------------------------------------------------------------------
# Asset orchestration
# ---------------------------------------------------------------------------

def ensure_cast_and_location(ep_dir: Path, provider: str) -> tuple[dict[str, Path], Path]:
    cast_dir = ROOT / "cast"
    cast_imgs = {
        "LUCIA": cast_dir / "lucia.png",
        "DANTE": cast_dir / "dante.png",
        "ROCCO": cast_dir / "rocco.png",
    }
    cast_md = cast_dir / "cast_sheets.md"
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    fal_key = os.environ.get("FAL_KEY", "").strip()

    if any(not p.exists() for p in cast_imgs.values()) and cast_md.exists():
        sections = cast_md.read_text(encoding="utf-8").split("## ")
        for sec in sections[1:]:
            name = sec.splitlines()[0].strip().upper()
            if name in cast_imgs and not cast_imgs[name].exists():
                prompt = sec.split("```")[1].strip()
                print(f"[api:{provider}] generating cast sheet for {name}...")
                if provider == "gemini":
                    model = os.environ.get("GEMINI_IMAGE_MODEL", "gemini-nano-banana-3")
                    gemini_generate_image(prompt, "4:3", cast_imgs[name], gemini_key, model)
                else:
                    model = os.environ.get("FAL_IMAGE_MODEL", "fal-ai/nano-banana-2")
                    res = fal_run_queue(model, {"prompt": prompt, "aspect_ratio": "4:3", "resolution": "2K"}, fal_key)
                    download_file(res["images"][0]["url"], cast_imgs[name])

    loc_img = ep_dir / "location.png"
    loc_prompt_file = ep_dir / "prompts" / "location.txt"
    if not loc_img.exists() and loc_prompt_file.exists():
        prompt = loc_prompt_file.read_text(encoding="utf-8").strip()
        print(f"[api:{provider}] generating location for {ep_dir.name}...")
        if provider == "gemini":
            model = os.environ.get("GEMINI_IMAGE_MODEL", "gemini-nano-banana-3")
            gemini_generate_image(prompt, "16:9", loc_img, gemini_key, model)
        else:
            model = os.environ.get("FAL_IMAGE_MODEL", "fal-ai/nano-banana-2")
            res = fal_run_queue(model, {"prompt": prompt, "aspect_ratio": "16:9", "resolution": "2K"}, fal_key)
            download_file(res["images"][0]["url"], loc_img)

    return cast_imgs, loc_img


def maybe_generate_assets(ep_dir: Path, generate: bool) -> bool:
    """Ensure clip1.mp4 & clip2.mp4 exist; optionally generate via Gemini or fal.ai."""
    clip1 = ep_dir / "clip1.mp4"
    clip2 = ep_dir / "clip2.mp4"
    if clip1.exists() and clip2.exists():
        return True
    if not generate:
        return False

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    fal_key = os.environ.get("FAL_KEY", "").strip()
    preferred = os.environ.get("PROVIDER", "").strip().lower()

    if preferred == "fal" and fal_key:
        provider = "fal"
    elif gemini_key:
        provider = "gemini"
    elif fal_key:
        provider = "fal"
    else:
        print(
            f"[skip] {ep_dir.name}: clip1.mp4 / clip2.mp4 missing and neither GEMINI_API_KEY nor FAL_KEY is set in {ROOT / 'config.env'} (or .env)."
        )
        return False

    cast_imgs, loc_img = ensure_cast_and_location(ep_dir, provider)
    refs_1 = [cast_imgs["LUCIA"], cast_imgs["DANTE"], loc_img]
    refs_2 = [cast_imgs["ROCCO"], cast_imgs["DANTE"], cast_imgs["LUCIA"], loc_img]

    if not clip1.exists():
        prompt1 = (ep_dir / "prompts" / "clip1.txt").read_text(encoding="utf-8").strip()
        print(f"[api:{provider}] generating clip1.mp4 for {ep_dir.name}...")
        if provider == "gemini":
            vmodel = os.environ.get("GEMINI_VIDEO_MODEL", "gemini-omni-1.2-flash")
            gemini_generate_video(prompt1, refs_1, clip1, gemini_key, vmodel)
        else:
            vmodel = os.environ.get("FAL_VIDEO_MODEL", "fal-ai/seedance-2.5/reference-to-video")
            res = fal_run_queue(
                vmodel,
                {
                    "prompt": prompt1,
                    "image_urls": [_to_data_uri(p) for p in refs_1],
                    "aspect_ratio": "9:16",
                    "duration": "15",
                    "resolution": "720p",
                    "generate_audio": True,
                },
                fal_key,
            )
            download_file(res["video"]["url"], clip1)

    if not clip2.exists():
        prompt2 = (ep_dir / "prompts" / "clip2.txt").read_text(encoding="utf-8").strip()
        print(f"[api:{provider}] generating clip2.mp4 for {ep_dir.name}...")
        if provider == "gemini":
            vmodel = os.environ.get("GEMINI_VIDEO_MODEL", "gemini-omni-1.2-flash")
            gemini_generate_video(prompt2, refs_2, clip2, gemini_key, vmodel)
        else:
            vmodel = os.environ.get("FAL_VIDEO_MODEL", "fal-ai/seedance-2.5/reference-to-video")
            res = fal_run_queue(
                vmodel,
                {
                    "prompt": prompt2,
                    "image_urls": [_to_data_uri(p) for p in refs_2],
                    "aspect_ratio": "9:16",
                    "duration": "15",
                    "resolution": "720p",
                    "generate_audio": True,
                },
                fal_key,
            )
            download_file(res["video"]["url"], clip2)

    return clip1.exists() and clip2.exists()


def process_episode(
    ep_dir: Path,
    generate: bool = False,
    force: bool = False,
    do_notify: bool = False,
    upload: bool = False,
    privacy: str = "private",
) -> bool:
    final_mp4 = ep_dir / "final.mp4"
    rendered = False

    if not final_mp4.exists() or force:
        if not maybe_generate_assets(ep_dir, generate=generate):
            return False

        finish_sh = SCRIPTS_DIR / "finish.sh"
        burn_sh = SCRIPTS_DIR / "burn_subs.sh"
        make_srt = SCRIPTS_DIR / "make_srt.py"

        print(f"[1/3] Running finish.sh on {ep_dir.name}...")
        subprocess.run(
            ["bash", str(finish_sh), str(ep_dir / "ep"), str(ep_dir / "clip1.mp4"), str(ep_dir / "clip2.mp4")],
            check=True,
        )

        print(f"[2/3] Generating subtitles for {ep_dir.name}...")
        subprocess.run(["python3", str(make_srt), str(ep_dir)], check=True)

        print(f"[3/3] Burning yellow subtitles -> {final_mp4}...")
        subprocess.run(
            ["bash", str(burn_sh), str(ep_dir / "ep-ps2.mp4"), str(ep_dir / "ep.srt"), str(final_mp4)],
            check=True,
        )
        rendered = True
        if do_notify:
            notify("PS2 Sitcom Ready", f"Rendered {ep_dir.name}/final.mp4")

    if upload and final_mp4.exists() and not (ep_dir / "youtube_uploaded.json").exists():
        uploader = SCRIPTS_DIR / "youtube_upload.py"
        print(f"[youtube] Uploading {ep_dir.name}/final.mp4 ({privacy})...")
        subprocess.run(
            ["python3", str(uploader), str(ep_dir), "--privacy", privacy],
            check=True,
        )
        rendered = True

    return rendered


def main() -> None:
    load_dotenv(ROOT / "config.env")
    load_dotenv(ROOT / ".env")

    parser = argparse.ArgumentParser(description="Automate PS2 AI sitcom episode rendering.")
    parser.add_argument("episode", nargs="?", help="Episode slug or path (omit with --batch).")
    parser.add_argument("--batch", action="store_true", help="Process all ready episodes in ./episodes/.")
    parser.add_argument("--generate", action="store_true", help="Call Gemini (or fal.ai) API if clips are missing.")
    parser.add_argument("--force", action="store_true", help="Re-render even if final.mp4 exists.")
    parser.add_argument("--notify", action="store_true", help="Send Android notification via agy-notify.")
    parser.add_argument("--upload", action="store_true", help="Upload rendered final.mp4 to YouTube Shorts.")
    parser.add_argument(
        "--privacy",
        default=os.environ.get("YOUTUBE_PRIVACY", "private"),
        choices=["private", "unlisted", "public"],
        help="YouTube upload privacy (default: private).",
    )
    args = parser.parse_args()

    if args.batch:
        episodes_dir = ROOT / "episodes"
        processed = 0
        for ep in sorted(episodes_dir.iterdir()):
            if ep.is_dir() and process_episode(
                ep,
                generate=args.generate,
                force=args.force,
                do_notify=args.notify,
                upload=args.upload,
                privacy=args.privacy,
            ):
                processed += 1
        print(f"Batch complete: processed {processed} episode(s).")
        return

    if not args.episode:
        parser.print_help()
        return

    ep_path = Path(args.episode)
    if not ep_path.exists():
        ep_path = ROOT / "episodes" / args.episode
    if not ep_path.is_dir():
        raise SystemExit(f"Episode folder not found: {ep_path}")

    ok = process_episode(
        ep_path.resolve(),
        generate=args.generate,
        force=args.force,
        do_notify=args.notify,
        upload=args.upload,
        privacy=args.privacy,
    )
    if not ok:
        print(f"Nothing rendered for {ep_path.name} (ensure clip1.mp4 & clip2.mp4 exist, or pass --force/--generate).")


if __name__ == "__main__":
    main()
