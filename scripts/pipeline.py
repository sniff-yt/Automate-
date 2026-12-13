#!/usr/bin/env python3
"""End-to-end free PS2 sitcom episode pipeline runner.

Automates:
1. Optional local AI story creation via Ollama (ai_builder.py --new-episode).
2. Free 3D PS2 clip generation:
   - Optional AI 3D prop generation via Hunyuan3D-2 (gradio_client, CC0 fallback)
   - Free neural TTS dialogue synthesis (edge-tts)
   - Rigged GLB 3D scene rendering (Three.js GLTFLoader + Playwright)
3. Post-processing with finish.sh (trim black fade, concat, PS2 pixelate, 1.5x speed).
4. Subtitle generation with make_srt.py (exact timeline.json or faster-whisper).
5. Burning yellow 9:16 subtitles with burn_subs.sh -> final.mp4.
6. Optional upload to YouTube Shorts via youtube_upload.py.
7. Optional Android notification via agy-notify.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
RENDERER_DIR = ROOT / "renderer"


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


def render_free_3d_clips(ep_dir: Path, use_hunyuan: bool = True) -> bool:
    """Optionally generate 3D prop via Hunyuan3D-2, synthesize TTS, and render GLB clips."""
    ai_script = RENDERER_DIR / "ai_builder.py"
    tts_script = RENDERER_DIR / "tts_builder.py"
    render_script = RENDERER_DIR / "render_clip.mjs"
    if not tts_script.exists() or not render_script.exists():
        raise FileNotFoundError(f"Free 3D renderer files not found in {RENDERER_DIR}")

    if use_hunyuan and ai_script.exists():
        subprocess.run(["python3", str(ai_script), "--gen-prop", str(ep_dir)], check=False)

    print(f"[0/3] Synthesizing character voices for {ep_dir.name}...")
    subprocess.run(["python3", str(tts_script), str(ep_dir)], check=True)

    print(f"[0/3] Rendering rigged GLB PS2 scenes for {ep_dir.name} via Three.js + Playwright...")
    subprocess.run(["node", str(render_script), str(ep_dir)], check=True)
    return (ep_dir / "clip1.mp4").exists() and (ep_dir / "clip2.mp4").exists()


def maybe_prepare_clips(ep_dir: Path, generate: bool, force: bool, use_hunyuan: bool = True) -> bool:
    clip1 = ep_dir / "clip1.mp4"
    clip2 = ep_dir / "clip2.mp4"
    if clip1.exists() and clip2.exists() and not force:
        return True
    if not generate:
        return False
    return render_free_3d_clips(ep_dir, use_hunyuan=use_hunyuan)


def process_episode(
    ep_dir: Path,
    generate: bool = False,
    force: bool = False,
    do_notify: bool = False,
    upload: bool = False,
    privacy: str = "private",
    use_hunyuan: bool = True,
) -> bool:
    final_mp4 = ep_dir / "final.mp4"
    rendered = False

    if not final_mp4.exists() or force:
        if not maybe_prepare_clips(ep_dir, generate=generate, force=force, use_hunyuan=use_hunyuan):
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


def find_next_episode(episodes_dir: Path) -> Path | None:
    for ep in sorted(episodes_dir.iterdir()):
        if ep.is_dir() and (ep / "episode.json").exists() and not (ep / "youtube_uploaded.json").exists():
            return ep
    return None


def main() -> None:
    load_dotenv(ROOT / "config.env")
    load_dotenv(ROOT / ".env")

    parser = argparse.ArgumentParser(description="Automate free PS2 3D sitcom rendering and YouTube Shorts upload.")
    parser.add_argument("episode", nargs="?", help="Episode slug or path (omit with --batch, --next, or --ai-story).")
    parser.add_argument("--batch", action="store_true", help="Process all episodes in ./episodes/.")
    parser.add_argument("--next", action="store_true", help="Pick the next un-uploaded episode automatically.")
    parser.add_argument("--ai-story", action="store_true", help="Use local Ollama LLM to write a brand-new episode first.")
    parser.add_argument("--no-hunyuan", action="store_true", help="Skip Hunyuan3D-2 and use bundled CC0 GLB props directly.")
    parser.add_argument("--generate", action="store_true", help="Render clip1.mp4 & clip2.mp4 using the free 3D/TTS renderer.")
    parser.add_argument("--force", action="store_true", help="Re-render even if clips/final.mp4 exist.")
    parser.add_argument("--notify", action="store_true", help="Send Android notification via agy-notify.")
    parser.add_argument("--upload", action="store_true", help="Upload rendered final.mp4 to YouTube Shorts.")
    parser.add_argument(
        "--privacy",
        default=os.environ.get("YOUTUBE_PRIVACY", "private"),
        choices=["private", "unlisted", "public"],
        help="YouTube upload privacy (default: private).",
    )
    args = parser.parse_args()

    episodes_dir = ROOT / "episodes"
    use_hunyuan = not args.no_hunyuan

    if args.ai_story:
        import sys
        sys.path.insert(0, str(RENDERER_DIR))
        import ai_builder  # type: ignore

        ep_dir = ai_builder.generate_story_with_ollama(model=os.environ.get("OLLAMA_MODEL", "qwen2.5:1.5b"))
        process_episode(
            ep_dir,
            generate=True,
            force=True,
            do_notify=args.notify,
            upload=args.upload,
            privacy=args.privacy,
            use_hunyuan=use_hunyuan,
        )
        return

    if args.next:
        nxt = find_next_episode(episodes_dir)
        if not nxt:
            print("All episodes have already been uploaded!")
            return
        print(f"Selected next episode: {nxt.name}")
        process_episode(
            nxt,
            generate=args.generate,
            force=args.force,
            do_notify=args.notify,
            upload=args.upload,
            privacy=args.privacy,
            use_hunyuan=use_hunyuan,
        )
        return

    if args.batch:
        processed = 0
        for ep in sorted(episodes_dir.iterdir()):
            if ep.is_dir() and process_episode(
                ep,
                generate=args.generate,
                force=args.force,
                do_notify=args.notify,
                upload=args.upload,
                privacy=args.privacy,
                use_hunyuan=use_hunyuan,
            ):
                processed += 1
        print(f"Batch complete: processed {processed} episode(s).")
        return

    if not args.episode:
        parser.print_help()
        return

    ep_path = Path(args.episode)
    if not ep_path.exists():
        ep_path = episodes_dir / args.episode
    if not ep_path.is_dir():
        raise SystemExit(f"Episode folder not found: {ep_path}")

    ok = process_episode(
        ep_path.resolve(),
        generate=args.generate,
        force=args.force,
        do_notify=args.notify,
        upload=args.upload,
        privacy=args.privacy,
        use_hunyuan=use_hunyuan,
    )
    if not ok:
        print(f"Nothing rendered for {ep_path.name} (ensure clip1.mp4 & clip2.mp4 exist, or pass --generate/--force).")


if __name__ == "__main__":
    main()
