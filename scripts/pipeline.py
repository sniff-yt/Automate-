#!/usr/bin/env python3
"""End-to-end free PS2 sitcom episode pipeline runner.

Automates:
1. Free 3D PS2 clip generation (edge-tts voices + Three.js/Playwright 3D renderer)
   when --generate is passed and clip1.mp4 / clip2.mp4 are missing.
2. Post-processing with finish.sh (trim black fade, concat, PS2 pixelate, 1.5x speed).
3. Subtitle generation with make_srt.py (exact timeline.json or faster-whisper).
4. Burning yellow 9:16 subtitles with burn_subs.sh -> final.mp4.
5. Optional upload to YouTube Shorts via youtube_upload.py.
6. Optional Android notification via agy-notify.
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


def render_free_3d_clips(ep_dir: Path) -> bool:
    """Synthesize TTS dialogue + render 3D PS2 clips with Three.js & Playwright."""
    tts_script = RENDERER_DIR / "tts_builder.py"
    render_script = RENDERER_DIR / "render_clip.mjs"
    if not tts_script.exists() or not render_script.exists():
        raise FileNotFoundError(f"Free 3D renderer files not found in {RENDERER_DIR}")

    print(f"[0/3] Synthesizing character voices for {ep_dir.name}...")
    subprocess.run(["python3", str(tts_script), str(ep_dir)], check=True)

    print(f"[0/3] Rendering PS2 3D scenes for {ep_dir.name} via Three.js + Playwright...")
    subprocess.run(["node", str(render_script), str(ep_dir)], check=True)
    return (ep_dir / "clip1.mp4").exists() and (ep_dir / "clip2.mp4").exists()


def maybe_prepare_clips(ep_dir: Path, generate: bool, force: bool) -> bool:
    clip1 = ep_dir / "clip1.mp4"
    clip2 = ep_dir / "clip2.mp4"
    if clip1.exists() and clip2.exists() and not force:
        return True
    if not generate:
        return False
    return render_free_3d_clips(ep_dir)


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
        if not maybe_prepare_clips(ep_dir, generate=generate, force=force):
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
    parser.add_argument("episode", nargs="?", help="Episode slug or path (omit with --batch or --next).")
    parser.add_argument("--batch", action="store_true", help="Process all episodes in ./episodes/.")
    parser.add_argument("--next", action="store_true", help="Pick the next un-uploaded episode automatically.")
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
    )
    if not ok:
        print(f"Nothing rendered for {ep_path.name} (ensure clip1.mp4 & clip2.mp4 exist, or pass --generate/--force).")


if __name__ == "__main__":
    main()
